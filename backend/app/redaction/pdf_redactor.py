"""Secure PDF-to-PDF redaction using PyMuPDF physical text removal."""

from pathlib import Path
from typing import Dict, List

import fitz  # PyMuPDF

from app.schemas.entities import DetectedEntity
from app.schemas.redaction import RedactionMethod


def redact_pdf_file(
    source_pdf: Path,
    output_pdf: Path,
    entities: List[DetectedEntity],
    replacements: Dict[str, str],
    default_method: RedactionMethod = "redact",
    category_overrides: Dict[str, RedactionMethod] | None = None,
) -> Path:
    """
    Physically remove selected sensitive text from PDF using PyMuPDF redaction annotations,
    strip sensitive metadata/objects, and save to a new file without incremental saving.
    """
    doc = fitz.open(str(source_pdf))
    try:
        selected = [e for e in entities if e.selected and e.bounding_boxes]

        # Group boxes by page
        page_ops: Dict[int, List[tuple[DetectedEntity, str, RedactionMethod]]] = {}
        for ent in selected:
            method = ent.transformation or (category_overrides or {}).get(ent.entity_type, default_method)
            rep = replacements.get(ent.id, "█" * max(3, len(ent.text)))
            for box in ent.bounding_boxes:
                page_ops.setdefault(box.page, []).append((ent, rep, method))

        for page_idx in range(doc.page_count):
            page = doc[page_idx]
            page_num = page_idx + 1

            # Remove any existing non-redaction annotations or links containing sensitive text
            for annot in list(page.annots() or []):
                page.delete_annot(annot)

            # Remove links (e.g., mailto: links) on the page that overlap redacted regions
            for link in list(page.get_links() or []):
                uri = str(link.get("uri", ""))
                if uri:
                    for ent in selected:
                        if ent.text.lower() in uri.lower():
                            page.delete_link(link)
                            break

            # Add redaction annotations for every bounding box on this page
            for ent in selected:
                method = ent.transformation or (category_overrides or {}).get(ent.entity_type, default_method)
                rep = replacements.get(ent.id, "█" * max(3, len(ent.text)))
                boxes_on_page = [b for b in ent.bounding_boxes if b.page == page_num]
                for idx, box in enumerate(boxes_on_page):
                    rect = fitz.Rect(box.x0, box.y0, box.x1, box.y1)
                    if method == "redact":
                        page.add_redact_annot(rect, fill=(0, 0, 0))
                    else:
                        # Only place replacement text on the first line box of a multiline entity
                        box_text = rep if idx == 0 else ""
                        fontsize = max(6.0, min(11.0, rect.height * 0.72))
                        page.add_redact_annot(
                            rect,
                            text=box_text,
                            fill=(1, 1, 1),
                            text_color=(0, 0, 0),
                            fontsize=fontsize,
                        )

            # Physically apply redactions (removes underlying text characters)
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)

        # Strip document metadata and embedded files
        doc.set_metadata({})
        try:
            doc.del_xml_metadata()
        except Exception:
            pass

        try:
            for name in list(doc.embfile_names()):
                doc.embfile_del(name)
        except Exception:
            pass

        # Save to a completely new file with full garbage collection and compression
        doc.save(
            str(output_pdf),
            garbage=4,
            deflate=True,
            clean=True,
            incremental=False,
        )
    finally:
        doc.close()

    return output_pdf
