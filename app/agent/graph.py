"""状态机编排：analyze → plan → act → verify →（repair → verify）* → finalize。

为什么用显式状态机而不是让模型自己决定下一步：
简历改写的步骤是固定的，但"改得合不合格"必须由校验器说了算。
所以循环的边由校验结果决定，模型只负责在节点内产出结构化结果。
"""
from __future__ import annotations

from typing import Any, Callable

from app.agent import checks, tools
from app.agent.llm import LLMError
from app.agent.render import render_resume, render_review_notes
from app.agent.state import AgentResult, AgentState, StepTrace
from app.config import settings

MAX_NODE_VISITS = 12

NODE_LABELS = {
    "analyze": "解析岗位要求与简历结构",
    "plan": "制定改写计划",
    "act": "生成优化后的简历",
    "verify": "校验改写质量",
    "repair": "修复校验问题",
    "finalize": "生成自我介绍与改写说明",
}


def _emit(state: AgentState, payload: dict[str, Any]) -> None:
    if state.emit is None:
        return
    try:
        state.emit(payload)
    except Exception:
        pass  # 推送失败不能影响主流程


def _log(state: AgentState, node: str, tool: str, meta, status: str = "ok", detail: str = "") -> None:
    state.log(StepTrace(
        node=node,
        tool=tool,
        status=status,
        tokens=meta.tokens,
        prompt_tokens=getattr(meta, "prompt_tokens", 0),
        completion_tokens=getattr(meta, "completion_tokens", 0),
        duration_ms=meta.duration_ms,
        strategy=meta.strategy,
        detail=detail,
    ))


# ---------- 节点 ----------

def node_analyze(state: AgentState) -> str:
    """解析输入：JD 画像 + 简历结构。"""
    jd, meta = tools.extract_jd_profile(state.jd_text)
    _log(state, "analyze", "extract_jd_profile", meta, detail=f"关键词 {len(jd.keywords)} 个")
    state.jd = jd

    profile, meta = tools.extract_resume_profile(state.resume_text)
    _log(state, "analyze", "extract_resume_profile", meta, detail=f"板块 {len(profile.blocks)} 个")
    state.profile = profile
    return "plan"


def node_plan(state: AgentState) -> str:
    """规划：先定顺序和目标关键词，再动手改。"""
    plan, meta = tools.plan_rewrite(
        state.jd, state.profile, state.job_type, state.jd_text, state.resume_text
    )
    _log(state, "plan", "plan_rewrite", meta, detail=f"目标关键词 {len(plan.target_keywords)} 个")
    state.plan = plan
    return "act"


def node_act(state: AgentState) -> str:
    """执行：按计划产出结构化改写稿。"""
    draft, meta = tools.rewrite_resume(
        state.jd, state.profile, state.plan, state.jd_text, state.resume_text
    )
    _log(state, "act", "rewrite_resume", meta, detail=f"板块 {len(draft.blocks)} 个")
    state.draft = draft
    return "verify"


def _budget_used(state: AgentState) -> float:
    """已消耗 token 占预算的比例。"""
    budget = settings.AGENT_TOKEN_BUDGET
    if budget <= 0:
        return 0.0
    return state.tokens / budget


def node_verify(state: AgentState) -> str:
    """校验：确定性规则 + 可选的大模型语义评审。"""
    state.rendered_text = render_resume(state.draft, state.plan.section_order if state.plan else None)

    report = checks.check_draft(
        source_text=state.resume_text,
        profile=state.profile,
        plan=state.plan,
        draft=state.draft,
        rendered=state.rendered_text,
    )
    detail = f"确定性校验：{'通过' if report.passed else '未通过'}，问题 {len(report.issues)} 条"

    # 语义评审是可选的质量增强：预算吃紧时先砍它，保住确定性校验这条底线
    budget_exhausted = _budget_used(state) >= 1.0
    if settings.AGENT_ENABLE_JUDGE and not settings.AGENT_MOCK and not budget_exhausted:
        try:
            judge_report, meta = tools.judge_draft(
                state.jd, state.profile, state.draft, state.rendered_text,
                state.resume_text, state.jd_text,
            )
            _log(state, "verify", "judge_draft", meta,
                 detail=f"语义评审：{'通过' if judge_report.passed else '未通过'}")
            report = checks.merge_reports(report, judge_report)
        except LLMError as e:
            # 评审失败不影响主流程，只记录
            state.log(StepTrace(node="verify", tool="judge_draft", status="failed", detail=str(e)[:200]))
    elif budget_exhausted:
        state.log(StepTrace(
            node="verify", tool="judge_draft", status="skipped",
            detail=f"token 预算已用尽（{state.tokens}/{settings.AGENT_TOKEN_BUDGET}），跳过语义评审",
        ))

    state.report = report
    state.scores = dict(report.scores)
    state.log(StepTrace(node="verify", tool="deterministic_checks", status="ok", detail=detail))
    _emit(state, {
        "event": "verify",
        "passed": report.passed,
        "iteration": state.retry_count + 1,
        "scores": state.scores,
        "issues": [f"[{i.severity}] {i.message}" for i in report.issues[:8]],
    })

    if report.passed:
        return "finalize"
    if state.retry_count >= settings.AGENT_MAX_RETRIES:
        state.degraded = True
        state.degraded_reason = "校验未通过且修复次数已用尽：" + "；".join(state.blockers()[:3])
        _emit(state, {"event": "degraded", "reason": state.degraded_reason})
        return "finalize"
    # 修复一轮要重传整份上下文，成本最高；预算接近上限时直接交付，避免为质量赌上成本
    if _budget_used(state) >= settings.AGENT_BUDGET_REPAIR_CUTOFF:
        state.degraded = True
        state.degraded_reason = (
            f"token 预算接近上限（{state.tokens}/{settings.AGENT_TOKEN_BUDGET}），"
            "跳过修复直接交付当前版本：" + "；".join(state.blockers()[:2])
        )
        _emit(state, {"event": "degraded", "reason": state.degraded_reason})
        return "finalize"
    return "repair"


