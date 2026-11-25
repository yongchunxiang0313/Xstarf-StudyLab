import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Secrets may also be provided as files named after the variable (e.g. a Compose secret
    # mounted as /run/secrets/studylab_database_url) when STUDYLAB_SECRETS_DIR is set.
    model_config = SettingsConfigDict(
        env_prefix="STUDYLAB_",
        env_file=None,
        extra="ignore",
        secrets_dir=os.environ.get("STUDYLAB_SECRETS_DIR") or None,
    )

    environment: Literal["development", "test", "production"] = "production"
    database_url: SecretStr = SecretStr("postgresql+psycopg://studylab@localhost:5432/studylab")

    # Identity
    registration_mode: Literal["open", "closed"] = "closed"
    session_cookie_name: str = "studylab_session"
    session_cookie_secure: bool = True
    session_idle_hours: int = Field(default=24 * 7, ge=1)
    session_absolute_hours: int = Field(default=24 * 30, ge=1)
    login_failure_limit: int = Field(default=10, ge=1)
    login_failure_window_minutes: int = Field(default=15, ge=1)
    # Hostnames (scheme://host[:port]) allowed in the Origin header of state-changing requests.
    # Empty means the Origin must match the request's Host header.
    allowed_origins: list[str] = []

    # Storage
    storage_root: Path = Path("/var/lib/studylab/storage")
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, ge=1024)
    user_storage_quota_bytes: int = Field(default=200 * 1024 * 1024, ge=1024)
    max_note_chars: int = Field(default=1_000_000, ge=1000)
    max_backup_bytes: int = Field(default=20 * 1024 * 1024, ge=1024)

    # Document processing (runs in a resource-limited child process)
    extraction_timeout_seconds: int = Field(default=90, ge=5)
    extraction_memory_bytes: int = Field(default=768 * 1024 * 1024, ge=64 * 1024 * 1024)
    extraction_max_chars: int = Field(default=2_000_000, ge=1000)
    extraction_max_pages: int = Field(default=500, ge=1)
    job_max_attempts: int = Field(default=3, ge=1)
    worker_poll_seconds: float = Field(default=2.0, gt=0)

    # Optional model provider for future AI-assisted generation. Disabled: no generation happens.
    model_provider: Literal["disabled"] = "disabled"


@lru_cache
def get_settings() -> Settings:
    return Settings()
