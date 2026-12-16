"""FastAPI application entry point for PrivacyShield AI."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import update

from app.api import analytics, auth, detection, documents, health, redaction, users
from app.config import get_settings
from app.db.database import db_session_scope
from app.db.models import Analysis
from app.services.model_service import get_model_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("privacyshield")


def _mark_abandoned_analyses() -> None:
    """Mark any analyses left in PENDING/PROCESSING after a server restart as FAILED."""
    try:
        with db_session_scope() as db:
            db.execute(
                update(Analysis)
                .where(Analysis.status.in_(("PENDING", "PROCESSING")))
                .values(
                    status="FAILED",
                    stage_label="Interrupted by server restart",
                    error_message="Analysis was interrupted by a backend restart. Please re-run analysis.",
                )
            )
    except Exception as exc:
        logger.warning("Could not check abandoned analyses on startup: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)

    _mark_abandoned_analyses()

    # Load GLiNER model in background thread on startup so /api/health responds immediately
    ms = get_model_service()
    loop = asyncio.get_running_loop()
    loop.run_in_executor(None, ms.load_model)

    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Local Hybrid PII Detection and Automated Redaction System with PostgreSQL & JWT Auth",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(detection.router)
    app.include_router(redaction.router)
    app.include_router(documents.router)
    app.include_router(analytics.router)

    return app


app = create_app()
