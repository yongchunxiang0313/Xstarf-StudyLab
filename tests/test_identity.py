"""Account lifecycle: registration, verification, recovery, profile, sessions, deletion, export."""

import hashlib
import logging
import smtplib
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update

from api.main import create_app
from infrastructure.config import Settings, get_settings
from infrastructure.database.models import AccountToken, Consent, Course, EmailMessage, SecurityEvent, User, UserSession
from infrastructure.database.session import get_sessionmaker, session_scope
from infrastructure.email import EmailError, OutgoingEmail
from infrastructure.email.capture import MemoryProvider
from infrastructure.email.smtp import SmtpProvider
from services import audit, identity, mail
from tests.conftest import PASSWORD, deliver_mail, last_token

NEW_PASSWORD = "a different passphrase 42"


def form(**overrides: Any) -> dict[str, Any]:
    body = {
        "displayName": "Dana Example",
        "username": "dana",
        "email": "dana@example.com",
        "password": PASSWORD,
        "acceptTerms": True,
    }
    body.update(overrides)
    return body


def login(client: TestClient, identifier: str, password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return client.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})


def user_row(email: str) -> User | None:
    with session_scope() as db:
        return db.scalar(select(User).where(User.email == email))


def events(kind: str) -> int:
    with session_scope() as db:
        return db.scalar(select(func.count()).select_from(SecurityEvent).where(SecurityEvent.kind == kind)) or 0


def app_with(**overrides: Any):  # type: ignore[no-untyped-def]
    custom = create_app()
    settings = get_settings().model_copy(update=overrides)
    custom.dependency_overrides[get_settings] = lambda: settings
    return custom


# --- registration and verification ----------------------------------------------------------


def test_complete_user_journey(app) -> None:
    client = TestClient(app)
    assert client.get("/api/v1/auth/config").json()["registrationOpen"] is True
    response = client.post("/api/v1/auth/register", json=form(phone="+1 (555) 010-0199"))
    assert response.status_code == 202
    assert "set-cookie" not in response.headers
    row = user_row("dana@example.com")
    assert row is not None and row.email_verified_at is None and row.phone == "+15550100199"

    blocked = login(client, "dana")
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "email_not_verified"
    assert client.get("/api/v1/workspace").status_code == 401

    token = last_token("dana@example.com", "/verify-email")
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 204

    signed_in = login(client, "DANA")  # username, case-insensitive
    assert signed_in.status_code == 200
    csrf = signed_in.json()["csrfToken"]
    assert signed_in.json()["user"]["username"] == "dana"
    assert client.get("/api/v1/workspace").status_code == 200
    assert client.post("/api/v1/courses", json={"name": "Algorithms"}, headers={"X-CSRF-Token": csrf}).status_code == 201

    other_device = TestClient(app)
    assert login(other_device, "dana@example.com").status_code == 200
    assert client.post("/api/v1/auth/password-reset", json={"identifier": "dana@example.com"}).status_code == 202
    reset = last_token("dana@example.com", "/reset-password")
    confirm = client.post("/api/v1/auth/password-reset/confirm", json={"token": reset, "newPassword": NEW_PASSWORD})
    assert confirm.status_code == 204
    assert client.get("/api/v1/workspace").status_code == 401  # every session revoked
    assert other_device.get("/api/v1/workspace").status_code == 401
    assert login(client, "dana", PASSWORD).status_code == 401

    again = login(client, "dana", NEW_PASSWORD)
    assert again.status_code == 200
    csrf = again.json()["csrfToken"]
    profile = client.put(
        "/api/v1/account/profile",
        json={"displayName": "Dana Q. Example", "username": "dana_q", "phone": ""},
        headers={"X-CSRF-Token": csrf},
    )
    assert profile.status_code == 200
    assert profile.json() | {"createdAt": None, "passwordChangedAt": None} == {
        "email": "dana@example.com",
        "username": "dana_q",
        "displayName": "Dana Q. Example",
        "phone": None,
        "emailVerified": True,
        "createdAt": None,
        "passwordChangedAt": None,
    }
    assert [c["name"] for c in client.get("/api/v1/courses").json()] == ["Algorithms"]
    kinds = [e["kind"] for e in client.get("/api/v1/account/events").json()]
    for kind in ("account_registered", "email_verified", "password_reset_completed", "login_succeeded", "profile_updated"):
        assert kind in kinds
    sent = {m.subject.split(" · ")[0] for m in deliver_mail()}
    assert {"Verify your email address", "Reset your password", "Your password was changed"} <= sent


