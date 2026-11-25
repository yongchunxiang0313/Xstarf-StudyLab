import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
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
    # Public origin of the web app (e.g. https://study.xstarf.ai), used for links in emails.
    public_url: str = ""

    # Identity
    # "open": anyone may create an account (email verification required before first sign-in).
    # "closed": only the operator creates accounts (api.cli create-user).
    registration_mode: Literal["open", "closed"] = "closed"
    terms_version: str = Field(default="2026-11-25", max_length=40)
    privacy_version: str = Field(default="2026-11-25", max_length=40)
    email_verification_hours: int = Field(default=24, ge=1)
    password_reset_minutes: int = Field(default=60, ge=5)
    email_change_hours: int = Field(default=24, ge=1)
    # Accounts whose address was never verified are removed after this many days.
    unverified_account_days: int = Field(default=7, ge=1)
    registration_ip_hourly_limit: int = Field(default=5, ge=1)
    registration_hourly_limit: int = Field(default=100, ge=1)
    email_request_hourly_limit: int = Field(default=3, ge=1)
    email_request_ip_hourly_limit: int = Field(default=20, ge=1)
    token_failure_ip_limit: int = Field(default=30, ge=1)
    security_event_retention_days: int = Field(default=365, ge=30)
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

    # Transactional email (delivered by the mailer service from the email_outbox table).
    # "smtp": any SMTP relay with authentication, e.g. the Amazon SES SMTP interface.
    # "file": development capture, one .eml file per message in email_capture_dir.
    # "memory": tests only. "disabled": messages are recorded as failed and never sent.
    email_provider: Literal["disabled", "smtp", "file", "memory"] = "disabled"
    email_from: str = ""
    email_reply_to: str = ""
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    smtp_username: SecretStr = SecretStr("")
    smtp_password: SecretStr = SecretStr("")
    smtp_timeout_seconds: int = Field(default=20, ge=1, le=120)
    email_capture_dir: Path = Path("/var/lib/studylab/mail-capture")
    email_max_attempts: int = Field(default=5, ge=1, le=20)
    # At most this many messages per recipient address per hour (protects against mail bombing).
    email_recipient_hourly_limit: int = Field(default=5, ge=1)
    mailer_poll_seconds: float = Field(default=2.0, gt=0)

    @model_validator(mode="after")
    def _consistent(self) -> "Settings":
        if self.environment == "production":
            if self.email_provider in ("file", "memory"):
                raise ValueError("email_provider 'file' and 'memory' are for development and tests only")
            if self.email_provider == "smtp" and self.smtp_security == "none":
                raise ValueError("smtp_security 'none' is not allowed in production")
        if self.email_provider != "disabled":
            if not self.public_url.startswith(("https://", "http://")):
                raise ValueError("public_url is required when email is enabled")
            if "@" not in self.email_from:
                raise ValueError("email_from is required when email is enabled")
            if self.email_provider == "smtp" and not self.smtp_host:
                raise ValueError("smtp_host is required for the smtp email provider")
        if self.registration_mode == "open" and self.email_provider == "disabled":
            raise ValueError("open registration requires email delivery (email_provider)")
        return self

    @property
    def email_enabled(self) -> bool:
        return self.email_provider != "disabled"


@lru_cache
def get_settings() -> Settings:
    return Settings()
