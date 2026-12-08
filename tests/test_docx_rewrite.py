"""docx 保格式改写测试：样式节点必须逐字节不变。"""
import base64
import io
import os
import tempfile
import unittest
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from lxml import etree

from app.config import settings


def make_docx() -> bytes:
    from docx import Document as D

    doc = D()
    p = doc.add_paragraph()
    r = p.add_run("张三")
    r.bold = True
    r.font.size = Pt(20)
    r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    p = doc.add_paragraph()
    r = p.add_run("负责门户首页开发，使用 Vue.js 实现组件化页面")
    r.italic = True
    r.font.size = Pt(10.5)

    p = doc.add_paragraph()
    r = p.add_run("项目时间 2025.02 - 2025.06，绩效提升 30%")
    r.font.size = Pt(10)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def style_fingerprint(content: bytes) -> list[str]:
    """提取所有 run 的样式节点 XML，不包含文字。"""
    doc = Document(io.BytesIO(content))
    out = []
    for el in doc.element.body.iter(qn("w:r")):
        rPr = el.find(qn("w:rPr"))
        out.append(etree.tostring(rPr, encoding="unicode") if rPr is not None else "")
    return out


def paragraph_fingerprint(content: bytes) -> list[dict]:
    """段落级样式：对齐方式 + 所有 run 样式。"""
    doc = Document(io.BytesIO(content))
    out = []
    for p in doc.paragraphs:
        out.append({
            "alignment": str(p.alignment),
            "style": p.style.name,
            "runs": [
                etree.tostring(r._r.find(qn("w:rPr")), encoding="unicode")
                if r._r.find(qn("w:rPr")) is not None else ""
                for r in p.runs
            ],
        })
    return out


class DocxRewriteTest(unittest.TestCase):
    def setUp(self):
        self.old_mock = settings.AGENT_MOCK
        settings.AGENT_MOCK = True
        self.content = make_docx()

    def tearDown(self):
        settings.AGENT_MOCK = self.old_mock

    def test_style_nodes_untouched(self):
        from app.services.docx_rewrite import rewrite_docx

        new, meta = rewrite_docx(self.content, "前端岗位，要求 Vue.js", "技术岗")
        self.assertEqual(style_fingerprint(self.content), style_fingerprint(new))
        self.assertEqual(paragraph_fingerprint(self.content), paragraph_fingerprint(new))

    def test_text_actually_changed(self):
        from app.services.docx_rewrite import rewrite_docx

        new, meta = rewrite_docx(self.content, "前端岗位，要求 Vue.js", "技术岗")
        self.assertGreater(meta["changed"], 0)
        self.assertIn("承担门户首页开发", extract_text(new))

    def test_digits_preserved(self):
        from app.services.docx_rewrite import rewrite_docx

        new, _ = rewrite_docx(self.content, "前端岗位", "技术岗")
        text = extract_text(new)
        self.assertIn("2025.02", text)
        self.assertIn("30%", text)

    def test_stub_preserves_all_ids(self):
        from app.services.docx_rewrite import mock_rewrite_runs

        runs = [{"id": 0, "text": "负责开发"}, {"id": 1, "text": "2025.02 上线"}]
        items = mock_rewrite_runs(runs)
        self.assertEqual([i["id"] for i in items], [0, 1])
        self.assertEqual(items[1]["text"], "2025.02 上线")

    def test_reject_bad_rewrite(self):
        from app.services.docx_rewrite import _accept

        self.assertEqual(_accept("提升 30%", "提升 50%"), "提升 30%")
        self.assertEqual(_accept("负责开发", "**负责开发**"), "负责开发")
        self.assertEqual(_accept("负责开发", "负责开发\n换行"), "负责开发")
        self.assertEqual(_accept("负责开发", "负责"), "负责开发")


def extract_text(content: bytes) -> str:
    doc = Document(io.BytesIO(content))
    return "\n".join(p.text for p in doc.paragraphs)


class DocxApiTest(unittest.TestCase):
    """接口层：用 FastAPI TestClient 验证 multipart 与返回契约。"""

    def setUp(self):
        from fastapi.testclient import TestClient
        from app.main import app

        self.old_dev = getattr(settings, "DEV_MODE", False)
        self.old_mock = settings.AGENT_MOCK
        settings.DEV_MODE = True
        settings.AGENT_MOCK = True
        self.client = TestClient(app)
        self.headers = {"X-Mock-User-Id": "docx-test-user"}

    def tearDown(self):
        settings.DEV_MODE = self.old_dev
        settings.AGENT_MOCK = self.old_mock

    def test_parse_docx_returns_text(self):
        r = self.client.post(
            "/api/parse-docx",
            files={"file": ("resume.docx", make_docx(), "application/vnd.openxmlformats-openxmlformats-officedocument.wordprocessingml.document")},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("张三", r.json()["text"])

    def test_parse_docx_rejects_pdf(self):
        r = self.client.post(
            "/api/parse-docx",
            files={"file": ("resume.pdf", b"%PDF-1.4 fake", "application/pdf")},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 400)

    def test_rewrite_docx_contract(self):
        r = self.client.post(
            "/api/rewrite-docx",
            files={"file": ("resume.docx", make_docx(), "application/octet-stream")},
            data={"jd_text": "前端岗位", "job_type": "技术岗"},
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["docx_base64"])
        self.assertTrue(base64.b64decode(body["docx_base64"]).startswith(b"PK"))
        self.assertGreater(body["runs"], 0)
        self.assertIsInstance(body["review_notes"], list)
        self.assertIn("interview_text", body)


if __name__ == "__main__":
    unittest.main()
