"""Entity detection and review schemas."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class BoundingBox(BaseModel):
    page: int
    x0: float
    y0: float
    x1: float
    y1: float


class DetectionEvidence(BaseModel):
    ai_score: Optional[float] = None
    ai_label: Optional[str] = None
    regex_pattern: Optional[str] = None
    regex_validation: Optional[str] = None
    heuristic_score: Optional[float] = None
    context_adjustment: Optional[str] = None


class DetectedEntity(BaseModel):
    id: str
    text: str
    entity_type: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    score: Optional[float] = None
    source: Literal["regex", "ai", "hybrid", "manual"]
    validation_status: str = "unvalidated"
    risk_level: Literal["high", "medium", "low"] = "medium"
    confidence_tier: Literal["high", "medium", "low", "manual", "pattern"] = "medium"
    selected: bool = True
    page_number: Optional[int] = None
    bounding_boxes: List[BoundingBox] = Field(default_factory=list)
    reason: str = ""
    transformation: Optional[Literal["redact", "mask", "replace", "pseudonymize"]] = None
    evidence: DetectionEvidence = Field(default_factory=DetectionEvidence)


class EntityUpdateRequest(BaseModel):
    entity_type: Optional[str] = None
    selected: Optional[bool] = None
    transformation: Optional[Literal["redact", "mask", "replace", "pseudonymize", ""]] = None
    apply_to_identical: bool = False


class EntityCreateRequest(BaseModel):
    text: str = Field(min_length=1)
    entity_type: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    selected: bool = True
    transformation: Optional[Literal["redact", "mask", "replace", "pseudonymize"]] = None


class BulkReviewRequest(BaseModel):
    action: Literal["select_all", "deselect_all", "select_category", "deselect_category", "reset"]
    category: Optional[str] = None
    transformation: Optional[Literal["redact", "mask", "replace", "pseudonymize"]] = None
