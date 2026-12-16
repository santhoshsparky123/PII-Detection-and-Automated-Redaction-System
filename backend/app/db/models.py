"""SQLAlchemy 2.x ORM models for PrivacyShield AI."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    preferences: Mapped[Optional["UserPreference"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    documents: Mapped[List["Document"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    analyses: Mapped[List["Analysis"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    redacted_files: Mapped[List["RedactedFile"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    refresh_tokens: Mapped[List["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    activity_logs: Mapped[List["ActivityLog"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    privacy_reports: Mapped[List["PrivacyReport"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    theme: Mapped[str] = mapped_column(String(20), default="light", nullable=False)
    default_detection_mode: Mapped[str] = mapped_column(String(20), default="hybrid", nullable=False)
    ai_confidence_threshold: Mapped[float] = mapped_column(Float, default=0.3, nullable=False)
    default_redaction_method: Mapped[str] = mapped_column(String(20), default="redact", nullable=False)
    enabled_pii_categories: Mapped[Optional[List[str]]] = mapped_column(JSONB, nullable=True)
    masking_configuration: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, default=lambda: {"visible_start": 1, "visible_end": 4, "mask_char": "X"}, nullable=False
    )
    default_privacy_preset: Mapped[str] = mapped_column(String(40), default="general", nullable=False)
    default_export_format: Mapped[str] = mapped_column(String(10), default="pdf", nullable=False)
    original_file_retention_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=30)
    output_file_retention_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=30)
    auto_delete_originals: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferences: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="preferences")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)  # Encrypted filename
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(20), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True, nullable=False)
    input_type: Mapped[str] = mapped_column(String(10), nullable=False)  # TEXT | PDF | DOCX
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    character_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="documents")
    analyses: Mapped[List["Analysis"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        Index("ix_analyses_user_created", "user_id", "created_at"),
        Index("ix_analyses_doc_created", "document_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)
    stage_label: Mapped[str] = mapped_column(String(120), default="Queued", nullable=False)
    detection_mode: Mapped[str] = mapped_column(String(20), default="hybrid", nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.3, nullable=False)
    detection_settings: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    encrypted_extracted_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    encrypted_position_mapping: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_entities: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    selected_entities: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    excluded_entities: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processing_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    warnings: Mapped[List[Dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    review_revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="analyses")
    document: Mapped["Document"] = relationship(back_populates="analyses")
    entities: Mapped[List["PiiEntity"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", order_by="PiiEntity.start_offset"
    )
    redacted_files: Mapped[List["RedactedFile"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )
    privacy_reports: Mapped[List["PrivacyReport"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )


class PiiEntity(Base):
    __tablename__ = "pii_entities"
    __table_args__ = (
        Index("ix_pii_entities_analysis_offset", "analysis_id", "start_offset"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    encrypted_entity_text: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    start_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    end_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence_tier: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)
    detection_source: Mapped[str] = mapped_column(String(20), nullable=False)  # regex | ai | hybrid | manual
    validation_status: Mapped[str] = mapped_column(String(60), default="unvalidated", nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bounding_boxes: Mapped[List[Dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_manually_added: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    redaction_method: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    encrypted_replacement_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detection_evidence: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    analysis: Mapped["Analysis"] = relationship(back_populates="entities")


class RedactedFile(Base):
    __tablename__ = "redacted_files"
    __table_args__ = (
        Index("ix_redacted_files_analysis_rev", "analysis_id", "review_revision"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    output_format: Mapped[str] = mapped_column(String(10), nullable=False)  # pdf | docx | txt
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True, nullable=False)
    redaction_method: Mapped[str] = mapped_column(String(20), nullable=False)
    transformation_settings: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    review_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False)  # PASSED | FAILED
    verification_report: Mapped[Dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    encrypted_pseudonym_mapping: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="redacted_files")
    analysis: Mapped["Analysis"] = relationship(back_populates="redacted_files")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_family", "token_family_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    token_family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_token_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="refresh_tokens")


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    __table_args__ = (
        Index("ix_activity_logs_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(40), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="SUCCESS", nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column("metadata", JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="activity_logs")


class PrivacyReport(Base):
    __tablename__ = "privacy_reports"
    __table_args__ = (
        Index("ix_privacy_reports_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_data: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False)
    total_detected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_redacted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_excluded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="privacy_reports")
    analysis: Mapped["Analysis"] = relationship(back_populates="privacy_reports")
