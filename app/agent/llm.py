"""大模型调用封装：强制结构化输出 + 策略降级 + 校验修复 + token 计量。

设计要点：
1. 不再让模型自由输出文本再切分，而是用 function calling 强制产出 JSON Schema 规定的结构。
2. 不同供应商对 tool_choice 的支持程度不同，这里按 forced → required → auto → json_object 逐级降级，
   并缓存首个可用策略，避免每次调用重复试错。
3. 结构校验失败时把 Pydantic 的错误回灌给模型自修一次，而不是直接抛给用户。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Type

from pydantic import BaseModel, ValidationError

from app.config import settings


class LLMError(Exception):
    """大模型调用或结构化解析失败。"""


@dataclass
class CallMeta:
    tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    duration_ms: int = 0
    strategy: str = ""
    repaired: bool = False


_client = None
# tool_name -> 可用策略下标，避免重复试错
_strategy_cache: dict[str, int] = {}

STRATEGIES = ("forced_tool", "required", "auto", "json_object")


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI

        _client = OpenAI(
            api_key=settings.DEEPSEEK_API_KEY,
            base_url=settings.DEEPSEEK_BASE_URL,
            timeout=settings.AGENT_TIMEOUT,
            max_retries=0,  # 重试逻辑自己控制，便于统计与降级
        )
    return _client


def _tool_spec(tool_name: str, description: str, schema: Type[BaseModel]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool_name,
            "description": description,
            "parameters": schema.model_json_schema(),
        },
    }


def _loads(payload: str | None) -> dict[str, Any]:
    """容忍模型把 JSON 包在代码块或前后带解释文字的情况。"""
    if not payload:
        raise LLMError("模型没有返回结构化内容")
    text = payload.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise LLMError(f"模型输出不是 JSON：{text[:200]}")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise LLMError(f"JSON 解析失败：{e}")


def _extract_payload(resp: Any, tool_name: str) -> str | None:
    message = resp.choices[0].message
    for call in getattr(message, "tool_calls", None) or []:
        if call.function.name == tool_name:
            return call.function.arguments
    return message.content


def _call_once(messages: list[dict[str, str]], tool_name: str, description: str,
               schema: Type[BaseModel], temperature: float, strategy: str) -> tuple[str, int, int, int]:
    client = _get_client()
    kwargs: dict[str, Any] = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
    }

    if strategy == "json_object":
        # 最后一档：不依赖工具调用，直接要求 JSON 输出
        instruction = (
            "你必须只输出一个 JSON 对象，不要输出任何解释文字。"
            f"JSON 结构必须严格符合以下 JSON Schema：\n{json.dumps(schema.model_json_schema(), ensure_ascii=False)}"
        )
        kwargs["messages"] = [{"role": "system", "content": instruction}, *messages]
        kwargs["response_format"] = {"type": "json_object"}
    else:
        kwargs["tools"] = [_tool_spec(tool_name, description, schema)]
        if strategy == "forced_tool":
            kwargs["tool_choice"] = {"type": "function", "function": {"name": tool_name}}
        elif strategy == "required":
            kwargs["tool_choice"] = "required"
        else:
            kwargs["tool_choice"] = "auto"

    resp = client.chat.completions.create(**kwargs)
    payload = _extract_payload(resp, tool_name)
    usage = getattr(resp, "usage", None)
    total = usage.total_tokens if usage else 0
    prompt_tokens = getattr(usage, "prompt_tokens", 0) if usage else 0
    completion_tokens = getattr(usage, "completion_tokens", 0) if usage else 0
    return payload or "", total, prompt_tokens, completion_tokens


def _call_with_retry(messages: list[dict[str, str]], tool_name: str, description: str,
                     schema: Type[BaseModel], temperature: float) -> tuple[str, int, int, int, str]:
    """带瞬时错误重试与策略降级的单次结构化调用。"""
    start_idx = _strategy_cache.get(tool_name, 0)
    last_error: Exception | None = None

    for idx in range(start_idx, len(STRATEGIES)):
        strategy = STRATEGIES[idx]
        for attempt in range(3):
            try:
                payload, total, pt, ct = _call_once(
                    messages, tool_name, description, schema, temperature, strategy
                )
                if not payload.strip():
                    raise LLMError(f"策略 {strategy} 未返回内容")
                _strategy_cache[tool_name] = idx
                return payload, total, pt, ct, strategy
            except LLMError as e:
                last_error = e
                break  # 该策略拿不到内容，换下一档
            except Exception as e:  # 网络/限流/5xx 等瞬时错误
                last_error = e
                status = getattr(e, "status_code", None)
                if status and 400 <= status < 500 and status not in (408, 409, 429):
                    break  # 参数类错误换策略重试无意义
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))

    raise LLMError(f"结构化调用失败（{tool_name}）：{last_error}")


def call_structured(
    messages: list[dict[str, str]],
    tool_name: str,
    description: str,
    schema: Type[BaseModel],
    temperature: float = 0.2,
    mock_context: dict[str, Any] | None = None,
) -> tuple[BaseModel, CallMeta]:
    """调用大模型并返回通过校验的模型实例。"""
    started = time.time()

    if settings.AGENT_MOCK:
        from app.agent import mock

        data = mock.stub(tool_name, mock_context or {})
        try:
            instance = schema.model_validate(data)
        except ValidationError as e:
            raise LLMError(f"Mock 数据不符合 {schema.__name__}：{e}")
        return instance, CallMeta(
            tokens=0,
            duration_ms=int((time.time() - started) * 1000),
            strategy="mock",
        )

    payload, tokens, pt, ct, strategy = _call_with_retry(
        messages, tool_name, description, schema, temperature
    )
    meta = CallMeta(tokens=tokens, prompt_tokens=pt, completion_tokens=ct, strategy=strategy)

    try:
        instance = schema.model_validate(_loads(payload))
    except ValidationError as e:
        # 结构不合格：把错误回灌，让模型自修一次
        repair_messages = [
            *messages,
            {"role": "assistant", "content": payload},
            {
                "role": "user",
                "content": (
                    "上一次输出未通过结构校验，错误如下，请只输出修正后的完整 JSON：\n"
                    f"{e.errors()[:5]}"
                ),
            },
        ]
        payload2, tokens2, pt2, ct2, strategy2 = _call_with_retry(
            repair_messages, tool_name, description, schema, temperature
        )
        meta.tokens += tokens2
        meta.prompt_tokens += pt2
        meta.completion_tokens += ct2
        meta.strategy = strategy2
        meta.repaired = True
        try:
            instance = schema.model_validate(_loads(payload2))
        except ValidationError as e2:
            raise LLMError(f"结构校验两次失败（{tool_name}）：{e2.errors()[:3]}")

    meta.duration_ms = int((time.time() - started) * 1000)
    return instance, meta
