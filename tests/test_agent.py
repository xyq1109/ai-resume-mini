"""Agent 工作流离线测试：不联网、不花钱，验证状态机、校验器与渲染器。

运行方式：
    AGENT_MOCK=true python -m unittest discover tests -v
"""
import os

os.environ.setdefault("AGENT_MOCK", "true")

import unittest

from app.agent import checks
from app.agent.graph import run_agent
from app.agent.render import render_resume
from app.agent.schemas import (
    JudgeReport,
    OptimizedResume,
    ResumeBlock,
    ResumeBullet,
    ResumeExperience,
    ResumeProfile,
    RewritePlan,
)

SAMPLE_JD = """招聘后端开发工程师
要求熟悉 Python、FastAPI、MySQL，有 RESTful API 开发经验，了解 Linux 部署。
"""

SAMPLE_RESUME = """张三
求职意向：后端开发工程师

教育经历
西华师范大学 软件工程 本科 2023-2027

项目经历
全国大学生AI大模型门户 | 后端开发 | 2026.07-2026.09
- 后端模块：基于 FastAPI 搭建核心接口，使用 SQLAlchemy 做 ORM 映射
- 部署运维：使用宝塔面板与 Linux 完成环境配置与服务上线

技能
Python、FastAPI、MySQL、SQLite、Linux
"""


class TestAgentPipeline(unittest.TestCase):
    def test_end_to_end_mock(self):
        result = run_agent(SAMPLE_JD, SAMPLE_RESUME, "技术岗")

        self.assertTrue(result.optimized_text)
        self.assertTrue(result.interview_text)
        self.assertTrue(result.review_notes)
        self.assertFalse(result.degraded, result.degraded_reason)

        nodes = [s["node"] for s in result.steps]
        for expected in ("analyze", "plan", "act", "verify", "finalize"):
            self.assertIn(expected, nodes)

        # 原文板块必须都还在
        for title in ("教育经历", "项目经历", "技能"):
            self.assertIn(title, result.optimized_text)
        # 经历名不能丢
        self.assertIn("全国大学生AI大模型门户", result.optimized_text)
        # 交付纯文本
        self.assertNotIn("#", result.optimized_text)

    def test_scores_present(self):
        result = run_agent(SAMPLE_JD, SAMPLE_RESUME, "技术岗")
        for key in ("section_retention", "experience_retention", "keyword_coverage"):
            self.assertIn(key, result.scores)
        self.assertEqual(result.scores["section_retention"], 1.0)