def node_repair(state: AgentState) -> str:
    """修复：只针对校验问题做最小改动，然后回到校验。"""
    issues = [f"[{i.severity}] {i.message}" for i in state.report.issues][:12]
    draft, meta = tools.repair_resume(
        state.jd, state.profile, state.plan, state.draft, issues,
        state.jd_text, state.resume_text,
    )
    state.retry_count += 1
    _log(state, "repair", "repair_resume", meta, status="repaired",
         detail=f"第 {state.retry_count} 轮修复，针对 {len(issues)} 条问题")
    _emit(state, {"event": "repair", "iteration": state.retry_count, "issues": issues[:8]})
    state.draft = draft
    return "verify"


def node_finalize(state: AgentState) -> str:
    """收尾：自我介绍 + 改写说明合并为一次调用，省掉一份重复上下文。"""
    try:
        result, meta = tools.generate_final_deliverables(
            state.jd, state.profile, state.plan, state.draft, state.job_type,
            state.scores, state.jd_text, state.resume_text,
        )
        state.interview_text = result.interview.strip()
        state.review_notes_text = render_review_notes(
            [(i.change, i.reason) for i in result.review_notes]
        )
        _log(state, "finalize", "generate_final_deliverables", meta)
    except LLMError as e:
        state.interview_text = ""
        state.review_notes_text = ""
        state.log(StepTrace(
            node="finalize", tool="generate_final_deliverables",
            status="failed", detail=str(e)[:200],
        ))

    return "END"


def _with_events(name: str, fn: Callable[[AgentState], str]) -> Callable[[AgentState], str]:
    """给节点包一层开始/结束事件，供流式接口推送真实进度。"""
    def wrapper(state: AgentState) -> str:
        _emit(state, {"event": "node", "node": name, "label": NODE_LABELS.get(name, name), "phase": "start"})
        next_node = fn(state)
        _emit(state, {"event": "node", "node": name, "label": NODE_LABELS.get(name, name), "phase": "end"})
        return next_node

    return wrapper


NODES = {
    name: _with_events(name, fn)
    for name, fn in {
        "analyze": node_analyze,
        "plan": node_plan,
        "act": node_act,
        "verify": node_verify,
        "repair": node_repair,
        "finalize": node_finalize,
    }.items()
}


def run_agent(
    jd_text: str,
    resume_text: str,
    job_type: str = "其他",
    emit: Callable[[dict[str, Any]], None] | None = None,
) -> AgentResult:
    """跑完整条工作流。节点异常时按配置回退到旧的单轮调用。

    emit 不为空时，节点与步骤事件会实时回调，用于 SSE 流式输出。
    """
    state = AgentState(jd_text=jd_text, resume_text=resume_text, job_type=job_type, emit=emit)

    node = "analyze"
    visits = 0
    try:
        while node != "END" and visits < MAX_NODE_VISITS:
            node = NODES[node](state)
            visits += 1
    except LLMError as e:
        if not settings.AGENT_FALLBACK_LEGACY:
            raise
        return _legacy_fallback(state, str(e))

    return AgentResult(
        optimized_text=state.rendered_text,
        interview_text=state.interview_text,
        review_notes=state.review_notes_text,
        tokens=state.tokens,
        prompt_tokens=state.prompt_tokens,
        completion_tokens=state.completion_tokens,
        iterations=state.retry_count + 1,
        degraded=state.degraded,
        degraded_reason=state.degraded_reason,
        scores=state.scores,
        steps=[s.to_dict() for s in state.steps],
    )


def _legacy_fallback(state: AgentState, reason: str) -> AgentResult:
    """Agent 链路不可用时退回单轮调用，保证服务不中断。"""
    from app.services.llm import optimize_resume

    optimized, interview, review_notes, tokens = optimize_resume(
        state.jd_text, state.resume_text, state.job_type
    )
    state.log(StepTrace(node="fallback", tool="legacy_single_call", status="failed", detail=reason[:200]))
    _emit(state, {"event": "degraded", "reason": "Agent 工作流异常，已回退单轮调用"})
    return AgentResult(
        optimized_text=optimized,
        interview_text=interview,
        review_notes=review_notes,
        tokens=tokens,
        iterations=1,
        degraded=True,
        degraded_reason=f"Agent 工作流异常，已回退单轮调用：{reason[:120]}",
        scores={},
        steps=[s.to_dict() for s in state.steps],
    )
