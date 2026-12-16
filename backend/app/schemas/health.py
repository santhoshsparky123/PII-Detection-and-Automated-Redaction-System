"""Health and model status schemas."""

from typing import Dict, List, Optional
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    libreoffice_available: bool
    active_sessions: int
    database: Optional[Dict[str, object]] = None


class ModelStatusResponse(BaseModel):
    model_name: str
    status: str  # unloaded | loading | ready | failed
    device: str  # cpu | cuda | unknown
    max_sequence_length: Optional[int] = None
    default_threshold: float
    error: Optional[str] = None


class CategoryInfoResponse(BaseModel):
    category: str
    display_name: str
    group: str
    description: str
    color: str
    default_risk_level: str
    enabled_by_default: bool
    support_level: str
    gliner_labels: List[str]
