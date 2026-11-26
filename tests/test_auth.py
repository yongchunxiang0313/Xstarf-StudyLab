import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from api import cli
from api.main import create_app
from infrastructure.config import Settings, get_settings
from infrastructure.database.models import User, UserSession
from infrastructure.database.session import session_scope
from services import identity
from services.errors import Forbidden
from tests.conftest import PASSWORD


def test_login_sets_hardened_session_cookie(app) -> None:
    with session_scope() as db:
        identity.create_user(db, "New@Example.com", PASSWORD, "New User")
    client = TestClient(app)
    response = client.post("/api/v1/auth/login", json={"identifier": "NEW@example.com", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == "new@example.com"
    assert body["user"]["emailVerified"] is True
    assert len(body["csrfToken"]) >= 40
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/api" in cookie
    assert client.get("/api/v1/auth/me").json()["user"]["email"] == "new@example.com"


def test_passwords_are_stored_as_argon2id_and_tokens_as_digests(alice) -> None:
    token = alice.client.cookies.get(get_settings().session_cookie_name)
    with session_scope() as db:
        user = db.scalar(select(User).where(User.email == alice.email))
        assert user.password_hash.startswith("$argon2id$")
        assert PASSWORD not in user.password_hash
        session = db.scalar(select(UserSession).where(UserSession.user_id == user.id))
        assert session.token_hash == identity.token_digest(token)
        assert token.encode() not in session.token_hash


def test_registration_closed_by_default() -> None:
    assert Settings.model_fields["registration_mode"].default == "closed"
    form = identity.Registration("x@example.com", "xuser", PASSWORD, "X", accept_terms=True)
    with session_scope() as db, pytest.raises(Forbidden):
        identity.register(db, Settings(registration_mode="closed"), identity.Client(), form)


def test_closed_registration_rejected_over_http() -> None:
    closed = create_app()
    closed.dependency_overrides[get_settings] = lambda: Settings(registration_mode="closed")
    client = TestClient(closed)
    assert client.get("/api/v1/auth/config").json()["registrationOpen"] is False
    # A v0.2-style body is still answered with the policy decision, not a validation error.
    response = client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": PASSWORD})
    assert response.status_code == 403
    assert "set-cookie" not in response.headers
    with session_scope() as db:
        assert db.scalar(select(User).where(User.email == "x@example.com")) is None


def test_login_logout_cycle(app, alice) -> None:
    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json={"email": alice.email, "password": "wrong password!"}).status_code == 401
    ok = client.post("/api/v1/auth/login", json={"email": alice.email, "password": PASSWORD})
    assert ok.status_code == 200
    csrf = ok.json()["csrfToken"]
    assert client.get("/api/v1/courses").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 403  # no CSRF token
    assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert client.get("/api/v1/courses").status_code == 401


def test_unknown_user_and_wrong_password_look_identical(app, alice) -> None:
    client = TestClient(app)
    a = client.post("/api/v1/auth/login", json={"email": alice.email, "password": "wrong password!"})
    b = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong password!"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_login_throttled_after_repeated_failures(app, alice) -> None:
    client = TestClient(app)
    limit = get_settings().login_failure_limit
    for _ in range(limit):
        assert client.post("/api/v1/auth/login", json={"email": alice.email, "password": "wrong password!"}).status_code == 401
    blocked = client.post("/api/v1/auth/login", json={"email": alice.email, "password": PASSWORD})
    assert blocked.status_code == 429


@pytest.mark.parametrize(
    ("method", "url", "body"),
    [
        ("get", "/api/v1/workspace", None),
        ("get", "/api/v1/courses", None),
        ("post", "/api/v1/courses", {"name": "x"}),
        ("get", "/api/v1/analytics", None),
        ("get", "/api/v1/backup/export", None),
        ("post", "/api/v1/backup/import", {"source": "backup_file", "data": {}}),
        ("get", "/api/v1/upload-policy", None),
    ],
)
def test_endpoints_require_authentication(app, method, url, body) -> None:
    client = TestClient(app)
    response = getattr(client, method)(url, **({"json": body} if body is not None else {}))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_state_changes_require_csrf_token(alice) -> None:
    del alice.client.headers["X-CSRF-Token"]
    assert alice.post("/api/v1/courses", json={"name": "x"}).status_code == 403
    assert alice.post("/api/v1/courses", json={"name": "x"}, headers={"X-CSRF-Token": "forged"}).status_code == 403
    assert alice.post("/api/v1/courses", json={"name": "x"}, headers={"X-CSRF-Token": alice.csrf}).status_code == 201


def test_cross_origin_writes_rejected(alice, app) -> None:
    hostile = {"Origin": "https://evil.example"}
    assert alice.post("/api/v1/courses", json={"name": "x"}, headers=hostile).status_code == 403
    same = {"Origin": "http://testserver"}
    assert alice.post("/api/v1/courses", json={"name": "x"}, headers=same).status_code == 201
    client = TestClient(app)
    login = client.post("/api/v1/auth/login", json={"email": alice.email, "password": PASSWORD}, headers=hostile)
    assert login.status_code == 403


def test_password_change_revokes_other_sessions(app, alice) -> None:
    other = TestClient(app)
    assert other.post("/api/v1/auth/login", json={"email": alice.email, "password": PASSWORD}).status_code == 200
    new = "another long passphrase"
    wrong = alice.post("/api/v1/auth/password", json={"current_password": "nope nope nope", "new_password": new})
    assert wrong.status_code == 401
    assert alice.post("/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": new}).status_code == 204
    assert alice.get("/api/v1/auth/me").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401


def test_cli_create_and_disable_user(app, monkeypatch, capsys) -> None:
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    assert cli.main(["create-user", "admin@example.com", "--name", "Admin"]) == 0
    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": PASSWORD}).status_code == 200
    assert cli.main(["disable-user", "admin@example.com"]) == 0
    assert client.get("/api/v1/auth/me").status_code == 401
    again = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": PASSWORD})
    assert again.status_code == 401


def test_cli_set_password_replaces_credentials_without_printing_them(app, alice, monkeypatch, capsys) -> None:
    import io

    replacement = "operator-set-passphrase"
    monkeypatch.setattr("sys.stdin", io.StringIO(replacement + "\n"))
    assert cli.main(["set-password", alice.email]) == 0
    captured = capsys.readouterr()
    assert alice.email in captured.out
    assert replacement not in captured.out
    assert replacement not in captured.err
    assert "argon2" not in captured.out.lower()
    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json={"email": alice.email, "password": PASSWORD}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": alice.email, "password": replacement}).status_code == 200
    assert alice.get("/api/v1/auth/me").status_code == 401


def test_api_responses_not_cached_and_docs_hidden(alice, app) -> None:
    response = alice.get("/api/v1/courses")
    assert response.headers["cache-control"] == "no-store"
    assert TestClient(app).get("/api/docs").status_code == 404


def test_health_endpoints(app) -> None:
    client = TestClient(app)
    assert client.get("/api/health").json() == {"status": "ok"}
    ready = client.get("/api/health/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"


def test_readiness_fails_when_schema_is_not_at_the_code_revision(app, monkeypatch) -> None:
    from api.routes import health

    monkeypatch.setattr(health, "expected_revision", lambda: "9999")
    ready = TestClient(app).get("/api/health/ready")
    assert ready.status_code == 503
    assert ready.json()["checks"]["migration"].endswith("(expected 9999)")
