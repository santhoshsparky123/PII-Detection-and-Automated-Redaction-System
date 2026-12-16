"""Persistent PostgreSQL-backed orchestration for document ingestion, detection, redaction, and verification."""

import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import db_session_scope
from app.db.models import Analysis, Document, PiiEntity, PrivacyReport, RedactedFile, User
from app.detectors.hybrid_detector import HybridDetector
from app.processors.document_converter import (
    convert_docx_to_pdf,
    generate_docx_from_text,
    generate_pdf_from_text,
)
from app.processors.docx_processor import extract_docx
from app.processors.pdf_processor import CharCoord, extract_pdf, map_entities_to_pdf_boxes
from app.processors.text_processor import DocumentValidationError, process_text_input
from app.redaction.docx_redactor import redact_docx_file
from app.redaction.pdf_redactor import redact_pdf_file
from app.redaction.transformations import apply_text_transformations, resolve_entity_method
from app.redaction.verification import verify_redacted_outputs
from app.schemas.analysis import (
    AnalysisConfig,
    AnalysisDetailResponse,
    DocumentPageInfo,
    DocxBlockInfo,
    UnsupportedRegionWarning,
)
from app.schemas.entities import BoundingBox, DetectedEntity, DetectionEvidence
from app.schemas.redaction import (
    MaskingConfig,
    RedactionApplyResponse,
    RedactionMethod,
    RedactionPreviewResponse,
    VerificationReport,
)
from app.services.auth_service import record_activity
from app.services.encryption_service import get_encryption_service
from app.services.storage_service import get_storage_service
from app.utils.entity_registry import get_default_enabled_categories


