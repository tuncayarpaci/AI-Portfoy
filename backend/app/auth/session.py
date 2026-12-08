"""HMAC-SHA256 imzalı oturum çerezi ve OAuth CSRF state çerezi yönetimi (sıfır harici bağımlılık)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from typing import Any

from fastapi import Response

from app.config import Settings

logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "aiportfoy_session"
OAUTH_STATE_COOKIE_NAME = "aiportfoy_oauth_state"
SESSION_TTL_SECONDS = 14 * 24 * 3600  # 14 gün
OAUTH_STATE_TTL_SECONDS = 10 * 60     # 10 dakika

_EPHEMERAL_SECRET: str | None = None


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def get_effective_session_secret(settings: Settings) -> str:
    """Yapılandırılmış SESSION_SECRET değerini döner; boşsa süreç içi geçici güvenli anahtar üretir."""
    global _EPHEMERAL_SECRET
    configured = settings.session_secret.strip()
    if configured:
        return configured
    if _EPHEMERAL_SECRET is None:
        _EPHEMERAL_SECRET = secrets.token_urlsafe(48)
        if settings.app_env.lower() == "production" or settings.auth_enabled:
            logger.warning(
                "SESSION_SECRET tanımlı değil; geçici rastgele anahtar üretildi. "
                "Yeniden başlatmalarda oturumların korunması için .env içinde kalıcı SESSION_SECRET belirleyin."
            )
    return _EPHEMERAL_SECRET


def is_secure_cookie(settings: Settings) -> bool:
    """HTTPS veya prodüksiyon ortamında Secure çerez bayrağını etkinleştirir."""
    base = settings.app_base_url.strip().lower()
    if base.startswith("https://"):
        return True
    if settings.app_env.lower() != "production":
        return False
    if base.startswith("http://localhost") or base.startswith("http://127.0.0.1"):
        return False
    return True


def create_session_token(
    *,
    user_id: int,
    email: str,
    role: str,
    secret: str,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> str:
    """Kullanıcı kimliği için HMAC-SHA256 imzalı oturum belirteci üretir."""
    now = int(time.time())
    payload = {
        "uid": int(user_id),
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + int(ttl_seconds),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = _b64url_encode(sig)
    return f"{payload_b64}.{sig_b64}"


def verify_session_token(token: str | None, secret: str) -> dict[str, Any] | None:
    """İmzalı oturum belirtecini zamanlama saldırısına dayanıklı doğrular."""
    if not token or not secret or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    payload_b64, sig_b64 = parts
    if not payload_b64 or not sig_b64:
        return None

    expected_sig = _b64url_encode(
        hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(expected_sig, sig_b64):
        return None

    try:
        data = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None

    if not isinstance(data, dict):
        return None

    try:
        exp = int(data["exp"])
        uid = int(data["uid"])
        email = str(data["email"])
        role = str(data["role"])
    except (KeyError, TypeError, ValueError):
        return None

    if exp < int(time.time()):
        return None

    return {"user_id": uid, "email": email, "role": role}


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_secure_cookie(settings),
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        samesite="lax",
        secure=is_secure_cookie(settings),
        path="/",
    )


def set_oauth_state_cookie(response: Response, state: str, settings: Settings) -> None:
    response.set_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        value=state,
        max_age=OAUTH_STATE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_secure_cookie(settings),
        path="/",
    )


def clear_oauth_state_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        httponly=True,
        samesite="lax",
        secure=is_secure_cookie(settings),
        path="/",
    )
