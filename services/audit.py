"""Security event recording, event-based rate limits, and redaction of sensitive values."""

import hashlib
import logging
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from infrastructure.database.models import SecurityEvent
from services.errors import RateLimited

_SENSITIVE_KEYS = ("password", "token", "secret", "code", "body")
_SENSITIVE_TEXT = re.compile(
    r"(?i)((?:password|token|secret)[\"']?\s*[:=]\s*[\"']?)[^\s\"'&,;]+|(#token=)[A-Za-z0-9_-]+"
)


@dataclass(frozen=True)
class Client:
    """Where an anonymous or authenticated request came from."""

    ip: str = ""
    user_agent: str = ""


def subject_hash(value: str) -> str:
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()


def redact(details: dict[str, Any]) -> dict[str, Any]:
    return {
        key: "[redacted]" if any(s in key.lower() for s in _SENSITIVE_KEYS) else value
        for key, value in details.items()
    }


def redact_text(text: str) -> str:
    return _SENSITIVE_TEXT.sub(lambda m: (m.group(1) or m.group(2)) + "[redacted]", text)


class RedactingFilter(logging.Filter):
    """Masks password/token values in log messages as a last line of defence."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        cleaned = redact_text(message)
        if cleaned != message:
            record.msg, record.args = cleaned, None
        return True


def install_log_redaction() -> None:
    redactor = RedactingFilter()
    for handler in logging.getLogger().handlers:
        handler.addFilter(redactor)
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        for handler in logging.getLogger(name).handlers:
            handler.addFilter(redactor)


def record(
    db: Session,
    kind: str,
    client: Client,
    *,
    user_id: uuid.UUID | None = None,
    subject: str | None = None,
    **details: Any,
) -> None:
    db.add(
        SecurityEvent(
            user_id=user_id,
            kind=kind,
            ip_address=client.ip[:64],
            user_agent=client.user_agent[:300],
            subject_hash=subject_hash(subject) if subject else None,
            details=redact(details),
        )
    )
    db.flush()


def count(
    db: Session,
    kinds: Iterable[str],
    window: timedelta,
    *,
    ip: str | None = None,
    subject: str | None = None,
    user_id: uuid.UUID | None = None,
) -> int:
    query = select(func.count()).select_from(SecurityEvent).where(
        SecurityEvent.kind.in_(list(kinds)),
        SecurityEvent.created_at >= datetime.now(timezone.utc) - window,
    )
    if ip is not None:
        query = query.where(SecurityEvent.ip_address == ip[:64])
    if subject is not None:
        query = query.where(SecurityEvent.subject_hash == subject_hash(subject))
    if user_id is not None:
        query = query.where(SecurityEvent.user_id == user_id)
    return db.scalar(query) or 0


def throttle(db: Session, kinds: Iterable[str], window: timedelta, limit: int, message: str, **scope: Any) -> None:
    if count(db, kinds, window, **scope) >= limit:
        raise RateLimited(message)
