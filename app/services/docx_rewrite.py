"""Word 简历的保格式改写。

设计目标：只改文字，不改任何格式。

python-docx 里一个段落由若干 run 组成，run 的 <w:rPr> 保存字体、字号、
加粗、颜色等样式，<w:t> 保存文字。本模块只给 run.text 赋值——
python-docx 在替换 text 时会保留 <w:rPr>，所以样式节点一个字节都不动。

不改的东西：段落样式、run 样式、表格结构、分栏、页眉页脚、图片、编号。
改不了的东西：文字变长后的换行位置（这是排版引擎的行为，不是样式被改）。
"""
from __future__ import annotations

import io
import logging
import re
from typing import Any

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from app.agent.llm import call_structured
from app.agent.prompts import DOCX_REWRITE_SYSTEM
from app.agent.schemas import DocxRewriteBatch

logger = logging.getLogger(__name__)

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

_MARKDOWN_RE = re.compile(r"[#*_`~]")
_DIGITS_RE = re.compile(r"\d+")
_LATIN_CJK_RE = re.compile(r"[\u4e00-\u9fffA-Za-z]")
_MIN_RUN_CHARS = 3
_MAX_RUNS = 150

# mock 模式下的保守同义替换：等长、不引入新事实，仅用于离线演示与测试。
_MOCK_SYNONYMS = (
    ("负责", "承担"),
    ("进行", "开展"),
    ("使用", "运用"),
    ("完成", "达成"),
)


def iter_paragraphs(document: Document):
    """按文档顺序遍历所有段落，包含表格单元格里的段落。

    直接遍历 XML 的 <w:p> 节点，避免 document.paragraphs 漏掉表格内容，
    也避免合并单元格在 cells 迭代中被重复处理。
    """
    for el in document.element.body.iter(qn("w:p")):
        yield Paragraph(el, document)


def extract_docx_text(content: bytes) -> str:
    """从 docx 提取纯文本，用于填入表单让用户在改写前确认内容。"""
    doc = Document(io.BytesIO(content))
    lines = []
    for para in iter_paragraphs(doc):
        text = para.text.rstrip()
        if text.strip():
            lines.append(text)
    return "\n".join(lines)


def _collect_runs(document: Document) -> list[dict[str, Any]]:
    """收集值得改写的 run，带上所在段落作为上下文。"""
    units: list[dict[str, Any]] = []
    for para in iter_paragraphs(document):
        para_text = para.text.strip()
        for run in para.runs:
            text = run.text
            if len(text.strip()) < _MIN_RUN_CHARS:
                continue
            if not _LATIN_CJK_RE.search(text):
                continue  # 纯数字、日期、分隔线等不改
            units.append({
                "id": len(units),
                "run": run,
                "text": text,
                "context": para_text[:180],
            })
            if len(units) >= _MAX_RUNS:
                return units
    return units


def _accept(original: str, rewritten: Any) -> str:
    """确定性校验：不通过就保留原文，宁可不改也不能破坏事实或排版。"""
    if not isinstance(rewritten, str):
        return original
    new = rewritten.strip()
    if not new:
        return original
    if _MARKDOWN_RE.search(new) or "\n" in new or "\r" in new:
        return original
    # 数字（年份、百分比、数量）必须与原文完全一致，防止编造指标
    if _DIGITS_RE.findall(original) != _DIGITS_RE.findall(new):
        return original
    # 长度差异过大必然改变换行位置，直接放弃这条改写
    if not (len(original) * 0.7 <= len(new) <= len(original) * 1.3):
        return original
    return new


def rewrite_docx(
    content: bytes,
    jd_text: str,
    job_type: str = "其他",
) -> tuple[bytes, dict[str, Any]]:
    """保格式改写整份 docx，返回（新文档字节, 元信息）。"""
    doc = Document(io.BytesIO(content))
    units = _collect_runs(doc)
    if not units:
        raise ValueError("文档中没有可改写的文字（可能是图片版简历）")

    lines = []
    for unit in units:
        text = unit["text"].strip()
        context = unit["context"]
        if text == context:
            lines.append(f'{unit["id"]} | {text}')
        else:
            lines.append(f'{unit["id"]} | {text} | 所在段落：{context}')

    user_text = (
        f"目标岗位：{job_type}\n"
        f"岗位 JD：\n{jd_text[:3000]}\n\n"
        "下面是需要改写的文字片段（id | 原文 | 所在段落）：\n"
        + "\n".join(lines)
    )

    result, meta = call_structured(
        [
            {"role": "system", "content": DOCX_REWRITE_SYSTEM},
            {"role": "user", "content": user_text},
        ],
        "rewrite_docx_runs",
        "逐片段润色简历文字，保持事实与长度不变",
        DocxRewriteBatch,
        temperature=0.2,
        mock_context={
            "jd_text": jd_text,
            "runs": [{"id": u["id"], "text": u["text"], "context": u["context"]} for u in units],
        },
    )

    mapping = {item.id: item.text for item in result.items}
    expected = {u["id"] for u in units}
    if set(mapping) != expected or len(result.items) != len(units):
        logger.warning(
            "docx 改写结果编号不匹配：期望 %s 项，实得 %s 项，全部保留原文",
            len(units), len(result.items),
        )
        changed = 0
    else:
        changed = 0
        for unit in units:
            original = unit["text"]
            new = _accept(original, mapping.get(unit["id"], original))
            if new != original:
                # 只动 <w:t>；run 的 <w:rPr> 不会被 python-docx 改写
                unit["run"].text = new
                changed += 1

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue(), {
        "runs": len(units),
        "changed": changed,
        "tokens": meta.tokens,
        "strategy": meta.strategy,
        "interview": result.interview,
        "review_notes": result.review_notes,
    }


def mock_rewrite_runs(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """离线桩：等长同义词替换，方便在没有模型时演示"改文字不改格式"。"""
    items = []
    for run in runs:
        text = run.get("text", "")
        new = text
        for old, replacement in _MOCK_SYNONYMS:
            if old in new:
                new = new.replace(old, replacement, 1)
                break
        items.append({"id": run.get("id", 0), "text": new})
    return items
