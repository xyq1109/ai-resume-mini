"""把优化后的简历文本导出为 PDF。

中文使用 reportlab 内置的 STSong-Light CID 字体，不需要额外下载字体文件。
"""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

_FONT = "STSong-Light"
pdfmetrics.registerFont(UnicodeCIDFont(_FONT))

_STYLE = ParagraphStyle(
    name="resume",
    fontName=_FONT,
    fontSize=10.5,
    leading=16,
    spaceAfter=2,
)


def build_resume_pdf(text: str) -> bytes:
    """纯文本简历 → A4 PDF 字节。"""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="优化后的简历",
        author="AI 简历优化助手",
    )
    story = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            story.append(Spacer(1, 6))
        else:
            story.append(Paragraph(escape(line), _STYLE))
    doc.build(story)
    return buf.getvalue()
