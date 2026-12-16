"""Deterministic privacy transformation engine (redact, mask, replace, pseudonymize)."""

from typing import Dict, List, Optional, Tuple

from app.schemas.entities import DetectedEntity
from app.schemas.redaction import MaskingConfig, RedactionMethod, TransformedSpan


class Pseudonymizer:
    """Session-consistent pseudonym generator."""

    def __init__(self) -> None:
        self._counters: Dict[str, int] = {}
        self._mapping: Dict[Tuple[str, str], str] = {}

    def get_pseudonym(self, entity_type: str, value: str) -> str:
        norm = value.strip().lower()
        key = (entity_type, norm)
        if key not in self._mapping:
            next_idx = self._counters.get(entity_type, 0) + 1
            self._counters[entity_type] = next_idx
            self._mapping[key] = f"{entity_type}_{next_idx:03d}"
        return self._mapping[key]


def mask_value(value: str, entity_type: str, cfg: MaskingConfig) -> str:
    """Apply entity-aware partial masking while preserving configurable visible characters."""
    if not value:
        return value

    mc = cfg.mask_char or "X"
    vs = cfg.visible_start
    ve = cfg.visible_end

    if entity_type == "EMAIL" and "@" in value:
        local, domain = value.split("@", 1)
        keep = min(max(1, vs), max(1, len(local) - 1)) if len(local) > 1 else 0
        masked_local = local[:keep] + ("*" * max(3, len(local) - keep))
        return f"{masked_local}@{domain}"

    if entity_type in ("PERSON", "FIRST_NAME", "LAST_NAME"):
        words = value.split(" ")
        masked_words = []
        for w in words:
            if len(w) <= 1:
                masked_words.append("*" * len(w))
            else:
                keep = min(max(1, vs), len(w) - 1)
                masked_words.append(w[:keep] + "*" * (len(w) - keep))
        return " ".join(masked_words)

    if entity_type in (
        "PHONE_NUMBER",
        "AADHAAR_NUMBER",
        "PAN_NUMBER",
        "CREDIT_CARD",
        "DEBIT_CARD",
        "BANK_ACCOUNT",
    ):
        if len(value) <= ve:
            return mc * len(value)
        prefix_len = len(value) - ve
        masked_prefix = "".join(mc if ch.isalnum() else ch for ch in value[:prefix_len])
        return masked_prefix + value[prefix_len:]

    # Generic masking
    if len(value) <= vs + ve:
        return mc * len(value)
    middle_len = len(value) - vs - ve
    start_part = value[:vs] if vs > 0 else ""
    end_part = value[-ve:] if ve > 0 else ""
    return f"{start_part}{mc * middle_len}{end_part}"


def compute_replacement(
    entity: DetectedEntity,
    method: RedactionMethod,
    cfg: MaskingConfig,
    pseudonymizer: Pseudonymizer,
) -> str:
    """Compute replacement string for a single entity under the chosen method."""
    if method == "redact":
        return "█" * max(3, len(entity.text))
    if method == "mask":
        return mask_value(entity.text, entity.entity_type, cfg)
    if method == "replace":
        return f"[{entity.entity_type}]"
    if method == "pseudonymize":
        return pseudonymizer.get_pseudonym(entity.entity_type, entity.text)
    return "█" * max(3, len(entity.text))


def resolve_entity_method(
    entity: DetectedEntity,
    default_method: RedactionMethod,
    category_overrides: Optional[Dict[str, RedactionMethod]] = None,
) -> RedactionMethod:
    """Determine effective transformation method: per-entity > per-category > global default."""
    if entity.transformation:
        return entity.transformation
    if category_overrides and entity.entity_type in category_overrides:
        return category_overrides[entity.entity_type]
    return default_method


def apply_text_transformations(
    text: str,
    entities: List[DetectedEntity],
    default_method: RedactionMethod = "redact",
    category_overrides: Optional[Dict[str, RedactionMethod]] = None,
    masking_config: Optional[MaskingConfig] = None,
) -> Tuple[str, List[TransformedSpan], Dict[str, str]]:
    """
    Apply transformations to selected non-overlapping entities using validated character ranges.
    Returns (redacted_text, transformed_spans, entity_id_to_replacement).
    """
    cfg = masking_config or MaskingConfig()
    pseudonymizer = Pseudonymizer()

    selected = [e for e in entities if e.selected and 0 <= e.start < e.end <= len(text)]
    selected.sort(key=lambda e: (e.start, e.end))

    out_parts: List[str] = []
    spans: List[TransformedSpan] = []
    replacements: Dict[str, str] = {}

    src_cursor = 0
    out_cursor = 0

    for ent in selected:
        # Guard against overlapping ranges so source text is never corrupted
        if ent.start < src_cursor:
            continue

        if ent.start > src_cursor:
            unchanged = text[src_cursor:ent.start]
            out_parts.append(unchanged)
            out_cursor += len(unchanged)

        method = resolve_entity_method(ent, default_method, category_overrides)
        replacement = compute_replacement(ent, method, cfg, pseudonymizer)
        replacements[ent.id] = replacement

        red_start = out_cursor
        out_parts.append(replacement)
        out_cursor += len(replacement)

        spans.append(
            TransformedSpan(
                entity_id=ent.id,
                entity_type=ent.entity_type,
                original_start=ent.start,
                original_end=ent.end,
                redacted_start=red_start,
                redacted_end=out_cursor,
                replacement=replacement,
                method=method,
            )
        )
        src_cursor = ent.end

    if src_cursor < len(text):
        out_parts.append(text[src_cursor:])

    return "".join(out_parts), spans, replacements
