from openai import OpenAI
from app.config import settings
from app.prompts import RESUME_SYSTEM_PROMPT, RESUME_USER_TEMPLATE

_client = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=settings.DEEPSEEK_API_KEY,
            base_url=settings.DEEPSEEK_BASE_URL,
        )
    return _client


def optimize_resume(jd_text: str, resume_text: str) -> tuple[str, str, int]:
    """
    返回：(optimized_text, interview_text, total_tokens)
    """
    client = _get_client()
    resp = client.chat.completions.create(
        model=settings.DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": RESUME_SYSTEM_PROMPT},
            {"role": "user", "content": RESUME_USER_TEMPLATE.format(jd=jd_text, resume=resume_text)},
        ],
        temperature=0.3,  # 低温度，输出稳定不跑偏
    )
    content = resp.choices[0].message.content or ""
    tokens = resp.usage.total_tokens if resp.usage else 0

    # 简单切分【优化后的简历段落】和【面试自我介绍】
    optimized, interview = content, ""
    if "【面试自我介绍】" in content:
        parts = content.split("【面试自我介绍】", 1)
        optimized = parts[0].replace("【优化后的简历段落】", "").strip()
        interview = parts[1].strip()

    return optimized, interview, tokens