def test_registration_records_consent_and_requires_it(app) -> None:
    client = TestClient(app)
    refused = client.post("/api/v1/auth/register", json=form(acceptTerms=False))
    assert refused.status_code == 422 and "Terms" in refused.json()["error"]["message"]
    assert client.post("/api/v1/auth/register", json=form()).status_code == 202
    with session_scope() as db:
        rows = db.scalars(select(Consent)).all()
        assert sorted((c.document, c.version) for c in rows) == [
            ("privacy", get_settings().privacy_version),
            ("terms", get_settings().terms_version),
        ]


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"email": "not-an-email"}, "valid email"),
        ({"username": "ab"}, "Usernames"),
        ({"username": "Has Space"}, "Usernames"),
        ({"username": "admin"}, "not available"),
        ({"displayName": "  "}, "full name"),
        ({"phone": "555-0199"}, "international"),
        ({"password": "short"}, "at least 10"),
        ({"password": "password123"}, "easy to guess"),
        ({"password": "dana@example.com"}, "not your email"),
        ({"password": "aaaaaaaaaaaa"}, "easy to guess"),
    ],
)
def test_invalid_registrations_rejected(app, overrides, fragment) -> None:
    response = TestClient(app).post("/api/v1/auth/register", json=form(**overrides))
    assert response.status_code == 422
    assert fragment in response.json()["error"]["message"]
    assert user_row("dana@example.com") is None


def test_duplicate_email_is_not_disclosed(app, alice) -> None:
    client = TestClient(app)
    fresh = client.post("/api/v1/auth/register", json=form())
    taken = client.post("/api/v1/auth/register", json=form(email="ALICE@example.com", username="alice2"))
    assert fresh.status_code == taken.status_code == 202
    assert fresh.json() == taken.json()
    with session_scope() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.email == "alice@example.com")) == 1
        assert db.scalar(select(User.username).where(User.email == "alice@example.com")) == "alice"
    sent = [m for m in deliver_mail() if m.to == "alice@example.com"]
    assert len(sent) == 1 and "already have an account" in sent[0].subject


def test_duplicate_unverified_email_resends_verification(app) -> None:
    client = TestClient(app)
    assert client.post("/api/v1/auth/register", json=form()).status_code == 202
    first = last_token("dana@example.com", "/verify-email")
    assert client.post("/api/v1/auth/register", json=form(username="dana2")).status_code == 202
    second = last_token("dana@example.com", "/verify-email")
    assert first != second
    assert client.post("/api/v1/auth/verify-email", json={"token": first}).status_code == 422  # superseded
    assert client.post("/api/v1/auth/verify-email", json={"token": second}).status_code == 204
    assert user_row("dana@example.com").username == "dana"  # type: ignore[union-attr]


def test_taken_username_is_reported(app, alice) -> None:
    response = TestClient(app).post("/api/v1/auth/register", json=form(username="ALICE"))
    assert response.status_code == 409


