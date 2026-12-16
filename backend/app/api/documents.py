"""Authenticated document library, controlled download, audit report, and deletion endpoints."""

import tempfile
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Analysis, Document, RedactedFile, User
from app.processors.document_converter import generate_pdf_from_text
from app.schemas.analysis import AnalysisConfig, AnalysisDetailResponse
from app.schemas.users import (
    DocumentListItem,
    DocumentListResponse,
    DocumentRenameRequest,
    RedactedFileSummary,
)
from app.services.auth_service import get_current_user, record_activity
from app.services.document_service import get_document_service
from app.services.storage_service import get_storage_service

router = APIRouter(prefix="/api", tags=["Documents & Reports"])


def _get_owned_document(db: Session, document_id: str, user: User) -> Document:
    try:
        did = uuid.UUID(document_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Document not found.") from exc
    doc = db.execute(
        select(Document).where(Document.id == did, Document.user_id == user.id)
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return doc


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


@router.get("/documents", response_model=DocumentListResponse)
def list_documents(
    response: Response,
    search: Optional[str] = Query(default=None),
    input_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    sort_by: Literal["created_at", "file_size", "display_name"] = Query(default="created_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    response.headers["Cache-Control"] = "no-store"
    stmt = select(Document).where(Document.user_id == current_user.id)
    if search:
        stmt = stmt.where(Document.display_name.ilike(f"%{search.strip()}%"))
    if input_type and input_type.upper() in ("TEXT", "PDF", "DOCX"):
        stmt = stmt.where(Document.input_type == input_type.upper())

    order_col = getattr(Document, sort_by)
    stmt = stmt.order_by(asc(order_col) if sort_dir == "asc" else desc(order_col))
    docs = db.execute(stmt).scalars().all()

    items: List[DocumentListItem] = []
    for d in docs:
        analyses = sorted(d.analyses, key=lambda a: a.created_at, reverse=True)
        latest = analyses[0] if analyses else None
        if status_filter and (not latest or latest.status != status_filter):
            continue
        formats: List[str] = []
        if latest:
            formats = sorted({rf.output_format for rf in latest.redacted_files if rf.verification_status == "PASSED"})
        items.append(
            DocumentListItem(
                id=str(d.id),
                display_name=d.display_name,
                input_type=d.input_type,
                file_extension=d.file_extension,
                file_size=d.file_size,
                page_count=d.page_count,
                word_count=d.word_count,
                character_count=d.character_count,
                created_at=d.created_at,
                analyses_count=len(analyses),
                latest_analysis_id=str(latest.id) if latest else None,
                latest_status=latest.status if latest else None,
                latest_entity_count=latest.total_entities if latest else 0,
                available_formats=formats,
            )
        )

    total = len(items)
    start = (page - 1) * page_size
    paged = items[start : start + page_size]
    return DocumentListResponse(items=paged, total=total, page=page, page_size=page_size)


@router.get("/documents/{document_id}", response_model=DocumentListItem)
def get_document_meta(
    document_id: str,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListItem:
    response.headers["Cache-Control"] = "no-store"
    d = _get_owned_document(db, document_id, current_user)
    analyses = sorted(d.analyses, key=lambda a: a.created_at, reverse=True)
    latest = analyses[0] if analyses else None
    formats = (
        sorted({rf.output_format for rf in latest.redacted_files if rf.verification_status == "PASSED"})
        if latest
        else []
    )
    return DocumentListItem(
        id=str(d.id),
        display_name=d.display_name,
        input_type=d.input_type,
        file_extension=d.file_extension,
        file_size=d.file_size,
        page_count=d.page_count,
        word_count=d.word_count,
        character_count=d.character_count,
        created_at=d.created_at,
        analyses_count=len(analyses),
        latest_analysis_id=str(latest.id) if latest else None,
        latest_status=latest.status if latest else None,
        latest_entity_count=latest.total_entities if latest else 0,
        available_formats=formats,
    )


@router.patch("/documents/{document_id}", response_model=DocumentListItem)
def rename_document(
    document_id: str,
    payload: DocumentRenameRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListItem:
    d = _get_owned_document(db, document_id, current_user)
    d.display_name = payload.display_name.strip()[:255]
    db.commit()
    db.refresh(d)
    return get_document_meta(document_id, Response(), current_user, db)


@router.delete("/documents/{document_id}")
def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    d = _get_owned_document(db, document_id, current_user)
    doc_id_str = str(d.id)
    db.delete(d)
    record_activity(db, current_user.id, "DOCUMENT_DELETED", "document", doc_id_str)
    db.commit()
    return {"deleted": True, "document_id": doc_id_str}


@router.get("/documents/{document_id}/download")
def download_original_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    d = _get_owned_document(db, document_id, current_user)
    raw = get_storage_service().decrypt_file_bytes(d.file_data)
    record_activity(db, current_user.id, "FILE_DOWNLOADED", "document", str(d.id), metadata={"kind": "original"})
    db.commit()
    return StreamingResponse(
        iter([raw]),
        media_type=d.content_type,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Content-Disposition": f'attachment; filename="{d.display_name}"',
        },
    )


@router.get("/documents/{document_id}/analyses")
def list_document_analyses(
    document_id: str,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    response.headers["Cache-Control"] = "no-store"
    d = _get_owned_document(db, document_id, current_user)
    analyses = sorted(d.analyses, key=lambda a: a.created_at, reverse=True)
    return [
        {
            "analysis_id": str(a.id),
            "title": a.title,
            "status": a.status,
            "detection_mode": a.detection_mode,
            "total_entities": a.total_entities,
            "selected_entities": a.selected_entities,
            "review_revision": a.review_revision,
            "processing_time_ms": a.processing_time_ms,
            "created_at": a.created_at.isoformat(),
        }
        for a in analyses
    ]


@router.get("/documents/{document_id}/exports", response_model=List[RedactedFileSummary])
def list_document_exports(
    document_id: str,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[RedactedFileSummary]:
    response.headers["Cache-Control"] = "no-store"
    d = _get_owned_document(db, document_id, current_user)
    rows = db.execute(
        select(RedactedFile)
        .join(Analysis, RedactedFile.analysis_id == Analysis.id)
        .where(Analysis.document_id == d.id, RedactedFile.user_id == current_user.id)
        .order_by(RedactedFile.created_at.desc())
    ).scalars().all()
    return [
        RedactedFileSummary(
            id=str(rf.id),
            analysis_id=str(rf.analysis_id),
            filename=rf.filename,
            output_format=rf.output_format,
            file_size=rf.file_size,
            redaction_method=rf.redaction_method,
            review_revision=rf.review_revision,
            verification_status=rf.verification_status,
            created_at=rf.created_at,
        )
        for rf in rows
    ]


@router.post("/documents/{document_id}/analyze", response_model=AnalysisDetailResponse, status_code=status.HTTP_202_ACCEPTED)
def reanalyze_existing_document(
    document_id: str,
    config: AnalysisConfig,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    d = _get_owned_document(db, document_id, current_user)
    doc_service = get_document_service()
    analysis = doc_service.reanalyze_document(db=db, user=current_user, doc=d, config=config, run_async=True)
    return doc_service.to_detail_response(db, analysis)


@router.get("/analyses/{analysis_id}/document")
def get_source_document(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    doc = analysis.document
    raw = get_storage_service().decrypt_file_bytes(doc.file_data)
    return StreamingResponse(
        iter([raw]),
        media_type=doc.content_type,
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


def _serve_verified_output(
    analysis_id: str,
    fmt: str,
    current_user: User,
    db: Session,
) -> StreamingResponse:
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    rf = db.execute(
        select(RedactedFile)
        .where(
            RedactedFile.analysis_id == analysis.id,
            RedactedFile.user_id == current_user.id,
            RedactedFile.output_format == fmt,
            RedactedFile.review_revision == analysis.review_revision,
        )
        .order_by(RedactedFile.created_at.desc())
    ).scalars().first()

    if not rf:
        raise HTTPException(status_code=409, detail="Output has not been generated for the current review revision.")
    if rf.verification_status != "PASSED":
        raise HTTPException(
            status_code=409,
            detail="Download blocked: post-redaction verification detected unexpected retained values.",
        )

    raw = get_storage_service().decrypt_file_bytes(rf.file_data)
    record_activity(
        db,
        current_user.id,
        "FILE_DOWNLOADED",
        "redacted_file",
        str(rf.id),
        metadata={"format": fmt, "revision": rf.review_revision},
    )
    db.commit()
    return StreamingResponse(
        iter([raw]),
        media_type=rf.content_type,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Content-Disposition": f'attachment; filename="{rf.filename}"',
        },
    )


@router.get("/analyses/{analysis_id}/download/pdf")
def download_pdf(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    return _serve_verified_output(analysis_id, "pdf", current_user, db)


@router.get("/analyses/{analysis_id}/download/docx")
def download_docx(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    return _serve_verified_output(analysis_id, "docx", current_user, db)


@router.get("/analyses/{analysis_id}/download/txt")
def download_txt(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    return _serve_verified_output(analysis_id, "txt", current_user, db)


@router.get("/analyses/{analysis_id}/report")
def download_audit_report(
    analysis_id: str,
    format: Literal["json", "pdf"] = Query(default="json"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    detail = get_document_service().to_detail_response(db, analysis)

    by_category = dict(Counter(e.entity_type for e in detail.entities))
    by_source = dict(Counter(e.source for e in detail.entities))
    selected_count = sum(1 for e in detail.entities if e.selected)
    excluded_count = len(detail.entities) - selected_count
    manual_count = sum(1 for e in detail.entities if e.source == "manual")
    methods_used = sorted(
        {e.transformation or detail.config.default_redaction_method for e in detail.entities if e.selected}
    )

    report = {
        "analysis_id": detail.analysis_id,
        "document_title": detail.title,
        "document_type": detail.input_format,
        "page_count": detail.page_count,
        "word_count": detail.word_count,
        "char_count": detail.char_count,
        "total_pii_detected": len(detail.entities),
        "detections_by_category": by_category,
        "detections_by_source": by_source,
        "selected_entities": selected_count,
        "excluded_entities": excluded_count,
        "manually_added_entities": manual_count,
        "applied_transformation_methods": methods_used,
        "processing_duration_ms": detail.processing_time_ms,
        "model_name": detail.model_name,
        "detection_configuration": {
            "mode": detail.config.detection_mode,
            "ai_threshold": detail.config.ai_threshold,
            "default_redaction_method": detail.config.default_redaction_method,
            "preset": detail.config.preset,
        },
        "verification": detail.verification.model_dump(mode="json") if detail.verification else None,
        "unsupported_content_warnings": [w.description for w in detail.unsupported_warnings],
        "export_timestamp": datetime.now(timezone.utc).isoformat(),
        "privacy_note": "Raw PII values are intentionally omitted from this audit report.",
    }

    if format == "json":
        return JSONResponse(
            content=report,
            headers={
                "Cache-Control": "no-store",
                "Content-Disposition": f'attachment; filename="{Path(detail.title).stem}_audit_report.json"',
            },
        )

    lines = [
        "PrivacyShield AI — Privacy Audit Report",
        f"Analysis ID: {report['analysis_id']}",
        f"Document Title: {report['document_title']}",
        f"Document Type: {report['document_type'].upper()}",
        f"Pages: {report['page_count'] or 'N/A'} | Words: {report['word_count']} | Characters: {report['char_count']}",
        f"Processing Duration: {report['processing_duration_ms']} ms",
        f"Model: {report['model_name']}",
        f"Total PII Detected: {report['total_pii_detected']}",
        f"Selected: {report['selected_entities']} | Excluded: {report['excluded_entities']} | Manual: {report['manually_added_entities']}",
        "",
        "Detections by Category:",
    ]
    for k, v in report["detections_by_category"].items():
        lines.append(f"  - {k}: {v}")
    lines.append("")
    lines.append(report["privacy_note"])

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp_path = Path(tmp.name)
    tmp.close()
    generate_pdf_from_text("\n".join(lines), tmp_path, title="PrivacyShield AI Audit Report")
    pdf_bytes = tmp_path.read_bytes()
    tmp_path.unlink(missing_ok=True)
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="{Path(detail.title).stem}_audit_report.pdf"',
        },
    )


@router.delete("/analyses/{analysis_id}")
def delete_analysis(
    analysis_id: str,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    analysis = _get_owned_analysis(db, analysis_id, current_user)
    aid_str = str(analysis.id)
    db.delete(analysis)
    db.commit()
    return {"deleted": True, "analysis_id": aid_str}
