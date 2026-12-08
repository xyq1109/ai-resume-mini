"""把保格式改写后的 docx 转成 PDF。

这条链路从「改写后的 Word」出发，字体、字号、颜色、表格、分栏都由排版引擎
重新渲染，所以导出的 PDF 与 Word 里的样式一致。

服务器需要以下任一转换器：
- Linux / 宝塔：安装 LibreOffice（soffice），无头模式转换；
- Windows：安装 Microsoft Word，通过 COM 转换（本地开发环境）。

两者都没有时明确报错，绝不偷偷退回纯文本 PDF。
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


class DocxPdfError(RuntimeError):
    """无法在不破坏格式的前提下完成转换。"""


def _ps_quote(path: Path) -> str:
    """给 PowerShell 单引号字符串使用，内部单引号需 doubling。"""
    return str(path).replace("'", "''")


def _convert_with_libreoffice(src: Path, out_dir: Path) -> bool:
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return False
    try:
        proc = subprocess.run(
            [
                exe,
                "--headless",
                "--norestore",
                "--convert-to",
                "pdf",
                "--outdir",
                str(out_dir),
                str(src),
            ],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=120,
            check=False,
        )
    except Exception:
        logger.exception("LibreOffice 转换 PDF 失败")
        return False
    if proc.returncode != 0:
        logger.warning("LibreOffice 返回 %s: %s", proc.returncode, proc.stderr.strip()[:500])
        return False
    return (out_dir / "resume.pdf").exists()


def _convert_with_word_com(src: Path, out: Path) -> bool:
    if sys.platform != "win32":
        return False
    exe = shutil.which("powershell.exe") or shutil.which("powershell")
    if not exe:
        return False

    # 只处理服务端临时目录里由我们自己命名的文件，路径不含用户可控内容。
    script = f"""
$word = $null
try {{
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Open('{_ps_quote(src)}', $false, $true)
    $doc.SaveAs('{_ps_quote(out)}', 17)
    $doc.Close($false)
}} finally {{
    if ($word -ne $null) {{
        $word.Quit()
        [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
    }}
}}
"""
    try:
        proc = subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=120,
            check=False,
        )
    except Exception:
        logger.exception("Word COM 转换 PDF 失败")
        return False
    if proc.returncode != 0:
        logger.warning("Word COM 返回 %s: %s", proc.returncode, proc.stderr.strip()[:500])
        return False
    return out.exists()


def convert_docx_to_pdf(docx_bytes: bytes) -> bytes:
    """docx 字节 → 保留原样式的 PDF 字节；转换器缺失时抛 DocxPdfError。"""
    if not docx_bytes.startswith(b"PK"):
        raise DocxPdfError("文件不是有效的 .docx")

    with tempfile.TemporaryDirectory(prefix="resume-docx-pdf-") as td:
        out_dir = Path(td)
        src = out_dir / "resume.docx"
        out = out_dir / "resume.pdf"
        src.write_bytes(docx_bytes)

        if not _convert_with_libreoffice(src, out_dir):
            if not _convert_with_word_com(src, out):
                raise DocxPdfError(
                    "服务器未安装 LibreOffice / Word，无法保留原排版导出 PDF；"
                    "请直接打开改写后的 Word 并另存为 PDF"
                )

        if not out.exists() or out.stat().st_size == 0:
            raise DocxPdfError("排版转换没有生成 PDF 文件")
        return out.read_bytes()
