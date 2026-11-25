import logging
import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request

from infrastructure.config import Settings, get_settings
from infrastructure.database.session import get_sessionmaker, session_scope
from infrastructure.storage.filesystem import FilesystemStorage
from services import identity
from services.context import ServiceContext

log = logging.getLogger("studylab.api")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@lru_cache
def get_storage() -> FilesystemStorage:
    return FilesystemStorage(get_settings().storage_root)


@dataclass(frozen=True)
class Auth:
    user_id: uuid.UUID
    email: str
    display_name: str
    session_id: uuid.UUID
    csrf_token: str


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def origin_allowed(request: Request, settings: Settings) -> bool:
    origin = request.headers.get("origin")
    if origin is None:
        return True
    if origin in settings.allowed_origins:
        return True
    host = request.headers.get("host", "")
    return urlsplit(origin).netloc == host and host != ""


def check_unsafe_request(request: Request, settings: Settings) -> None:
    if request.method in SAFE_METHODS:
        return
    if not origin_allowed(request, settings):
        raise HTTPException(status_code=403, detail="Cross-origin request rejected.")


def get_auth(request: Request, settings: Settings = Depends(get_settings)) -> Auth:
    token = request.cookies.get(settings.session_cookie_name, "")
    auth: Auth | None = None
    with session_scope() as db:
        resolved = identity.resolve_session(db, settings, token)
        if resolved is not None:
            user, session = resolved
            auth = Auth(user.id, user.email, user.display_name, session.id, session.csrf_token)
    if auth is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    if request.method not in SAFE_METHODS:
        check_unsafe_request(request, settings)
        presented = request.headers.get("x-csrf-token") or ""
        if not presented or not secrets.compare_digest(auth.csrf_token, presented):
            raise HTTPException(status_code=403, detail="Missing or invalid CSRF token.")
    return auth


@contextmanager
def unit_of_work(auth: Auth) -> Iterator[ServiceContext]:
    """One transaction per request, committed before the response is produced. Blob deletions
    run only after a successful commit; blobs written by a failed request are removed."""
    db = get_sessionmaker()()
    ctx = ServiceContext(db=db, user_id=auth.user_id, storage=get_storage(), settings=get_settings())
    try:
        yield ctx
        db.commit()
    except BaseException:
        db.rollback()
        for undo in ctx.on_rollback:
            try:
                undo()
            except Exception:
                log.exception("rollback cleanup failed")
        raise
    finally:
        db.close()
    for action in ctx.after_commit:
        try:
            action()
        except Exception:
            log.exception("post-commit cleanup failed")
