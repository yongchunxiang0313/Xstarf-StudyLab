"""Accounts, credentials, email verification, password recovery, and server-side sessions.

- Passwords: Argon2id via argon2-cffi (library defaults, RFC 9106 low-memory profile).
- Sessions: 256-bit random tokens from ``secrets``; only their SHA-256 digest is stored, so a
  database leak does not expose usable session cookies. Sessions have idle and absolute expiry
  and are only issued to active accounts with a verified email address.
- Email tokens (verification, password reset, email change): 256-bit random, SHA-256 digest
  stored, expiring, and consumed atomically (``UPDATE … WHERE used_at IS NULL``) so they work
  once. Issuing a new token of the same purpose invalidates older ones.
- CSRF: each session has a random synchronizer token that state-changing requests must echo in
  the ``X-CSRF-Token`` header.
- Enumeration: registration, verification resend, and password reset answer identically
  whether or not an account exists; sign-in failures are indistinguishable.
- Throttling: sign-in failures per account and per client address (login_attempts); registration,
  email requests, and invalid tokens through security events (services.audit).

Extension points (not implemented): see docs/server-edition/identity.md — external identity
providers (Google OIDC) attach to ``complete_sign_in``; MFA/passkeys add a second step before
``issue_session``; phone verification would set a ``phone_verified_at`` column.
"""

import hashlib
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from infrastructure.config import Settings
from infrastructure.database.models import (
    PHONE_PATTERN,
    USERNAME_PATTERN,
    AccountToken,
    Consent,
    LoginAttempt,
    SecurityEvent,
    User,
    UserSession,
)
from services import audit, mail, notifications
from services.audit import Client
from services.errors import Conflict, Forbidden, InvalidInput, NotFound, RateLimited, Unauthorized

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))
MIN_PASSWORD = 10
MAX_PASSWORD = 256
TOUCH_INTERVAL = timedelta(minutes=5)
HOUR = timedelta(hours=1)
INVALID_LINK = "This link is invalid or has expired. Request a new one."
_USERNAME = re.compile(USERNAME_PATTERN)
_PHONE = re.compile(PHONE_PATTERN)
RESERVED_USERNAMES = frozenset(
    """abuse admin administrator api billing help info mail mailer noreply no_reply owner postmaster
    root security staff studylab support system webmaster www xstarf""".split()
)
COMMON_PASSWORDS = frozenset(
    """password123 password1234 1234567890 12345678910 qwertyuiop qwerty12345 iloveyou123
    letmein123 welcome123 admin12345 abcdefghij 0987654321 1q2w3e4r5t passw0rd123""".split()
)


class EmailNotVerified(Forbidden):
    code = "email_not_verified"


@dataclass(frozen=True)
class IssuedSession:
    token: str
    csrf_token: str
    session: UserSession


def _now() -> datetime:
    return datetime.now(timezone.utc)


