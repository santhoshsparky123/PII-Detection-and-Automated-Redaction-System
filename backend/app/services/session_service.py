"""Bounded in-memory session store with TTL expiration and temporary file cleanup."""

import copy
import shutil
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from app.config import get_settings
from app.processors.pdf_processor import CharCoord
from app.schemas.analysis import (
    AnalysisConfig,
    AnalysisStatus,
    DocumentPageInfo,
    DocxBlockInfo,
    UnsupportedRegionWarning,
)
from app.schemas.entities import DetectedEntity
from app.schemas.redaction import VerificationReport


@dataclass
class AnalysisSession:
    analysis_id: str
    title: str
    input_format: str  # text | pdf | docx
    status: AnalysisStatus
    stage_label: str
    created_at: datetime
    expires_at: datetime
    config: AnalysisConfig
    processing_time_ms: Optional[float] = None
    char_count: int = 0
    word_count: int = 0
    page_count: Optional[int] = None
    text: str = ""
    entities: List[DetectedEntity] = field(default_factory=list)
    initial_entities: List[DetectedEntity] = field(default_factory=list)
    pages: List[DocumentPageInfo] = field(default_factory=list)
    char_coords: List[Optional[CharCoord]] = field(default_factory=list)
    docx_blocks: List[DocxBlockInfo] = field(default_factory=list)
    unsupported_warnings: List[UnsupportedRegionWarning] = field(default_factory=list)
    source_file_path: Optional[Path] = None
    output_files: Dict[str, Path] = field(default_factory=dict)
    output_modes: Dict[str, str] = field(default_factory=dict)
    redacted_text: Optional[str] = None
    verification: Optional[VerificationReport] = None
    model_name: str = ""
    error: Optional[str] = None


class SessionService:
    """Thread-safe bounded session manager with automatic temp file cleanup."""

    _instance: Optional["SessionService"] = None
    _singleton_lock = threading.Lock()

    def __new__(cls) -> "SessionService":
        if cls._instance is None:
            with cls._singleton_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._sessions: Dict[str, AnalysisSession] = {}
        self._lock = threading.RLock()
        settings = get_settings()
        settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        settings.outputs_dir.mkdir(parents=True, exist_ok=True)
        self._initialized = True

    def create_session(
        self,
        title: str,
        input_format: str,
        config: AnalysisConfig,
        ttl_minutes: Optional[int] = None,
    ) -> AnalysisSession:
        settings = get_settings()
        ttl = ttl_minutes or settings.SESSION_TTL_MINUTES
        now = datetime.now(timezone.utc)
        analysis_id = f"ana_{uuid.uuid4().hex[:16]}"

        session = AnalysisSession(
            analysis_id=analysis_id,
            title=title,
            input_format=input_format,
            status="queued",
            stage_label="Queued for analysis",
            created_at=now,
            expires_at=now + timedelta(minutes=ttl),
            config=config,
            model_name=settings.GLINER_MODEL_NAME,
        )

        with self._lock:
            self.cleanup_expired()
            # Evict oldest if at capacity
            while len(self._sessions) >= settings.MAX_SESSIONS:
                oldest_id = min(self._sessions, key=lambda k: self._sessions[k].created_at)
                self.delete_session(oldest_id)
            self._sessions[analysis_id] = session

        return session

    def get_session(self, analysis_id: str) -> Optional[AnalysisSession]:
        with self._lock:
            self.cleanup_expired()
            return self._sessions.get(analysis_id)

    def list_sessions(self) -> List[AnalysisSession]:
        with self._lock:
            self.cleanup_expired()
            return sorted(self._sessions.values(), key=lambda s: s.created_at, reverse=True)

    def invalidate_redaction(self, session: AnalysisSession) -> None:
        """Invalidate previous verification and output files whenever review decisions change."""
        with self._lock:
            session.verification = None
            session.redacted_text = None
            for p in session.output_files.values():
                try:
                    if p.exists():
                        p.unlink()
                except OSError:
                    pass
            session.output_files.clear()
            session.output_modes.clear()

    def reset_entities(self, session: AnalysisSession) -> List[DetectedEntity]:
        with self._lock:
            session.entities = copy.deepcopy(session.initial_entities)
            self.invalidate_redaction(session)
            return session.entities

    def delete_session(self, analysis_id: str) -> bool:
        settings = get_settings()
        with self._lock:
            session = self._sessions.pop(analysis_id, None)
            if session is None:
                return False
            self._cleanup_session_files(session, settings.uploads_dir, settings.outputs_dir)
            return True

    def clear_all(self) -> int:
        settings = get_settings()
        with self._lock:
            count = len(self._sessions)
            for session in list(self._sessions.values()):
                self._cleanup_session_files(session, settings.uploads_dir, settings.outputs_dir)
            self._sessions.clear()
            return count

    def cleanup_expired(self) -> int:
        settings = get_settings()
        now = datetime.now(timezone.utc)
        removed = 0
        with self._lock:
            expired_ids = [aid for aid, s in self._sessions.items() if s.expires_at <= now]
            for aid in expired_ids:
                session = self._sessions.pop(aid, None)
                if session:
                    self._cleanup_session_files(session, settings.uploads_dir, settings.outputs_dir)
                    removed += 1
        return removed

    @staticmethod
    def _cleanup_session_files(session: AnalysisSession, uploads_dir: Path, outputs_dir: Path) -> None:
        if session.source_file_path and session.source_file_path.exists():
            try:
                session.source_file_path.unlink()
            except OSError:
                pass
        for p in session.output_files.values():
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass
        out_subdir = outputs_dir / session.analysis_id
        if out_subdir.exists() and out_subdir.is_dir():
            shutil.rmtree(out_subdir, ignore_errors=True)
        up_subdir = uploads_dir / session.analysis_id
        if up_subdir.exists() and up_subdir.is_dir():
            shutil.rmtree(up_subdir, ignore_errors=True)


def get_session_service() -> SessionService:
    return SessionService()
