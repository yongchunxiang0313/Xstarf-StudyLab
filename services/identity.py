"""Accounts, password verification, and server-side sessions.

- Passwords: Argon2id via argon2-cffi (library defaults, RFC 9106 low-memory profile).
- Sessions: 256-bit random tokens from ``secrets``; only their SHA-256 digest is stored, so a
  database leak does not expose usable session cookies. Sessions have idle and absolute expiry.
- CSRF: each session has a random synchronizer token that state-changing requests must echo in
  the ``X-CSRF-Token`` header.
- Login throttling: failed attempts are counted per email and per client address.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from infrastructure.config import Settings
from infrastructure.database.models import LoginAttempt, User, UserSession
from services.errors import Conflict, Forbidden, InvalidInput, RateLimited, Unauthorized

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))
MIN_PASSWORD = 10
MAX_PASSWORD = 256
TOUCH_INTERVAL = timedelta(minutes=5)


@dataclass(frozen=True)
class IssuedSession:
    token: str
    csrf_token: str
    session: UserSession


def _now() -> datetime:
    return datetime.now(timezone.utc)


def token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def normalize_email(email: str) -> str:
    try:
        return validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        raise InvalidInput("Enter a valid email address.") from exc


def check_password_policy(password: str, email: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise InvalidInput(f"Passwords must be at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise InvalidInput(f"Passwords must be at most {MAX_PASSWORD} characters.")
    if not password.strip() or password.strip().lower() == email.lower():
        raise InvalidInput("Choose a password that is not your email address.")


def register(db: Session, settings: Settings, email: str, password: str, display_name: str) -> User:
    if settings.registration_mode != "open":
        raise Forbidden("Registration is closed on this server.")
    return create_user(db, email, password, display_name)


def create_user(db: Session, email: str, password: str, display_name: str = "") -> User:
    normalized = normalize_email(email)
    check_password_policy(password, normalized)
    if db.scalar(select(User.id).where(User.email == normalized)):
        raise Conflict("An account with this email already exists.")
    user = User(
        email=normalized,
        password_hash=_hasher.hash(password),
        display_name=display_name.strip()[:100],
    )
    db.add(user)
    db.flush()
    return user


def authenticate(db: Session, settings: Settings, email: str, password: str, ip: str) -> User:
    try:
        normalized = normalize_email(email)
    except InvalidInput:
        normalized = email.strip().lower()[:320]
    window_start = _now() - timedelta(minutes=settings.login_failure_window_minutes)
    failures = select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.succeeded.is_(False), LoginAttempt.created_at >= window_start
    )
    by_email = db.scalar(failures.where(LoginAttempt.email == normalized)) or 0
    by_ip = db.scalar(failures.where(LoginAttempt.ip_address == ip)) or 0
    if by_email >= settings.login_failure_limit or by_ip >= settings.login_failure_limit * 5:
        raise RateLimited("Too many failed sign-in attempts. Try again later.")

    user = db.scalar(select(User).where(User.email == normalized))
    ok = False
    try:
        ok = _hasher.verify(user.password_hash if user else _DUMMY_HASH, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        ok = False
    ok = ok and user is not None and user.is_active
    db.add(LoginAttempt(email=normalized, ip_address=ip[:64], succeeded=ok))
    if not ok or user is None:
        db.flush()
        raise Unauthorized("Incorrect email or password.")
    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = _hasher.hash(password)
    return user


def issue_session(db: Session, settings: Settings, user: User, user_agent: str, ip: str) -> IssuedSession:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    now = _now()
    session = UserSession(
        user_id=user.id,
        token_hash=token_digest(token),
        csrf_token=csrf,
        last_seen_at=now,
        expires_at=now + timedelta(hours=settings.session_absolute_hours),
        user_agent=user_agent[:300],
        ip_address=ip[:64],
    )
    db.add(session)
    db.flush()
    return IssuedSession(token=token, csrf_token=csrf, session=session)


def resolve_session(db: Session, settings: Settings, token: str) -> tuple[User, UserSession] | None:
    if not token or len(token) > 128:
        return None
    session = db.scalar(select(UserSession).where(UserSession.token_hash == token_digest(token)))
    if session is None:
        return None
    now = _now()
    idle_limit = session.last_seen_at + timedelta(hours=settings.session_idle_hours)
    if session.expires_at <= now or idle_limit <= now:
        db.delete(session)
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    if now - session.last_seen_at > TOUCH_INTERVAL:
        session.last_seen_at = now
    return user, session


def csrf_matches(session: UserSession, presented: str | None) -> bool:
    return bool(presented) and secrets.compare_digest(session.csrf_token, presented or "")


def revoke_session(db: Session, session_id: uuid.UUID) -> None:
    db.execute(delete(UserSession).where(UserSession.id == session_id))


def change_password(
    db: Session, user: User, current: str, new: str, keep_session_id: uuid.UUID
) -> None:
    try:
        _hasher.verify(user.password_hash, current)
    except (VerifyMismatchError, VerificationError, InvalidHashError) as exc:
        raise Unauthorized("Your current password is incorrect.") from exc
    check_password_policy(new, user.email)
    user.password_hash = _hasher.hash(new)
    db.execute(
        delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != keep_session_id)
    )


def purge_expired(db: Session, settings: Settings) -> None:
    now = _now()
    db.execute(delete(UserSession).where(UserSession.expires_at <= now))
    db.execute(
        delete(UserSession).where(
            UserSession.last_seen_at <= now - timedelta(hours=settings.session_idle_hours)
        )
    )
    db.execute(delete(LoginAttempt).where(LoginAttempt.created_at <= now - timedelta(days=7)))
