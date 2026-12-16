"""Hybrid PII detection engine integrating Regex, GLiNER AI, contextual validation, and deterministic fusion."""

from typing import List, Optional, Set

from app.detectors.context_validator import ContextValidator
from app.detectors.gliner_detector import GLiNERDetector
from app.detectors.regex_detector import RegexDetector
from app.schemas.entities import DetectedEntity


# Categories where deterministic regex patterns are structurally authoritative
_STRUCTURED_CATEGORIES = {
    "EMAIL",
    "AADHAAR_NUMBER",
    "PAN_NUMBER",
    "IFSC_CODE",
    "UPI_ID",
    "CREDIT_CARD",
    "DEBIT_CARD",
    "IP_ADDRESS",
    "MAC_ADDRESS",
    "API_KEY",
    "PASSPORT_NUMBER",
    "VOTER_ID",
    "DRIVING_LICENSE",
}


class HybridDetector:
    """Combines RegexDetector, GLiNERDetector, ContextValidator, and overlap resolution."""

    def __init__(
        self,
        regex_detector: Optional[RegexDetector] = None,
        gliner_detector: Optional[GLiNERDetector] = None,
        context_validator: Optional[ContextValidator] = None,
    ) -> None:
        self.regex_detector = regex_detector or RegexDetector()
        self.gliner_detector = gliner_detector or GLiNERDetector()
        self.context_validator = context_validator or ContextValidator()

    def detect(
        self,
        text: str,
        mode: str = "hybrid",
        ai_threshold: float = 0.3,
        enabled_categories: Optional[Set[str]] = None,
    ) -> List[DetectedEntity]:
        if not text:
            return []

        regex_entities: List[DetectedEntity] = []
        ai_entities: List[DetectedEntity] = []

        if mode in ("regex_only", "hybrid"):
            regex_entities = self.regex_detector.detect(text, enabled_categories=enabled_categories)

        if mode in ("ai_only", "hybrid"):
            ai_entities = self.gliner_detector.detect(
                text,
                threshold=ai_threshold,
                enabled_categories=enabled_categories,
            )

        # Apply contextual validation to both sets before fusion
        regex_entities = self.context_validator.validate(text, regex_entities)
        ai_entities = self.context_validator.validate(text, ai_entities)

        if mode == "regex_only":
            return self._resolve_overlaps(regex_entities)
        if mode == "ai_only":
            return self._resolve_overlaps(ai_entities)

        fused = self._fuse(regex_entities, ai_entities)
        return self._resolve_overlaps(fused)

    @staticmethod
    def _span_iou(a: DetectedEntity, b: DetectedEntity) -> float:
        inter = min(a.end, b.end) - max(a.start, b.start)
        if inter <= 0:
            return 0.0
        union = max(a.end, b.end) - min(a.start, b.start)
        return inter / union if union > 0 else 0.0

    def _fuse(
        self,
        regex_entities: List[DetectedEntity],
        ai_entities: List[DetectedEntity],
    ) -> List[DetectedEntity]:
        """Fuse matching regex and AI detections into hybrid entities with combined evidence."""
        used_ai = set()
        fused: List[DetectedEntity] = []

        for r_ent in regex_entities:
            best_idx = -1
            best_iou = 0.0
            for idx, a_ent in enumerate(ai_entities):
                if idx in used_ai:
                    continue
                iou = self._span_iou(r_ent, a_ent)
                if iou >= 0.75 and iou > best_iou:
                    # Compatible if same category or regex is structured identifier
                    if r_ent.entity_type == a_ent.entity_type or r_ent.entity_type in _STRUCTURED_CATEGORIES:
                        best_iou = iou
                        best_idx = idx

            if best_idx != -1:
                a_ent = ai_entities[best_idx]
                used_ai.add(best_idx)
                # Create fused hybrid entity
                r_ent.source = "hybrid"
                r_ent.score = a_ent.score
                r_ent.confidence_tier = a_ent.confidence_tier
                r_ent.evidence.ai_score = a_ent.evidence.ai_score
                r_ent.evidence.ai_label = a_ent.evidence.ai_label
                r_ent.reason = f"Detected by both AI and regex: {r_ent.reason}"
            fused.append(r_ent)

        for idx, a_ent in enumerate(ai_entities):
            if idx not in used_ai:
                fused.append(a_ent)

        return fused

    @staticmethod
    def _priority_key(ent: DetectedEntity) -> tuple:
        source_rank = {"hybrid": 4, "regex": 3, "ai": 2, "manual": 5}.get(ent.source, 1)
        val_rank = 2 if ent.validation_status in ("checksum_valid", "ipaddress_valid", "format_valid") else 1
        score_rank = ent.score if ent.score is not None else (ent.evidence.heuristic_score or 0.5)
        span_len = ent.end - ent.start
        return (source_rank, val_rank, score_rank, span_len)

    def _resolve_overlaps(self, entities: List[DetectedEntity]) -> List[DetectedEntity]:
        """
        Deterministically resolve overlapping spans so transformations never corrupt text.
        Higher-priority entity remains selected; lower-priority conflicting candidates are
        marked selected=False with an overlap note so reviewers can still inspect them.
        """
        if len(entities) <= 1:
            return entities

        # Sort by priority descending to pick winners first
        ranked = sorted(entities, key=self._priority_key, reverse=True)
        accepted: List[DetectedEntity] = []
        output: List[DetectedEntity] = []

        for ent in ranked:
            overlaps_with = None
            for acc in accepted:
                if ent.start < acc.end and acc.start < ent.end:
                    overlaps_with = acc
                    break

            if overlaps_with is None:
                accepted.append(ent)
                output.append(ent)
            else:
                # If exact same span and same category, drop duplicate
                if (
                    ent.start == overlaps_with.start
                    and ent.end == overlaps_with.end
                    and ent.entity_type == overlaps_with.entity_type
                ):
                    continue
                # Preserve conflicting candidate for manual review, deselected by default
                ent.selected = False
                ent.reason = f"{ent.reason} (overlaps with {overlaps_with.entity_type} '{overlaps_with.text}')"
                output.append(ent)

        output.sort(key=lambda e: (e.start, e.end))
        return output
