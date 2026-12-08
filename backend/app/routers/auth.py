"""Google OAuth 2.0 giriş, çıkış ve oturum bilgisi uçları."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.auth.deps import get_current_user_optional
from app.auth.oauth import (
    OAuthConfigError,
    OAuthExchangeError,
    build_google_authorize_url,
    exchange_code_for_userinfo,
    generate_oauth_state,
    get_redirect_uri,
    is_google_oauth_configured,
    upsert_google_user,
)
from app.auth.session import (
    OAUTH_STATE_COOKIE_NAME,
    clear_oauth_state_cookie,
    clear_session_cookie,
    create_session_token,
    get_effective_session_secret,
    set_oauth_state_cookie,
    set_session_cookie,
)
from app.errors import AppError

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
async def auth_me(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    db = request.app.state.db
    user = await get_current_user_optional(request)

    pending_count = 0
    if user is not None and user.is_admin and user.status == "active":
        row = await db.fetchone("SELECT COUNT(*) AS cnt FROM users WHERE status = 'pending'")
        pending_count = int(row["cnt"]) if row else 0

    return {
        "auth_enabled": settings.auth_enabled,
        "authenticated": user is not None,
        "google_configured": is_google_oauth_configured(settings),
        "user": user.to_dict() if user is not None else None,
        "pending_count": pending_count,
    }


@router.get("/google/login")
async def google_login(request: Request) -> RedirectResponse:
    settings = request.app.state.settings
    if not is_google_oauth_configured(settings):
        raise AppError(
            detail="Google OAuth yapılandırılmamış.",
            status_code=503,
            code="OAUTH_NOT_CONFIGURED",
        )

    state = generate_oauth_state()
    try:
        auth_url = build_google_authorize_url(
            state=state,
            client_id=settings.google_client_id.strip(),
            redirect_uri=get_redirect_uri(settings),
        )
    except OAuthConfigError as exc:
        raise AppError(detail=str(exc), status_code=503, code="OAUTH_NOT_CONFIGURED") from exc

    response = RedirectResponse(url=auth_url, status_code=302)
    set_oauth_state_cookie(response, state, settings)
    return response


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    settings = request.app.state.settings
    db = request.app.state.db

    if error:
        raise AppError(
            detail=f"Google girişi tamamlanamadı: {error}",
            status_code=400,
            code="OAUTH_ERROR",
        )

    cookie_state = request.cookies.get(OAUTH_STATE_COOKIE_NAME)
    if not state or not cookie_state or not hmac.compare_digest(state, cookie_state):
        raise AppError(
            detail="Geçersiz veya süresi dolmuş OAuth state değeri.",
            status_code=400,
            code="INVALID_OAUTH_STATE",
        )

    if not code:
        raise AppError(
            detail="Google yetkilendirme kodu (code) eksik.",
            status_code=400,
            code="MISSING_OAUTH_CODE",
        )

    if not is_google_oauth_configured(settings):
        raise AppError(
            detail="Google OAuth yapılandırılmamış.",
            status_code=503,
            code="OAUTH_NOT_CONFIGURED",
        )

    try:
        info = await exchange_code_for_userinfo(
            code=code,
            client_id=settings.google_client_id.strip(),
            client_secret=settings.google_client_secret.strip(),
            redirect_uri=get_redirect_uri(settings),
        )
    except OAuthConfigError as exc:
        raise AppError(detail=str(exc), status_code=503, code="OAUTH_NOT_CONFIGURED") from exc
    except OAuthExchangeError as exc:
        raise AppError(detail=str(exc), status_code=400, code="OAUTH_EXCHANGE_FAILED") from exc

    user_row, _is_new_pending = await upsert_google_user(
        db,
        google_sub=str(info["sub"]),
        email=str(info["email"]),
        name=str(info.get("name") or ""),
        avatar_url=info.get("picture"),
        admin_email=settings.admin_email,
        initial_balance_usd=settings.default_initial_balance_usd,
    )

    secret = get_effective_session_secret(settings)
    token = create_session_token(
        user_id=int(user_row["id"]),
        email=str(user_row["email"]),
        role=str(user_row["role"]),
        secret=secret,
    )

    response = RedirectResponse(url="/", status_code=302)
    clear_oauth_state_cookie(response, settings)
    set_session_cookie(response, token, settings)
    return response


@router.post("/logout")
async def auth_logout(request: Request) -> JSONResponse:
    settings = request.app.state.settings
    response = JSONResponse(content={"ok": True})
    clear_session_cookie(response, settings)
    clear_oauth_state_cookie(response, settings)
    return response
