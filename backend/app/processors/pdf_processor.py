"""PDF text extraction and character-level coordinate mapping using PyMuPDF."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import fitz  # PyMuPDF

from app.config import get_settings
from app.processors.text_processor import DocumentValidationError
from app.schemas.analysis import DocumentPageInfo, UnsupportedRegionWarning
from app.schemas.entities import BoundingBox, DetectedEntity


@dataclass
class CharCoord:
    page: int
    line_id: int
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class PDFExtractionResult:
    text: str
    page_count: int
    char_count: int
    word_count: int
    pages: List[DocumentPageInfo] = field(default_factory=list)
    char_coords: List[Optional[CharCoord]] = field(default_factory=list)
    unsupported_warnings: List[UnsupportedRegionWarning] = field(default_factory=list)


def extract_pdf(file_path: Path) -> PDFExtractionResult:
    settings = get_settings()
    if not file_path.exists() or file_path.stat().st_size == 0:
        raise DocumentValidationError("Uploaded PDF file is empty.")
    if file_path.stat().st_size > settings.max_file_size_bytes:
        raise DocumentValidationError(
            f"PDF file exceeds maximum allowed size of {settings.MAX_FILE_SIZE_MB} MB."
        )

    try:
        doc = fitz.open(str(file_path))
    except Exception as exc:
        raise DocumentValidationError(f"Corrupted or invalid PDF file: {exc}") from exc

    try:
        if doc.needs_pass:
            raise DocumentValidationError("Password-protected PDFs are not supported in Phase 1.")
        if doc.page_count == 0:
            raise DocumentValidationError("PDF contains zero pages.")
        if doc.page_count > settings.MAX_PDF_PAGES:
            raise DocumentValidationError(
                f"PDF has {doc.page_count} pages, exceeding the limit of {settings.MAX_PDF_PAGES} pages."
            )

        text_parts: List[str] = []
        char_coords: List[Optional[CharCoord]] = []
        pages_info: List[DocumentPageInfo] = []
        warnings: List[UnsupportedRegionWarning] = []
        global_line_id = 0
        total_chars = 0

        for page_idx in range(doc.page_count):
            page = doc[page_idx]
            page_num = page_idx + 1
            rect = page.rect
            images = page.get_images(full=False)
            has_images = len(images) > 0

            raw = page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
            page_has_text = False

            if page_idx > 0:
                text_parts.append("\n\n")
                char_coords.extend([None, None])
                total_chars += 2

            blocks = raw.get("blocks", [])
            text_blocks = [b for b in blocks if b.get("type", 0) == 0]

            for b_idx, block in enumerate(text_blocks):
                if b_idx > 0:
                    text_parts.append("\n")
                    char_coords.append(None)
                    total_chars += 1

                for l_idx, line in enumerate(block.get("lines", [])):
                    if l_idx > 0:
                        text_parts.append("\n")
                        char_coords.append(None)
                        total_chars += 1

                    global_line_id += 1
                    for span in line.get("spans", []):
                        for ch_info in span.get("chars", []):
                            ch = ch_info.get("c", "")
                            if not ch:
                                continue
                            bbox = ch_info.get("bbox", (0, 0, 0, 0))
                            if ch.strip():
                                page_has_text = True
                            text_parts.append(ch)
                            coord = CharCoord(
                                page=page_num,
                                line_id=global_line_id,
                                x0=float(bbox[0]),
                                y0=float(bbox[1]),
                                x1=float(bbox[2]),
                                y1=float(bbox[3]),
                            )
                            # If char is multi-codepoint, pad coords to match len(ch)
                            for _ in range(len(ch)):
                                char_coords.append(coord)
                            total_chars += len(ch)

            if not page_has_text and has_images:
                warnings.append(
                    UnsupportedRegionWarning(
                        region_type="scanned_page",
                        page_number=page_num,
                        description=f"Page {page_num} appears to be image-only or scanned (OCR is outside Phase 1 scope) and was not analyzed.",
                    )
                )
            elif not page_has_text:
                warnings.append(
                    UnsupportedRegionWarning(
                        region_type="empty_page",
                        page_number=page_num,
                        description=f"Page {page_num} contains no extractable text.",
                    )
                )
            elif has_images:
                warnings.append(
                    UnsupportedRegionWarning(
                        region_type="embedded_images",
                        page_number=page_num,
                        description=f"Page {page_num} contains {len(images)} embedded image(s); text inside images is not analyzed.",
                    )
                )

            pages_info.append(
                DocumentPageInfo(
                    page_number=page_num,
                    width=float(rect.width),
                    height=float(rect.height),
                    has_text=page_has_text,
                    has_images=has_images,
                )
            )

        full_text = "".join(text_parts)
        if not full_text.strip():
            raise DocumentValidationError(
                "No extractable text found in PDF. Scanned or image-only PDFs are not supported in Phase 1."
            )
        if len(full_text) > settings.MAX_TEXT_LENGTH:
            raise DocumentValidationError(
                f"Extracted PDF text exceeds maximum length of {settings.MAX_TEXT_LENGTH:,} characters."
            )

        return PDFExtractionResult(
            text=full_text,
            page_count=doc.page_count,
            char_count=len(full_text),
            word_count=len(full_text.split()),
            pages=pages_info,
            char_coords=char_coords,
            unsupported_warnings=warnings,
        )
    finally:
        doc.close()


def map_entities_to_pdf_boxes(
    entities: List[DetectedEntity],
    char_coords: List[Optional[CharCoord]],
) -> None:
    """Populate page_number and line-grouped bounding_boxes on each detected entity."""
    n = len(char_coords)
    for ent in entities:
        s = max(0, ent.start)
        e = min(n, ent.end)
        if e <= s:
            continue

        # Group character boxes by (page, line_id) so multiline entities get clean per-line boxes
        grouped: Dict[Tuple[int, int], List[CharCoord]] = {}
        for idx in range(s, e):
            cc = char_coords[idx]
            if cc is None:
                continue
            key = (cc.page, cc.line_id)
            grouped.setdefault(key, []).append(cc)

        boxes: List[BoundingBox] = []
        for (page_num, _line_id), coords in sorted(grouped.items()):
            x0 = min(c.x0 for c in coords)
            y0 = min(c.y0 for c in coords)
            x1 = max(c.x1 for c in coords)
            y1 = max(c.y1 for c in coords)
            boxes.append(
                BoundingBox(
                    page=page_num,
                    x0=round(x0, 2),
                    y0=round(y0, 2),
                    x1=round(x1, 2),
                    y1=round(y1, 2),
                )
            )

        ent.bounding_boxes = boxes
        if boxes:
            ent.page_number = boxes[0].page
