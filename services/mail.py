"""Transactional email outbox.

Messages are written in the same transaction as the account change that causes them, so an
email is sent only if that change commits. The mailer process claims messages with
``FOR UPDATE SKIP LOCKED``, delivers them through the configured provider, and retries
temporary failures with exponential backoff up to ``email_max_attempts``. Bodies (which may
contain single-use links) are cleared once a message is sent or has finally failed.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from infrastructure.config import Settings
from infrastructure.database.models import EmailMessage
from infrastructure.email import EmailError, EmailProvider, OutgoingEmail
from services.audit import redact_text
from services.notifications import Rendered

log = logging.getLogger("studylab.mail")
STALE_AFTER = timedelta(minutes=10)
MAX_BACKOFF = timedelta(hours=1)
RETENTION = timedelta(days=30)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def enqueue(db: Session, settings: Settings, to: str, message: Rendered, user_id: uuid.UUID | None = None) -> EmailMessage | None:
    """Queues a message. Returns None (and queues nothing) when the recipient already received
    ``email_recipient_hourly_limit`` messages in the last hour."""
    recent = db.scalar(
        select(func.count())
        .select_from(EmailMessage)
        .where(EmailMessage.to_address == to, EmailMessage.created_at >= _now() - timedelta(hours=1))
    ) or 0
    if recent >= settings.email_recipient_hourly_limit:
        log.warning("email to a recipient suppressed: hourly limit reached (template %s)", message.template)
        return None
    row = EmailMessage(user_id=user_id, to_address=to, template=message.template, subject=message.subject[:200])
    if settings.email_enabled:
        row.body_text, row.body_html = message.text, message.html
    else:
        row.status, row.last_error = "failed", "Email delivery is not configured."
    db.add(row)
    db.flush()
    return row


def _finish(row: EmailMessage, status: str, error: str | None = None) -> None:
    row.status = status
    row.last_error = redact_text(error)[:500] if error else None
    row.locked_at = None
    row.body_text = row.body_html = None


def claim_next(db: Session) -> EmailMessage | None:
    row = db.scalar(
        select(EmailMessage)
        .where(EmailMessage.status == "queued", EmailMessage.available_at <= _now())
        .order_by(EmailMessage.available_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if row is not None:
        row.status = "sending"
        row.attempts += 1
        row.locked_at = _now()
    return row


def deliver_next(factory: sessionmaker[Session], provider: EmailProvider, settings: Settings) -> bool:
    """Delivers one queued message. Returns False when nothing was due."""
    with factory.begin() as db:
        row = claim_next(db)
        if row is None:
            return False
        message_id, attempts = row.id, row.attempts
        outgoing = OutgoingEmail(to=row.to_address, subject=row.subject, text=row.body_text or "", html=row.body_html)
    try:
        provider_id = provider.send(outgoing)
    except EmailError as exc:
        with factory.begin() as db:
            row = db.get(EmailMessage, message_id)
            if row is None:
                return True
            if exc.permanent or attempts >= settings.email_max_attempts:
                _finish(row, "failed", str(exc))
                log.warning("email %s failed permanently after %d attempts: %s", message_id, attempts, exc)
            else:
                row.status, row.locked_at = "queued", None
                row.last_error = redact_text(str(exc))[:500]
                row.available_at = _now() + min(timedelta(seconds=30 * 2 ** (attempts - 1)), MAX_BACKOFF)
                log.info("email %s attempt %d failed, retrying: %s", message_id, attempts, exc)
        return True
    except Exception:
        log.exception("email provider crashed for message %s", message_id)
        with factory.begin() as db:
            row = db.get(EmailMessage, message_id)
            if row is not None:
                if attempts >= settings.email_max_attempts:
                    _finish(row, "failed", "Provider error")
                else:
                    row.status, row.locked_at = "queued", None
                    row.available_at = _now() + MAX_BACKOFF / 4
        return True
    with factory.begin() as db:
        row = db.get(EmailMessage, message_id)
        if row is not None:
            _finish(row, "sent")
            row.sent_at = _now()
            row.provider_message_id = provider_id[:200]
    return True


def housekeeping(db: Session) -> int:
    """Requeues messages whose mailer died mid-send and removes old finished records."""
    requeued = db.execute(
        update(EmailMessage)
        .where(EmailMessage.status == "sending", EmailMessage.locked_at < _now() - STALE_AFTER)
        .values(status="queued", locked_at=None)
    ).rowcount
    db.execute(
        delete(EmailMessage).where(
            EmailMessage.status.in_(("sent", "failed")), EmailMessage.created_at < _now() - RETENTION
        )
    )
    return requeued or 0
