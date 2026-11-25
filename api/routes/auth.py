"""Sign-in, registration, email verification, and password recovery.

Anonymous state-changing endpoints check the Origin header (there is no session yet, so no
CSRF token); endpoints that act on a session require the session's CSRF token (``get_auth``).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from api.deps import Auth, audited_scope, check_unsafe_request, client_info, get_auth
from api.schemas import (
    EmailIn,
    LoginIn,
    PasswordChangeIn,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    RegisterIn,
    TokenIn,
)
from infrastructure.config import Settings, get_settings
from infrastructure.database.models import User
from infrastructure.database.session import session_scope
from services import identity
from services.account import profile_out

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
ACCEPTED = {"status": "accepted"}


def _session_out(user: User, csrf_token: str) -> dict[str, Any]:
    return {"user": profile_out(user), "csrfToken": csrf_token}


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


def _clear_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        settings.session_cookie_name, path="/api", secure=settings.session_cookie_secure, httponly=True, samesite="lax"
    )


@router.get("/config")
def config(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    return {
        "registrationOpen": settings.registration_mode == "open",
        "emailEnabled": settings.email_enabled,
        "termsVersion": settings.terms_version,
        "privacyVersion": settings.privacy_version,
        "minPasswordLength": identity.MIN_PASSWORD,
    }


@router.post("/register", status_code=202)
def register(body: RegisterIn, request: Request, settings: Settings = Depends(get_settings)) -> dict[str, str]:
    """Always answers 202 for a valid request, whether or not the address already has an account.
    No session is created: the address must be verified before the first sign-in."""
    check_unsafe_request(request, settings)
    form = identity.Registration(
        email=body.email,
        username=body.username,
        password=body.password,
        full_name=body.display_name,
        phone=body.phone,
        accept_terms=body.accept_terms,
    )
    with audited_scope() as db:
        identity.register(db, settings, client_info(request), form)
    return ACCEPTED


@router.post("/login")
def login(
    body: LoginIn, request: Request, response: Response, settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    check_unsafe_request(request, settings)
    identifier = body.identifier or body.email or ""
    client = client_info(request)
    with audited_scope() as db:
        user = identity.authenticate(db, settings, identifier, body.password, client)
        issued = identity.complete_sign_in(db, settings, user, client)
        out = _session_out(user, issued.csrf_token)
    _set_cookie(response, settings, issued.token)
    return out


@router.post("/logout", status_code=204)
def logout(
    response: Response, auth: Auth = Depends(get_auth), settings: Settings = Depends(get_settings)
) -> Response:
    with session_scope() as db:
        identity.revoke_session(db, auth.session_id)
    response.status_code = 204
    _clear_cookie(response, settings)
    return response


@router.get("/me")
def me(auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with session_scope() as db:
        user = db.get(User, auth.user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="Sign in to continue.")
        return _session_out(user, auth.csrf_token)


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChangeIn, request: Request, auth: Auth = Depends(get_auth), settings: Settings = Depends(get_settings)
) -> Response:
    with audited_scope() as db:
        user = db.get(User, auth.user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="Sign in to continue.")
        identity.change_password(
            db, settings, client_info(request), user, body.current_password, body.new_password, auth.session_id
        )
    return Response(status_code=204)


@router.post("/verify-email", status_code=204)
def verify_email(body: TokenIn, request: Request, settings: Settings = Depends(get_settings)) -> Response:
    check_unsafe_request(request, settings)
    with audited_scope() as db:
        identity.verify_email(db, settings, client_info(request), body.token)
    return Response(status_code=204)


@router.post("/resend-verification", status_code=202)
def resend_verification(body: EmailIn, request: Request, settings: Settings = Depends(get_settings)) -> dict[str, str]:
    check_unsafe_request(request, settings)
    with audited_scope() as db:
        identity.resend_verification(db, settings, client_info(request), body.email)
    return ACCEPTED


@router.post("/password-reset", status_code=202)
def request_password_reset(
    body: PasswordResetRequestIn, request: Request, settings: Settings = Depends(get_settings)
) -> dict[str, str]:
    check_unsafe_request(request, settings)
    with audited_scope() as db:
        identity.request_password_reset(db, settings, client_info(request), body.identifier)
    return ACCEPTED


@router.post("/password-reset/confirm", status_code=204)
def confirm_password_reset(
    body: PasswordResetConfirmIn, request: Request, response: Response, settings: Settings = Depends(get_settings)
) -> Response:
    check_unsafe_request(request, settings)
    with audited_scope() as db:
        identity.reset_password(db, settings, client_info(request), body.token, body.new_password)
    response.status_code = 204
    _clear_cookie(response, settings)
    return response


@router.post("/email-change/confirm", status_code=204)
def confirm_email_change(body: TokenIn, request: Request, settings: Settings = Depends(get_settings)) -> Response:
    check_unsafe_request(request, settings)
    with audited_scope() as db:
        identity.confirm_email_change(db, settings, client_info(request), body.token)
    return Response(status_code=204)
