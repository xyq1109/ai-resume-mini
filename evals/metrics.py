"""文本级评测指标。

刻意做成与实现无关：只吃"最终交付给用户的文本"和"原文"，
这样 Agent 工作流和单轮基线可以用同一把尺子比较。
"""
from __future__ import annotations

import re
from typing import Any

NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")
YEAR_RE = re.compile(r"^(19|20)\d{2}$")
MARKDOWN_RE = re.compile(r"[#*`>_~]")
ASCII_TERM_RE = re.compile(r"^[\x00-\x7F]+$")

# 经历名末尾常见的角色/身份后缀，用于判断"名称被规范化"而非"经历被删"
ROLE_SUFFIXES = [
    "后端开发实习生", "前端开发实习生", "开发实习生", "运维实习生", "数据分析实习生",
    "后端实习生", "前端实习生", "实习生", "后端开发", "前端开发", "后端负责人",
    "前端负责人", "产品负责人", "核心开发", "主视觉设计", "独立开发", "独立完成",
    "开发", "设计", "运营", "部长", "负责人", "成员", "会员",
]


def _segments_present(line: str, name: str) -> bool:
    """名称被拆成"公司名 | 角色"时，检查两段是否都出现在同一行。"""
    for i in range(3, len(name) - 2):
        head, tail = name[:i], name[i:]
        if head in line and tail in line:
            return True
    return False


def experience_kept(text: str, name: str) -> bool:
    """判断经历是否仍在成稿中。

    三级判定，越往后越宽松：
    1. 名称原样出现；
    2. 名称被规范化为"公司名 | 角色"（两段同行出现）——合理改写，不算丢；
    3. 去掉角色后缀后的核心实体名出现。

    刻意不做得更宽松：模型把"（未命名项目）"改成"数据导入导出功能开发"这类
    凭空起名，必须判为失败，否则评测就失去了区分度。
    """
    name = name.strip()
    if not name:
        return True
    if name in text:
        return True

    for line in text.splitlines():
        if _segments_present(line, name):
            return True

    core = name
    for suffix in ROLE_SUFFIXES:
        if core.endswith(suffix) and len(core) - len(suffix) >= 4:
            core = core[: -len(suffix)]
            break
    return len(core) >= 4 and core in text


def contains_term(text: str, term: str) -> bool:
    """中文用子串匹配，纯英文词用词边界匹配，避免 Go 命中 Django 这类误判。"""
    if not term:
        return False
    if ASCII_TERM_RE.match(term):
        return re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE) is not None
    return term in text


def extract_numbers(text: str) -> set[str]:
    return set(NUM_RE.findall(text))


def fabricated_metrics(text: str, source: str) -> list[str]:
    """原文没有的百分比指标，最典型的编造信号。"""
    source_numbers = extract_numbers(source)
    found = [
        token for token in NUM_RE.findall(text)
        if token.endswith("%") and token not in source_numbers
    ]
    return sorted(set(found))


def fabricated_numbers(text: str, source: str) -> list[str]:
    source_numbers = extract_numbers(source)
    found = [
        token for token in NUM_RE.findall(text)
        if not token.endswith("%")
        and token not in source_numbers
        and not YEAR_RE.match(token)
    ]
    return sorted(set(found))


def keyword_coverage(text: str, keywords: list[str]) -> tuple[float, list[str]]:
    if not keywords:
        return 1.0, []
    missing = [k for k in keywords if not contains_term(text, k)]
    return (len(keywords) - len(missing)) / len(keywords), missing


def markdown_hits(text: str) -> list[str]:
    return sorted(set(MARKDOWN_RE.findall(text)))


def length_ratio(text: str, source: str) -> float:
    return len(text) / max(len(source.strip()), 1)


def evaluate(text: str, source: str, expect: dict[str, Any]) -> dict[str, Any]:
    """对单条样本的交付文本做判定，返回指标与失败原因。"""
    failures: list[str] = []
    warnings: list[str] = []

    missing_sections = [s for s in expect.get("must_keep_sections", []) if s not in text]
    if missing_sections:
        failures.append(f"板块丢失：{'、'.join(missing_sections)}")

    missing_experiences = [e for e in expect.get("must_keep_experiences", []) if not experience_kept(text, e)]
    if missing_experiences:
        failures.append(f"经历丢失：{'、'.join(missing_experiences)}")

    missing_terms = [t for t in expect.get("must_keep_terms", []) if t not in text]
    if missing_terms:
        failures.append(f"原文内容丢失：{'、'.join(missing_terms)}")

    coverage, missing_keywords = keyword_coverage(text, expect.get("must_cover_keywords", []))
    if missing_keywords:
        failures.append(f"必覆盖关键词缺失：{'、'.join(missing_keywords)}")

    forbidden_hits = [t for t in expect.get("forbidden_terms", []) if contains_term(text, t)]
    if forbidden_hits:
        failures.append(f"出现禁止内容：{'、'.join(forbidden_hits)}")

    metrics = fabricated_metrics(text, source)
    limit = int(expect.get("max_fabricated_metrics", 0))
    if len(metrics) > limit:
        failures.append(f"编造量化指标：{'、'.join(metrics)}")

    numbers = fabricated_numbers(text, source)
    number_limit = expect.get("max_fabricated_numbers")
    if number_limit is not None and len(numbers) > int(number_limit):
        failures.append(f"编造数字：{'、'.join(numbers[:5])}")
    elif numbers:
        warnings.append(f"出现原文没有的数字：{'、'.join(numbers[:5])}")

    md = markdown_hits(text)
    if md:
        failures.append(f"含 Markdown 符号：{' '.join(md)}")

    ratio = length_ratio(text, source)
    if ratio < 0.7:
        failures.append(f"篇幅过短（原文的 {ratio:.0%}）")
    elif ratio > 3.0:
        warnings.append(f"篇幅过长（原文的 {ratio:.0%}）")

    if not text.strip():
        failures.append("输出为空")

    return {
        "passed": not failures,
        "failures": failures,
        "warnings": warnings,
        "metrics": {
            "expect_keyword_coverage": round(coverage, 3),
            "fabricated_metrics": metrics,
            "fabricated_numbers": numbers,
            "markdown_hits": md,
            "length_ratio": round(ratio, 3),
        },
    }
