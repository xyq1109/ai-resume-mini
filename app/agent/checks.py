"""确定性校验器。

这一层不依赖大模型，保证同样的输入永远得到同样的判定，
是 Agent 自我修复循环的"事实锚点"：模型可以说自己没问题，但数字不会撒谎。
"""
from __future__ import annotations

import re

from app.agent.schemas import (
    Issue,
    JDProfile,
    JudgeReport,
    OptimizedResume,
    ResumeProfile,
    RewritePlan,
    VerificationReport,
)
from app.config import settings

NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")
YEAR_RE = re.compile(r"^(19|20)\d{2}$")
MARKDOWN_RE = re.compile(r"[#*`>_~]")
ASCII_TERM_RE = re.compile(r"^[\x00-\x7F]+$")

# 语义评审只有报告这些类别时，才允许触发修复循环。
# 确定性校验器已覆盖的类别（section_lost / experience_lost / fabricated_metric 等）
# 由它自己判定即可；评审若自创其他类别的 blocker，多半是误报，
# 只会白白烧掉一整轮重写的 token。
JUDGE_BLOCKER_CODES = {"fabricated_fact", "experience_lost", "section_lost"}


def _contains(text: str, term: str) -> bool:
    """中文子串匹配，纯英文词用词边界，避免 Go 命中 Django 这类误判。"""
    term = term.strip()
    if not term:
        return False
    if ASCII_TERM_RE.match(term):
        return re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE) is not None
    return term in text


def _text_fields(resume: OptimizedResume) -> list[str]:
    fields = [resume.headline, resume.summary]
    for block in resume.blocks:
        fields.extend(block.skills)
        fields.extend(block.education)
        fields.extend(block.paragraphs)
        for exp in block.experiences:
            fields.extend(exp.tech_stack)
            for bullet in exp.bullets:
                fields.extend([bullet.module, bullet.detail])
    return [f for f in fields if f]


def keyword_coverage(text: str, keywords: list[str]) -> tuple[float, list[str]]:
    """JD 关键词在成稿中的覆盖率。"""
    if not keywords:
        return 1.0, []
    lower = text.lower()
    missing = [k for k in keywords if k.strip() and k.strip().lower() not in lower]
    covered = len(keywords) - len(missing)
    return covered / len(keywords), missing


def _block_map(resume: OptimizedResume | ResumeProfile) -> dict[str, object]:
    return {b.title.strip(): b for b in resume.blocks if b.title.strip()}


