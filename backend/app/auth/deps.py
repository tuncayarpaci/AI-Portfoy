"""FastAPI kimlik doğrulama ve rol bazlı yetkilendirme bağımlılıkları."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from fastapi import Request, WebSocket

from app.auth.session import (
    SESSION_COOKIE_NAME,
    get_effective_session_secret,
    verify_session_token,
)
from app.config import Settings
from app.errors import AppError


def _normalize_origin(raw_url: str) -> str:
    parsed = urlparse((raw_url or "").strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def is_allowed_origin(raw_origin_or_referer: str, settings: Settings) -> bool:
    """Origin veya Referer başlığının app_base_url ya da cors_origin_list ile eşleştiğini doğrular."""
    candidate = _normalize_origin(raw_origin_or_referer)
    if not candidate:
        return False
    allowed: set[str] = set()
    base_origin = _normalize_origin(settings.app_base_url)
    if base_origin:
        allowed.add(base_origin)
    for item in settings.cors_origin_list:
        norm = _normalize_origin(item)
        if norm:
            allowed.add(norm)
    return candidate in allowed


@dataclass(frozen=True)
class AuthUser:
    id: int
    email: str
    name: str
    avatar_url: str | None
    role: str
    status: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "avatar_url": self.avatar_url,
            "role": self.role,
            "status": self.status,
            "is_admin": self.is_admin,
        }


def _row_to_auth_user(row: dict[str, Any]) -> AuthUser:
    return AuthUser(
        id=int(row["id"]),
        email=str(row["email"]),
        name=str(row.get("name") or ""),
        avatar_url=row.get("avatar_url"),
        role=str(row["role"]),
        status=str(row["status"]),
    )


async def get_current_user_optional(request: Request) -> AuthUser | None:
    """Oturumdaki kullanıcıyı DB'den güncel rol/durumuyla döndürür.

    auth_enabled=False iken yerel geliştirme ve test uyumluluğu için bootstrap
    yönetici (id=1) döndürülür.
    """
    settings = request.app.state.settings
    db = request.app.state.db

    if not settings.auth_enabled:
        row = await db.fetchone("SELECT * FROM users WHERE id = 1")
        if row is not None:
            return _row_to_auth_user(row)
        return AuthUser(
            id=1,
            email=settings.admin_email,
            name="Yönetici",
            avatar_url=None,
            role="admin",
            status="active",
        )

    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None

    secret = get_effective_session_secret(settings)
    claims = verify_session_token(token, secret)
    if claims is None:
        return None

    row = await db.fetchone("SELECT * FROM users WHERE id = ?", (claims["user_id"],))
    if row is None:
        return None
    return _row_to_auth_user(row)


async def require_active_user(request: Request) -> AuthUser:
    """Aktif (onaylı) oturum gerektirir; girişsizse 401, onaysız/reddedilmişse 403 döner."""
    user = await get_current_user_optional(request)
    if user is None:
        raise AppError(
            detail="Devam etmek için giriş yapmalısınız.",
            status_code=401,
            code="AUTH_REQUIRED",
        )
    if user.status == "pending":
        raise AppError(
            detail="Hesabınız yönetici onayı bekliyor.",
            status_code=403,
            code="ACCOUNT_PENDING",
        )
    if user.status != "active":
        raise AppError(
            detail="Hesabınız onaylanmadı veya devre dışı bırakıldı.",
            status_code=403,
            code="ACCOUNT_REJECTED",
        )
    return user


async def require_admin(request: Request) -> AuthUser:
    """Aktif yönetici yetkisi gerektirir; aksi halde 401/403 döner."""
    user = await require_active_user(request)
    if not user.is_admin:
        raise AppError(
            detail="Bu işlem için yönetici yetkisi gereklidir.",
            status_code=403,
            code="ADMIN_REQUIRED",
        )
    return user


async def get_ws_active_user(websocket: WebSocket) -> AuthUser | None:
    """WebSocket bağlantısı için oturum çerezini ve DB'deki 'active' durumunu doğrular."""
    settings = websocket.app.state.settings
    db = websocket.app.state.db

    if not settings.auth_enabled:
        row = await db.fetchone("SELECT * FROM users WHERE id = 1")
        if row is not None:
            return _row_to_auth_user(row)
        return AuthUser(
            id=1,
            email=settings.admin_email,
            name="Yönetici",
            avatar_url=None,
            role="admin",
            status="active",
        )

    token = websocket.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None

    secret = get_effective_session_secret(settings)
    claims = verify_session_token(token, secret)
    if claims is None:
        return None

    row = await db.fetchone("SELECT * FROM users WHERE id = ?", (claims["user_id"],))
    if row is None:
        return None

    user = _row_to_auth_user(row)
    if user.status != "active":
        return None
    return user
