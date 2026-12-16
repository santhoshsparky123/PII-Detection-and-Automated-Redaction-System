"""GLiNER AI-based PII detection engine with safe overlapping document chunking."""

import uuid
from typing import Dict, List, Optional, Set, Tuple

from app.schemas.entities import DetectedEntity, DetectionEvidence
from app.services.model_service import ModelService, get_model_service
from app.utils.entity_registry import (
    ENTITY_REGISTRY,
    get_gliner_labels_for_categories,
    map_gliner_label,
)


class GLiNERDetector:
    """Runs local GLiNER inference with chunking, offset preservation, and deduplication."""

    def __init__(self, model_service: Optional[ModelService] = None) -> None:
        self.model_service = model_service or get_model_service()

    def _compute_chunk_budget_chars(self, num_labels: int) -> Tuple[int, int]:
        """
        Calculate safe character budget per chunk accounting for model max sequence length
        and label prompt tokens.
        """
        max_tokens = max(128, self.model_service.max_sequence_length or 384)
        # Reserve ~3 tokens per label + 32 special/overhead tokens
        label_tokens = num_labels * 3 + 32
        available_tokens = max(80, max_tokens - label_tokens)
        # Conservative ~3.5 chars per token so we stay safely within sequence limit
        chunk_chars = max(350, min(1400, int(available_tokens * 3.2)))
        overlap_chars = min(150, max(60, chunk_chars // 6))
        return chunk_chars, overlap_chars

    def chunk_text(self, text: str, chunk_chars: int, overlap_chars: int) -> List[Tuple[int, str]]:
        """Split text into overlapping chunks preferring natural paragraph/sentence/word boundaries."""
        n = len(text)
        if n <= chunk_chars:
            return [(0, text)]

        chunks: List[Tuple[int, str]] = []
        start = 0
        while start < n:
            end = min(n, start + chunk_chars)
            if end < n:
                # Prefer paragraph break, then newline, then sentence end, then whitespace
                window_start = max(start + chunk_chars // 2, start + 1)
                split_pos = -1
                for sep in ("\n\n", "\n", ". ", "! ", "? ", " "):
                    pos = text.rfind(sep, window_start, end)
                    if pos != -1:
                        split_pos = pos + len(sep)
                        break
                if split_pos > start:
                    end = split_pos

            chunks.append((start, text[start:end]))
            if end >= n:
                break
            next_start = max(start + 1, end - overlap_chars)
            # Snap next_start forward to a word boundary if in the middle of a word
            if next_start > 0 and next_start < n and not text[next_start - 1].isspace() and not text[next_start].isspace():
                ws = text.find(" ", next_start, min(n, next_start + 30))
                if ws != -1:
                    next_start = ws + 1
            start = next_start

        return chunks

    @staticmethod
    def _confidence_tier(score: float) -> str:
        if score >= 0.95:
            return "high"
        if score >= 0.70:
            return "medium"
        return "low"

    def detect(
        self,
        text: str,
        threshold: float = 0.3,
        enabled_categories: Optional[Set[str]] = None,
    ) -> List[DetectedEntity]:
        if not text or not text.strip():
            return []

        cat_list = list(enabled_categories) if enabled_categories is not None else None
        labels = get_gliner_labels_for_categories(cat_list)
        if not labels:
            return []

        self.model_service.ensure_ready()
        chunk_chars, overlap_chars = self._compute_chunk_budget_chars(len(labels))
        chunks = self.chunk_text(text, chunk_chars, overlap_chars)

        chunk_texts = [c[1] for c in chunks]
        # Process in mini-batches of 8 chunks to bound memory
        raw_predictions: List[List[Dict]] = []
        batch_size = 8
        for i in range(0, len(chunk_texts), batch_size):
            batch = chunk_texts[i : i + batch_size]
            raw_predictions.extend(
                self.model_service.batch_predict_entities(batch, labels, threshold=threshold)
            )

        candidates: List[DetectedEntity] = []
        for (chunk_offset, chunk_str), preds in zip(chunks, raw_predictions):
            for pred in preds:
                raw_label = str(pred.get("label", ""))
                canonical = map_gliner_label(raw_label)
                if not canonical:
                    continue
                if enabled_categories is not None and canonical not in enabled_categories:
                    continue

                local_start = int(pred.get("start", 0))
                local_end = int(pred.get("end", 0))
                if local_end <= local_start or local_start < 0 or local_end > len(chunk_str):
                    continue

                global_start = chunk_offset + local_start
                global_end = chunk_offset + local_end
                span_text = text[global_start:global_end]
                if not span_text.strip():
                    continue

                score = round(float(pred.get("score", 0.0)), 4)
                info = ENTITY_REGISTRY.get(canonical)
                risk = info.default_risk_level if info else "medium"

                candidates.append(
                    DetectedEntity(
                        id=f"ent_{uuid.uuid4().hex[:12]}",
                        text=span_text,
                        entity_type=canonical,
                        start=global_start,
                        end=global_end,
                        score=score,
                        source="ai",
                        validation_status="ai_predicted",
                        risk_level=risk,
                        confidence_tier=self._confidence_tier(score),
                        selected=True,
                        page_number=None,
                        bounding_boxes=[],
                        reason=f"Recognized by GLiNER contextual NER as '{raw_label}'",
                        evidence=DetectionEvidence(
                            ai_score=score,
                            ai_label=raw_label,
                        ),
                    )
                )

        # Deduplicate overlapping predictions from chunk overlaps (same category & overlapping span)
        return self._deduplicate_chunk_overlaps(candidates)

    def _deduplicate_chunk_overlaps(self, entities: List[DetectedEntity]) -> List[DetectedEntity]:
        if len(entities) <= 1:
            return entities
        entities.sort(key=lambda e: (e.start, -(e.score or 0.0), -(e.end - e.start)))
        deduped: List[DetectedEntity] = []
        for ent in entities:
            merged = False
            for existing in deduped:
                if existing.entity_type == ent.entity_type:
                    # Check overlap
                    inter = min(existing.end, ent.end) - max(existing.start, ent.start)
                    if inter > 0:
                        union = max(existing.end, ent.end) - min(existing.start, ent.start)
                        if inter / union >= 0.6 or (existing.start == ent.start and existing.end == ent.end):
                            if (ent.score or 0.0) > (existing.score or 0.0):
                                existing.score = ent.score
                                existing.confidence_tier = ent.confidence_tier
                                existing.evidence.ai_score = ent.evidence.ai_score
                                existing.evidence.ai_label = ent.evidence.ai_label
                            merged = True
                            break
            if not merged:
                deduped.append(ent)
        return deduped