def check_draft(
    source_text: str,
    profile: ResumeProfile,
    plan: RewritePlan | None,
    draft: OptimizedResume,
    rendered: str,
) -> VerificationReport:
    issues: list[Issue] = []
    scores: dict[str, float] = {}

    # 1. 板块保留：原文有的板块，成稿必须都在
    source_titles = [b.title.strip() for b in profile.blocks if b.title.strip()]
    draft_titles = {b.title.strip() for b in draft.blocks if b.title.strip()}
    missing_sections = [t for t in source_titles if t not in draft_titles]
    scores["section_retention"] = (
        1.0 if not source_titles else (len(source_titles) - len(missing_sections)) / len(source_titles)
    )
    for title in missing_sections:
        issues.append(Issue(
            code="section_lost",
            severity="blocker",
            message=f"原文板块「{title}」在改写稿中丢失",
            evidence=title,
        ))

    # 2. 经历保留：每段经历的名字必须还在（防止模型擅自合并或删除经历）
    draft_blocks = _block_map(draft)
    total_exp, kept_exp = 0, 0
    for block in profile.blocks:
        if not block.experiences:
            continue
        target = draft_blocks.get(block.title.strip())
        target_names = {e.name.strip() for e in (target.experiences if target else [])}
        for exp in block.experiences:
            total_exp += 1
            if exp.name.strip() and exp.name.strip() in target_names:
                kept_exp += 1
            else:
                issues.append(Issue(
                    code="experience_lost",
                    severity="blocker",
                    message=f"经历「{exp.name}」在板块「{block.title}」中丢失或被改名",
                    evidence=exp.name,
                ))
    scores["experience_retention"] = 1.0 if total_exp == 0 else kept_exp / total_exp

    # 2.5 技术栈保留：原文技术栈是事实，不能被 JD 关键词替换成别的东西
    total_stack, kept_stack = 0, 0
    for block in profile.blocks:
        target = draft_blocks.get(block.title.strip())
        target_exps = {e.name.strip(): e for e in (target.experiences if target else [])}
        for exp in block.experiences:
            source_stack = {s.strip().lower() for s in exp.tech_stack if s.strip()}
            if not source_stack:
                continue
            total_stack += len(source_stack)
            draft_exp = target_exps.get(exp.name.strip())
            if not draft_exp:
                continue
            draft_stack = {s.strip().lower() for s in draft_exp.tech_stack if s.strip()}
            hit = len(source_stack & draft_stack)
            kept_stack += hit
            if hit / len(source_stack) < 0.6:
                lost = sorted(source_stack - draft_stack)[:6]
                issues.append(Issue(
                    code="tech_stack_lost",
                    severity="blocker",
                    message=f"经历「{exp.name}」的原文技术栈丢失或被改写：{'、'.join(lost)}",
                    evidence="、".join(lost),
                ))
    scores["tech_stack_retention"] = (
        1.0 if total_stack == 0 else round(kept_stack / total_stack, 3)
    )

    # 2.6 要点数量与时间范围保留。
    # 实测里模型最容易做两件"看起来更简洁"但事实上有损的事：
    # 把几条 bullet 合并成一条，以及把"2025.07 - 2026.07"缩成"2026.07"。
    # 这两类都不能靠篇幅比例兜住，必须逐条对齐。
    total_bullets, kept_bullets = 0, 0
    total_periods, kept_periods = 0, 0

    def norm_period(value: str) -> str:
        return re.sub(r"\s+", "", value or "")

    for block in profile.blocks:
        target = draft_blocks.get(block.title.strip())
        target_exps = {e.name.strip(): e for e in (target.experiences if target else [])}
        for exp in block.experiences:
            draft_exp = target_exps.get(exp.name.strip())

            source_count = len(exp.bullets)
            if source_count:
                total_bullets += source_count
                draft_count = len(draft_exp.bullets) if draft_exp else 0
                kept_bullets += min(source_count, draft_count)
                if draft_count < source_count:
                    issues.append(Issue(
                        code="bullet_loss",
                        severity="blocker",
                        message=(
                            f"经历「{exp.name}」原文有 {source_count} 条要点，"
                            f"成稿只剩 {draft_count} 条，疑似删减内容"
                        ),
                        evidence=exp.name,
                    ))

            source_period = norm_period(exp.period)
            if source_period:
                total_periods += 1
                draft_period = norm_period(draft_exp.period) if draft_exp else ""
                if draft_period == source_period:
                    kept_periods += 1
                else:
                    issues.append(Issue(
                        code="period_lost",
                        severity="blocker",
                        message=(
                            f"经历「{exp.name}」的时间范围被改动："
                            f"原文「{exp.period.strip()}」，成稿「{(draft_exp.period if draft_exp else '').strip()}」"
                        ),
                        evidence=exp.period.strip(),
                    ))

    scores["bullet_retention"] = (
        1.0 if total_bullets == 0 else round(kept_bullets / total_bullets, 3)
    )
    scores["period_retention"] = (
        1.0 if total_periods == 0 else round(kept_periods / total_periods, 3)
    )

    # 3. 空内容：不允许出现空板块或空要点
    for block in draft.blocks:
        has_content = bool(
            block.experiences or block.skills or block.education or block.paragraphs
        )
        if not has_content:
            issues.append(Issue(
                code="empty_block",
                severity="blocker",
                message=f"板块「{block.title}」内容为空",
                evidence=block.title,
            ))
        for exp in block.experiences:
            if not exp.bullets:
                issues.append(Issue(
                    code="empty_experience",
                    severity="blocker",
                    message=f"经历「{exp.name}」没有任何要点",
                    evidence=exp.name,
                ))
            for bullet in exp.bullets:
                if not bullet.detail.strip():
                    issues.append(Issue(
                        code="empty_bullet",
                        severity="blocker",
                        message=f"经历「{exp.name}」存在空要点",
                        evidence=exp.name,
                    ))

    # 4. 编造数字：成稿里出现原文没有的数字，是最典型的幻觉信号
    source_numbers = set(NUM_RE.findall(source_text))
    fabricated_metrics: list[str] = []
    fabricated_numbers: list[str] = []
    for field in _text_fields(draft):
        for token in NUM_RE.findall(field):
            if token in source_numbers or YEAR_RE.match(token.rstrip("%")):
                continue
            if token.endswith("%"):
                fabricated_metrics.append(token)
            else:
                fabricated_numbers.append(token)

    scores["no_fabrication"] = 1.0 if not fabricated_metrics else max(0.0, 1 - 0.5 * len(fabricated_metrics))
    for token in sorted(set(fabricated_metrics)):
        issues.append(Issue(
            code="fabricated_metric",
            severity="blocker",
            message=f"成稿出现原文没有的量化指标 {token}，属于编造",
            evidence=token,
        ))
    for token in sorted(set(fabricated_numbers)):
        issues.append(Issue(
            code="fabricated_number",
            severity="warning",
            message=f"成稿出现原文没有的数字 {token}，请确认是否有依据",
            evidence=token,
        ))

    # 5. 关键词覆盖：只对"简历原文里本来就有的词"强制覆盖。
    #    JD 要求但简历完全没有的技能，逼模型去覆盖等于逼它编造，因此只提示不拦截。
    keywords = list(plan.target_keywords) if plan and plan.target_keywords else []
    reachable = [k for k in keywords if _contains(source_text, k)]
    unreachable = [k for k in keywords if k not in reachable]
    coverage, missing_keywords = keyword_coverage(rendered, reachable)
    scores["keyword_coverage"] = round(coverage, 3)
    if keywords:
        scores["keyword_reachable_ratio"] = round(len(reachable) / len(keywords), 3)
    if unreachable:
        issues.append(Issue(
            code="keyword_unreachable",
            severity="warning",
            message=f"JD 要求但简历原文未体现，无法通过改写覆盖：{'、'.join(unreachable[:6])}",
            evidence="、".join(unreachable[:6]),
        ))
    if reachable and coverage < settings.AGENT_KEYWORD_COVERAGE_MIN / 2:
        issues.append(Issue(
            code="keyword_gap",
            severity="blocker",
            message=f"可达成关键词覆盖率过低（{coverage:.0%}），缺少：{'、'.join(missing_keywords[:6])}",
            evidence="、".join(missing_keywords[:6]),
        ))
    elif reachable and coverage < settings.AGENT_KEYWORD_COVERAGE_MIN:
        issues.append(Issue(
            code="keyword_gap",
            severity="warning",
            message=f"可达成关键词覆盖不足（{coverage:.0%}），缺少：{'、'.join(missing_keywords[:6])}",
            evidence="、".join(missing_keywords[:6]),
        ))

    # 6. 篇幅：既不能删内容，也不能注水
    src_len = max(len(source_text.strip()), 1)
    ratio = len(rendered) / src_len
    scores["content_retention"] = round(min(ratio, 1.0), 3)
    if ratio < 0.7:
        issues.append(Issue(
            code="content_loss",
            severity="blocker",
            message=f"成稿篇幅仅为原文的 {ratio:.0%}，疑似删减内容",
            evidence=f"原文 {src_len} 字，成稿 {len(rendered)} 字",
        ))
    elif ratio > 3.0:
        issues.append(Issue(
            code="too_long",
            severity="warning",
            message=f"成稿篇幅为原文的 {ratio:.0%}，疑似注水",
            evidence=f"原文 {src_len} 字，成稿 {len(rendered)} 字",
        ))

    # 7. 格式：交付纯文本，不允许 Markdown 符号
    if MARKDOWN_RE.search(rendered):
        issues.append(Issue(
            code="markdown_symbol",
            severity="blocker",
            message="成稿包含 Markdown 符号，需要改为纯文本",
            evidence=MARKDOWN_RE.search(rendered).group(0),
        ))

    passed = not any(i.severity == "blocker" for i in issues)
    return VerificationReport(passed=passed, issues=issues, scores=scores)


