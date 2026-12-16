"""Initial PostgreSQL schema for PrivacyShield AI.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_preferences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("theme", sa.String(length=20), nullable=False, server_default="light"),
        sa.Column("default_detection_mode", sa.String(length=20), nullable=False, server_default="hybrid"),
        sa.Column("ai_confidence_threshold", sa.Float(), nullable=False, server_default="0.3"),
        sa.Column("default_redaction_method", sa.String(length=20), nullable=False, server_default="redact"),
        sa.Column("enabled_pii_categories", postgresql.JSONB(), nullable=True),
        sa.Column("masking_configuration", postgresql.JSONB(), nullable=False),
        sa.Column("default_privacy_preset", sa.String(length=40), nullable=False, server_default="general"),
        sa.Column("default_export_format", sa.String(length=10), nullable=False, server_default="pdf"),
        sa.Column("original_file_retention_days", sa.Integer(), nullable=True),
        sa.Column("output_file_retention_days", sa.Integer(), nullable=True),
        sa.Column("auto_delete_originals", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("preferences", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_user_preferences_user_id"),
    )
    op.create_index("ix_user_preferences_user_id", "user_preferences", ["user_id"], unique=True)

    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_filename", sa.Text(), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("file_extension", sa.String(length=20), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("file_data", sa.LargeBinary(), nullable=False),
        sa.Column("input_type", sa.String(length=10), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("character_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_documents_user_id", "documents", ["user_id"])
    op.create_index("ix_documents_file_hash", "documents", ["file_hash"])
    op.create_index("ix_documents_user_created", "documents", ["user_id", "created_at"])

    op.create_table(
        "analyses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING"),
        sa.Column("stage_label", sa.String(length=120), nullable=False, server_default="Queued"),
        sa.Column("detection_mode", sa.String(length=20), nullable=False, server_default="hybrid"),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("confidence_threshold", sa.Float(), nullable=False, server_default="0.3"),
        sa.Column("detection_settings", postgresql.JSONB(), nullable=False),
        sa.Column("encrypted_extracted_text", sa.Text(), nullable=True),
        sa.Column("encrypted_position_mapping", sa.Text(), nullable=True),
        sa.Column("total_entities", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("selected_entities", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("excluded_entities", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processing_time_ms", sa.Float(), nullable=True),
        sa.Column("warnings", postgresql.JSONB(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("review_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_analyses_user_id", "analyses", ["user_id"])
    op.create_index("ix_analyses_document_id", "analyses", ["document_id"])
    op.create_index("ix_analyses_user_created", "analyses", ["user_id", "created_at"])
    op.create_index("ix_analyses_doc_created", "analyses", ["document_id", "created_at"])

    op.create_table(
        "pii_entities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("analysis_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("encrypted_entity_text", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.String(length=60), nullable=False),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("confidence_tier", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("detection_source", sa.String(length=20), nullable=False),
        sa.Column("validation_status", sa.String(length=60), nullable=False, server_default="unvalidated"),
        sa.Column("risk_level", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("bounding_boxes", postgresql.JSONB(), nullable=False),
        sa.Column("is_selected", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_manually_added", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("redaction_method", sa.String(length=20), nullable=True),
        sa.Column("encrypted_replacement_value", sa.Text(), nullable=True),
        sa.Column("detection_evidence", postgresql.JSONB(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_pii_entities_analysis_id", "pii_entities", ["analysis_id"])
    op.create_index("ix_pii_entities_entity_type", "pii_entities", ["entity_type"])
    op.create_index("ix_pii_entities_analysis_offset", "pii_entities", ["analysis_id", "start_offset"])

    op.create_table(
        "redacted_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("output_format", sa.String(length=10), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("file_data", sa.LargeBinary(), nullable=False),
        sa.Column("redaction_method", sa.String(length=20), nullable=False),
        sa.Column("transformation_settings", postgresql.JSONB(), nullable=False),
        sa.Column("review_revision", sa.Integer(), nullable=False),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column("verification_report", postgresql.JSONB(), nullable=False),
        sa.Column("encrypted_pseudonym_mapping", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_redacted_files_user_id", "redacted_files", ["user_id"])
    op.create_index("ix_redacted_files_analysis_id", "redacted_files", ["analysis_id"])
    op.create_index("ix_redacted_files_analysis_rev", "redacted_files", ["analysis_id", "review_revision"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_token_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)
    op.create_index("ix_refresh_tokens_family", "refresh_tokens", ["token_family_id"])

    op.create_table(
        "activity_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("resource_type", sa.String(length=40), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="SUCCESS"),
        sa.Column("metadata", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_activity_logs_user_id", "activity_logs", ["user_id"])
    op.create_index("ix_activity_logs_user_created", "activity_logs", ["user_id", "created_at"])

    op.create_table(
        "privacy_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_data", postgresql.JSONB(), nullable=False),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column("total_detected", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_redacted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_excluded", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_privacy_reports_user_id", "privacy_reports", ["user_id"])
    op.create_index("ix_privacy_reports_analysis_id", "privacy_reports", ["analysis_id"])
    op.create_index("ix_privacy_reports_user_created", "privacy_reports", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_table("privacy_reports")
    op.drop_table("activity_logs")
    op.drop_table("refresh_tokens")
    op.drop_table("redacted_files")
    op.drop_table("pii_entities")
    op.drop_table("analyses")
    op.drop_table("documents")
    op.drop_table("user_preferences")
    op.drop_table("users")
