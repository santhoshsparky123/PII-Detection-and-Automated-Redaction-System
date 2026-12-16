"""Real GLiNER-PII Base v1.0 integration smoke test."""

import pytest
from app.detectors.hybrid_detector import HybridDetector
from app.services.model_service import get_model_service


@pytest.mark.integration
def test_real_gliner_model_smoke():
    ms = get_model_service()
    loaded = ms.load_model()
    assert loaded is True, f"GLiNER model failed to load: {ms.error}"

    detector = HybridDetector()
    text = "My name is Arun Kumar. My email is arun@example.com and my PAN is ABCDE1234F."
    entities = detector.detect(text, mode="hybrid", ai_threshold=0.3)

    types = {e.entity_type for e in entities}
    assert "EMAIL" in types
    assert "PAN_NUMBER" in types
    assert any(e.entity_type in ("PERSON", "FIRST_NAME", "LAST_NAME") for e in entities)
