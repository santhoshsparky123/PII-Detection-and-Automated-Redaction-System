"""Analysis request and response schemas."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.schemas.entities import DetectedEntity
from app.schemas.redaction import MaskingConfig, RedactionMethod, VerificationReport


DetectionMode = Literal["hybrid", "ai_only", "regex_only"]
AnalysisStatus = Literal["queued", "validating", "extracting", "detecting_regex", "detecting_ai", "resolving", "ready", "failed"]


class AnalysisConfig(BaseModel):
    detection_mode: DetectionMode = "hybrid"
    ai_threshold: float = Field(default=0.3, ge=0.05, le=0.99)
    enabled_categories: Optional[List[str]] = None
    default_redaction_method: RedactionMethod = "redact"
    masking_config: MaskingConfig = Field(default_factory=MaskingConfig)
    preset: str = "general"


class TextAnalysisRequest(BaseModel):
    text: str = Field(min_length=1)
    title: str = "Text Analysis"
    config: AnalysisConfig = Field(default_factory=AnalysisConfig)


class UnsupportedRegionWarning(BaseModel):
    region_type: str
    page_number: Optional[int] = None
    description: str


class DocumentPageInfo(BaseModel):
    page_number: int
    width: float
    height: float
    has_text: bool = True
    has_images: bool = False


class DocxBlockInfo(BaseModel):
    block_type: Literal["paragraph", "heading", "table", "header", "footer"]
    level: Optional[int] = None
    text: str = ""
    start: int = 0
    end: int = 0
    rows: Optional[List[List[Dict[str, Any]]]] = None


class AnalysisProgress(BaseModel):
    analysis_id: str
    status: AnalysisStatus
    stage_label: str
    error: Optional[str] = None


class AnalysisDetailResponse(BaseModel):
    analysis_id: str
    document_id: Optional[str] = None
    title: str
    input_format: Literal["text", "pdf", "docx"]
    status: AnalysisStatus
    db_status: Optional[str] = None
    review_revision: int = 1
    stage_label: str
    created_at: datetime
    expires_at: datetime
    processing_time_ms: Optional[float] = None
    char_count: int = 0
    word_count: int = 0
    page_count: Optional[int] = None
    text: str = ""
    entities: List[DetectedEntity] = Field(default_factory=list)
    config: AnalysisConfig
    pages: List[DocumentPageInfo] = Field(default_factory=list)
    docx_blocks: List[DocxBlockInfo] = Field(default_factory=list)
    unsupported_warnings: List[UnsupportedRegionWarning] = Field(default_factory=list)
    verification: Optional[VerificationReport] = None
    redacted_formats_ready: List[str] = Field(default_factory=list)
    model_name: str = ""
    error: Optional[str] = None
