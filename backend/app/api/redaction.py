"""Authenticated redaction preview, apply, and verification endpoints."""

import uuid
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Analysis, RedactedFile, User
from app.schemas.redaction import (
    RedactionApplyRequest,
    RedactionApplyResponse,
    RedactionPreviewRequest,
    RedactionPreviewResponse,
    VerificationReport,
)
from app.services.auth_service import get_current_user
from app.services.document_service import get_document_service

router = APIRouter(prefix="/api", tags=["Redaction & Verification"])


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


@router.post("/analyses/{analysis_id}/redaction/preview", response_model=RedactionPreviewResponse)
def preview_redaction(
    analysis_id: str,
    payload: RedactionPreviewRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RedactionPreviewResponse:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    if analysis.status not in ("PENDING_REVIEW", "COMPLETED"):
        raise HTTPException(status_code=409, detail="Analysis is not ready for redaction.")

    return get_document_service().preview_redaction(
        analysis=analysis,
        default_method=payload.default_method,
        category_overrides=payload.category_overrides,
        masking_config=payload.masking_config,
    )


@router.post("/analyses/{analysis_id}/redaction/apply", response_model=RedactionApplyResponse)
def apply_redaction(
    analysis_id: str,
    payload: RedactionApplyRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RedactionApplyResponse:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    if analysis.status not in ("PENDING_REVIEW", "COMPLETED"):
        raise HTTPException(status_code=409, detail="Analysis is not ready for redaction.")

    return get_document_service().apply_and_verify_redaction(
        db=db,
        user=current_user,
        analysis=analysis,
        default_method=payload.default_method,
        category_overrides=payload.category_overrides,
        masking_config=payload.masking_config,
        target_formats=list(payload.target_formats),
        run_second_pass_scan=payload.run_second_pass_scan,
    )


@router.post("/analyses/{analysis_id}/verify", response_model=VerificationReport)
def get_or_run_verification(
    analysis_id: str,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VerificationReport:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    latest = db.execute(
        select(RedactedFile)
        .where(
            RedactedFile.analysis_id == analysis.id,
            RedactedFile.review_revision == analysis.review_revision,
        )
        .order_by(RedactedFile.created_at.desc())
    ).scalars().first()
    if not latest or not latest.verification_report:
        raise HTTPException(status_code=409, detail="No generated output available for current review revision.")
    return VerificationReport(**latest.verification_report)
