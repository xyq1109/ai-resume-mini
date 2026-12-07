"""工具层：每个工具 = Prompt + 结构化契约 + 调用封装。

工具既供状态机节点调用，也通过 function calling 的 JSON Schema 暴露给模型，
因此"模型能做什么"和"模型产出什么形状"都在这里集中定义。
"""
from __future__ import annotations

from typing import Type

from pydantic import BaseModel

from app.agent import prompts
from app.agent.llm import CallMeta, call_structured
from app.agent.schemas import (
    FinalDeliverables,
    JDProfile,
    JudgeReport,
    OptimizedResume,
    ResumeProfile,
    RewritePlan,
)

TOOL_REGISTRY: dict[str, str] = {
    "extract_jd_profile": "从 JD 抽取结构化岗位画像",
    "extract_resume_profile": "把简历原文解析为结构化数据",
    "plan_rewrite": "生成改写计划：板块顺序、目标关键词、逐板块指令",
    "rewrite_resume": "按计划执行改写，产出结构化简历",
    "repair_resume": "针对校验问题做最小修复",
    "generate_final_deliverables": "一次生成面试自我介绍与改写说明",
    "judge_draft": "对改写稿做语义质检",
}

# 成本观测：记录每个工具实际送进模型的上下文字符数，用于定位重复内容
CONTEXT_SIZES: dict[str, int] = {}


# ---------- 上下文裁剪 ----------
# 同一份结构化数据在多个节点间反复全量重传是最大的 token 浪费源。
# 但实测表明：把简历原文裁成"骨架"会让模型丢失板块结构感，导致丢板块标题、
# 重复求职意向，修复轮次从 1.21 涨到 1.83，省下的输入 token 全被多出的修复吃掉。
# 因此只裁剪确定无害的部分：去掉 JSON 键名引号的紧凑排版、丢弃空字段、
# 去掉语义等价的重复内容。原文与成稿的完整正文一律保留。

def _jd_brief(jd: JDProfile) -> str:
    """岗位画像的紧凑表示：丢弃空字段，避免大段空数组占位。"""
    parts = []
    if jd.role_title:
        parts.append(f"岗位：{jd.role_title}")
    if jd.seniority:
        parts.append(f"职级：{jd.seniority}")
    if jd.must_have_skills:
        parts.append(f"硬性技能：{'、'.join(jd.must_have_skills)}")
    if jd.nice_to_have_skills:
        parts.append(f"加分项：{'、'.join(jd.nice_to_have_skills)}")
    if jd.responsibilities:
        parts.append("职责：" + "；".join(jd.responsibilities))
    if jd.keywords:
        parts.append(f"关键词：{'、'.join(jd.keywords)}")
    if jd.tone:
        parts.append(f"风格：{jd.tone}")
    return "\n".join(parts)


def _plan_brief(plan: RewritePlan, include_directives: bool = True) -> str:
    """改写计划的紧凑表示。"""
    parts = []
    if plan.strategy:
        parts.append(f"整体策略：{plan.strategy}")
    if plan.section_order:
        parts.append(f"板块顺序：{' → '.join(plan.section_order)}")
    if plan.target_keywords:
        parts.append(f"目标关键词：{'、'.join(plan.target_keywords)}")
    if include_directives and plan.directives:
        parts.append("逐板块指令：")
        for d in plan.directives:
            kw = f"（强化：{'、'.join(d.emphasis_keywords)}）" if d.emphasis_keywords else ""
            parts.append(f"  {d.position}. {d.section}{kw}：{d.instruction}")
    return "\n".join(parts)


