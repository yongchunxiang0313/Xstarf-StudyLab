from functools import lru_cache
from pathlib import Path
from typing import Any

from alembic.script import ScriptDirectory
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from api.deps import get_storage
from infrastructure.database.session import get_engine

router = APIRouter(prefix="/api/health", tags=["health"])
MIGRATIONS = Path(__file__).resolve().parents[2] / "infrastructure" / "database" / "migrations"


@lru_cache
def expected_revision() -> str | None:
    return ScriptDirectory(str(MIGRATIONS)).get_current_head()


@router.get("")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready() -> JSONResponse:
    checks: dict[str, Any] = {}
    try:
        with get_engine().connect() as conn:
            checks["database"] = "ok"
            revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            checks["migration"] = revision or "missing"
    except Exception:
        checks.setdefault("database", "unavailable")
        checks.setdefault("migration", "unknown")
    checks["storage"] = "ok" if get_storage().writable() else "unavailable"
    expected = expected_revision()
    if checks["migration"] not in ("missing", "unknown") and checks["migration"] != expected:
        checks["migration"] = f"{checks['migration']} (expected {expected})"
    healthy = checks["database"] == "ok" and checks["storage"] == "ok" and checks["migration"] == expected
    return JSONResponse({"status": "ok" if healthy else "unavailable", "checks": checks}, status_code=200 if healthy else 503)
