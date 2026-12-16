"""Unit tests for RegexDetector, ContextValidator, HybridDetector, and chunking."""

from unittest.mock import MagicMock

from app.detectors.context_validator import ContextValidator
from app.detectors.gliner_detector import GLiNERDetector
from app.detectors.hybrid_detector import HybridDetector
from app.detectors.regex_detector import RegexDetector, luhn_check, verhoeff_check


def test_verhoeff_aadhaar_validation():
    # Generate a known valid 12-digit Verhoeff number starting with 2..9
    # 23412341234 + check digit: let's compute or test known valid
    from app.detectors.regex_detector import _VERHOEFF_D, _VERHOEFF_P

    base = "23456789012"
    # Find check digit
    valid_num = None
    for d in "0123456789":
        cand = base + d
        if verhoeff_check(cand):
            valid_num = cand
            break
    assert valid_num is not None
    assert verhoeff_check(valid_num) is True
    # Flip last digit -> invalid
    bad_digit = str((int(valid_num[-1]) + 1) % 10)
    assert verhoeff_check(base + bad_digit) is False
    assert verhoeff_check("123456789012") is False  # cannot start with 1


def test_luhn_validation():
    assert luhn_check("4111111111111111") is True
    assert luhn_check("4111111111111112") is False


def test_regex_detector_core_patterns():
    det = RegexDetector()
    text = (
        "Email: arun@example.com, Phone: +91 9876543210, PAN: ABCDE1234F, "
        "IFSC: SBIN0001234, UPI: arun@okaxis, IP: 192.168.1.10, MAC: AA:BB:CC:DD:EE:FF, "
        "EMP: EMP1024"
    )
    entities = det.detect(text)
    types = {e.entity_type for e in entities}
    assert {"EMAIL", "PHONE_NUMBER", "PAN_NUMBER", "IFSC_CODE", "UPI_ID", "IP_ADDRESS", "MAC_ADDRESS", "EMPLOYEE_ID"}.issubset(types)

    for e in entities:
        assert text[e.start:e.end] == e.text
        assert e.score is None  # No fabricated ML probability


def test_context_validation_distinguishes_ambiguous_numbers():
    det = RegexDetector()
    cv = ContextValidator()
    text = "Phone number: 9876543210\nProduct reference: 9876543210"
    entities = cv.validate(text, det.detect(text))
    assert len(entities) == 2
    first, second = entities[0], entities[1]
    assert first.evidence.heuristic_score > second.evidence.heuristic_score


def test_unicode_and_emoji_offsets():
    det = RegexDetector()
    text = "👋 Hello Arun! Email: arun@example.com 🚀 PAN: ABCDE1234F"
    entities = det.detect(text)
    for e in entities:
        assert text[e.start:e.end] == e.text


def test_repeated_and_multiline_entities():
    det = RegexDetector()
    text = "Contact arun@example.com or backup arun@example.com."
    entities = det.detect(text)
    emails = [e for e in entities if e.entity_type == "EMAIL"]
    assert len(emails) == 2
    assert emails[0].start != emails[1].start


def test_long_document_chunking_and_overlap_dedup():
    mock_ms = MagicMock()
    mock_ms.max_sequence_length = 256
    mock_ms.ensure_ready.return_value = None

    # Mock batch_predict_entities returning an entity in chunk
    def fake_batch(texts, labels, threshold=0.3):
        out = []
        for t in texts:
            idx = t.find("Arun Kumar")
            if idx != -1:
                out.append([{"start": idx, "end": idx + 10, "label": "name", "score": 0.92}])
            else:
                out.append([])
        return out

    mock_ms.batch_predict_entities.side_effect = fake_batch
    gdet = GLiNERDetector(model_service=mock_ms)

    padding = "This is neutral filler text without personal data. " * 25
    text = f"{padding}My name is Arun Kumar.{padding}"
    entities = gdet.detect(text, threshold=0.3, enabled_categories={"PERSON"})
    assert len(entities) == 1
    assert entities[0].text == "Arun Kumar"
    assert text[entities[0].start:entities[0].end] == "Arun Kumar"


def test_hybrid_fusion_and_overlap_resolution():
    mock_ms = MagicMock()
    mock_ms.max_sequence_length = 384
    mock_ms.ensure_ready.return_value = None
    text = "Email: arun@example.com"
    idx = text.index("arun@example.com")
    mock_ms.batch_predict_entities.return_value = [
        [{"start": idx, "end": idx + len("arun@example.com"), "label": "email address", "score": 0.96}]
    ]
    hybrid = HybridDetector(
        regex_detector=RegexDetector(),
        gliner_detector=GLiNERDetector(model_service=mock_ms),
    )
    entities = hybrid.detect(text, mode="hybrid", enabled_categories={"EMAIL"})
    assert len(entities) == 1
    assert entities[0].source == "hybrid"
    assert entities[0].evidence.ai_score == 0.96
    assert entities[0].evidence.regex_validation == "format_valid"
