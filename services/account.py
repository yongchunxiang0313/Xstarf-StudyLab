"""Account self-service for signed-in users: profile, sessions, security activity, export, and
deletion. Every function acts only on the authenticated user's own records."""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from infrastructure.database.models import Consent, SecurityEvent, User, UserSession
from services import audit, mail, notifications
from services.audit import Client
from services.backup import export_backup
from services.context import ServiceContext
from services.errors import Conflict, InvalidInput, NotFound
from services.identity import check_current_password, normalize_name, normalize_phone, normalize_username
from services.workspace import iso

EVENT_LIMIT = 50
DELETE_CONFIRMATION = "DELETE"


def _iso(value: datetime | None) -> str | None:
    return iso(value) if value else None


def profile_out(user: User) -> dict[str, Any]:
    return {
        "email": user.email,
        "username": user.username,
        "displayName": user.display_name,
        "phone": user.phone,
        "emailVerified": user.email_verified_at is not None,
        "createdAt": _iso(user.created_at),
        "passwordChangedAt": _iso(user.password_changed_at),
    }


def _user(ctx: ServiceContext) -> User:
    user = ctx.db.get(User, ctx.user_id)
    if user is None:
        raise NotFound("Account not found.")
    return user


def update_profile(ctx: ServiceContext, client: Client, full_name: str, username: str, phone: str | None) -> dict[str, Any]:
    user = _user(ctx)
    changes: dict[str, Any] = {
        "display_name": normalize_name(full_name),
        "username": normalize_username(username),
        "phone": normalize_phone(phone),
    }
    if changes["username"] != user.username and ctx.db.scalar(
        select(User.id).where(User.username == changes["username"], User.id != user.id)
    ):
        raise Conflict("This username is taken. Choose another one.")
    changed = [field for field, value in changes.items() if getattr(user, field) != value]
    for field in changed:
        setattr(user, field, changes[field])
    try:
        with ctx.db.begin_nested():
            ctx.db.flush()
    except IntegrityError as exc:
        raise Conflict("This username is taken. Choose another one.") from exc
    if changed:
        audit.record(ctx.db, "profile_updated", client, user_id=user.id, fields=changed)
    return profile_out(user)


def list_sessions(ctx: ServiceContext, current: uuid.UUID) -> list[dict[str, Any]]:
    rows = ctx.db.scalars(
        select(UserSession).where(UserSession.user_id == ctx.user_id).order_by(UserSession.last_seen_at.desc())
    )
    return [
        {
            "id": str(s.id),
            "current": s.id == current,
            "createdAt": _iso(s.created_at),
            "lastSeenAt": _iso(s.last_seen_at),
            "expiresAt": _iso(s.expires_at),
            "userAgent": s.user_agent,
            "ipAddress": s.ip_address,
        }
        for s in rows
    ]


def revoke_session(ctx: ServiceContext, client: Client, session_id: str) -> None:
    try:
        key = uuid.UUID(session_id)
    except ValueError as exc:
        raise NotFound("Session not found.") from exc
    removed = ctx.db.execute(
        delete(UserSession).where(UserSession.id == key, UserSession.user_id == ctx.user_id)
    ).rowcount
    if not removed:
        raise NotFound("Session not found.")
    audit.record(ctx.db, "session_revoked", client, user_id=ctx.user_id)


def revoke_other_sessions(ctx: ServiceContext, client: Client, current: uuid.UUID) -> int:
    removed = ctx.db.execute(
        delete(UserSession).where(UserSession.user_id == ctx.user_id, UserSession.id != current)
    ).rowcount or 0
    audit.record(ctx.db, "sessions_revoked", client, user_id=ctx.user_id, count=removed)
    return removed


def _events(ctx: ServiceContext, limit: int | None) -> list[dict[str, Any]]:
    query = (
        select(SecurityEvent)
        .where(SecurityEvent.user_id == ctx.user_id)
        .order_by(SecurityEvent.created_at.desc())
    )
    if limit:
        query = query.limit(limit)
    return [
        {"kind": e.kind, "createdAt": _iso(e.created_at), "ipAddress": e.ip_address, "userAgent": e.user_agent}
        for e in ctx.db.scalars(query)
    ]


def list_events(ctx: ServiceContext) -> list[dict[str, Any]]:
    return _events(ctx, EVENT_LIMIT)


def export_account(ctx: ServiceContext, client: Client, current: uuid.UUID) -> dict[str, Any]:
    """Everything stored about the account: profile, consents, sessions, security events, and the
    learning workspace (in the same format as the workspace export)."""
    user = _user(ctx)
    consents = ctx.db.scalars(select(Consent).where(Consent.user_id == user.id).order_by(Consent.accepted_at))
    audit.record(ctx.db, "account_exported", client, user_id=user.id)
    return {
        "format": "xstarf-studylab-account-export",
        "version": 1,
        "exportedAt": iso(datetime.now(timezone.utc)),
        "account": {**profile_out(user), "lastLoginAt": _iso(user.last_login_at)},
        "consents": [
            {"document": c.document, "version": c.version, "acceptedAt": _iso(c.accepted_at), "ipAddress": c.ip_address}
            for c in consents
        ],
        "sessions": list_sessions(ctx, current),
        "securityEvents": _events(ctx, None),
        "workspace": export_backup(ctx),
        "notIncluded": "Original uploaded files are not included; download them individually from Course Materials.",
    }


def delete_account(ctx: ServiceContext, client: Client, password: str, confirmation: str) -> None:
    """Permanently deletes the account and everything it owns. Stored files are removed after
    the transaction commits. A confirmation email is sent to the former address."""
    user = _user(ctx)
    check_current_password(ctx.db, user, password, client)
    if confirmation.strip() != DELETE_CONFIRMATION:
        raise InvalidInput(f"Type {DELETE_CONFIRMATION} to confirm.")
    email, name, prefix = user.email, user.display_name, str(user.id)
    mail.enqueue(ctx.db, ctx.settings, email, notifications.account_deleted(ctx.settings, name))
    audit.record(ctx.db, "account_deleted", client, subject=email)
    ctx.db.delete(user)
    ctx.db.flush()
    ctx.after_commit.append(lambda: ctx.storage.delete_prefix(prefix))
