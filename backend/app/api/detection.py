"""Authenticated analysis submission, status polling, and persistent entity review endpoints."""

import json
import re
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import Analysis, PiiEntity, User
from app.processors.pdf_processor import CharCoord, map_entities_to_pdf_boxes
from app.processors.text_processor import DocumentValidationError, process_text_input
from app.schemas.analysis import (
    AnalysisConfig,
    AnalysisDetailResponse,
    AnalysisProgress,
    TextAnalysisRequest,
)
from app.schemas.entities import (
    BulkReviewRequest,
    DetectedEntity,
    DetectionEvidence,
    EntityCreateRequest,
    EntityUpdateRequest,
)
from app.services.auth_service import get_current_user
from app.services.document_service import get_document_service
from app.services.encryption_service import get_encryption_service
from app.utils.entity_registry import ENTITY_REGISTRY

router = APIRouter(prefix="/api", tags=["Detection & Review"])


def _safe_filename(name: str) -> str:
    base = Path(name or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return cleaned or "document"


def _get_owned_analysis(db: Session, analysis_id: str, user: User) -> Analysis:
    try:
        aid = uuid.UUID(analysis_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Analysis not found.") from exc
    analysis = db.execute(
        select(Analysis).where(Analysis.id == aid, Analysis.user_id == user.id)
    ).scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    return analysis


def _recompute_counts_and_bump_revision(analysis: Analysis) -> None:
    total = len(analysis.entities)
    selected = sum(1 for e in analysis.entities if e.is_selected)
    analysis.total_entities = total
    analysis.selected_entities = selected
    analysis.excluded_entities = total - selected
    analysis.review_revision += 1
    if analysis.status == "COMPLETED":
        analysis.status = "PENDING_REVIEW"


@router.post("/analyze/text", response_model=AnalysisDetailResponse, status_code=status.HTTP_202_ACCEPTED)
def analyze_text(
    payload: TextAnalysisRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    doc_service = get_document_service()
    try:
        process_text_input(payload.text)
        analysis = doc_service.submit_text_analysis(
            db=db,
            user=current_user,
            text=payload.text,
            title=payload.title or "Text Analysis",
            config=payload.config,
            run_async=True,
        )
    except DocumentValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return doc_service.to_detail_response(db, analysis)


@router.post("/analyze/document", response_model=AnalysisDetailResponse, status_code=status.HTTP_202_ACCEPTED)
async def analyze_document(
    response: Response,
    file: UploadFile = File(...),
    config_json: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    settings = get_settings()

    safe_name = _safe_filename(file.filename or "upload")
    ext = Path(safe_name).suffix.lower()
    if ext == ".doc":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Legacy .doc files are not supported. Please convert to .docx.",
        )
    if ext not in (".pdf", ".docx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Only .pdf and .docx files are accepted.",
        )

    config = AnalysisConfig()
    if config_json:
        try:
            config = AnalysisConfig(**json.loads(config_json))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid config JSON: {exc}") from exc

    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > settings.max_file_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum size of {settings.MAX_FILE_SIZE_MB} MB.",
        )

    if ext == ".pdf" and not content.lstrip().startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File extension is .pdf but content is not a valid PDF header.")
    if ext == ".docx" and not content.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="File extension is .docx but content is not a valid OOXML zip archive.")

    media_type = (
        "application/pdf"
        if ext == ".pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    doc_service = get_document_service()
    analysis = doc_service.submit_document_analysis(
        db=db,
        user=current_user,
        content_bytes=content,
        filename=safe_name,
        input_format=ext.lstrip("."),
        content_type=media_type,
        config=config,
        run_async=True,
    )
    return doc_service.to_detail_response(db, analysis)


@router.get("/analyses/{analysis_id}/status", response_model=AnalysisProgress)
def get_analysis_status(
    analysis_id: str,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisProgress:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    ui_status = get_document_service().map_db_status_to_ui(analysis.status, analysis.stage_label)
    return AnalysisProgress(
        analysis_id=str(analysis.id),
        status=ui_status,  # type: ignore[arg-type]
        stage_label=analysis.stage_label,
        error=analysis.error_message,
    )


@router.get("/analyses/{analysis_id}", response_model=AnalysisDetailResponse)
def get_analysis(
    analysis_id: str,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    return get_document_service().to_detail_response(db, analysis)


@router.patch("/analyses/{analysis_id}/entities/{entity_id}", response_model=AnalysisDetailResponse)
def update_entity(
    analysis_id: str,
    entity_id: str,
    payload: EntityUpdateRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    try:
        eid = uuid.UUID(entity_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Entity not found.") from exc

    target = next((e for e in analysis.entities if e.id == eid), None)
    if not target:
        raise HTTPException(status_code=404, detail="Entity not found.")

    if payload.entity_type is not None:
        if payload.entity_type not in ENTITY_REGISTRY:
            raise HTTPException(status_code=400, detail=f"Unknown entity category: {payload.entity_type}")
        target.entity_type = payload.entity_type
        target.risk_level = ENTITY_REGISTRY[payload.entity_type].default_risk_level

    if payload.selected is not None:
        target.is_selected = payload.selected

    if payload.transformation is not None:
        target.redaction_method = payload.transformation or None

    if payload.apply_to_identical:
        enc = get_encryption_service()
        norm = enc.decrypt_text(target.encrypted_entity_text).strip().lower()
        for ent in analysis.entities:
            if enc.decrypt_text(ent.encrypted_entity_text).strip().lower() == norm:
                if payload.selected is not None:
                    ent.is_selected = payload.selected
                if payload.entity_type is not None:
                    ent.entity_type = target.entity_type
                    ent.risk_level = target.risk_level
                if payload.transformation is not None:
                    ent.redaction_method = target.redaction_method

    _recompute_counts_and_bump_revision(analysis)
    db.commit()
    db.refresh(analysis)
    return get_document_service().to_detail_response(db, analysis)


@router.post("/analyses/{analysis_id}/entities", response_model=AnalysisDetailResponse, status_code=201)
def add_manual_entity(
    analysis_id: str,
    payload: EntityCreateRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    if payload.entity_type not in ENTITY_REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unknown entity category: {payload.entity_type}")

    enc = get_encryption_service()
    text = enc.decrypt_text(analysis.encrypted_extracted_text) if analysis.encrypted_extracted_text else ""
    if payload.end <= payload.start or payload.end > len(text):
        raise HTTPException(status_code=400, detail="Invalid character offset range for document text.")

    actual_slice = text[payload.start:payload.end]
    info = ENTITY_REGISTRY[payload.entity_type]

    temp_ent = DetectedEntity(
        id="temp",
        text=actual_slice,
        entity_type=payload.entity_type,
        start=payload.start,
        end=payload.end,
        score=None,
        source="manual",
        validation_status="manual_selection",
        risk_level=info.default_risk_level,
        confidence_tier="manual",
        selected=payload.selected,
        page_number=None,
        bounding_boxes=[],
        reason="Manually added by reviewer",
        transformation=payload.transformation,
        evidence=DetectionEvidence(),
    )

    doc_service = get_document_service()
    if analysis.document.input_type == "PDF":
        pos = doc_service._decrypt_position_mapping(analysis)
        raw_coords = pos.get("char_coords", [])
        if raw_coords:
            char_coords = [
                CharCoord(page=c[0], line_id=c[1], x0=c[2], y0=c[3], x1=c[4], y1=c[5]) if c else None
                for c in raw_coords
            ]
            map_entities_to_pdf_boxes([temp_ent], char_coords)

    db_ent = PiiEntity(
        analysis_id=analysis.id,
        encrypted_entity_text=enc.encrypt_text(actual_slice),
        entity_type=payload.entity_type,
        start_offset=payload.start,
        end_offset=payload.end,
        confidence_score=None,
        confidence_tier="manual",
        detection_source="manual",
        validation_status="manual_selection",
        risk_level=info.default_risk_level,
        page_number=temp_ent.page_number,
        bounding_boxes=[b.model_dump() for b in temp_ent.bounding_boxes],
        is_selected=payload.selected,
        is_manually_added=True,
        redaction_method=payload.transformation,
        detection_evidence={},
        reason="Manually added by reviewer",
    )
    db.add(db_ent)
    db.flush()
    db.refresh(analysis)
    _recompute_counts_and_bump_revision(analysis)
    db.commit()
    db.refresh(analysis)
    return doc_service.to_detail_response(db, analysis)


@router.delete("/analyses/{analysis_id}/entities/{entity_id}", response_model=AnalysisDetailResponse)
def delete_entity(
    analysis_id: str,
    entity_id: str,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    try:
        eid = uuid.UUID(entity_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Entity not found.") from exc

    target = next((e for e in analysis.entities if e.id == eid), None)
    if not target:
        raise HTTPException(status_code=404, detail="Entity not found.")

    db.delete(target)
    db.flush()
    db.refresh(analysis)
    _recompute_counts_and_bump_revision(analysis)
    db.commit()
    db.refresh(analysis)
    return get_document_service().to_detail_response(db, analysis)


@router.post("/analyses/{analysis_id}/review", response_model=AnalysisDetailResponse)
def bulk_review(
    analysis_id: str,
    payload: BulkReviewRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)

    for ent in analysis.entities:
        if payload.action == "select_all":
            ent.is_selected = True
        elif payload.action == "deselect_all":
            ent.is_selected = False
        elif payload.action == "select_category" and payload.category == ent.entity_type:
            ent.is_selected = True
            if payload.transformation:
                ent.redaction_method = payload.transformation
        elif payload.action == "deselect_category" and payload.category == ent.entity_type:
            ent.is_selected = False
        elif payload.action == "reset":
            ent.is_selected = True
            ent.redaction_method = None

    _recompute_counts_and_bump_revision(analysis)
    db.commit()
    db.refresh(analysis)
    return get_document_service().to_detail_response(db, analysis)
