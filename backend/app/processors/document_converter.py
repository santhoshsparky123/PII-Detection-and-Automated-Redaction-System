"""Document format conversion utilities (LibreOffice headless + ReportLab fallback)."""

import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from xml.sax.saxutils import escape

from app.config import get_settings


def find_libreoffice() -> Optional[str]:
    """Locate LibreOffice soffice executable if installed."""
    settings = get_settings()
    if settings.LIBREOFFICE_PATH and Path(settings.LIBREOFFICE_PATH).exists():
        return settings.LIBREOFFICE_PATH

    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found

    common_windows = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]
    for p in common_windows:
        if Path(p).exists():
            return p
    return None


def _register_unicode_font() -> str:
    """Register a Unicode-capable TTF font if available on Windows/Linux, else Helvetica."""
    candidates = [
        ("DejaVuSans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ("SegoeUI", r"C:\Windows\Fonts\segoeui.ttf"),
        ("ArialUnicode", r"C:\Windows\Fonts\arial.ttf"),
    ]
    for name, path in candidates:
        if Path(path).exists():
            try:
                if name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(name, path))
                return name
            except Exception:
                continue
    return "Helvetica"


def generate_pdf_from_text(text: str, output_path: Path, title: str = "Sanitized Document") -> Path:
    """Generate a clean Unicode-capable PDF from sanitized plain text using ReportLab."""
    font_name = _register_unicode_font()
    styles = getSampleStyleSheet()
    body_style = styles["Normal"]
    body_style.fontName = font_name
    body_style.fontSize = 10.5
    body_style.leading = 15

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=50,
        leftMargin=50,
        topMargin=50,
        bottomMargin=50,
        title=title,
    )

    story = []
    for para in text.split("\n\n"):
        cleaned = para.strip()
        if not cleaned:
            story.append(Spacer(1, 8))
            continue
        html_safe = escape(cleaned).replace("\n", "<br/>")
        story.append(Paragraph(html_safe, body_style))
        story.append(Spacer(1, 8))

    if not story:
        story.append(Paragraph(" ", body_style))

    doc.build(story)
    return output_path


def generate_docx_from_text(text: str, output_path: Path) -> Path:
    """Generate a clean DOCX document from sanitized plain text."""
    doc = Document()
    for para in text.split("\n\n"):
        doc.add_paragraph(para)
    doc.save(str(output_path))
    return output_path


def convert_docx_to_pdf(docx_path: Path, output_pdf_path: Path, fallback_text: str) -> Tuple[Path, str]:
    """
    Convert a sanitized DOCX to PDF.
    Uses LibreOffice headless if available (layout-preserving),
    otherwise falls back to ReportLab text-based PDF generation (regenerated).
    """
    soffice = find_libreoffice()
    if soffice:
        try:
            out_dir = output_pdf_path.parent
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(docx_path)],
                check=True,
                timeout=60,
                capture_output=True,
            )
            converted = out_dir / f"{docx_path.stem}.pdf"
            if converted.exists():
                if converted != output_pdf_path:
                    converted.replace(output_pdf_path)
                return output_pdf_path, "layout_preserving"
        except Exception:
            pass

    generate_pdf_from_text(fallback_text, output_pdf_path)
    return output_pdf_path, "regenerated"