def test_verification_tokens_are_single_use_hashed_and_expire(app) -> None:
    client = TestClient(app)
    client.post("/api/v1/auth/register", json=form())
    token = last_token("dana@example.com", "/verify-email")
    with session_scope() as db:
        row = db.scalar(select(AccountToken))
        assert row.token_hash == hashlib.sha256(token.encode()).digest()
        dump = db.execute(text("SELECT string_agg(t::text, '') FROM account_tokens t")).scalar()
        assert token not in dump
        assert db.scalar(select(func.count()).select_from(EmailMessage).where(EmailMessage.body_text.is_not(None))) == 0
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 204
    replay = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert replay.status_code == 422 and "invalid or has expired" in replay.json()["error"]["message"]

    client.post("/api/v1/auth/password-reset", json={"identifier": "dana"})
    reset = last_token("dana@example.com", "/reset-password")
    with session_scope() as db:
        db.execute(update(AccountToken).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
    expired = client.post("/api/v1/auth/password-reset/confirm", json={"token": reset, "newPassword": NEW_PASSWORD})
    assert expired.status_code == 422
    assert login(client, "dana", PASSWORD).status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": "forged"}).status_code == 422


def test_resend_and_reset_requests_do_not_reveal_accounts(app, alice) -> None:
    client = TestClient(app)
    client.post("/api/v1/auth/register", json=form())
    deliver_mail()
    before = len(MemoryProvider.sent)
    responses = [
        client.post("/api/v1/auth/resend-verification", json={"email": "dana@example.com"}),
        client.post("/api/v1/auth/resend-verification", json={"email": "nobody@example.com"}),
        client.post("/api/v1/auth/resend-verification", json={"email": "alice@example.com"}),  # already verified
        client.post("/api/v1/auth/password-reset", json={"identifier": "alice"}),
        client.post("/api/v1/auth/password-reset", json={"identifier": "nobody@example.com"}),
    ]
    assert {r.status_code for r in responses} == {202}
    assert len({r.text for r in responses}) == 1
    recipients = [m.to for m in deliver_mail()[before:]]
    assert sorted(recipients) == ["alice@example.com", "dana@example.com"]


def test_unverified_or_disabled_accounts_have_no_session_access(alice) -> None:
    with session_scope() as db:
        db.execute(update(User).where(User.email == alice.email).values(email_verified_at=None))
    assert alice.get("/api/v1/auth/me").status_code == 401
    assert alice.get("/api/v1/workspace").status_code == 401


# --- rate limiting --------------------------------------------------------------------------


def test_registration_is_rate_limited_per_address() -> None:
    client = TestClient(app_with(registration_ip_hourly_limit=2))
    assert client.post("/api/v1/auth/register", json=form()).status_code == 202
    assert client.post("/api/v1/auth/register", json=form(email="e@example.com", username="eve1")).status_code == 202
    blocked = client.post("/api/v1/auth/register", json=form(email="f@example.com", username="fay1"))
    assert blocked.status_code == 429
    assert user_row("f@example.com") is None


def test_email_requests_are_rate_limited_per_address(app, alice) -> None:
    client = TestClient(app)
    limit = get_settings().email_request_hourly_limit
    for _ in range(limit):
        assert client.post("/api/v1/auth/password-reset", json={"identifier": "alice@example.com"}).status_code == 202
    assert client.post("/api/v1/auth/password-reset", json={"identifier": "alice"}).status_code == 429
    assert client.post("/api/v1/auth/password-reset", json={"identifier": "nobody@example.com"}).status_code == 202


def test_invalid_tokens_are_rate_limited_per_address() -> None:
    client = TestClient(app_with(token_failure_ip_limit=3))
    for _ in range(3):
        assert client.post("/api/v1/auth/verify-email", json={"token": "guess"}).status_code == 422
    assert client.post("/api/v1/auth/verify-email", json={"token": "guess"}).status_code == 429
    assert events("token_rejected") == 3


def test_recipient_hourly_cap_limits_mail_bombing(app, alice) -> None:
    settings = get_settings()
    with session_scope() as db:
        user = db.scalar(select(User).where(User.email == alice.email))
        for _ in range(settings.email_recipient_hourly_limit + 3):
            identity._send_verification(db, settings, user)  # noqa: SLF001
    assert len([m for m in deliver_mail() if m.to == alice.email]) == settings.email_recipient_hourly_limit


def test_sign_in_with_username_shares_the_account_throttle(app, alice) -> None:
    client = TestClient(app)
    limit = get_settings().login_failure_limit
    for i in range(limit):
        assert login(client, "alice" if i % 2 else "alice@example.com", "wrong password!").status_code == 401
    assert login(client, "alice").status_code == 429


# --- signed-in account management -------------------------------------------------------------


def test_password_change_notifies_and_keeps_current_session(app, alice) -> None:
    other = TestClient(app)
    assert login(other, "alice").status_code == 200
    changed = alice.post("/api/v1/auth/password", json={"currentPassword": PASSWORD, "newPassword": NEW_PASSWORD})
    assert changed.status_code == 204
    assert alice.get("/api/v1/auth/me").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401
    assert any(m.to == alice.email and "password was changed" in m.subject for m in deliver_mail())


def test_wrong_current_password_is_recorded_and_limited(alice) -> None:
    for _ in range(10):
        response = alice.post("/api/v1/auth/password", json={"currentPassword": "not my password", "newPassword": NEW_PASSWORD})
        assert response.status_code == 401
    assert events("password_check_failed") == 10
    blocked = alice.post("/api/v1/auth/password", json={"currentPassword": PASSWORD, "newPassword": NEW_PASSWORD})
    assert blocked.status_code == 429


def test_email_change_requires_confirmation_from_new_address(app, alice, bob) -> None:
    wrong = alice.post("/api/v1/account/email", json={"newEmail": "alice@new.example", "password": "nope nope nope"})
    assert wrong.status_code == 401
    requested = alice.post("/api/v1/account/email", json={"newEmail": "alice@new.example", "password": PASSWORD})
    assert requested.status_code == 202
    assert user_row("alice@example.com") is not None  # unchanged until confirmed
    token = last_token("alice@new.example", "/confirm-email")
    assert any(m.to == "alice@example.com" and "Email change requested" in m.subject for m in deliver_mail())
    assert TestClient(app).post("/api/v1/auth/email-change/confirm", json={"token": token}).status_code == 204
    assert user_row("alice@example.com") is None
    assert login(TestClient(app), "alice@new.example").status_code == 200
    assert any(m.to == "alice@example.com" and "email address was changed" in m.subject for m in deliver_mail())

    taken = bob.post("/api/v1/account/email", json={"newEmail": "alice@new.example", "password": PASSWORD})
    assert taken.status_code == 202  # same answer; the owner of the address is told instead
    assert user_row("bob@example.com") is not None
    with session_scope() as db:
        assert db.scalar(select(func.count()).select_from(AccountToken).where(AccountToken.purpose == "change_email", AccountToken.used_at.is_(None))) == 0


def test_profile_username_must_be_unique(alice, bob) -> None:
    clash = bob.put("/api/v1/account/profile", json={"displayName": "Bob", "username": "alice", "phone": None})
    assert clash.status_code == 409
    ok = bob.put("/api/v1/account/profile", json={"displayName": "Bob B", "username": "bob_b", "phone": "+44 20 7946 0958"})
    assert ok.status_code == 200 and ok.json()["phone"] == "+442079460958"


def test_session_management_is_scoped_to_the_account(app, alice, bob) -> None:
    second = TestClient(app)
    assert login(second, "alice").status_code == 200
    sessions = alice.get("/api/v1/account/sessions").json()
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    other_id = next(s["id"] for s in sessions if not s["current"])
    bob_session = bob.get("/api/v1/account/sessions").json()[0]["id"]
    assert alice.delete(f"/api/v1/account/sessions/{bob_session}").status_code == 404
    assert bob.get("/api/v1/auth/me").status_code == 200
    assert alice.delete(f"/api/v1/account/sessions/{other_id}").status_code == 204
    assert second.get("/api/v1/auth/me").status_code == 401
    assert login(second, "alice").status_code == 200
    assert alice.post("/api/v1/account/sessions/revoke-others").json() == {"revoked": 1}
    assert second.get("/api/v1/auth/me").status_code == 401


def test_account_export_contains_account_data_without_secrets(alice) -> None:
    alice.course("Graphs")
    response = alice.get("/api/v1/account/export")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    data = response.json()
    assert data["account"]["email"] == alice.email and data["account"]["username"] == "alice"
    assert [c["name"] for c in data["workspace"]["courses"]] == ["Graphs"]
    assert data["sessions"] and data["securityEvents"]
    raw = response.text.lower()
    assert "argon2" not in raw and "password_hash" not in raw and "csrf" not in raw


def test_account_deletion_removes_everything(app, alice, bob) -> None:
    course = alice.course()
    upload = alice.post(
        f"/api/v1/courses/{course}/materials/upload?filename=notes.txt", content=b"Term: definition\n",
        headers={"Content-Type": "application/octet-stream"},
    )
    assert upload.status_code == 201, upload.text
    storage = get_settings().storage_root
    alice_id = str(user_row(alice.email).id)  # type: ignore[union-attr]
    assert any((storage / alice_id).rglob("*"))
    bob.course("Bob's course")

    assert alice.post("/api/v1/account/delete", json={"password": "wrong password!", "confirmation": "DELETE"}).status_code == 401
    assert alice.post("/api/v1/account/delete", json={"password": PASSWORD, "confirmation": "delete it"}).status_code == 422
    assert user_row(alice.email) is not None
    deleted = alice.post("/api/v1/account/delete", json={"password": PASSWORD, "confirmation": "DELETE"})
    assert deleted.status_code == 204
    assert user_row(alice.email) is None
    assert not (storage / alice_id).exists()
    assert alice.get("/api/v1/auth/me").status_code == 401
    assert login(TestClient(app), "alice").status_code == 401
    with session_scope() as db:
        assert db.scalar(select(func.count()).select_from(Course)) == 1  # bob's course remains
        assert db.scalar(select(func.count()).select_from(UserSession).where(UserSession.user_id == alice_id)) == 0
    assert any(m.to == alice.email and "account was deleted" in m.subject for m in deliver_mail())
    assert bob.get("/api/v1/courses").status_code == 200


def test_new_account_endpoints_require_authentication_and_csrf(app, alice) -> None:
    anonymous = TestClient(app)
    for method, url in [
        ("get", "/api/v1/account"),
        ("get", "/api/v1/account/sessions"),
        ("get", "/api/v1/account/events"),
        ("get", "/api/v1/account/export"),
        ("post", "/api/v1/account/sessions/revoke-others"),
        ("post", "/api/v1/account/delete"),
    ]:
        assert getattr(anonymous, method)(url).status_code == 401
    del alice.client.headers["X-CSRF-Token"]
    assert alice.post("/api/v1/account/sessions/revoke-others").status_code == 403
    assert alice.post("/api/v1/account/delete", json={"password": PASSWORD, "confirmation": "DELETE"}).status_code == 403
    hostile = {"Origin": "https://evil.example"}
    assert anonymous.post("/api/v1/auth/register", json=form(), headers=hostile).status_code == 403
    assert anonymous.post("/api/v1/auth/password-reset", json={"identifier": "alice"}, headers=hostile).status_code == 403


# --- email delivery ---------------------------------------------------------------------------


def test_temporary_failures_retry_with_backoff_then_fail(alice) -> None:
    settings = get_settings()
    alice.post("/api/v1/auth/password-reset", json={"identifier": "alice"})
    provider = MemoryProvider(settings)
    MemoryProvider.fail_next.extend(EmailError("SMTP error 451", permanent=False) for _ in range(settings.email_max_attempts))
    for attempt in range(1, settings.email_max_attempts + 1):
        assert mail.deliver_next(get_sessionmaker(), provider, settings)
        with session_scope() as db:
            row = db.scalar(select(EmailMessage))
            assert row.attempts == attempt
            if attempt < settings.email_max_attempts:
                assert row.status == "queued" and row.available_at > datetime.now(timezone.utc)
                assert row.body_text is not None
                db.execute(update(EmailMessage).values(available_at=datetime.now(timezone.utc)))
    with session_scope() as db:
        row = db.scalar(select(EmailMessage))
        assert row.status == "failed" and row.body_text is None and row.body_html is None
        assert row.last_error == "SMTP error 451"
    assert not MemoryProvider.sent


def test_permanent_failure_is_not_retried(alice) -> None:
    alice.post("/api/v1/auth/password-reset", json={"identifier": "alice"})
    MemoryProvider.fail_next.append(EmailError("Recipient refused", permanent=True))
    assert mail.deliver_next(get_sessionmaker(), MemoryProvider(get_settings()), get_settings())
    with session_scope() as db:
        row = db.scalar(select(EmailMessage))
        assert (row.status, row.attempts, row.body_text) == ("failed", 1, None)


def test_disabled_email_records_failures_and_reports_it(app, alice) -> None:
    client = TestClient(app_with(email_provider="disabled", registration_mode="closed"))
    assert client.get("/api/v1/auth/config").json()["emailEnabled"] is False
    assert client.post("/api/v1/auth/password-reset", json={"identifier": "alice"}).status_code == 202
    with session_scope() as db:
        assert db.scalar(select(func.count()).select_from(AccountToken)) == 0


@pytest.mark.parametrize(
    ("exception", "permanent"),
    [
        (smtplib.SMTPRecipientsRefused({"x@example.com": (550, b"no such user")}), True),
        (smtplib.SMTPRecipientsRefused({"x@example.com": (452, b"mailbox full")}), False),
        (smtplib.SMTPDataError(554, b"message rejected"), True),
        (smtplib.SMTPDataError(421, b"try later"), False),
        (smtplib.SMTPAuthenticationError(535, b"bad credentials"), False),
        (ConnectionRefusedError(), False),
        (TimeoutError(), False),
    ],
)
def test_smtp_errors_are_classified(monkeypatch, exception, permanent) -> None:
    sent: list[Any] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: int) -> None:
            if isinstance(exception, OSError):
                raise exception

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *_: object) -> None:
            pass

        def ehlo(self) -> None:
            pass

        def starttls(self, context: Any) -> None:
            sent.append("starttls")

        def login(self, user: str, password: str) -> None:
            sent.append(("login", user))

        def send_message(self, message: Any) -> None:
            raise exception

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    settings = get_settings().model_copy(
        update={"email_provider": "smtp", "smtp_host": "email-smtp.us-east-1.amazonaws.com", "smtp_username": __import__("pydantic").SecretStr("AKIAEXAMPLE")}
    )
    with pytest.raises(EmailError) as caught:
        SmtpProvider(settings).send(OutgoingEmail("x@example.com", "Subject", "Body"))
    assert caught.value.permanent is permanent
    if not isinstance(exception, OSError):
        assert sent[0] == "starttls" and sent[1] == ("login", "AKIAEXAMPLE")  # TLS before credentials


