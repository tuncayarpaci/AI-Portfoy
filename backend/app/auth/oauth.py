"""Google OAuth 2.0 yetkilendirme URL üretimi, token/profil değişimi ve kullanıcı kaydı."""

from __future__ import annotations

import secrets
from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import Settings
from app.db.database import Database, utc_now_iso
from app.errors import AppError

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


class OAuthConfigError(RuntimeError):
    """Google OAuth ayarları eksik olduğunda fırlatılır."""


class OAuthExchangeError(RuntimeError):
    """Google token veya userinfo değişimi başarısız olduğunda fırlatılır."""


def generate_oauth_state() -> str:
    """Rastgele CSRF state değeri üretir."""
    return secrets.token_urlsafe(32)


def is_google_oauth_configured(settings: Settings) -> bool:
    return bool(settings.google_client_id.strip() and settings.google_client_secret.strip())


def get_redirect_uri(settings: Settings) -> str:
    return f"{settings.app_base_url.strip().rstrip('/')}/auth/google/callback"


def build_google_authorize_url(
    *,
    state: str,
    client_id: str,
    redirect_uri: str,
) -> str:
    """Google OAuth 2.0 yetkilendirme yönlendirme URL'sini oluşturur."""
    if not client_id:
        raise OAuthConfigError("Google OAuth yapılandırılmamış (GOOGLE_CLIENT_ID eksik).")
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def exchange_code_for_userinfo(
    *,
    code: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Authorization code ile Google erişim belirteci ve doğrulanmış kullanıcı profilini çeker."""
    if not client_id or not client_secret:
        raise OAuthConfigError("Google OAuth yapılandırılmamış.")

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(verify=True, timeout=15.0)
    try:
        try:
            token_resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise OAuthExchangeError(f"Google token isteği başarısız: {exc}") from exc

        if token_resp.status_code >= 400:
            raise OAuthExchangeError(f"Google token hatası: HTTP {token_resp.status_code}")

        token_data = token_resp.json()
        access_token = token_data.get("access_token")
        if not access_token:
            raise OAuthExchangeError("Google erişim belirteci alınamadı.")

        try:
            info_resp = await client.get(
                GOOGLE_USERINFO_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
            )
        except httpx.HTTPError as exc:
            raise OAuthExchangeError(f"Google profil isteği başarısız: {exc}") from exc

        if info_resp.status_code >= 400:
            raise OAuthExchangeError(f"Google profil hatası: HTTP {info_resp.status_code}")

        info = info_resp.json()
        if not info.get("email") or not info.get("sub"):
            raise OAuthExchangeError("Google profilinde e-posta veya sub bilgisi eksik.")
        if info.get("email_verified") is not True:
            raise OAuthExchangeError("Google e-posta adresi doğrulanmamış.")
        return info
    finally:
        if owns_client:
            await client.aclose()


async def upsert_google_user(
    db: Database,
    *,
    google_sub: str,
    email: str,
    name: str,
    avatar_url: str | None,
    admin_email: str,
    initial_balance_usd: float = 1000.0,
) -> tuple[dict[str, Any], bool]:
    """Google profilini users tablosuna ekler/günceller.

    admin_email ile eşleşen hesap her zaman role='admin', status='active' olarak korunur.
    Diğer yeni kullanıcılar role='user', status='pending' olarak kaydedilir ve ikinci dönüş
    değeri True (yeni onay bekliyor) olur.
    """
    clean_email = email.strip()
    clean_name = (name or "").strip()
    now_iso = utc_now_iso()
    clean_admin = admin_email.strip().lower()
    is_admin_email = bool(clean_admin and clean_email.lower() == clean_admin)

    async with db.transaction() as conn:
        cursor = await conn.execute(
            "SELECT * FROM users WHERE google_sub = ? LIMIT 1",
            (google_sub,),
        )
        existing = await cursor.fetchone()
        if existing is None:
            cursor = await conn.execute(
                "SELECT * FROM users WHERE email = ? COLLATE NOCASE LIMIT 1",
                (clean_email,),
            )
            existing = await cursor.fetchone()
            if existing is not None:
                existing_sub = str(existing["google_sub"] or "").strip()
                if existing_sub and existing_sub != google_sub:
                    raise AppError(
                        "Bu e-posta başka bir Google hesabıyla eşleşmiş.",
                        status_code=403,
                        code="GOOGLE_SUB_MISMATCH",
                    )

        if existing is not None:
            user_id = int(existing["id"])
            if is_admin_email:
                await conn.execute(
                    """
                    UPDATE users
                    SET google_sub = COALESCE(NULLIF(google_sub, ''), ?),
                        name = CASE WHEN ? != '' THEN ? ELSE name END,
                        avatar_url = COALESCE(?, avatar_url),
                        role = 'admin',
                        status = 'active',
                        approved_at = COALESCE(approved_at, ?),
                        last_login_at = ?
                    WHERE id = ?
                    """,
                    (google_sub, clean_name, clean_name, avatar_url, now_iso, now_iso, user_id),
                )
                await db.ensure_user_portfolios_in_tx(conn, user_id, initial_balance_usd=initial_balance_usd)
            else:
                await conn.execute(
                    """
                    UPDATE users
                    SET google_sub = COALESCE(NULLIF(google_sub, ''), ?),
                        name = CASE WHEN ? != '' THEN ? ELSE name END,
                        avatar_url = COALESCE(?, avatar_url),
                        last_login_at = ?
                    WHERE id = ?
                    """,
                    (google_sub, clean_name, clean_name, avatar_url, now_iso, user_id),
                )
            row_cur = await conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            row = await row_cur.fetchone()
            return dict(row), False

        role = "admin" if is_admin_email else "user"
        status = "active" if is_admin_email else "pending"
        approved_at = now_iso if is_admin_email else None

        cur = await conn.execute(
            """
            INSERT INTO users (
                google_sub, email, name, avatar_url, role, status,
                created_at, approved_at, last_login_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                google_sub,
                clean_email,
                clean_name,
                avatar_url,
                role,
                status,
                now_iso,
                approved_at,
                now_iso,
            ),
        )
        user_id = int(cur.lastrowid)
        if is_admin_email:
            await db.ensure_user_portfolios_in_tx(conn, user_id, initial_balance_usd=initial_balance_usd)
        row_cur = await conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = await row_cur.fetchone()
        return dict(row), (status == "pending")
