"""Health, model status, and entity category registry endpoints."""

from typing import List
from fastapi import APIRouter

from app.config import get_settings
from app.db.database import check_db_health
from app.processors.document_converter import find_libreoffice
from app.schemas.health import CategoryInfoResponse, HealthResponse, ModelStatusResponse
from app.services.model_service import get_model_service
from app.utils.entity_registry import ENTITY_REGISTRY

router = APIRouter(prefix="/api", tags=["Health & Model"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    settings = get_settings()
    db_status = check_db_health()
    return HealthResponse(
        status="ok" if db_status.get("connected") else "degraded",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        libreoffice_available=find_libreoffice() is not None,
        active_sessions=0,
        database=db_status,
    )


@router.get("/model/status", response_model=ModelStatusResponse)
def model_status() -> ModelStatusResponse:
    ms = get_model_service()
    return ModelStatusResponse(**ms.get_status())


@router.get("/categories", response_model=List[CategoryInfoResponse])
def list_categories() -> List[CategoryInfoResponse]:
    return [
        CategoryInfoResponse(
            category=info.category,
            display_name=info.display_name,
            group=info.group,
            description=info.description,
            color=info.color,
            default_risk_level=info.default_risk_level,
            enabled_by_default=info.enabled_by_default,
            support_level=info.support_level,
            gliner_labels=info.gliner_labels,
        )
        for info in ENTITY_REGISTRY.values()
    ]
