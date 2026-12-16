"""Redaction, transformation, and verification schemas."""

from datetime import datetime
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


RedactionMethod = Literal["redact", "mask", "replace", "pseudonymize"]


class MaskingConfig(BaseModel):
    visible_start: int = Field(default=1, ge=0, le=10)
    visible_end: int = Field(default=4, ge=0, le=10)
    mask_char: str = Field(default="X", min_length=1, max_length=1)


class RedactionPreviewRequest(BaseModel):
    default_method: RedactionMethod = "redact"
    category_overrides: Dict[str, RedactionMethod] = Field(default_factory=dict)
    masking_config: MaskingConfig = Field(default_factory=MaskingConfig)


class TransformedSpan(BaseModel):
    entity_id: str
    entity_type: str
    original_start: int
    original_end: int
    redacted_start: int
    redacted_end: int
    replacement: str
    method: RedactionMethod


class RedactionPreviewResponse(BaseModel):
    analysis_id: str
    redacted_text: str
    transformed_count: int
    spans: List[TransformedSpan] = Field(default_factory=list)


class RedactionApplyRequest(BaseModel):
    default_method: RedactionMethod = "redact"
    category_overrides: Dict[str, RedactionMethod] = Field(default_factory=dict)
    masking_config: MaskingConfig = Field(default_factory=MaskingConfig)
    target_formats: List[Literal["pdf", "docx", "txt"]] = Field(default_factory=lambda: ["pdf", "docx", "txt"])
    run_second_pass_scan: bool = True


class VerificationReport(BaseModel):
    passed: bool
    verified_at: datetime
    selected_entities_processed: int
    unexpected_retained_count: int
    retained_findings: List[str] = Field(default_factory=list)
    second_pass_pii_count: int = 0
    unsupported_warnings: List[str] = Field(default_factory=list)
    output_modes: Dict[str, str] = Field(default_factory=dict)  # format -> layout_preserving | regenerated
    notes: List[str] = Field(default_factory=list)


class RedactionApplyResponse(BaseModel):
    analysis_id: str
    redacted_text: str
    generated_formats: List[str]
    verification: VerificationReport
    generation_time_ms: float
