"""Tests for document extraction, all 4 transformations, security, verification, and API endpoints."""

import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.main import app
from app.processors.docx_processor import extract_docx
from app.processors.pdf_processor import extract_pdf, map_entities_to_pdf_boxes
from app.processors.text_processor import DocumentValidationError, process_text_input
from app.redaction.docx_redactor import redact_docx_file
from app.redaction.pdf_redactor import redact_pdf_file
from app.redaction.transformations import apply_text_transformations
from app.redaction.verification import verify_redacted_outputs
from app.schemas.entities import DetectedEntity
from app.schemas.redaction import MaskingConfig


def _make_sample_pdf(path: Path, text_lines: list[str]) -> Path:
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in text_lines:
        page.insert_text((72, y), line, fontsize=11)
        y += 20
    doc.set_metadata({"author": "Arun Kumar", "title": "Confidential"})
    doc.save(str(path))
    doc.close()
    return path


def _make_sample_docx(path: Path) -> Path:
    doc = Document()
    doc.sections[0].header.paragraphs[0].text = "Header: arun@example.com"
    p = doc.add_paragraph()
    p.add_run("Name: ")
    # Split entity across two Word runs!
    p.add_run("Arun ")
    p.add_run("Kumar")
    tbl = doc.add_table(rows=1, cols=2)
    tbl.cell(0, 0).text = "PAN"
    tbl.cell(0, 1).text = "ABCDE1234F"
    doc.sections[0].footer.paragraphs[0].text = "Footer: 9876543210"
    doc.core_properties.author = "Arun Kumar"
    doc.save(str(path))
    return path


def test_empty_and_invalid_inputs():
    with pytest.raises(DocumentValidationError):
        process_text_input("   ")