def _profile_brief(profile: ResumeProfile) -> str:
    """改写/收尾节点需要的原文结构：保留正文但去掉空字段。

    与 model_dump_json() 的区别是紧凑排版，不带 JSON 键名和引号，
    中文场景下能省下可观的结构开销。
    """
    lines: list[str] = []
    if profile.name:
        lines.append(f"姓名：{profile.name}")
    if profile.headline:
        lines.append(f"求职意向：{profile.headline}")
    if profile.summary:
        lines.append(f"个人简介：{profile.summary}")
    for block in profile.blocks:
        lines.append(f"\n【{block.title}】")
        for exp in block.experiences:
            meta = " | ".join(p for p in (exp.name, exp.role, exp.period) if p)
            lines.append(f"  {meta}")
            if exp.tech_stack:
                lines.append(f"    技术栈：{'、'.join(exp.tech_stack)}")
            for b in exp.bullets:
                prefix = f"{b.module}：" if b.module else ""
                lines.append(f"    - {prefix}{b.detail}")
        if block.skills:
            lines.append("  " + "、".join(block.skills))
        for edu in block.education:
            lines.append(f"  {edu}")
        for para in block.paragraphs:
            lines.append(f"  {para}")
    return "\n".join(lines)


def _draft_brief(draft: OptimizedResume) -> str:
    """改写稿的紧凑表示，结构与 _profile_brief 对齐便于模型对照。"""
    lines: list[str] = []
    if draft.name:
        lines.append(f"姓名：{draft.name}")
    if draft.headline:
        lines.append(f"求职意向：{draft.headline}")
    if draft.summary:
        lines.append(f"个人简介：{draft.summary}")
    for block in draft.blocks:
        lines.append(f"\n【{block.title}】")
        for exp in block.experiences:
            meta = " | ".join(p for p in (exp.name, exp.role, exp.period) if p)
            lines.append(f"  {meta}")
            if exp.tech_stack:
                lines.append(f"    技术栈：{'、'.join(exp.tech_stack)}")
            for b in exp.bullets:
                prefix = f"{b.module}：" if b.module else ""
                lines.append(f"    - {prefix}{b.detail}")
        if block.skills:
            lines.append("  " + "、".join(block.skills))
        for edu in block.education:
            lines.append(f"  {edu}")
        for para in block.paragraphs:
            lines.append(f"  {para}")
    return "\n".join(lines)


def _run(
    tool_name: str,
    system: str,
    user: str,
    schema: Type[BaseModel],
    temperature: float = 0.2,
    mock_context: dict | None = None,
) -> tuple[BaseModel, CallMeta]:
    full_system = f"{prompts.COMMON_RULES}\n{system}"
    CONTEXT_SIZES[tool_name] = len(full_system) + len(user)
    messages = [
        {"role": "system", "content": full_system},
        {"role": "user", "content": user},
    ]
    return call_structured(
        messages=messages,
        tool_name=tool_name,
        description=TOOL_REGISTRY[tool_name],
        schema=schema,
        temperature=temperature,
        mock_context=mock_context,
    )


def extract_jd_profile(jd_text: str) -> tuple[JDProfile, CallMeta]:
    return _run(
        "extract_jd_profile",
        prompts.EXTRACT_JD_SYSTEM,
        f"岗位描述（JD）：\n{jd_text}",
        JDProfile,
        temperature=0.1,
        mock_context={"jd_text": jd_text},
    )


def extract_resume_profile(resume_text: str) -> tuple[ResumeProfile, CallMeta]:
    return _run(
        "extract_resume_profile",
        prompts.EXTRACT_RESUME_SYSTEM,
        f"简历原文：\n{resume_text}",
        ResumeProfile,
        temperature=0.1,
        mock_context={"resume_text": resume_text},
    )


def plan_rewrite(
    jd: JDProfile, profile: ResumeProfile, job_type: str, jd_text: str, resume_text: str
) -> tuple[RewritePlan, CallMeta]:
    # 规划要判断"哪段经历更相关"，需要看到每条 bullet 的实际内容才能排序；
    # 实测只给骨架会导致规划失准、后续反复修复，反而更贵。这里保留完整原文结构。
    user = (
        f"岗位类型：{job_type}\n\n"
        f"岗位画像：\n{_jd_brief(jd)}\n\n"
        f"简历结构（板块顺序与标题）：\n{_profile_brief(profile)}"
    )
    return _run(
        "plan_rewrite",
        prompts.PLAN_SYSTEM,
        user,
        RewritePlan,
        temperature=0.2,
        mock_context={"jd_text": jd_text, "resume_text": resume_text, "job_type": job_type,
                      "profile": profile.model_dump(), "jd": jd.model_dump()},
    )


