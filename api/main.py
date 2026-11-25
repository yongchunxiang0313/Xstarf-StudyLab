import logging

from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api import errors
from api.routes import account, auth, backup, cards, courses, health, materials
from infrastructure.config import get_settings
from services.audit import install_log_redaction

API_VERSION = "0.3.0"


class RequestLimits:
    """Rejects bodies above ``max_bytes`` (declared or streamed) and marks API responses
    as uncacheable."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            await self._too_large(send)
            return
        received = 0
        started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge
            return message

        async def wrapped_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                hdrs = list(message.get("headers", []))
                present = {k.lower() for k, _ in hdrs}
                if b"cache-control" not in present:
                    hdrs.append((b"cache-control", b"no-store"))
                if b"x-content-type-options" not in present:
                    hdrs.append((b"x-content-type-options", b"nosniff"))
                message["headers"] = hdrs
            await send(message)

        try:
            await self.app(scope, limited_receive, wrapped_send)
        except _BodyTooLarge:
            if not started:
                await self._too_large(send)

    @staticmethod
    async def _too_large(send: Send) -> None:
        body = b'{"error":{"code":"too_large","message":"Request body is too large."}}'
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            }
        )
        await send({"type": "http.response.body", "body": body})


class _BodyTooLarge(Exception):
    pass


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    install_log_redaction()
    public_docs = settings.environment == "development"
    app = FastAPI(
        title="Xstarf StudyLab API",
        version=API_VERSION,
        docs_url="/api/docs" if public_docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if public_docs else None,
    )
    errors.install(app)
    for module in (health, auth, account, courses, materials, cards, backup):
        app.include_router(module.router)
    limit = max(settings.max_upload_bytes, settings.max_backup_bytes) + 256 * 1024
    app.add_middleware(RequestLimits, max_bytes=limit)
    return app


app = create_app()