def token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def password_matches(user: User | None, password: str) -> bool:
    """Constant-work check: unknown users are verified against a dummy hash."""
    try:
        ok = _hasher.verify(user.password_hash if user else _DUMMY_HASH, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        ok = False
    return ok and user is not None


# --- validation ---------------------------------------------------------------------------


def normalize_email(email: str) -> str:
    try:
        return validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        raise InvalidInput("Enter a valid email address.") from exc


def normalize_username(username: str) -> str:
    value = username.strip().lower()
    if not _USERNAME.match(value):
        raise InvalidInput(
            "Usernames are 3–30 characters: lowercase letters, digits, and underscores, starting with a letter or digit."
        )
    if value in RESERVED_USERNAMES:
        raise InvalidInput("This username is not available.")
    return value


def normalize_phone(phone: str | None) -> str | None:
    if phone is None or not phone.strip():
        return None
    value = re.sub(r"[\s().-]", "", phone.strip())
    if not _PHONE.match(value):
        raise InvalidInput("Enter the phone number in international format, for example +1 555 010 0199.")
    return value


def normalize_name(name: str) -> str:
    value = " ".join(name.split())
    if not 1 <= len(value) <= 100:
        raise InvalidInput("Enter your full name (up to 100 characters).")
    return value


def check_password_policy(password: str, email: str, username: str | None = None) -> None:
    if len(password) < MIN_PASSWORD:
        raise InvalidInput(f"Passwords must be at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise InvalidInput(f"Passwords must be at most {MAX_PASSWORD} characters.")
    lowered = password.strip().lower()
    if not lowered or lowered in (email.lower(), (username or "").lower(), email.split("@")[0].lower()):
        raise InvalidInput("Choose a password that is not your email address or username.")
    if lowered in COMMON_PASSWORDS or len(set(lowered)) < 4:
        raise InvalidInput("This password is too easy to guess. Choose a longer or less common one.")


def _user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def _user_by_identifier(db: Session, identifier: str) -> tuple[User | None, str]:
    """Finds an account by email address or username. Returns the user and the key used for
    per-account throttling (the account's email when found)."""
    value = identifier.strip()
    if "@" in value:
        try:
            key = normalize_email(value)
        except InvalidInput:
            key = value.lower()[:320]
        user = _user_by_email(db, key)
    else:
        key = value.lower()[:320]
        user = db.scalar(select(User).where(User.username == key))
    return user, (user.email if user else key)


# --- tokens -------------------------------------------------------------------------------


def _issue_token(db: Session, user: User, purpose: str, email: str, ttl: timedelta) -> str:
    db.execute(delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.purpose == purpose))
    token = secrets.token_urlsafe(32)
    db.add(AccountToken(user_id=user.id, purpose=purpose, token_hash=token_digest(token), email=email, expires_at=_now() + ttl))
    db.flush()
    return token


def _valid_token(db: Session, purpose: str, token: str) -> AccountToken | None:
    if not token or len(token) > 128:
        return None
    return db.scalar(
        select(AccountToken).where(
            AccountToken.token_hash == token_digest(token),
            AccountToken.purpose == purpose,
            AccountToken.used_at.is_(None),
            AccountToken.expires_at > _now(),
        )
    )


def _consume_token(db: Session, settings: Settings, client: Client, purpose: str, token: str) -> AccountToken:
    """Marks a token used exactly once. Invalid, expired, and used tokens are indistinguishable
    and count towards a per-address limit."""
    audit.throttle(
        db, ["token_rejected"], timedelta(minutes=15), settings.token_failure_ip_limit,
        "Too many invalid links from this network. Try again later.", ip=client.ip,
    )
    row = _valid_token(db, purpose, token)
    if row is not None:
        consumed = db.execute(
            update(AccountToken)
            .where(AccountToken.id == row.id, AccountToken.used_at.is_(None))
            .values(used_at=_now())
            .returning(AccountToken.id)
        ).first()
        if consumed is not None:
            db.refresh(row)
            return row
    audit.record(db, "token_rejected", client, purpose=purpose)
    raise InvalidInput(INVALID_LINK)


def _send_verification(db: Session, settings: Settings, user: User) -> None:
    token = _issue_token(db, user, "verify_email", user.email, timedelta(hours=settings.email_verification_hours))
    mail.enqueue(db, settings, user.email, notifications.verify_email(settings, user.display_name, token), user.id)


# --- accounts -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Registration:
    email: str
    username: str
    password: str
    full_name: str
    phone: str | None = None
    accept_terms: bool = False


def register(db: Session, settings: Settings, client: Client, form: Registration) -> None:
    """Self-service registration. Answers the same way whether or not the email address already
    has an account; the address owner is told by email instead. Usernames are public sign-in
    names, so a taken username is reported."""
    if settings.registration_mode != "open":
        raise Forbidden("Registration is closed on this server.")
    if not form.accept_terms:
        raise InvalidInput("Accept the Terms of Service and Privacy Notice to create an account.")
    email = normalize_email(form.email)
    username = normalize_username(form.username)
    full_name = normalize_name(form.full_name)
    phone = normalize_phone(form.phone)
    check_password_policy(form.password, email, username)
    busy = "Too many accounts were created from this network. Try again later."
    audit.throttle(db, ["registration_requested"], HOUR, settings.registration_ip_hourly_limit, busy, ip=client.ip)
    audit.throttle(
        db, ["registration_requested"], HOUR, settings.registration_hourly_limit,
        "Registration is temporarily unavailable. Try again later.",
    )
    audit.record(db, "registration_requested", client, subject=email)
    if db.scalar(select(User.id).where(User.username == username)):
        raise Conflict("This username is taken. Choose another one.")

    password_hash = hash_password(form.password)
    existing = _user_by_email(db, email)
    if existing is not None:
        if existing.is_active and existing.email_verified_at is None:
            _send_verification(db, settings, existing)
        elif existing.is_active:
            mail.enqueue(db, settings, email, notifications.account_exists(settings, existing.display_name), existing.id)
        audit.record(db, "registration_existing_email", client, user_id=existing.id)
        return

    user = User(email=email, username=username, password_hash=password_hash, display_name=full_name, phone=phone)
    try:
        with db.begin_nested():
            db.add(user)
            db.flush()
    except IntegrityError as exc:
        detail = str(getattr(exc, "orig", exc)).lower()
        if "username" in detail:
            raise Conflict("This username is taken. Choose another one.") from exc
        # The email was inserted concurrently. Answer as if it had already existed.
        owner = _user_by_email(db, email)
        if owner is not None and owner.is_active:
            if owner.email_verified_at is None:
                _send_verification(db, settings, owner)
            else:
                mail.enqueue(db, settings, email, notifications.account_exists(settings, owner.display_name), owner.id)
        return
    for document, version in (("terms", settings.terms_version), ("privacy", settings.privacy_version)):
        db.add(Consent(user_id=user.id, document=document, version=version, ip_address=client.ip[:64], user_agent=client.user_agent[:300]))
    audit.record(db, "account_registered", client, user_id=user.id)
    _send_verification(db, settings, user)


def create_user(
    db: Session, email: str, password: str, display_name: str = "", username: str | None = None
) -> User:
    """Operator-created account (CLI). The operator vouches for the address, so it is verified."""
    normalized = normalize_email(email)
    name = normalize_username(username) if username else None
    check_password_policy(password, normalized, name)
    if _user_by_email(db, normalized):
        raise Conflict("An account with this email already exists.")
    if name and db.scalar(select(User.id).where(User.username == name)):
        raise Conflict("This username is taken.")
    now = _now()
    user = User(
        email=normalized,
        username=name,
        password_hash=hash_password(password),
        display_name=" ".join(display_name.split())[:100],
        email_verified_at=now,
        password_changed_at=now,
    )
    db.add(user)
    db.flush()
    audit.record(db, "account_created_by_operator", Client(), user_id=user.id)
    return user


def set_password_by_operator(db: Session, settings: Settings, email: str, password: str) -> User:
    """Replaces the password of an existing account when a reset email cannot be delivered.

    The password is stored as an Argon2id hash and is not returned. Every session is signed out.
    A password-changed notice is queued only when email delivery is already configured; the
    notice does not contain the new password.
    """
    user = _user_by_email(db, normalize_email(email))
    if user is None:
        raise NotFound("No such user.")
    check_password_policy(password, user.email, user.username)
    _set_password(db, user, password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.execute(delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.purpose == "reset_password"))
    audit.record(db, "password_set_by_operator", Client(user_agent="api.cli"), user_id=user.id)
    if settings.email_enabled:
        mail.enqueue(db, settings, user.email, notifications.password_changed(settings, user.display_name), user.id)
    return user


def verify_email(db: Session, settings: Settings, client: Client, token: str) -> None:
    row = _consume_token(db, settings, client, "verify_email", token)
    user = db.get(User, row.user_id)
    if user is None or not user.is_active or user.email != row.email:
        audit.record(db, "token_rejected", client, purpose="verify_email")
        raise InvalidInput(INVALID_LINK)
    if user.email_verified_at is None:
        user.email_verified_at = _now()
    audit.record(db, "email_verified", client, user_id=user.id)


def _email_request_throttle(db: Session, settings: Settings, client: Client, kind: str, subject: str) -> None:
    busy = "Too many requests. Wait a while before asking for another email."
    audit.throttle(db, [kind], HOUR, settings.email_request_ip_hourly_limit, busy, ip=client.ip)
    audit.throttle(db, [kind], HOUR, settings.email_request_hourly_limit, busy, subject=subject)


def resend_verification(db: Session, settings: Settings, client: Client, email: str) -> None:
    normalized = normalize_email(email)
    _email_request_throttle(db, settings, client, "verification_resend_requested", normalized)
    audit.record(db, "verification_resend_requested", client, subject=normalized)
    user = _user_by_email(db, normalized)
    if user is not None and user.is_active and user.email_verified_at is None:
        _send_verification(db, settings, user)


def request_password_reset(db: Session, settings: Settings, client: Client, identifier: str) -> None:
    user, key = _user_by_identifier(db, identifier)
    _email_request_throttle(db, settings, client, "password_reset_requested", key)
    audit.record(db, "password_reset_requested", client, subject=key, user_id=user.id if user else None)
    if user is None or not user.is_active or not settings.email_enabled:
        return
    token = _issue_token(db, user, "reset_password", user.email, timedelta(minutes=settings.password_reset_minutes))
    mail.enqueue(db, settings, user.email, notifications.reset_password(settings, user.display_name, token), user.id)


def reset_password(db: Session, settings: Settings, client: Client, token: str, new_password: str) -> None:
    """Sets a new password from a reset link, verifies the address it was sent to, and signs the
    account out everywhere."""
    pending = _valid_token(db, "reset_password", token)
    user = db.get(User, pending.user_id) if pending else None
    if user is not None:
        check_password_policy(new_password, user.email, user.username)
    row = _consume_token(db, settings, client, "reset_password", token)
    user = db.get(User, row.user_id)
    if user is None or not user.is_active or user.email != row.email:
        audit.record(db, "token_rejected", client, purpose="reset_password")
        raise InvalidInput(INVALID_LINK)
    check_password_policy(new_password, user.email, user.username)
    _set_password(db, user, new_password)
    if user.email_verified_at is None:
        user.email_verified_at = _now()
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.execute(delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.purpose == "reset_password"))
    audit.record(db, "password_reset_completed", client, user_id=user.id)
    mail.enqueue(db, settings, user.email, notifications.password_changed(settings, user.display_name), user.id)