def test_corrupted_and_password_pdf(tmp_path: Path):
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"not a pdf")
    with pytest.raises(DocumentValidationError):
        extract_pdf(bad_pdf)

    # Password-protected PDF
    src = _make_sample_pdf(tmp_path / "plain.pdf", ["Secret"])
    enc = tmp_path / "enc.pdf"
    doc = fitz.open(str(src))
    doc.save(str(enc), encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    doc.close()
    with pytest.raises(DocumentValidationError, match="Password-protected"):
        extract_pdf(enc)


def test_image_only_pdf_rejected(tmp_path: Path):
    img_pdf = tmp_path / "image_only.pdf"
    doc = fitz.open()
    doc.new_page()  # blank page with no text
    doc.save(str(img_pdf))
    doc.close()
    with pytest.raises(DocumentValidationError, match="No extractable text"):
        extract_pdf(img_pdf)


def test_pdf_extraction_and_secure_redaction(tmp_path: Path):
    pdf_path = _make_sample_pdf(tmp_path / "emp.pdf", ["Name: Arun Kumar", "Email: arun@example.com"])
    res = extract_pdf(pdf_path)
    assert "Arun Kumar" in res.text
    assert "arun@example.com" in res.text

    s1 = res.text.index("Arun Kumar")
    s2 = res.text.index("arun@example.com")
    entities = [
        DetectedEntity(id="e1", text="Arun Kumar", entity_type="PERSON", start=s1, end=s1 + 10, source="manual", selected=True),
        DetectedEntity(id="e2", text="arun@example.com", entity_type="EMAIL", start=s2, end=s2 + 16, source="regex", selected=True),
    ]
    map_entities_to_pdf_boxes(entities, res.char_coords)
    assert len(entities[0].bounding_boxes) >= 1

    out_pdf = tmp_path / "emp_redacted.pdf"
    redact_pdf_file(pdf_path, out_pdf, entities, {"e1": "██████████", "e2": "████████████████"})

    # Verify underlying text is physically removed and metadata stripped
    check_doc = fitz.open(str(out_pdf))
    extracted = "\n".join(p.get_text("text") for p in check_doc)
    assert "Arun Kumar" not in extracted
    assert "arun@example.com" not in extracted
    assert check_doc.metadata.get("author", "") == ""
    check_doc.close()


def test_docx_extraction_split_runs_and_secure_redaction(tmp_path: Path):
    docx_path = _make_sample_docx(tmp_path / "record.docx")
    res = extract_docx(docx_path)
    assert "Arun Kumar" in res.text
    assert "ABCDE1234F" in res.text
    assert "arun@example.com" in res.text

    entities = []
    for eid, val, cat in [
        ("e1", "arun@example.com", "EMAIL"),
        ("e2", "Arun Kumar", "PERSON"),
        ("e3", "ABCDE1234F", "PAN_NUMBER"),
    ]:
        idx = res.text.index(val)
        entities.append(DetectedEntity(id=eid, text=val, entity_type=cat, start=idx, end=idx + len(val), source="manual", selected=True))

    out_docx = tmp_path / "record_redacted.docx"
    redact_docx_file(docx_path, out_docx, entities, {"e1": "[EMAIL]", "e2": "[PERSON]", "e3": "[PAN_NUMBER]"}, res.blocks)

    res_out = extract_docx(out_docx)
    assert "Arun Kumar" not in res_out.text
    assert "ABCDE1234F" not in res_out.text
    assert "arun@example.com" not in res_out.text
    assert "[PERSON]" in res_out.text

    # Check core properties stripped
    d = Document(str(out_docx))
    assert d.core_properties.author == ""


def test_all_four_transformations_and_consistent_pseudonymization():
    text = "Arun Kumar met Priya Sharma. Arun Kumar called 9876543210 and arun@example.com."
    e1 = DetectedEntity(id="1", text="Arun Kumar", entity_type="PERSON", start=0, end=10, source="manual", selected=True)
    e2 = DetectedEntity(id="2", text="Priya Sharma", entity_type="PERSON", start=15, end=27, source="manual", selected=True)
    e3 = DetectedEntity(id="3", text="Arun Kumar", entity_type="PERSON", start=29, end=39, source="manual", selected=True)
    e4 = DetectedEntity(id="4", text="9876543210", entity_type="PHONE_NUMBER", start=47, end=57, source="regex", selected=True)
    e5 = DetectedEntity(id="5", text="arun@example.com", entity_type="EMAIL", start=62, end=78, source="regex", selected=True)
    ents = [e1, e2, e3, e4, e5]

    red, _, _ = apply_text_transformations(text, ents, default_method="redact")
    assert "Arun Kumar" not in red and "██████████" in red

    masked, _, _ = apply_text_transformations(text, ents, default_method="mask", masking_config=MaskingConfig(visible_start=1, visible_end=4, mask_char="X"))
    assert "A*** K****" in masked
    assert "XXXXXX3210" in masked
    assert "a***@example.com" in masked

    replaced, _, _ = apply_text_transformations(text, ents, default_method="replace")
    assert "[PERSON]" in replaced and "[PHONE_NUMBER]" in replaced and "[EMAIL]" in replaced

    pseudo, _, reps = apply_text_transformations(text, ents, default_method="pseudonymize")
    assert reps["1"] == "PERSON_001"
    assert reps["2"] == "PERSON_002"
    assert reps["3"] == "PERSON_001"
    assert "Arun Kumar" not in pseudo


def test_verification_blocks_retained_value(tmp_path: Path):
    leaked_txt = tmp_path / "leaked.txt"
    leaked_txt.write_text("Name: Arun Kumar", encoding="utf-8")
    ent = DetectedEntity(id="1", text="Arun Kumar", entity_type="PERSON", start=6, end=16, source="manual", selected=True)

    ver = verify_redacted_outputs(
        output_files={"txt": leaked_txt},
        output_modes={"txt": "regenerated"},
        entities=[ent],
        default_method="redact",
        category_overrides={},
        unsupported_warnings=[],
    )
    assert ver.passed is False
    assert ver.unexpected_retained_count >= 1


def test_unauthenticated_endpoints_require_jwt():
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/analytics/summary").status_code == 401
    assert client.post("/api/analyze/text", json={"text": "hello"}).status_code == 401