class TestChecks(unittest.TestCase):
    def setUp(self):
        self.profile = ResumeProfile(
            name="张三",
            blocks=[
                ResumeBlock(
                    title="项目经历",
                    kind="experiences",
                    experiences=[
                        ResumeExperience(
                            name="门户系统",
                            role="后端",
                            period="2026.07-2026.09",
                            bullets=[ResumeBullet(module="接口", detail="用 FastAPI 写接口")],
                        )
                    ],
                ),
                ResumeBlock(title="技能", kind="skills", skills=["Python"]),
            ],
        )
        self.plan = RewritePlan(target_keywords=["FastAPI", "MySQL", "Redis"])
        self.source = (
            "张三\n项目经历\n门户系统 | 后端 | 2026.07-2026.09\n"
            "- 接口：用 FastAPI 写接口\n技能\nPython、MySQL、Redis"
        )

    def _draft(self, blocks):
        return OptimizedResume(name="张三", blocks=blocks)

    def test_fabricated_metric_is_blocker(self):
        draft = self._draft([
            ResumeBlock(
                title="项目经历",
                kind="experiences",
                experiences=[
                    ResumeExperience(
                        name="门户系统",
                        role="后端",
                        period="2026.07-2026.09",
                        bullets=[ResumeBullet(module="接口", detail="用 FastAPI 写接口，性能提升 30%")],
                    )
                ],
            ),
            ResumeBlock(title="技能", kind="skills", skills=["Python"]),
        ])
        rendered = render_resume(draft)
        report = checks.check_draft(self.source, self.profile, self.plan, draft, rendered)

        codes = {i.code for i in report.issues}
        self.assertIn("fabricated_metric", codes)
        self.assertFalse(report.passed)

    def test_lost_section_is_blocker(self):
        draft = self._draft([ResumeBlock(title="技能", kind="skills", skills=["Python"])])
        rendered = render_resume(draft)
        report = checks.check_draft(self.source, self.profile, self.plan, draft, rendered)

        codes = {i.code for i in report.issues}
        self.assertIn("section_lost", codes)
        self.assertIn("experience_lost", codes)
        self.assertFalse(report.passed)

    def test_keyword_gap(self):
        draft = self._draft([
            ResumeBlock(
                title="项目经历",
                kind="experiences",
                experiences=[
                    ResumeExperience(
                        name="门户系统",
                        role="后端",
                        period="2026.07-2026.09",
                        bullets=[ResumeBullet(module="接口", detail="用 FastAPI 写接口")],
                    )
                ],
            ),
            ResumeBlock(title="技能", kind="skills", skills=["Python"]),
        ])
        rendered = render_resume(draft)
        report = checks.check_draft(self.source, self.profile, self.plan, draft, rendered)

        coverage, missing = checks.keyword_coverage(rendered, self.plan.target_keywords)
        self.assertIn("MySQL", missing)
        self.assertLess(coverage, 1.0)
        self.assertIn("keyword_gap", {i.code for i in report.issues})


    def test_unreachable_keyword_is_not_blocker(self):
        """JD 要求但简历里没有的技能，只提示，不允许逼模型编造。"""
        plan = RewritePlan(target_keywords=["FastAPI", "Kubernetes"])
        draft = self._draft([
            ResumeBlock(
                title="项目经历",
                kind="experiences",
                experiences=[
                    ResumeExperience(
                        name="门户系统",
                        role="后端",
                        period="2026.07-2026.09",
                        bullets=[ResumeBullet(module="接口", detail="用 FastAPI 写接口")],
                    )
                ],
            ),
            ResumeBlock(title="技能", kind="skills", skills=["Python"]),
        ])
        rendered = render_resume(draft)
        report = checks.check_draft(self.source, self.profile, plan, draft, rendered)

        codes = {i.code for i in report.issues}
        self.assertIn("keyword_unreachable", codes)
        self.assertNotIn("keyword_gap", codes)
        self.assertTrue(report.passed)
        self.assertEqual(report.scores["keyword_coverage"], 1.0)


class TestJudgeGuard(unittest.TestCase):
    """语义评审是概率性的：它自创的 blocker 类别不得触发昂贵的修复轮次。"""

    def _deterministic(self):
        return checks.VerificationReport(passed=True, issues=[], scores={"keyword_coverage": 1.0})

    def test_unknown_blocker_is_downgraded(self):
        """评审自创的类别（枚举外）必须降级为提示，不能让校验不通过。"""
        judge = JudgeReport.model_validate({
            "passed": False,
            "issues": [{
                "code": "redundancy",
                "severity": "blocker",
                "message": "成稿缺少自我介绍板块",
                "evidence": "",
            }],
            "scores": {},
        })
        merged = checks.merge_reports(self._deterministic(), judge)
        self.assertTrue(merged.passed, "评审自创类别不应导致校验不通过")
        severities = {i.code: i.severity for i in merged.issues}
        self.assertEqual(severities["redundancy"], "warning")

    def test_known_blocker_is_kept(self):
        """编造事实属于确定性校验器也认的类别，评审报告的 blocker 必须保留。"""
        judge = JudgeReport.model_validate({
            "passed": False,
            "issues": [{
                "code": "fabricated_fact",
                "severity": "blocker",
                "message": "编造了原文没有的技能",
                "evidence": "Kubernetes",
            }],
            "scores": {},
        })
        merged = checks.merge_reports(self._deterministic(), judge)
        self.assertFalse(merged.passed)
        self.assertIn("fabricated_fact", {i.code for i in merged.issues})

    def test_judge_code_enum_rejects_invention(self):
        """评审不能发明枚举外的问题类别，这是白名单生效的前提。"""
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            JudgeReport.model_validate({
                "passed": False,
                "issues": [{"code": "要求补充自我介绍", "severity": "blocker", "message": "x"}],
                "scores": {},
            })