def _set_password(db: Session, user: User, password: str) -> None:
    user.password_hash = hash_password(password)
    user.password_changed_at = _now()


def authenticate(db: Session, settings: Settings, identifier: str, password: str, client: Client) -> User:
    """Checks credentials (email address or username). Failed attempts are recorded before the
    error is raised; the caller must commit them."""
    user, key = _user_by_identifier(db, identifier)
    window_start = _now() - timedelta(minutes=settings.login_failure_window_minutes)
    failures = select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.succeeded.is_(False), LoginAttempt.created_at >= window_start
    )
    by_account = db.scalar(failures.where(LoginAttempt.email == key)) or 0
    by_ip = db.scalar(failures.where(LoginAttempt.ip_address == client.ip[:64])) or 0
    if by_account >= settings.login_failure_limit or by_ip >= settings.login_failure_limit * 5:
        raise RateLimited("Too many failed sign-in attempts. Try again later.")

    ok = password_matches(user, password) and user is not None and user.is_active
    db.add(LoginAttempt(email=key, ip_address=client.ip[:64], succeeded=ok))
    if not ok or user is None:
        if user is not None:
            audit.record(db, "login_failed", client, user_id=user.id)
        db.flush()
        raise Unauthorized("Incorrect email, username, or password.")
    if user.email_verified_at is None:
        audit.record(db, "login_blocked_unverified", client, user_id=user.id)
        raise EmailNotVerified("Verify your email address before signing in. Check your inbox for the link.")
    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