def rewrite_resume(
    jd: JDProfile, profile: ResumeProfile, plan: RewritePlan, jd_text: str, resume_text: str
) -> tuple[OptimizedResume, CallMeta]:
    user = (
        f"改写计划：\n{_plan_brief(plan)}\n\n"
        f"岗位画像：\n{_jd_brief(jd)}\n\n"
        f"简历原文结构化数据：\n{_profile_brief(profile)}"
    )
    return _run(
        "rewrite_resume",
        prompts.REWRITE_SYSTEM,
        user,
        OptimizedResume,
        temperature=0.3,
        mock_context={"jd_text": jd_text, "resume_text": resume_text,
                      "profile": profile.model_dump(), "jd": jd.model_dump()},
    )


def repair_resume(
    jd: JDProfile,
    profile: ResumeProfile,
    plan: RewritePlan,
    draft: OptimizedResume,
    issues: list[str],
    jd_text: str,
    resume_text: str,
) -> tuple[OptimizedResume, CallMeta]:
    issue_text = "\n".join(f"- {i}" for i in issues)
    user = (
        f"上一版改写稿：\n{_draft_brief(draft)}\n\n"
        f"校验未通过的问题：\n{issue_text}\n\n"
        f"改写计划：\n{_plan_brief(plan)}\n\n"
        f"简历原文结构化数据：\n{_profile_brief(profile)}"
    )
    return _run(
        "repair_resume",
        prompts.REPAIR_SYSTEM,
        user,
        OptimizedResume,
        temperature=0.2,
        mock_context={"jd_text": jd_text, "resume_text": resume_text,
                      "profile": profile.model_dump(), "jd": jd.model_dump(),
                      "draft": draft.model_dump()},
    )


def generate_final_deliverables(
    jd: JDProfile, profile: ResumeProfile, plan: RewritePlan, draft: OptimizedResume,
    job_type: str, scores: dict[str, float], jd_text: str, resume_text: str,
) -> tuple[FinalDeliverables, CallMeta]:
    """收尾节点：自我介绍 + 改写说明合并为一次调用。

    两者都要读同一份岗位画像、计划与成稿，拆成两次等于把上下文传两遍。
    原文与成稿都保留完整内容：改写说明要讲清"改了什么、为什么"，
    必须能对照两者差异；只给骨架会让说明空洞甚至失真。
    """
    focus = "；".join(plan.interview_focus) if plan.interview_focus else "按岗位匹配度自由发挥"
    user = (
        f"岗位类型：{job_type}\n\n"
        f"岗位画像：\n{_jd_brief(jd)}\n\n"
        f"改写计划：\n{_plan_brief(plan, include_directives=False)}\n\n"
        f"自我介绍重点：{focus}\n\n"
        f"改写后简历：\n{_draft_brief(draft)}\n\n"
        f"原文结构：\n{_profile_brief(profile)}\n\n"
        f"校验指标：\n{scores}"
    )
    return _run(
        "generate_final_deliverables",
        prompts.FINAL_SYSTEM,
        user,
        FinalDeliverables,
        temperature=0.35,
        mock_context={"jd_text": jd_text, "resume_text": resume_text, "job_type": job_type,
                      "profile": profile.model_dump(), "jd": jd.model_dump(), "scores": scores},
    )


def judge_draft(
    jd: JDProfile, profile: ResumeProfile, draft: OptimizedResume, rendered: str,
    source_text: str, jd_text: str,
) -> tuple[JudgeReport, CallMeta]:
    # rendered 与 draft 结构化数据是同一份内容的两种表示，重复传等于双倍成本。
    # 质检要查"是否编造/是否删板块"，对照原文 + 交付文本即可，不需要再给结构化稿。
    user = (
        f"岗位画像：\n{_jd_brief(jd)}\n\n"
        f"简历原文：\n{source_text}\n\n"
        f"改写稿（最终交付文本）：\n{rendered}"
    )
    return _run(
        "judge_draft",
        prompts.JUDGE_SYSTEM,
        user,
        JudgeReport,
        temperature=0.1,
        mock_context={"jd_text": jd_text, "resume_text": source_text,
                      "profile": profile.model_dump(), "jd": jd.model_dump()},
    )
