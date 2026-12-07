"""Agent 运行状态与步骤 trace。

状态是显式的：每个节点只读状态、返回增量，由 graph 负责推进。
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

from app.agent.schemas import (
    JDProfile,
    ResumeProfile,
    RewritePlan,
    OptimizedResume,
    VerificationReport,
)


@dataclass
class StepTrace:
    """单个节点的执行记录，用于落库和排查。"""

    node: str
    tool: str = ""
    status: str = "ok"          # ok / repaired / failed
    tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    duration_ms: int = 0
    strategy: str = ""          # LLM 调用实际采用的策略
    detail: str = ""            # 关键信息，如问题列表摘要

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentState:
    jd_text: str
    resume_text: str
    job_type: str = "其他"

    jd: JDProfile | None = None
    profile: ResumeProfile | None = None
    plan: RewritePlan | None = None
    draft: OptimizedResume | None = None
    report: VerificationReport | None = None

    interview_text: str = ""
    review_notes_text: str = ""
    rendered_text: str = ""

    retry_count: int = 0
    degraded: bool = False
    degraded_reason: str = ""
    tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    steps: list[StepTrace] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)
    # 流式输出用：节点与步骤事件通过它实时抛给调用方
    emit: Any = None

    def log(self, step: StepTrace) -> None:
        self.steps.append(step)
        self.tokens += step.tokens
        self.prompt_tokens += step.prompt_tokens
        self.completion_tokens += step.completion_tokens
        if self.emit is not None:
            try:
                self.emit({"event": "step", **step.to_dict()})
            except Exception:
                pass  # 推送失败不影响主流程

    def blockers(self) -> list[str]:
        if not self.report:
            return []
        return [i.message for i in self.report.issues if i.severity == "blocker"]


@dataclass
class AgentResult:
    """对外结果，字段与旧接口保持兼容。"""

    optimized_text: str
    interview_text: str
    review_notes: str
    tokens: int
    iterations: int
    degraded: bool
    degraded_reason: str
    scores: dict[str, float]
    steps: list[dict[str, Any]]
    prompt_tokens: int = 0
    completion_tokens: int = 0
