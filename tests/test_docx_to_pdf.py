"""保留原排版的 docx → PDF 转换测试（不依赖本机是否装了 Word/LibreOffice）。"""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.docx_to_pdf import DocxPdfError, convert_docx_to_pdf


def _fake_soffice_run(args, **kwargs):
    out_dir = Path(args[6])
    (out_dir / "resume.pdf").write_bytes(b"%PDF-1.4 fake converted pdf")
    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")


class TestDocxToPdf(unittest.TestCase):
    @patch("app.services.docx_to_pdf.shutil.which")
    @patch("app.services.docx_to_pdf.subprocess.run", side_effect=_fake_soffice_run)
    def test_libreoffice_conversion(self, _run, which):
        which.side_effect = lambda name: "/usr/bin/soffice" if name == "soffice" else None
        pdf = convert_docx_to_pdf(b"PK\x03\x04 fake docx")
        self.assertTrue(pdf.startswith(b"%PDF"))

    @patch("app.services.docx_to_pdf.sys.platform", "linux")
    @patch("app.services.docx_to_pdf.shutil.which", return_value=None)
    def test_no_converter_fails_loudly(self, _which):
        with self.assertRaises(DocxPdfError) as ctx:
            convert_docx_to_pdf(b"PK\x03\x04 fake docx")
        self.assertIn("LibreOffice", str(ctx.exception))

    def test_invalid_docx_rejected(self):
        with self.assertRaises(DocxPdfError):
            convert_docx_to_pdf(b"not a docx")


if __name__ == "__main__":
    unittest.main()
