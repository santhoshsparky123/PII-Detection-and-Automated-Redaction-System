"""Authenticated user-scoped analytics, storage, activity, and history endpoints."""

from typing import List
from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Analysis, Document, User
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    DistributionResponse,
    HistoryResponse,
)
from app.schemas.users import ActivityLogItem, StorageStatsResponse
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/api", tags=["Analytics & History"])


@router.get("/analytics/summary", response_model=AnalyticsSummaryResponse)
def analytics_summary(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsSummaryResponse:
    response.headers["Cache-Control"] = "no-store"
    return AnalyticsService(db, current_user.id).get_summary()


@router.get("/analytics/distribution", response_model=DistributionResponse)
def analytics_distribution(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DistributionResponse:
    response.headers["Cache-Control"] = "no-store"
    return AnalyticsService(db, current_user.id).get_distribution()


@router.get("/analytics/history", response_model=HistoryResponse)
def analytics_history(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HistoryResponse:
    response.headers["Cache-Control"] = "no-store"
    return AnalyticsService(db, current_user.id).get_history()


@router.get("/analytics/storage", response_model=StorageStatsResponse)
def analytics_storage(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StorageStatsResponse:
    response.headers["Cache-Control"] = "no-store"
    return AnalyticsService(db, current_user.id).get_storage_stats()


@router.get("/analytics/activity", response_model=List[ActivityLogItem])
def analytics_activity(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ActivityLogItem]:
    response.headers["Cache-Control"] = "no-store"
    return AnalyticsService(db, current_user.id).get_activity()


@router.delete("/analyses")
def clear_all_analyses(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    res = db.execute(delete(Analysis).where(Analysis.user_id == current_user.id))
    db.execute(delete(Document).where(Document.user_id == current_user.id))
    db.commit()
    return {"cleared": res.rowcount or 0}
