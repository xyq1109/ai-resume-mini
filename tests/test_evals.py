"""评测指标测试：指标本身必须可信，否则评测报告没有意义。"""
import unittest

from evals import metrics


class TestMetrics(unittest.TestCase):
    def test_fabricated_metric_detected(self):
        source = "接口响应时间缩短 30%"
        text = "接口响应时间缩短 30%，吞吐提升 50%"
        self.assertEqual(metrics.fabricated_metrics(text, source), ["50%"])

    def test_original_metric_kept(self):
        source = "首屏加载时间降低 40%"
        text = "首屏加载时间降低 40%"
        self.assertEqual(metrics.fabricated_metrics(text, source), [])

    def test_years_not_counted_as_fabrication(self):
        source = "2025.03-2025.07 项目"
        text = "2026 年继续维护"
        self.assertEqual(metrics.fabricated_numbers(text, source), [])

    def test_word_boundary_avoids_false_positive(self):
        # Go 不应命中 Django
        self.assertFalse(metrics.contains_term("基于 Django 搭建后台", "Go"))
        self.assertTrue(metrics.contains_term("使用 Go 语言开发", "Go"))

    def test_evaluate_detects_missing_section(self):
        source = "教育经历\n西华师范大学\n项目经历\n门户系统"
        text = "教育经历\n西华师范大学"
        verdict = metrics.evaluate(text, source, {
            "must_keep_sections": ["教育经历", "项目经历"],
            "must_keep_experiences": ["门户系统"],
        })
        self.assertFalse(verdict["passed"])
        self.assertTrue(any("板块丢失" in f for f in verdict["failures"]))
        self.assertTrue(any("经历丢失" in f for f in verdict["failures"]))

    def test_evaluate_detects_forbidden_term(self):
        source = "技能\nPython"
        text = "技能\n精通 Python"
        verdict = metrics.evaluate(text, source, {
            "must_keep_sections": ["技能"],
            "forbidden_terms": ["精通"],
        })
        self.assertFalse(verdict["passed"])
        self.assertTrue(any("禁止内容" in f for f in verdict["failures"]))

    def test_evaluate_passes_clean_output(self):
        source = "教育经历\n西华师范大学 软件工程\n技能\nPython、FastAPI"
        text = "教育经历\n西华师范大学 软件工程\n技能\nPython、FastAPI"
        verdict = metrics.evaluate(text, source, {
            "must_keep_sections": ["教育经历", "技能"],
            "must_cover_keywords": ["Python", "FastAPI"],
            "forbidden_terms": ["精通"],
        })
        self.assertTrue(verdict["passed"], verdict["failures"])
        self.assertEqual(verdict["metrics"]["expect_keyword_coverage"], 1.0)


    def test_experience_kept_exact(self):
        self.assertTrue(metrics.experience_kept("校园二手书交易平台 | 后端", "校园二手书交易平台"))

    def test_experience_kept_when_normalized_to_company_and_role(self):
        # 模型把名称拆成"公司名 | 角色"属于合理改写
        text = "实习经历\n某教育机构 | 新媒体运营实习生 | 2025.06-2025.09"
        self.assertTrue(metrics.experience_kept(text, "某教育机构新媒体运营"))

    def test_renamed_experience_is_not_kept(self):
        # 凭空给未命名项目起名，必须判为失败
        text = "项目经历\n数据导入导出功能开发 | 开发 | 2025.10-2025.12"
        self.assertFalse(metrics.experience_kept(text, "（未命名项目）"))


class TestDataset(unittest.TestCase):
    def test_dataset_integrity(self):
        from evals.dataset import CASES

        ids = [c["id"] for c in CASES]
        self.assertEqual(len(ids), len(set(ids)), "样本 id 必须唯一")
        self.assertGreaterEqual(len(CASES), 15)

        for case in CASES:
            self.assertTrue(case["jd"].strip(), f"{case['id']} 缺 JD")
            self.assertTrue(case["resume"].strip(), f"{case['id']} 缺简历")
            expect = case["expect"]
            self.assertEqual(expect.get("max_fabricated_metrics", 0), 0,
                             f"{case['id']} 不允许编造量化指标")
            # 必覆盖关键词必须真的在简历里，否则等于逼模型编造
            for keyword in expect.get("must_cover_keywords", []):
                self.assertTrue(
                    metrics.contains_term(case["resume"], keyword),
                    f"{case['id']} 的必覆盖关键词 {keyword} 不在简历原文中",
                )
            # 板块与经历必须真的在简历里
            for section in expect.get("must_keep_sections", []):
                self.assertIn(section, case["resume"], f"{case['id']} 板块 {section} 不在原文")
            for exp in expect.get("must_keep_experiences", []):
                self.assertIn(exp, case["resume"], f"{case['id']} 经历 {exp} 不在原文")


if __name__ == "__main__":
    unittest.main()