class TestRender(unittest.TestCase):
    def test_section_order_follows_plan(self):
        draft = OptimizedResume(
            name="张三",
            blocks=[
                ResumeBlock(title="技能", kind="skills", skills=["Python", "FastAPI"]),
                ResumeBlock(title="教育经历", kind="education", education=["西华师范大学 软件工程"]),
            ],
        )
        text = render_resume(draft, section_order=["教育经历", "技能"])
        self.assertLess(text.index("教育经历"), text.index("技能"))
        self.assertIn("Python、FastAPI", text)


class TestRepairLoop(unittest.TestCase):
    """验证校验不通过时会真的回到修复节点，而不是直接交付。"""

    def test_repair_is_triggered(self):
        from unittest.mock import patch
        from app.agent import tools as agent_tools
        from app.agent.llm import CallMeta
        from app.agent.schemas import OptimizedResume as Draft

        def build(detail: str) -> Draft:
            return Draft(
                name="张三",
                blocks=[
                    ResumeBlock(title="教育经历", kind="education",
                                education=["西华师范大学 软件工程 本科 2023-2027"]),
                    ResumeBlock(
                        title="项目经历",
                        kind="experiences",
                        experiences=[
                            ResumeExperience(
                                name="全国大学生AI大模型门户",
                                role="后端开发",
                                period="2026.07-2026.09",
                                tech_stack=["FastAPI", "SQLAlchemy"],
                                bullets=[ResumeBullet(module="后端模块", detail=detail)],
                            )
                        ],
                    ),
                    ResumeBlock(title="技能", kind="skills", skills=["Python", "FastAPI", "MySQL"]),
                ],
            )

        bad = build("接口性能提升 45%")
        good = build("基于 FastAPI 搭建核心接口，使用 SQLAlchemy 做 ORM 映射")

        calls = {"rewrite": 0, "repair": 0}

        def fake_rewrite(*args, **kwargs):
            calls["rewrite"] += 1
            return bad, CallMeta(tokens=0, strategy="mock")

        def fake_repair(*args, **kwargs):
            calls["repair"] += 1
            return good, CallMeta(tokens=0, strategy="mock")

        with patch.object(agent_tools, "rewrite_resume", fake_rewrite), \
             patch.object(agent_tools, "repair_resume", fake_repair):
            result = run_agent(SAMPLE_JD, SAMPLE_RESUME, "技术岗")

        self.assertEqual(calls["rewrite"], 1)
        self.assertEqual(calls["repair"], 1)
        self.assertEqual(result.iterations, 2)
        self.assertFalse(result.degraded, result.degraded_reason)
        nodes = [s["node"] for s in result.steps]
        self.assertIn("repair", nodes)
        self.assertNotIn("45%", result.optimized_text)


class TestStreamEvents(unittest.TestCase):
    """流式接口依赖的事件回调必须覆盖每个节点与校验结论。"""

    def test_events_emitted(self):
        events = []
        result = run_agent(SAMPLE_JD, SAMPLE_RESUME, "技术岗", emit=events.append)

        self.assertTrue(result.optimized_text)
        node_starts = [e["node"] for e in events if e["event"] == "node" and e["phase"] == "start"]
        for node in ("analyze", "plan", "act", "verify", "finalize"):
            self.assertIn(node, node_starts)

        verify_events = [e for e in events if e["event"] == "verify"]
        self.assertEqual(len(verify_events), 1)
        self.assertTrue(verify_events[0]["passed"])
        self.assertIn("keyword_coverage", verify_events[0]["scores"])

        step_events = [e for e in events if e["event"] == "step"]
        self.assertGreaterEqual(len(step_events), 6)
        self.assertTrue(all("tool" in e and "status" in e for e in step_events))


if __name__ == "__main__":
    unittest.main()
