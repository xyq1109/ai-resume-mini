"""结构化简历渲染为纯文本。

渲染是确定性的：同一份结构化结果永远得到同一段文本，
这样校验器测的字符串与最终交付给用户的字符串完全一致。
"""
from __future__ import annotations

from app.agent.schemas import OptimizedResume, ResumeBlock


def _render_block(block: ResumeBlock) -> list[str]:
    lines: list[str] = [block.title.strip()]

    if block.kind == "experiences":
        for exp in block.experiences:
            header = " | ".join(p for p in [exp.name.strip(), exp.role.strip(), exp.period.strip()] if p)
            if header:
                lines.append(header)
            if exp.tech_stack:
                lines.append("技术栈：" + " · ".join(s.strip() for s in exp.tech_stack if s.strip()))
            for bullet in exp.bullets:
                module = bullet.module.strip()
                detail = bullet.detail.strip()
                if module and detail:
                    lines.append(f"- {module}：{detail}")
                elif detail:
                    lines.append(f"- {detail}")
            lines.append("")
    elif block.kind == "skills":
        skills = [s.strip() for s in block.skills if s.strip()]
        if skills:
            lines.append("、".join(skills))
        lines.append("")
    elif block.kind == "education":
        for item in block.education:
            if item.strip():
                lines.append(item.strip())
        lines.append("")
    else:
        for para in block.paragraphs:
            if para.strip():
                lines.append(para.strip())
        lines.append("")

    return lines


def render_resume(resume: OptimizedResume, section_order: list[str] | None = None) -> str:
    """按计划顺序渲染；计划缺失或板块对不上时退回原有顺序。"""
    blocks = list(resume.blocks)

    if section_order:
        order_index = {title.strip(): i for i, title in enumerate(section_order)}
        blocks.sort(key=lambda b: order_index.get(b.title.strip(), len(order_index)))

    lines: list[str] = []
    if resume.name.strip():
        lines.append(resume.name.strip())
    if resume.headline.strip():
        lines.append(resume.headline.strip())
    if resume.summary.strip():
        lines.append("")
        lines.append(resume.summary.strip())
    if lines:
        lines.append("")

    for block in blocks:
        lines.extend(_render_block(block))

    text = "\n".join(lines)
    # 收敛多余空行，保持纯文本观感
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text.strip()


def render_review_notes(items: list[tuple[str, str]]) -> str:
    lines = []
    for change, reason in items:
        change, reason = change.strip(), reason.strip()
        if change and reason:
            lines.append(f"- {change}（{reason}）")
        elif change:
            lines.append(f"- {change}")
    return "\n".join(lines)