def test_settings_refuse_unsafe_production_email_configuration() -> None:
    base = {"environment": "production", "public_url": "https://study.xstarf.ai", "email_from": "a@xstarf.ai"}
    for bad in (
        {"email_provider": "memory"},
        {"email_provider": "file"},
        {"email_provider": "smtp", "smtp_host": "smtp.example", "smtp_security": "none"},
        {"email_provider": "smtp"},  # no host
        {"email_provider": "disabled", "registration_mode": "open"},
        {"email_provider": "smtp", "smtp_host": "smtp.example", "public_url": ""},
    ):
        with pytest.raises(ValueError):
            Settings(**(base | bad))
    assert Settings(**base, email_provider="smtp", smtp_host="smtp.example").email_enabled


# --- audit and housekeeping -------------------------------------------------------------------


def test_security_events_and_logs_are_redacted(caplog) -> None:
    assert audit.redact({"password": "x", "token": "y", "fields": ["username"]}) == {
        "password": "[redacted]",
        "token": "[redacted]",
        "fields": ["username"],
    }
    assert audit.redact_text('{"token":"abc123","password": "hunter2"} /verify-email#token=XYZ') == (
        '{"token":"[redacted]","password": "[redacted]"} /verify-email#token=[redacted]'
    )
    logger = logging.getLogger("studylab.test")
    handler_filter = audit.RedactingFilter()
    record = logger.makeRecord("studylab.test", logging.INFO, __file__, 1, "reset with token=%s", ("SECRET",), None)
    handler_filter.filter(record)
    assert "SECRET" not in record.getMessage()


def test_failed_sign_ins_are_audited_for_the_account(app, alice) -> None:
    login(TestClient(app), "alice", "wrong password!")
    login(TestClient(app), "nobody", "wrong password!")
    kinds = [e["kind"] for e in alice.get("/api/v1/account/events").json()]
    assert "login_failed" in kinds and "login_succeeded" in kinds
    with session_scope() as db:
        details = db.scalars(select(SecurityEvent.details)).all()
        assert all("password" not in str(d).lower() or "[redacted]" in str(d) for d in details)


def test_never_verified_accounts_are_purged(app) -> None:
    TestClient(app).post("/api/v1/auth/register", json=form())
    settings = get_settings()
    with session_scope() as db:
        identity.purge_expired(db, settings)
        assert db.scalar(select(func.count()).select_from(User)) == 1
        old = datetime.now(timezone.utc) - timedelta(days=settings.unverified_account_days + 1)
        db.execute(update(User).values(created_at=old))
        identity.purge_expired(db, settings)
        assert db.scalar(select(func.count()).select_from(User)) == 0
