"""User profile, preferences, document library, and activity schemas."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    username: Optional[str] = Field(default=None, min_length=3, max_length=50)
    email: Optional[EmailStr] = None
    current_password: Optional[str] = None  # Required when changing email


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class UserProfileResponse(BaseModel):
    id: str
    username: str
    email: str
    full_name: str
    is_active: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None
    total_documents: int
    total_analyses: int
    storage_used_bytes: int
    storage_limit_bytes: int


class UserPreferenceResponse(BaseModel):
    theme: str
    default_detection_mode: str
    ai_confidence_threshold: float
    default_redaction_method: str
    enabled_pii_categories: Optional[List[str]]
    masking_configuration: Dict[str, Any]
    default_privacy_preset: str
    default_export_format: str
    original_file_retention_days: Optional[int]
    output_file_retention_days: Optional[int]
    auto_delete_originals: bool
    preferences: Dict[str, Any]


class UserPreferenceUpdateRequest(BaseModel):
    theme: Optional[Literal["light", "dark", "system"]] = None
    default_detection_mode: Optional[Literal["hybrid", "ai_only", "regex_only"]] = None
    ai_confidence_threshold: Optional[float] = Field(default=None, ge=0.05, le=0.99)
    default_redaction_method: Optional[Literal["redact", "mask", "replace", "pseudonymize"]] = None
    enabled_pii_categories: Optional[List[str]] = None
    masking_configuration: Optional[Dict[str, Any]] = None
    default_privacy_preset: Optional[str] = None
    default_export_format: Optional[Literal["pdf", "docx", "txt"]] = None
    original_file_retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    output_file_retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    auto_delete_originals: Optional[bool] = None
    preferences: Optional[Dict[str, Any]] = None


class RedactedFileSummary(BaseModel):
    id: str
    analysis_id: str
    filename: str
    output_format: str
    file_size: int
    redaction_method: str
    review_revision: int
    verification_status: str
    created_at: datetime


class DocumentListItem(BaseModel):
    id: str
    display_name: str
    input_type: str
    file_extension: str
    file_size: int
    page_count: Optional[int]
    word_count: int
    character_count: int
    created_at: datetime
    analyses_count: int
    latest_analysis_id: Optional[str] = None
    latest_status: Optional[str] = None
    latest_entity_count: int = 0
    available_formats: List[str] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    items: List[DocumentListItem]
    total: int
    page: int
    page_size: int


class DocumentRenameRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=255)


class ActivityLogItem(BaseModel):
    id: str
    action: str
    resource_type: str
    resource_id: Optional[str]
    status: str
    metadata: Dict[str, Any]
    created_at: datetime


class StorageStatsResponse(BaseModel):
    documents_bytes: int
    redacted_files_bytes: int
    total_bytes: int
    limit_bytes: int
    document_count: int
    redacted_file_count: int