class DocumentService:
    """Coordinates persistent DB-backed analysis jobs, review updates, and verified exports."""

    def __init__(self) -> None:
        self.detector = HybridDetector()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ps-db-analysis")

    @staticmethod
    def _check_storage_quota(db: Session, user_id: uuid.UUID, incoming_bytes: int) -> None:
        settings = get_settings()
        doc_bytes = db.execute(
            select(func.coalesce(func.sum(Document.file_size), 0)).where(Document.user_id == user_id)
        ).scalar_one()
        red_bytes = db.execute(
            select(func.coalesce(func.sum(RedactedFile.file_size), 0)).where(RedactedFile.user_id == user_id)
        ).scalar_one()
        if int(doc_bytes or 0) + int(red_bytes or 0) + incoming_bytes > settings.max_user_storage_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"User storage limit ({settings.MAX_USER_STORAGE_MB} MB) exceeded. Delete older documents to free space.",
            )

    def submit_text_analysis(
        self,
        db: Session,
        user: User,
        text: str,
        title: str,
        config: AnalysisConfig,
        run_async: bool = True,
    ) -> Analysis:
        res = process_text_input(text)
        raw_bytes = text.encode("utf-8")
        self._check_storage_quota(db, user.id, len(raw_bytes))

        enc = get_encryption_service()
        storage = get_storage_service()
        settings = get_settings()

        doc = Document(
            user_id=user.id,
            original_filename=enc.encrypt_text(f"{title}.txt"),
            display_name=title[:255],
            content_type="text/plain; charset=utf-8",
            file_extension=".txt",
            file_size=len(raw_bytes),
            file_data=storage.encrypt_file_bytes(raw_bytes),
            input_type="TEXT",
            file_hash=storage.compute_sha256(raw_bytes),
            page_count=None,
            word_count=res.word_count,
            character_count=res.char_count,
        )
        db.add(doc)
        db.flush()

        analysis = Analysis(
            user_id=user.id,
            document_id=doc.id,
            title=title[:255],
            status="PENDING",
            stage_label="Queued for local analysis",
            detection_mode=config.detection_mode,
            model_name=settings.GLINER_MODEL_NAME,
            confidence_threshold=config.ai_threshold,
            detection_settings=config.model_dump(),
        )
        db.add(analysis)
        record_activity(db, user.id, "DOCUMENT_UPLOADED", "document", str(doc.id), metadata={"input_type": "TEXT"})
        db.commit()
        db.refresh(analysis)

        if run_async:
            self._executor.submit(self._run_analysis_job, analysis.id)
        else:
            self._run_analysis_job(analysis.id)
            db.refresh(analysis)
        return analysis

    def submit_document_analysis(
        self,
        db: Session,
        user: User,
        content_bytes: bytes,
        filename: str,
        input_format: str,
        content_type: str,
        config: AnalysisConfig,
        run_async: bool = True,
    ) -> Analysis:
        self._check_storage_quota(db, user.id, len(content_bytes))
        enc = get_encryption_service()
        storage = get_storage_service()
        settings = get_settings()

        doc = Document(
            user_id=user.id,
            original_filename=enc.encrypt_text(filename),
            display_name=filename[:255],
            content_type=content_type,
            file_extension=f".{input_format}",
            file_size=len(content_bytes),
            file_data=storage.encrypt_file_bytes(content_bytes),
            input_type=input_format.upper(),
            file_hash=storage.compute_sha256(content_bytes),
        )
        db.add(doc)
        db.flush()

        analysis = Analysis(
            user_id=user.id,
            document_id=doc.id,
            title=filename[:255],
            status="PENDING",
            stage_label="Queued for local analysis",
            detection_mode=config.detection_mode,
            model_name=settings.GLINER_MODEL_NAME,
            confidence_threshold=config.ai_threshold,
            detection_settings=config.model_dump(),
        )
        db.add(analysis)
        record_activity(
            db,
            user.id,
            "DOCUMENT_UPLOADED",
            "document",
            str(doc.id),
            metadata={"input_type": input_format.upper()},
        )
        db.commit()
        db.refresh(analysis)

        if run_async:
            self._executor.submit(self._run_analysis_job, analysis.id)
        else:
            self._run_analysis_job(analysis.id)
            db.refresh(analysis)
        return analysis

    def reanalyze_document(
        self,
        db: Session,
        user: User,
        doc: Document,
        config: AnalysisConfig,
        title: Optional[str] = None,
        run_async: bool = True,
    ) -> Analysis:
        settings = get_settings()
        analysis = Analysis(
            user_id=user.id,
            document_id=doc.id,
            title=(title or doc.display_name)[:255],
            status="PENDING",
            stage_label="Queued for reanalysis",
            detection_mode=config.detection_mode,
            model_name=settings.GLINER_MODEL_NAME,
            confidence_threshold=config.ai_threshold,
            detection_settings=config.model_dump(),
        )
        db.add(analysis)
        db.commit()
        db.refresh(analysis)

        if run_async:
            self._executor.submit(self._run_analysis_job, analysis.id)
        else:
            self._run_analysis_job(analysis.id)
            db.refresh(analysis)
        return analysis

    def _run_analysis_job(self, analysis_id: uuid.UUID) -> None:
        t0 = time.perf_counter()
        enc = get_encryption_service()
        storage = get_storage_service()

        with db_session_scope() as db:
            analysis = db.get(Analysis, analysis_id)
            if not analysis:
                return
            doc = db.get(Document, analysis.document_id)
            if not doc:
                analysis.status = "FAILED"
                analysis.error_message = "Associated document not found."
                return

            try:
                analysis.status = "PROCESSING"
                analysis.stage_label = f"Extracting text from {doc.input_type}"
                db.commit()

                config = AnalysisConfig(**(analysis.detection_settings or {}))
                enabled = (
                    set(config.enabled_categories)
                    if config.enabled_categories is not None
                    else set(get_default_enabled_categories())
                )

                extracted_text = ""
                pages_info: List[DocumentPageInfo] = []
                docx_blocks: List[DocxBlockInfo] = []
                char_coords: List[Optional[CharCoord]] = []
                warnings: List[UnsupportedRegionWarning] = []

                if doc.input_type == "TEXT":
                    extracted_text = storage.decrypt_file_bytes(doc.file_data).decode("utf-8")
                    t_res = process_text_input(extracted_text)
                    doc.word_count = t_res.word_count
                    doc.character_count = t_res.char_count
                elif doc.input_type == "PDF":
                    with storage.temporary_decrypted_file(doc.file_data, ".pdf") as tmp_pdf:
                        p_res = extract_pdf(tmp_pdf)
                        extracted_text = p_res.text
                        pages_info = p_res.pages
                        char_coords = p_res.char_coords
                        warnings = p_res.unsupported_warnings
                        doc.page_count = p_res.page_count
                        doc.word_count = p_res.word_count
                        doc.character_count = p_res.char_count
                elif doc.input_type == "DOCX":
                    with storage.temporary_decrypted_file(doc.file_data, ".docx") as tmp_docx:
                        d_res = extract_docx(tmp_docx)
                        extracted_text = d_res.text
                        docx_blocks = d_res.blocks
                        warnings = d_res.unsupported_warnings
                        doc.word_count = d_res.word_count
                        doc.character_count = d_res.char_count
                else:
                    raise DocumentValidationError(f"Unsupported input type: {doc.input_type}")

                analysis.stage_label = "Running hybrid PII detection"
                db.commit()

                detected = self.detector.detect(
                    extracted_text,
                    mode=config.detection_mode,
                    ai_threshold=config.ai_threshold,
                    enabled_categories=enabled,
                )

                if doc.input_type == "PDF" and char_coords:
                    map_entities_to_pdf_boxes(detected, char_coords)

                pos_mapping = {
                    "pages": [p.model_dump() for p in pages_info],
                    "docx_blocks": [b.model_dump() for b in docx_blocks],
                    "char_coords": [
                        [c.page, c.line_id, c.x0, c.y0, c.x1, c.y1] if c else None
                        for c in char_coords
                    ]
                    if char_coords
                    else [],
                }
                analysis.encrypted_extracted_text = enc.encrypt_text(extracted_text)
                analysis.encrypted_position_mapping = enc.encrypt_json(pos_mapping)
                analysis.warnings = [w.model_dump() for w in warnings]

                for existing_ent in list(analysis.entities):
                    db.delete(existing_ent)
                db.flush()

                selected_count = 0
                for ent in detected:
                    if ent.selected:
                        selected_count += 1
                    db.add(
                        PiiEntity(
                            analysis_id=analysis.id,
                            encrypted_entity_text=enc.encrypt_text(ent.text),
                            entity_type=ent.entity_type,
                            start_offset=ent.start,
                            end_offset=ent.end,
                            confidence_score=ent.score,
                            confidence_tier=ent.confidence_tier,
                            detection_source=ent.source,
                            validation_status=ent.validation_status,
                            risk_level=ent.risk_level,
                            page_number=ent.page_number,
                            bounding_boxes=[b.model_dump() for b in ent.bounding_boxes],
                            is_selected=ent.selected,
                            is_manually_added=(ent.source == "manual"),
                            redaction_method=ent.transformation,
                            detection_evidence=ent.evidence.model_dump(),
                            reason=ent.reason,
                        )
                    )

                analysis.total_entities = len(detected)
                analysis.selected_entities = selected_count
                analysis.excluded_entities = len(detected) - selected_count
                analysis.processing_time_ms = round((time.perf_counter() - t0) * 1000, 2)
                analysis.status = "PENDING_REVIEW"
                analysis.stage_label = "Ready for interactive review"
                analysis.completed_at = datetime.now(timezone.utc)
                record_activity(
                    db,
                    analysis.user_id,
                    "ANALYSIS_COMPLETED",
                    "analysis",
                    str(analysis.id),
                    metadata={"total_entities": len(detected), "mode": config.detection_mode},
                )
                db.commit()
            except Exception as exc:
                analysis.status = "FAILED"
                analysis.stage_label = "Analysis failed"
                analysis.error_message = str(exc)[:1000]
                record_activity(
                    db,
                    analysis.user_id,
                    "ANALYSIS_COMPLETED",
                    "analysis",
                    str(analysis.id),
                    status_str="FAILED",
                )
                db.commit()

    @staticmethod
    def _decrypt_entities(analysis: Analysis) -> List[DetectedEntity]:
        enc = get_encryption_service()
        out: List[DetectedEntity] = []
        for row in analysis.entities:
            out.append(
                DetectedEntity(
                    id=str(row.id),
                    text=enc.decrypt_text(row.encrypted_entity_text),
                    entity_type=row.entity_type,
                    start=row.start_offset,
                    end=row.end_offset,
                    score=row.confidence_score,
                    source=row.detection_source,  # type: ignore[arg-type]
                    validation_status=row.validation_status,
                    risk_level=row.risk_level,  # type: ignore[arg-type]
                    confidence_tier=row.confidence_tier,  # type: ignore[arg-type]
                    selected=row.is_selected,
                    page_number=row.page_number,
                    bounding_boxes=[BoundingBox(**b) for b in (row.bounding_boxes or [])],
                    reason=row.reason,
                    transformation=row.redaction_method,  # type: ignore[arg-type]
                    evidence=DetectionEvidence(**(row.detection_evidence or {})),
                )
            )
        return out

    @staticmethod
    def _decrypt_position_mapping(analysis: Analysis) -> dict:
        if not analysis.encrypted_position_mapping:
            return {"pages": [], "docx_blocks": [], "char_coords": []}
        return get_encryption_service().decrypt_json(analysis.encrypted_position_mapping)

    @staticmethod
    def map_db_status_to_ui(db_status: str, stage_label: str) -> str:
        if db_status in ("PENDING_REVIEW", "COMPLETED"):
            return "ready"
        if db_status == "FAILED":
            return "failed"
        if db_status == "PENDING":
            return "queued"
        if "Extracting" in stage_label:
            return "extracting"
        return "detecting_ai"

    def to_detail_response(self, db: Session, analysis: Analysis) -> AnalysisDetailResponse:
        enc = get_encryption_service()
        doc = analysis.document
        text = enc.decrypt_text(analysis.encrypted_extracted_text) if analysis.encrypted_extracted_text else ""
        pos = self._decrypt_position_mapping(analysis)
        entities = self._decrypt_entities(analysis)
        config = AnalysisConfig(**(analysis.detection_settings or {}))

        rev_files = db.execute(
            select(RedactedFile)
            .where(
                RedactedFile.analysis_id == analysis.id,
                RedactedFile.review_revision == analysis.review_revision,
            )
            .order_by(RedactedFile.created_at.desc())
        ).scalars().all()

        ready_formats = sorted({rf.output_format for rf in rev_files})
        verification: Optional[VerificationReport] = None
        if rev_files:
            latest = rev_files[0]
            if latest.verification_report:
                verification = VerificationReport(**latest.verification_report)

        return AnalysisDetailResponse(
            analysis_id=str(analysis.id),
            document_id=str(analysis.document_id),
            title=analysis.title,
            input_format=doc.input_type.lower(),  # type: ignore[arg-type]
            status=self.map_db_status_to_ui(analysis.status, analysis.stage_label),  # type: ignore[arg-type]
            db_status=analysis.status,
            review_revision=analysis.review_revision,
            stage_label=analysis.stage_label,
            created_at=analysis.created_at,
            expires_at=doc.expires_at or (analysis.created_at + timedelta(days=30)),
            processing_time_ms=analysis.processing_time_ms,
            char_count=doc.character_count,
            word_count=doc.word_count,
            page_count=doc.page_count,
            text=text,
            entities=entities,
            config=config,
            pages=[DocumentPageInfo(**p) for p in pos.get("pages", [])],
            docx_blocks=[DocxBlockInfo(**b) for b in pos.get("docx_blocks", [])],
            unsupported_warnings=[UnsupportedRegionWarning(**w) for w in (analysis.warnings or [])],
            verification=verification,
            redacted_formats_ready=ready_formats,
            model_name=analysis.model_name,
            error=analysis.error_message,
        )

    def preview_redaction(
        self,
        analysis: Analysis,
        default_method: RedactionMethod,
        category_overrides: Dict[str, RedactionMethod],
        masking_config: MaskingConfig,
    ) -> RedactionPreviewResponse:
        enc = get_encryption_service()
        text = enc.decrypt_text(analysis.encrypted_extracted_text) if analysis.encrypted_extracted_text else ""
        entities = self._decrypt_entities(analysis)
        redacted_text, spans, _ = apply_text_transformations(
            text,
            entities,
            default_method=default_method,
            category_overrides=category_overrides,
            masking_config=masking_config,
        )
        return RedactionPreviewResponse(
            analysis_id=str(analysis.id),
            redacted_text=redacted_text,
            transformed_count=len(spans),
            spans=spans,
        )

    def apply_and_verify_redaction(
        self,
        db: Session,
        user: User,
        analysis: Analysis,
        default_method: RedactionMethod,
        category_overrides: Dict[str, RedactionMethod],
        masking_config: MaskingConfig,
        target_formats: List[str],
        run_second_pass_scan: bool = True,
    ) -> RedactionApplyResponse:
        t0 = time.perf_counter()
        enc = get_encryption_service()
        storage = get_storage_service()
        doc = analysis.document

        text = enc.decrypt_text(analysis.encrypted_extracted_text) if analysis.encrypted_extracted_text else ""
        entities = self._decrypt_entities(analysis)
        pos = self._decrypt_position_mapping(analysis)
        docx_blocks = [DocxBlockInfo(**b) for b in pos.get("docx_blocks", [])]
        warnings = [UnsupportedRegionWarning(**w) for w in (analysis.warnings or [])]

        redacted_text, _spans, replacements = apply_text_transformations(
            text,
            entities,
            default_method=default_method,
            category_overrides=category_overrides,
            masking_config=masking_config,
        )

        pseudonym_map: Dict[str, str] = {}
        for ent in entities:
            if ent.selected and resolve_entity_method(ent, default_method, category_overrides) == "pseudonymize":
                if ent.id in replacements:
                    pseudonym_map[ent.text] = replacements[ent.id]

        with tempfile.TemporaryDirectory() as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            output_files: Dict[str, Path] = {}
            output_modes: Dict[str, str] = {}

            txt_path = tmp_dir / "sanitized.txt"
            txt_path.write_text(redacted_text, encoding="utf-8")
            if "txt" in target_formats:
                output_files["txt"] = txt_path
                output_modes["txt"] = "regenerated"

            if doc.input_type == "PDF" and ("pdf" in target_formats):
                with storage.temporary_decrypted_file(doc.file_data, ".pdf") as src_pdf:
                    pdf_path = tmp_dir / "sanitized.pdf"
                    redact_pdf_file(
                        src_pdf,
                        pdf_path,
                        entities,
                        replacements,
                        default_method=default_method,
                        category_overrides=category_overrides,
                    )
                    output_files["pdf"] = pdf_path
                    output_modes["pdf"] = "layout_preserving"

            elif doc.input_type == "DOCX" and ("pdf" in target_formats or "docx" in target_formats):
                with storage.temporary_decrypted_file(doc.file_data, ".docx") as src_docx:
                    sanitized_docx = tmp_dir / "sanitized.docx"
                    redact_docx_file(src_docx, sanitized_docx, entities, replacements, docx_blocks)
                    if "docx" in target_formats:
                        output_files["docx"] = sanitized_docx
                        output_modes["docx"] = "layout_preserving"
                    if "pdf" in target_formats:
                        pdf_path = tmp_dir / "sanitized.pdf"
                        _, mode_used = convert_docx_to_pdf(sanitized_docx, pdf_path, redacted_text)
                        output_files["pdf"] = pdf_path
                        output_modes["pdf"] = mode_used

            if "pdf" in target_formats and "pdf" not in output_files:
                pdf_path = tmp_dir / "sanitized.pdf"
                generate_pdf_from_text(redacted_text, pdf_path, title="Sanitized Document")
                output_files["pdf"] = pdf_path
                output_modes["pdf"] = "regenerated"

            if "docx" in target_formats and "docx" not in output_files:
                docx_path = tmp_dir / "sanitized.docx"
                generate_docx_from_text(redacted_text, docx_path)
                output_files["docx"] = docx_path
                output_modes["docx"] = "regenerated"

            verify_map = dict(output_files)
            if "txt" not in verify_map:
                verify_map["txt"] = txt_path

            verification = verify_redacted_outputs(
                output_files=verify_map,
                output_modes=output_modes,
                entities=entities,
                default_method=default_method,
                category_overrides=category_overrides,
                unsupported_warnings=warnings,
                run_second_pass_scan=run_second_pass_scan,
            )

            total_new_bytes = sum(p.stat().st_size for p in output_files.values() if p.exists())
            self._check_storage_quota(db, user.id, total_new_bytes)

            media_types = {
                "pdf": "application/pdf",
                "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "txt": "text/plain; charset=utf-8",
            }
            stem = Path(doc.display_name).stem or "document"
            ver_dict = verification.model_dump(mode="json")
            enc_pseudo = enc.encrypt_json(pseudonym_map) if pseudonym_map else None

            for fmt, out_path in output_files.items():
                raw_out = out_path.read_bytes()
                rf = RedactedFile(
                    user_id=user.id,
                    analysis_id=analysis.id,
                    filename=f"{stem}_sanitized.{fmt}",
                    output_format=fmt,
                    content_type=media_types[fmt],
                    file_size=len(raw_out),
                    file_data=storage.encrypt_file_bytes(raw_out),
                    redaction_method=default_method,
                    transformation_settings={
                        "default_method": default_method,
                        "category_overrides": category_overrides,
                        "masking_config": masking_config.model_dump(),
                    },
                    review_revision=analysis.review_revision,
                    verification_status="PASSED" if verification.passed else "FAILED",
                    verification_report=ver_dict,
                    encrypted_pseudonym_mapping=enc_pseudo,
                )
                db.add(rf)

            report_payload = {
                "analysis_id": str(analysis.id),
                "document_type": doc.input_type.lower(),
                "total_pii_detected": analysis.total_entities,
                "selected_entities": analysis.selected_entities,
                "excluded_entities": analysis.excluded_entities,
                "redaction_method": default_method,
                "review_revision": analysis.review_revision,
                "verification": ver_dict,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }
            db.add(
                PrivacyReport(
                    user_id=user.id,
                    analysis_id=analysis.id,
                    report_data=report_payload,
                    verification_status="PASSED" if verification.passed else "FAILED",
                    total_detected=analysis.total_entities,
                    total_redacted=analysis.selected_entities if verification.passed else 0,
                    total_excluded=analysis.excluded_entities,
                )
            )

            if verification.passed:
                analysis.status = "COMPLETED"
            record_activity(
                db,
                user.id,
                "REDACTION_COMPLETED",
                "analysis",
                str(analysis.id),
                status_str="SUCCESS" if verification.passed else "FAILED",
                metadata={"formats": list(output_files.keys()), "revision": analysis.review_revision},
            )
            db.commit()

        gen_ms = round((time.perf_counter() - t0) * 1000, 2)
        return RedactionApplyResponse(
            analysis_id=str(analysis.id),
            redacted_text=redacted_text,
            generated_formats=list(output_files.keys()),
            verification=verification,
            generation_time_ms=gen_ms,
        )


_doc_service_singleton: Optional[DocumentService] = None


def get_document_service() -> DocumentService:
    global _doc_service_singleton
    if _doc_service_singleton is None:
        _doc_service_singleton = DocumentService()
    return _doc_service_singleton
