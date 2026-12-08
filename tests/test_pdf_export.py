"""PDF 导出离线测试。"""
import unittest

from app.services.pdf_export import build_resume_pdf


class TestPdfExport(unittest.TestCase):
    def test_build_pdf(self):
        content = build_resume_pdf("张三\n项目经历\n技术栈：Vue.js · Node.js · MySQL")
        self.assertTrue(content.startswith(b"%PDF"))
        self.assertGreater(len(content), 1000)

    def test_empty_text_still_builds(self):
        content = build_resume_pdf("   ")
        self.assertTrue(content.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