def merge_reports(deterministic: VerificationReport, judge: "JudgeReport | None") -> VerificationReport:
    """合并确定性校验与大模型语义评审的结果。

    语义评审是概率性的，实测会提出确定性校验器根本不认的"问题"
    （例如要求成稿包含原文没有的自我介绍板块），这些伪问题会触发
    一整轮昂贵的重写。因此只采纳它报告的、且属于已知类别的 blocker，
    其余一律降级为提示，不参与是否修复的判定。
    """
    if judge is None:
        return deterministic

    issues = list(deterministic.issues)
    seen = {(i.code, i.evidence) for i in issues}
    for judge_issue in judge.issues:
        if (judge_issue.code, judge_issue.evidence) in seen:
            continue
        severity = judge_issue.severity
        if severity == "blocker" and judge_issue.code not in JUDGE_BLOCKER_CODES:
            # 评审自创的类别：不能作为拦截理由，只提示
            severity = "warning"
        issues.append(Issue(
            code=judge_issue.code,
            severity=severity,
            message=judge_issue.message,
            evidence=judge_issue.evidence,
        ))

    scores = dict(deterministic.scores)
    for key, value in judge.scores.items():
        scores.setdefault(key, value)

    passed = not any(i.severity == "blocker" for i in issues)
    return VerificationReport(passed=passed, issues=issues, scores=scores)
