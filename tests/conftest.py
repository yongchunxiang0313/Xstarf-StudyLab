import re
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from api.deps import get_storage
from api.main import create_app
from infrastructure.config import get_settings
from infrastructure.database.base import Base
from infrastructure.database.session import get_engine, get_sessionmaker, session_scope
from infrastructure.email import OutgoingEmail
from infrastructure.email.capture import MemoryProvider
from services import identity, mail
from services.documents import jobs

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "correct horse battery"


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    settings = get_settings()
    assert settings.environment == "test", "tests must run against the disposable test database"
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")


@pytest.fixture(autouse=True)
def clean_state() -> Iterator[None]:
    MemoryProvider.reset()
    yield
    MemoryProvider.reset()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    root = get_settings().storage_root
    for child in root.iterdir() if root.exists() else []:
        if child.name != ".tmp":
            shutil.rmtree(child, ignore_errors=True)


@pytest.fixture(scope="session")
def app():  # type: ignore[no-untyped-def]
    return create_app()


class User:
    def __init__(self, client: TestClient, email: str, csrf: str) -> None:
        self.client = client
        self.email = email
        self.csrf = csrf
        client.headers["X-CSRF-Token"] = csrf

    def get(self, url: str, **kw):  # type: ignore[no-untyped-def]
        return self.client.get(url, **kw)

    def post(self, url: str, **kw):  # type: ignore[no-untyped-def]
        return self.client.post(url, **kw)

    def put(self, url: str, **kw):  # type: ignore[no-untyped-def]
        return self.client.put(url, **kw)

    def delete(self, url: str, **kw):  # type: ignore[no-untyped-def]
        return self.client.delete(url, **kw)

    def course(self, name: str = "Course") -> str:
        response = self.post("/api/v1/courses", json={"name": name})
        assert response.status_code == 201, response.text
        return response.json()["id"]


@pytest.fixture
def make_user(app) -> Iterator:  # type: ignore[no-untyped-def]
    """A verified account, signed in through the API."""
    clients: list[TestClient] = []

    def factory(email: str = "alice@example.com") -> User:
        with session_scope() as db:
            identity.create_user(db, email, PASSWORD, email.split("@")[0].title(), email.split("@")[0])
        client = TestClient(app)
        clients.append(client)
        response = client.post("/api/v1/auth/login", json={"identifier": email, "password": PASSWORD})
        assert response.status_code == 200, response.text
        return User(client, email, response.json()["csrfToken"])

    yield factory
    for client in clients:
        client.close()


@pytest.fixture
def alice(make_user) -> User:  # type: ignore[no-untyped-def]
    return make_user("alice@example.com")


@pytest.fixture
def bob(make_user) -> User:  # type: ignore[no-untyped-def]
    return make_user("bob@example.com")


def deliver_mail() -> list[OutgoingEmail]:
    """Runs the mailer until the outbox is empty; returns every message delivered so far."""
    provider = MemoryProvider(get_settings())
    while mail.deliver_next(get_sessionmaker(), provider, get_settings()):
        pass
    return list(MemoryProvider.sent)


def last_token(to: str, path: str) -> str:
    """Token from the most recent delivered message to ``to`` that links to ``path``."""
    for message in reversed(deliver_mail()):
        if message.to == to and (match := re.search(rf"{re.escape(path)}#token=([A-Za-z0-9_-]+)", message.text)):
            return match.group(1)
    raise AssertionError(f"no {path} link sent to {to}")


@pytest.fixture
def run_jobs():  # type: ignore[no-untyped-def]
    def run() -> int:
        count = 0
        while jobs.process_next(get_sessionmaker(), get_storage(), get_settings(), "pytest"):
            count += 1
        return count

    return run
