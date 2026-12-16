"""Microsoft Word (.docx) extraction, validation, and structural mapping using python-docx."""

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from docx import Document
from docx.oxml.ns import qn

from app.config import get_settings
from app.processors.text_processor import DocumentValidationError
from app.schemas.analysis import DocxBlockInfo, UnsupportedRegionWarning


@dataclass
class DocxExtractionResult:
    text: str
    char_count: int
    word_count: int
    blocks: List[DocxBlockInfo] = field(default_factory=list)
    unsupported_warnings: List[UnsupportedRegionWarning] = field(default_factory=list)


def _validate_docx_archive(file_path: Path) -> List[UnsupportedRegionWarning]:
    """Validate zip archive integrity, decompression bomb limits, and detect unsupported OOXML parts."""
    settings = get_settings()
    if not file_path.exists() or file_path.stat().st_size == 0:
        raise DocumentValidationError("Uploaded Word file is empty.")
    if file_path.stat().st_size > settings.max_file_size_bytes:
        raise DocumentValidationError(
            f"Word file exceeds maximum allowed size of {settings.MAX_FILE_SIZE_MB} MB."
        )

    if not zipfile.is_zipfile(file_path):
        raise DocumentValidationError("Invalid or corrupted .docx file (not a valid OOXML archive).")

    warnings: List[UnsupportedRegionWarning] = []
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > settings.docx_max_decompressed_bytes:
                raise DocumentValidationError(
                    f"DOCX decompressed content exceeds limit of {settings.DOCX_MAX_DECOMPRESSED_MB} MB."
                )
            names = set(zf.namelist())
            if "word/document.xml" not in names:
                raise DocumentValidationError("Invalid .docx archive: missing word/document.xml.")

            if any(n.startswith("word/embeddings/") for n in names):
                warnings.append(
                    UnsupportedRegionWarning(
                        region_type="embedded_objects",
                        description="Document contains embedded objects (word/embeddings/) which are not analyzed.",
                    )
                )
            if any(n.startswith("word/charts/") or n.startswith("word/diagrams/") for n in names):
                warnings.append(
                    UnsupportedRegionWarning(
                        region_type="charts_or_diagrams",
                        description="Document contains charts or SmartArt diagrams which are not analyzed.",
                    )
                )
            if any(n.startswith("word/media/") for n in names):
                warnings.append(
                    UnsupportedRegionWarning(
                        region_type="embedded_images",
                        description="Document contains embedded images; text inside images is not analyzed.",
                    )
                )
    except DocumentValidationError:
        raise
    except Exception as exc:
        raise DocumentValidationError(f"Corrupted .docx archive: {exc}") from exc

    return warnings


def extract_docx(file_path: Path) -> DocxExtractionResult:
    """Extract paragraphs, headings, tables, headers, and footers with exact text offsets."""
    settings = get_settings()
    warnings = _validate_docx_archive(file_path)

    try:
        doc = Document(str(file_path))
    except Exception as exc:
        raise DocumentValidationError(f"Failed to parse .docx file: {exc}") from exc

    text_parts: List[str] = []
    blocks: List[DocxBlockInfo] = []
    cursor = 0

    def append_segment(seg: str) -> tuple[int, int]:
        nonlocal cursor
        if cursor > 0:
            text_parts.append("\n")
            cursor += 1
        start = cursor
        text_parts.append(seg)
        cursor += len(seg)
        return start, cursor

    # 1. Headers
    for sec_idx, section in enumerate(doc.sections):
        for p in section.header.paragraphs:
            t = p.text
            if t.strip():
                s, e = append_segment(t)
                blocks.append(DocxBlockInfo(block_type="header", text=t, start=s, end=e))

    # 2. Body elements in document order (paragraphs & tables)
    body = doc.element.body
    para_map = {p._element: p for p in doc.paragraphs}
    table_map = {t._element: t for t in doc.tables}

    for child in body:
        if child in para_map:
            p = para_map[child]
            t = p.text
            if not t.strip():
                continue
            style_name = (p.style.name or "").lower() if p.style else ""
            if style_name.startswith("heading"):
                level = 1
                for ch in style_name:
                    if ch.isdigit():
                        level = int(ch)
                        break
                s, e = append_segment(t)
                blocks.append(DocxBlockInfo(block_type="heading", level=level, text=t, start=s, end=e))
            else:
                s, e = append_segment(t)
                blocks.append(DocxBlockInfo(block_type="paragraph", text=t, start=s, end=e))

        elif child in table_map:
            tbl = table_map[child]
            rows_info: List[List[Dict[str, Any]]] = []
            tbl_start = cursor + (1 if cursor > 0 else 0)
            for row in tbl.rows:
                row_cells: List[Dict[str, Any]] = []
                for cell in row.cells:
                    cell_text = "\n".join(p.text for p in cell.paragraphs if p.text.strip())
                    if cell_text.strip():
                        cs, ce = append_segment(cell_text)
                    else:
                        cs, ce = cursor, cursor
                    row_cells.append({"text": cell_text, "start": cs, "end": ce})
                rows_info.append(row_cells)
            tbl_end = cursor
            blocks.append(
                DocxBlockInfo(
                    block_type="table",
                    text="",
                    start=tbl_start,
                    end=tbl_end,
                    rows=rows_info,
                )
            )

    # 3. Footers
    for section in doc.sections:
        for p in section.footer.paragraphs:
            t = p.text
            if t.strip():
                s, e = append_segment(t)
                blocks.append(DocxBlockInfo(block_type="footer", text=t, start=s, end=e))

    # Check for tracked changes (<w:ins> / <w:del>) or comments
    xml_bytes = doc.element.xml
    if "w:del" in xml_bytes or "w:ins" in xml_bytes:
        warnings.append(
            UnsupportedRegionWarning(
                region_type="tracked_changes",
                description="Document contains tracked changes; they will be stripped on secure export.",
            )
        )

    full_text = "".join(text_parts)
    if not full_text.strip():
        raise DocumentValidationError("Word document contains no extractable text.")
    if len(full_text) > settings.MAX_TEXT_LENGTH:
        raise DocumentValidationError(
            f"Extracted Word text exceeds maximum length of {settings.MAX_TEXT_LENGTH:,} characters."
        )

    return DocxExtractionResult(
        text=full_text,
        char_count=len(full_text),
        word_count=len(full_text.split()),
        blocks=blocks,
        unsupported_warnings=warnings,
    )
