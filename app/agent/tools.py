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
    InterviewPitch,
    JDProfile,
    OptimizedResume,
    ResumeProfile,
    ReviewNotes,
    RewritePlan,
    VerificationReport,
)

TOOL_REGISTRY: dict[str, str] = {
    "extract_jd_profile": "从 JD 抽取结构化岗位画像",
    "extract_resume_profile": "把简历原文解析为结构化数据",
    "plan_rewrite": "生成改写计划：板块顺序、目标关键词、逐板块指令",
    "rewrite_resume": "按计划执行改写，产出结构化简历",
    "repair_resume": "针对校验问题做最小修复",
    "generate_interview": "生成 60 秒面试自我介绍",
    "write_review_notes": "生成改写说明",
    "judge_draft": "对改写稿做语义质检",
}


def _run(
    tool_name: str,
    system: str,
    user: str,
    schema: Type[BaseModel],
    temperature: float = 0.2,
    mock_context: dict | None = None,
) -> tuple[BaseModel, CallMeta]:
    messages = [
        {"role": "system", "content": f"{prompts.COMMON_RULES}\n{system}"},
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
    user = (
        f"岗位类型：{job_type}\n\n"
        f"岗位画像：\n{jd.model_dump_json()}\n\n"
        f"简历结构（板块顺序与标题）：\n{profile.model_dump_json()}"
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
        f"改写计划：\n{plan.model_dump_json()}\n\n"
        f"岗位画像：\n{jd.model_dump_json()}\n\n"
        f"简历原文结构化数据：\n{profile.model_dump_json()}"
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
        f"上一版改写稿：\n{draft.model_dump_json()}\n\n"
        f"校验未通过的问题：\n{issue_text}\n\n"
        f"改写计划：\n{plan.model_dump_json()}\n\n"
        f"简历原文结构化数据：\n{profile.model_dump_json()}"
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


def generate_interview(
    jd: JDProfile, profile: ResumeProfile, plan: RewritePlan, job_type: str,
    jd_text: str, resume_text: str,
) -> tuple[InterviewPitch, CallMeta]:
    user = (
        f"岗位类型：{job_type}\n\n"
        f"岗位画像：\n{jd.model_dump_json()}\n\n"
        f"自我介绍重点：\n{plan.model_dump_json(include={'interview_focus'})}\n\n"
        f"简历结构化数据：\n{profile.model_dump_json()}"
    )
    return _run(
        "generate_interview",
        prompts.INTERVIEW_SYSTEM,
        user,
        InterviewPitch,
        temperature=0.4,
        mock_context={"jd_text": jd_text, "resume_text": resume_text, "job_type": job_type,
                      "profile": profile.model_dump(), "jd": jd.model_dump()},
    )


def write_review_notes(
    jd: JDProfile, profile: ResumeProfile, plan: RewritePlan, draft: OptimizedResume,
    scores: dict[str, float], jd_text: str, resume_text: str,
) -> tuple[ReviewNotes, CallMeta]:
    user = (
        f"岗位画像：\n{jd.model_dump_json()}\n\n"
        f"改写计划：\n{plan.model_dump_json()}\n\n"
        f"改写后简历：\n{draft.model_dump_json()}\n\n"
        f"原文结构：\n{profile.model_dump_json()}\n\n"
        f"校验指标：\n{scores}"
    )
    return _run(
        "write_review_notes",
        prompts.REVIEW_SYSTEM,
        user,
        ReviewNotes,
        temperature=0.3,
        mock_context={"jd_text": jd_text, "resume_text": resume_text,
                      "profile": profile.model_dump(), "jd": jd.model_dump(), "scores": scores},
    )


def judge_draft(
    jd: JDProfile, profile: ResumeProfile, draft: OptimizedResume, rendered: str,
    source_text: str, jd_text: str,
) -> tuple[VerificationReport, CallMeta]:
    user = (
        f"岗位画像：\n{jd.model_dump_json()}\n\n"
        f"简历原文：\n{source_text}\n\n"
        f"改写稿（最终交付文本）：\n{rendered}\n\n"
        f"改写稿结构化数据：\n{draft.model_dump_json()}"
    )
    return _run(
        "judge_draft",
        prompts.JUDGE_SYSTEM,
        user,
        VerificationReport,
        temperature=0.1,
        mock_context={"jd_text": jd_text, "resume_text": source_text,
                      "profile": profile.model_dump(), "jd": jd.model_dump()},
    )
