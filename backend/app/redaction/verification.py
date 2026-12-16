"""Post-redaction verification engine to detect unexpected PII leakage in generated outputs."""

import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import fitz
from docx import Document

from app.detectors.regex_detector import RegexDetector
from app.schemas.analysis import UnsupportedRegionWarning
from app.schemas.entities import DetectedEntity
from app.schemas.redaction import RedactionMethod, VerificationReport


def _extract_text_from_output(file_path: Path, fmt: str) -> str:
    if fmt == "txt":
        return file_path.read_text(encoding="utf-8", errors="replace")
    if fmt == "pdf":
        doc = fitz.open(str(file_path))
        try:
            return "\n".join(page.get_text("text") for page in doc)
        finally:
            doc.close()
    if fmt == "docx":
        doc = Document(str(file_path))
        parts: List[str] = []
        for sec in doc.sections:
            parts.extend(p.text for p in sec.header.paragraphs if p.text)
        for p in doc.paragraphs:
            if p.text:
                parts.append(p.text)
        for tbl in doc.tables:
            for row in tbl.rows:
                for cell in row.cells:
                    parts.append(cell.text)
        for sec in doc.sections:
            parts.extend(p.text for p in sec.footer.paragraphs if p.text)
        return "\n".join(parts)
    return ""


def _check_output_metadata(file_path: Path, fmt: str, sensitive_values: List[str]) -> List[str]:
    leaks: List[str] = []
    if fmt == "pdf":
        doc = fitz.open(str(file_path))
        try:
            meta = " ".join(str(v) for v in (doc.metadata or {}).values() if v)
            for val in sensitive_values:
                if len(val) >= 4 and val.lower() in meta.lower():
                    leaks.append(f"Metadata retained sensitive value ({len(val)} chars)")
                    break
        finally:
            doc.close()
    elif fmt == "docx":
        with zipfile.ZipFile(file_path, "r") as zf:
            if "word/comments.xml" in zf.namelist():
                leaks.append("DOCX still contains word/comments.xml")
    return leaks


def verify_redacted_outputs(
    output_files: Dict[str, Path],
    output_modes: Dict[str, str],
    entities: List[DetectedEntity],
    default_method: RedactionMethod,
    category_overrides: Dict[str, RedactionMethod],
    unsupported_warnings: List[UnsupportedRegionWarning],
    run_second_pass_scan: bool = True,
) -> VerificationReport:
    """
    Reopen each generated output file, extract text & metadata, and verify that
    selected sensitive values do not unexpectedly remain.
    Accounts for unselected duplicates and intentionally retained masked characters.
    """
    selected = [e for e in entities if e.selected]
    unselected = [e for e in entities if not e.selected]

    # Count how many times each value was intentionally left unselected
    unselected_counts = Counter(e.text.strip() for e in unselected if e.text.strip())

    # Values that must NOT remain (i.e. not masked with partial chars, or full value must not remain)
    values_to_check: Counter = Counter()
    for ent in selected:
        method = ent.transformation or category_overrides.get(ent.entity_type, default_method)
        val = ent.text.strip()
        if not val or len(val) < 3:
            continue
        # For any method (redact, mask, replace, pseudonymize), the full original value should not appear
        # unless it's a very short token or identical to a masked output (which we check)
        if method == "mask":
            # Full original value should still not appear intact
            values_to_check[val] += 1
        else:
            values_to_check[val] += 1

    retained_findings: List[str] = []
    second_pass_count = 0
    regex_scanner = RegexDetector()

    for fmt, path in output_files.items():
        if not path.exists():
            retained_findings.append(f"Expected {fmt.upper()} output file missing.")
            continue

        extracted = _extract_text_from_output(path, fmt)
        meta_leaks = _check_output_metadata(path, fmt, list(values_to_check.keys()))
        retained_findings.extend(f"[{fmt.upper()}] {m}" for m in meta_leaks)

        for val in values_to_check:
            actual_occurrences = extracted.count(val)
            allowed_occurrences = unselected_counts.get(val, 0)
            if actual_occurrences > allowed_occurrences:
                retained_findings.append(
                    f"[{fmt.upper()}] Selected value ({len(val)} chars) still appears {actual_occurrences - allowed_occurrences} unexpected time(s)."
                )

        if run_second_pass_scan and fmt == "txt":
            # Run deterministic regex scan on sanitized text (excluding pseudonymized/replaced tokens)
            second_pass = regex_scanner.detect(extracted)
            second_pass_count = len(second_pass)

    notes: List[str] = [
        "Verification checks that selected full values were removed from extractable text and supported metadata.",
        "Successful verification does not guarantee absence of all PII in unsupported regions or unseen patterns.",
    ]
    if unsupported_warnings:
        notes.append("Document contains unsupported regions (e.g. images/charts) that were not analyzed.")

    passed = len(retained_findings) == 0

    return VerificationReport(
        passed=passed,
        verified_at=datetime.now(timezone.utc),
        selected_entities_processed=len(selected),
        unexpected_retained_count=len(retained_findings),
        retained_findings=retained_findings,
        second_pass_pii_count=second_pass_count,
        unsupported_warnings=[w.description for w in unsupported_warnings],
        output_modes=output_modes,
        notes=notes,
    )
