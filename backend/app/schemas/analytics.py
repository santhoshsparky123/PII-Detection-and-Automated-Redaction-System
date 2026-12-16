"""Analytics and history schemas."""

from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel


class AnalyticsSummaryResponse(BaseModel):
    total_documents: int
    total_entities_detected: int
    total_entities_redacted: int
    pending_review_count: int
    average_processing_time_ms: float
    verified_exports_count: int


class CategoryCount(BaseModel):
    category: str
    display_name: str
    count: int
    color: str


class SourceCount(BaseModel):
    source: str
    count: int


class ConfidenceBucket(BaseModel):
    tier: str
    count: int


class TimeSeriesPoint(BaseModel):
    timestamp: str
    label: str
    documents: int
    entities: int


class DistributionResponse(BaseModel):
    by_category: List[CategoryCount]
    by_source: List[SourceCount]
    by_confidence: List[ConfidenceBucket]
    over_time: List[TimeSeriesPoint]


class HistoryItem(BaseModel):
    analysis_id: str
    title: str
    input_format: str
    created_at: datetime
    processing_time_ms: Optional[float]
    total_entities: int
    selected_entities: int
    status: str
    verification_passed: Optional[bool]
    redacted_formats_ready: List[str]


class HistoryResponse(BaseModel):
    items: List[HistoryItem]
