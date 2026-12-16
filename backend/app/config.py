"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized configuration for PrivacyShield AI backend."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PrivacyShield AI"
    APP_VERSION: str = "1.1.0"
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # PostgreSQL Database
    DATABASE_URL: str = ""
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # JWT Authentication
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False  # Set true in HTTPS production

    # Application-Level Encryption (32-byte urlsafe base64 key)
    DATA_ENCRYPTION_KEY: str = ""

    # AI Model
    GLINER_MODEL_NAME: str = "knowledgator/gliner-pii-base-v1.0"
    DEFAULT_AI_THRESHOLD: float = 0.3
    DEFAULT_DETECTION_MODE: str = "hybrid"
    MAX_CONCURRENT_INFERENCE: int = 2

    # Document & Storage Limits
    MAX_FILE_SIZE_MB: int = 20
    MAX_TEXT_LENGTH: int = 500_000
    MAX_PDF_PAGES: int = 100
    DOCX_MAX_DECOMPRESSED_MB: int = 50
    ANALYSIS_TIMEOUT_SECONDS: int = 180
    TEMP_FILE_RETENTION_MINUTES: int = 60
    MAX_USER_STORAGE_MB: int = 250

    # Session & Storage
    SESSION_TTL_MINUTES: int = 60
    MAX_SESSIONS: int = 100
    STORAGE_DIR: str = "storage"

    # Optional LibreOffice path
    LIBREOFFICE_PATH: str = ""

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins

    @property
    def max_user_storage_bytes(self) -> int:
        return self.MAX_USER_STORAGE_MB * 1024 * 1024

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_DIR)
        if not p.is_absolute():
            p = BACKEND_ROOT / p
        return p

    @property
    def uploads_dir(self) -> Path:
        return self.storage_path / "uploads"

    @property
    def outputs_dir(self) -> Path:
        return self.storage_path / "outputs"

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @property
    def docx_max_decompressed_bytes(self) -> int:
        return self.DOCX_MAX_DECOMPRESSED_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
