"""Secure DOCX-to-DOCX redaction modifying actual OOXML text runs and stripping metadata."""

import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

from docx import Document
from docx.oxml.ns import qn

from app.schemas.analysis import DocxBlockInfo
from app.schemas.entities import DetectedEntity


def _replace_spans_in_paragraph(
    paragraph,
    local_edits: List[Tuple[int, int, str]],
) -> None:
    """
    Replace character ranges [start, end) within a python-docx Paragraph,
    correctly handling entities split across multiple <w:r> runs.
    """
    if not local_edits:
        return

    runs = list(paragraph.runs)
    if not runs:
        return

    # Sort edits in reverse order so earlier indices remain valid as we mutate runs
    local_edits.sort(key=lambda x: (x[0], x[1]), reverse=True)

    for edit_start, edit_end, replacement in local_edits:
        if edit_end <= edit_start:
            continue

        # Recompute run boundaries before each edit
        run_bounds: List[Tuple[int, int, int]] = []
        cursor = 0
        for r_idx, r in enumerate(runs):
            t = r.text or ""
            run_bounds.append((r_idx, cursor, cursor + len(t)))
            cursor += len(t)

        placed = False
        for r_idx, r_start, r_end in run_bounds:
            if r_end <= edit_start or r_start >= edit_end:
                continue

            r_text = runs[r_idx].text or ""
            ov_start = max(0, edit_start - r_start)
            ov_end = min(len(r_text), edit_end - r_start)

            if not placed:
                runs[r_idx].text = r_text[:ov_start] + replacement + r_text[ov_end:]
                placed = True
            else:
                runs[r_idx].text = r_text[:ov_start] + r_text[ov_end:]


def redact_docx_file(
    source_docx: Path,
    output_docx: Path,
    entities: List[DetectedEntity],
    replacements: Dict[str, str],
    blocks: List[DocxBlockInfo],
) -> Path:
    """
    Remove sensitive text from actual Word XML runs across paragraphs, headings,
    tables, headers, and footers, and sanitize document properties and tracked changes.
    """
    doc = Document(str(source_docx))
    selected = [e for e in entities if e.selected]

    def edits_for_range(b_start: int, b_end: int) -> List[Tuple[int, int, str]]:
        edits: List[Tuple[int, int, str]] = []
        for ent in selected:
            if ent.start >= b_start and ent.end <= b_end:
                rep = replacements.get(ent.id, "█" * max(3, len(ent.text)))
                edits.append((ent.start - b_start, ent.end - b_start, rep))
        return edits

    # Map block positions in extraction order to actual docx elements
    block_idx = 0

    # 1. Headers
    for section in doc.sections:
        for p in section.header.paragraphs:
            if not p.text.strip():
                continue
            if block_idx < len(blocks) and blocks[block_idx].block_type == "header":
                b = blocks[block_idx]
                _replace_spans_in_paragraph(p, edits_for_range(b.start, b.end))
                block_idx += 1

    # 2. Body paragraphs & tables
    body = doc.element.body
    para_map = {p._element: p for p in doc.paragraphs}
    table_map = {t._element: t for t in doc.tables}

    for child in body:
        if child in para_map:
            p = para_map[child]
            if not p.text.strip():
                continue
            if block_idx < len(blocks) and blocks[block_idx].block_type in ("paragraph", "heading"):
                b = blocks[block_idx]
                _replace_spans_in_paragraph(p, edits_for_range(b.start, b.end))
                block_idx += 1

        elif child in table_map:
            tbl = table_map[child]
            if block_idx < len(blocks) and blocks[block_idx].block_type == "table":
                b = blocks[block_idx]
                rows_info = b.rows or []
                for r_i, row in enumerate(tbl.rows):
                    if r_i >= len(rows_info):
                        break
                    for c_i, cell in enumerate(row.cells):
                        if c_i >= len(rows_info[r_i]):
                            break
                        cell_info = rows_info[r_i][c_i]
                        c_start = int(cell_info["start"])
                        c_end = int(cell_info["end"])
                        # Distribute cell edits across non-empty paragraphs in the cell
                        p_cursor = c_start
                        for p in cell.paragraphs:
                            if not p.text.strip():
                                continue
                            p_len = len(p.text)
                            _replace_spans_in_paragraph(p, edits_for_range(p_cursor, p_cursor + p_len))
                            p_cursor += p_len + 1  # +1 for '\n' joined in extract_docx
                block_idx += 1

    # 3. Footers
    for section in doc.sections:
        for p in section.footer.paragraphs:
            if not p.text.strip():
                continue
            if block_idx < len(blocks) and blocks[block_idx].block_type == "footer":
                b = blocks[block_idx]
                _replace_spans_in_paragraph(p, edits_for_range(b.start, b.end))
                block_idx += 1

    # Strip tracked changes (<w:del>) so deleted sensitive text is not retained in XML
    for del_el in list(doc.element.xpath(".//w:del")):
        parent = del_el.getparent()
        if parent is not None:
            parent.remove(del_el)

    # Sanitize core document properties
    cp = doc.core_properties
    cp.author = ""
    cp.last_modified_by = ""
    cp.title = ""
    cp.subject = ""
    cp.keywords = ""
    cp.comments = ""
    cp.category = ""

    # Save first via python-docx
    temp_path = output_docx.with_suffix(".tmp.docx")
    doc.save(str(temp_path))

    # Strip comments.xml and replace customXml payloads cleanly while keeping OOXML relationships valid
    with zipfile.ZipFile(temp_path, "r") as zin, zipfile.ZipFile(output_docx, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename in ("word/comments.xml", "word/commentsExtended.xml"):
                continue
            if item.filename.startswith("customXml/") and item.filename.endswith(".xml") and not item.filename.startswith("customXml/_rels/"):
                zout.writestr(item, b"<customXml/>")
                continue
            zout.writestr(item, zin.read(item.filename))

    if temp_path.exists():
        temp_path.unlink()

    return output_docx