def complete_sign_in(db: Session, settings: Settings, user: User, client: Client) -> "IssuedSession":
    """Final sign-in step after all factors are satisfied."""
    user.last_login_at = _now()
    audit.record(db, "login_succeeded", client, user_id=user.id)
    return issue_session(db, settings, user, client.user_agent, client.ip)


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
    if user is None or not user.is_active or user.email_verified_at is None:
        return None
    if now - session.last_seen_at > TOUCH_INTERVAL:
        session.last_seen_at = now
    return user, session


def csrf_matches(session: UserSession, presented: str | None) -> bool:
    return bool(presented) and secrets.compare_digest(session.csrf_token, presented or "")


def revoke_session(db: Session, session_id: uuid.UUID) -> None:
    db.execute(delete(UserSession).where(UserSession.id == session_id))


def check_current_password(db: Session, user: User, password: str, client: Client) -> None:
    """Re-authentication for sensitive account changes, limited to 10 failures per 15 minutes."""
    audit.throttle(
        db, ["password_check_failed"], timedelta(minutes=15), 10,
        "Too many incorrect passwords. Try again later.", user_id=user.id,
    )
    if not password_matches(user, password):
        audit.record(db, "password_check_failed", client, user_id=user.id)
        raise Unauthorized("Your current password is incorrect.")


