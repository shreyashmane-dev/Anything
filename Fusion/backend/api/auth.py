"""
FUSION-AI — Authentication API Router
Handles login, registration, session issuance, guest access, and CSRF/Origin validation.
"""

import re
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.api.contracts import (
    LoginRequest,
    RegisterRequest,
    BootstrapRequest,
)
from backend.core.config import ALLOWED_ORIGINS, LOCAL_GUEST_MODE, SESSION_COOKIE_NAME, FREE_TRIAL_DAYS
from backend.core.security.auth import AuthStore
from backend.core.security.audit import log_security_event

router = APIRouter(prefix="/api/auth", tags=["auth"])
auth_store = AuthStore()


_LOOPBACK_ORIGIN_RE = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$", re.IGNORECASE)


def is_trusted_origin(origin: Optional[str]) -> bool:
    """Returns True for explicitly allowlisted origins or local loopback ports."""
    if not origin:
        return True
    if origin in ALLOWED_ORIGINS:
        return True
    return bool(_LOOPBACK_ORIGIN_RE.match(origin))


def validate_origin(request: Request) -> None:
    """Verifies that requests originate from allowlisted domains or loopback cockpit ports."""
    origin = request.headers.get("origin")
    if origin and not is_trusted_origin(origin):
        raise HTTPException(status_code=403, detail="Untrusted origin.")


def is_loopback(request: Request) -> bool:
    if not request.client:
        return False
    return request.client.host.lower() in {"127.0.0.1", "::1", "localhost", "testclient"}


def get_current_user(request: Request) -> dict[str, Any]:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_token:
        auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            session_token = auth_header[7:].strip()

    user = auth_store.authenticate_session(session_token)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


@router.get("/status")
async def auth_status(request: Request):
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_token:
        auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            session_token = auth_header[7:].strip()

    user = auth_store.authenticate_session(session_token) if session_token else None
    return {
        "configured": True,
        "authenticated": user is not None,
        "user": user,
        "bootstrap_available": auth_store.is_bootstrap_available() and is_loopback(request),
        "local_owner_configured": True,
        "google_oauth_enabled": False,
        "free_trial_days": FREE_TRIAL_DAYS,
    }


@router.post("/bootstrap")
async def bootstrap_session(request: Request, response: Response, body: BootstrapRequest):
    validate_origin(request)
    if not is_loopback(request):
        log_security_event("BOOTSTRAP_REMOTE_BLOCKED", "/api/auth/bootstrap", "denied", ip_address=request.client.host if request.client else None)
        raise HTTPException(status_code=403, detail="Local bootstrap is strictly restricted to local loopback.")

    client_ip = request.client.host if request.client else "127.0.0.1"
    try:
        token, user = auth_store.verify_and_consume_bootstrap(body.challenge, ip_address=client_ip)
    except ValueError as err:
        raise HTTPException(status_code=401, detail=str(err))

    max_age = 8 * 3600
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    return {"success": True, "user": user}


@router.post("/refresh")
async def refresh_session(request: Request, response: Response):
    validate_origin(request)
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    new_token = auth_store.renew_session(token)
    if not new_token:
        raise HTTPException(status_code=401, detail="Session expired or invalid.")

    max_age = 8 * 3600
    response.set_cookie(
        SESSION_COOKIE_NAME,
        new_token,
        httponly=True,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    return {"success": True}


@router.post("/login")
async def login(request: Request, response: Response, body: LoginRequest):
    validate_origin(request)
    user = auth_store.verify_credentials(body.email, body.password)
    if not user:
        log_security_event("LOGIN_FAILED", "/api/auth/login", "denied", ip_address=request.client.host if request.client else None)
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    max_age = 30 * 24 * 3600 if body.remember_me else 8 * 3600
    token = auth_store.issue_session(user["id"], max_age_seconds=max_age)
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    log_security_event("LOGIN_SUCCESS", "/api/auth/login", "allowed", user_id=user["id"])
    return {"success": True, "user": user}


@router.post("/register")
async def register(request: Request, response: Response, body: RegisterRequest):
    validate_origin(request)
    try:
        user, token = auth_store.register_user(body.email, body.password)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err))

    max_age = 8 * 3600
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    log_security_event("USER_REGISTERED", "/api/auth/register", "allowed", user_id=user["id"])
    return {"success": True, "user": user}


@router.get("/me")
async def auth_me(user: dict[str, Any] = Depends(get_current_user)):
    return {"authenticated": True, "user": user}


@router.post("/logout")
async def logout(request: Request, response: Response):
    validate_origin(request)
    token = request.cookies.get(SESSION_COOKIE_NAME)
    auth_store.revoke_session(token)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/", httponly=True, samesite="lax")
    return {"success": True}


@router.post("/guest")
async def guest_login(request: Request, response: Response):
    validate_origin(request)
    if not LOCAL_GUEST_MODE or not is_loopback(request):
        raise HTTPException(status_code=403, detail="Guest mode is restricted to local loopback.")

    token, guest_user = auth_store.issue_guest_session()
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        max_age=2 * 3600,
        path="/",
    )
    return {"success": True, "user": guest_user}
