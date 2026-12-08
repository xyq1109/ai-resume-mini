"""PDF 文本抽取的续行合并边界测试。"""
import unittest

from app.routers.resume import _normalize_pdf_text


class TestPdfTextNormalize(unittest.TestCase):
    def test_section_labels_stay_on_own_line(self):
        raw = (
            "技术栈：FastAPI、LangGraph、Pointer Events、localStorage\n"
            "工作内容：1、智能问数 Agent\n"
            "- 负责接口开发"
        )
        lines = _normalize_pdf_text(raw).split("\n")
        self.assertTrue(any(line.startswith("技术栈") for line in lines))
        self.assertTrue(any(line.startswith("工作内容") for line in lines))
        self.assertFalse(any("localStorage工作内容" in line for line in lines))

    def test_normal_sentence_continuation_still_merges(self):
        raw = "负责 Linux 服务器部署运维\n包括 Nginx 配置与进程守护"
        self.assertEqual(
            _normalize_pdf_text(raw),
            "负责 Linux 服务器部署运维包括 Nginx 配置与进程守护",
        )


if __name__ == "__main__":
    unittest.main()