def change_password(
    db: Session, settings: Settings, client: Client, user: User, current: str, new: str, keep_session_id: uuid.UUID
) -> None:
    check_current_password(db, user, current, client)
    check_password_policy(new, user.email, user.username)
    _set_password(db, user, new)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != keep_session_id))
    db.execute(delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.purpose == "reset_password"))
    audit.record(db, "password_changed", client, user_id=user.id)
    mail.enqueue(db, settings, user.email, notifications.password_changed(settings, user.display_name), user.id)


def request_email_change(db: Session, settings: Settings, client: Client, user: User, new_email: str, password: str) -> None:
    check_current_password(db, user, password, client)
    if not settings.email_enabled:
        raise Forbidden("Email delivery is not configured on this server, so the address cannot be changed.")
    address = normalize_email(new_email)
    if address == user.email:
        raise InvalidInput("This is already your email address.")
    _email_request_throttle(db, settings, client, "email_change_requested", user.email)
    audit.record(db, "email_change_requested", client, user_id=user.id, subject=user.email)
    owner = _user_by_email(db, address)
    if owner is not None:
        mail.enqueue(db, settings, address, notifications.account_exists(settings, owner.display_name), owner.id)
        return
    token = _issue_token(db, user, "change_email", address, timedelta(hours=settings.email_change_hours))
    mail.enqueue(db, settings, address, notifications.confirm_email_change(settings, user.display_name, token), user.id)
    mail.enqueue(db, settings, user.email, notifications.email_change_requested(settings, user.display_name), user.id)


def confirm_email_change(db: Session, settings: Settings, client: Client, token: str) -> None:
    row = _consume_token(db, settings, client, "change_email", token)
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        audit.record(db, "token_rejected", client, purpose="change_email")
        raise InvalidInput(INVALID_LINK)
    if _user_by_email(db, row.email) is not None:
        raise Conflict("This email address is already used by another account.")
    previous = user.email
    user.email = row.email
    user.email_verified_at = _now()
    db.execute(delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.purpose != "change_email"))
    audit.record(db, "email_changed", client, user_id=user.id)
    mail.enqueue(db, settings, previous, notifications.email_changed(settings, user.display_name, row.email), user.id)


def purge_expired(db: Session, settings: Settings) -> None:
    now = _now()
    db.execute(delete(UserSession).where(UserSession.expires_at <= now))
    db.execute(
        delete(UserSession).where(
            UserSession.last_seen_at <= now - timedelta(hours=settings.session_idle_hours)
        )
    )
    db.execute(delete(LoginAttempt).where(LoginAttempt.created_at <= now - timedelta(days=7)))
    db.execute(delete(AccountToken).where(AccountToken.expires_at <= now - timedelta(days=1)))
    db.execute(
        delete(SecurityEvent).where(
            SecurityEvent.created_at <= now - timedelta(days=settings.security_event_retention_days)
        )
    )
    # Never-verified accounts cannot sign in and hold no data; removing them frees the address.
    db.execute(
        delete(User).where(
            User.email_verified_at.is_(None),
            User.created_at <= now - timedelta(days=settings.unverified_account_days),
        )
    )
