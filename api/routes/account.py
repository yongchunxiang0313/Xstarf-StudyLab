"""Account self-service for the signed-in user."""

import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from api.deps import Auth, client_info, get_auth, unit_of_work
from api.schemas import AccountDeleteIn, EmailChangeIn, ProfileIn
from infrastructure.config import Settings, get_settings
from infrastructure.database.models import User
from services import account, identity

router = APIRouter(prefix="/api/v1/account", tags=["account"])


@router.get("")
def profile(auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        user = ctx.db.get(User, auth.user_id)
        return account.profile_out(user)  # type: ignore[arg-type]


@router.put("/profile")
def update_profile(body: ProfileIn, request: Request, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return account.update_profile(ctx, client_info(request), body.display_name, body.username, body.phone)


@router.post("/email", status_code=202)
def change_email(
    body: EmailChangeIn, request: Request, auth: Auth = Depends(get_auth), settings: Settings = Depends(get_settings)
) -> dict[str, str]:
    """Sends a confirmation link to the new address; the change applies once it is confirmed.
    Answers the same way when the new address belongs to another account."""
    with unit_of_work(auth, audited=True) as ctx:
        user = ctx.db.get(User, auth.user_id)
        identity.request_email_change(ctx.db, settings, client_info(request), user, body.new_email, body.password)  # type: ignore[arg-type]
    return {"status": "accepted"}


@router.get("/sessions")
def sessions(auth: Auth = Depends(get_auth)) -> list[dict[str, Any]]:
    with unit_of_work(auth) as ctx:
        return account.list_sessions(ctx, auth.session_id)


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: str, request: Request, auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        account.revoke_session(ctx, client_info(request), session_id)
    return Response(status_code=204)


@router.post("/sessions/revoke-others")
def revoke_other_sessions(request: Request, auth: Auth = Depends(get_auth)) -> dict[str, int]:
    with unit_of_work(auth) as ctx:
        return {"revoked": account.revoke_other_sessions(ctx, client_info(request), auth.session_id)}


@router.get("/events")
def events(auth: Auth = Depends(get_auth)) -> list[dict[str, Any]]:
    with unit_of_work(auth) as ctx:
        return account.list_events(ctx)


@router.get("/export")
def export(request: Request, auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        data = account.export_account(ctx, client_info(request), auth.session_id)
    day = datetime.now(timezone.utc).date().isoformat()
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="xstarf-studylab-account-{day}.json"'},
    )


@router.post("/delete", status_code=204)
def delete_account(
    body: AccountDeleteIn, request: Request, auth: Auth = Depends(get_auth), settings: Settings = Depends(get_settings)
) -> Response:
    with unit_of_work(auth, audited=True) as ctx:
        account.delete_account(ctx, client_info(request), body.password, body.confirmation)
    response = Response(status_code=204)
    response.delete_cookie(
        settings.session_cookie_name, path="/api", secure=settings.session_cookie_secure, httponly=True, samesite="lax"
    )
    return response
