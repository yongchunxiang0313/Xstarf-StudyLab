from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from api.deps import Auth, check_unsafe_request, client_ip, get_auth
from api.schemas import LoginIn, PasswordChangeIn, RegisterIn
from infrastructure.config import Settings, get_settings
from infrastructure.database.models import User
from infrastructure.database.session import get_sessionmaker, session_scope
from services import identity
from services.errors import RateLimited, Unauthorized

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _user_out(email: str, display_name: str, csrf_token: str) -> dict[str, Any]:
    return {"user": {"email": email, "displayName": display_name}, "csrfToken": csrf_token}


def _set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_absolute_hours * 3600,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/api",
    )


@router.get("/config")
def config(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    return {"registrationOpen": settings.registration_mode == "open"}


@router.post("/register", status_code=201)
def register(
    body: RegisterIn, request: Request, response: Response, settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    check_unsafe_request(request, settings)
    with session_scope() as db:
        user = identity.register(db, settings, body.email, body.password, body.display_name)
        issued = identity.issue_session(
            db, settings, user, request.headers.get("user-agent", ""), client_ip(request)
        )
        out = _user_out(user.email, user.display_name, issued.csrf_token)
    _set_cookie(response, settings, issued.token)
    return out


@router.post("/login")
def login(
    body: LoginIn, request: Request, response: Response, settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    check_unsafe_request(request, settings)
    db = get_sessionmaker()()
    try:
        try:
            user = identity.authenticate(db, settings, body.email, body.password, client_ip(request))
        except (Unauthorized, RateLimited):
            db.commit()  # failed attempts must persist for throttling
            raise
        issued = identity.issue_session(
            db, settings, user, request.headers.get("user-agent", ""), client_ip(request)
        )
        out = _user_out(user.email, user.display_name, issued.csrf_token)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()
    _set_cookie(response, settings, issued.token)
    return out


@router.post("/logout", status_code=204)
def logout(
    response: Response, auth: Auth = Depends(get_auth), settings: Settings = Depends(get_settings)
) -> Response:
    with session_scope() as db:
        identity.revoke_session(db, auth.session_id)
    response.status_code = 204
    response.delete_cookie(
        settings.session_cookie_name, path="/api", secure=settings.session_cookie_secure, httponly=True, samesite="lax"
    )
    return response


@router.get("/me")
def me(auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    return _user_out(auth.email, auth.display_name, auth.csrf_token)


@router.post("/password", status_code=204)
def change_password(body: PasswordChangeIn, auth: Auth = Depends(get_auth)) -> Response:
    with session_scope() as db:
        user = db.get(User, auth.user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="Sign in to continue.")
        identity.change_password(db, user, body.current_password, body.new_password, auth.session_id)
    return Response(status_code=204)
