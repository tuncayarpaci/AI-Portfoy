"""Yönetici kullanıcı listeleme, onaylama ve reddetme API uçları."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.auth.deps import AuthUser, require_admin
from app.db.database import utc_now_iso
from app.errors import AppError, NotFoundError

router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


def _serialize_user(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "email": str(row["email"]),
        "name": str(row.get("name") or ""),
        "avatar_url": row.get("avatar_url"),
        "role": str(row["role"]),
        "status": str(row["status"]),
        "is_admin": row["role"] == "admin",
        "created_at": row.get("created_at"),
        "approved_at": row.get("approved_at"),
        "approved_by": row.get("approved_by"),
        "last_login_at": row.get("last_login_at"),
    }


@router.get("/users")
async def list_users(
    request: Request,
    status: str | None = Query(default=None, pattern="^(all|pending|active|rejected)$"),
) -> dict[str, Any]:
    db = request.app.state.db

    if status and status != "all":
        rows = await db.fetchall(
            """
            SELECT * FROM users
            WHERE status = ?
            ORDER BY created_at DESC, id DESC
            """,
            (status,),
        )
    else:
        rows = await db.fetchall(
            """
            SELECT * FROM users
            ORDER BY
                CASE status
                    WHEN 'pending' THEN 0
                    WHEN 'active' THEN 1
                    ELSE 2
                END,
                created_at DESC,
                id DESC
            """
        )

    pending_row = await db.fetchone("SELECT COUNT(*) AS cnt FROM users WHERE status = 'pending'")
    pending_count = int(pending_row["cnt"]) if pending_row else 0

    return {
        "users": [_serialize_user(r) for r in rows],
        "pending_count": pending_count,
        "total": len(rows),
    }


@router.post("/users/{user_id}/approve")
async def approve_user(
    user_id: int,
    request: Request,
    admin: AuthUser = Depends(require_admin),
) -> dict[str, Any]:
    db = request.app.state.db
    settings = request.app.state.settings
    now_iso = utc_now_iso()

    async with db.transaction() as conn:
        cur = await conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        existing = await cur.fetchone()
        if existing is None:
            raise NotFoundError(f"Kullanıcı bulunamadı: {user_id}")

        await conn.execute(
            """
            UPDATE users
            SET status = 'active',
                approved_at = COALESCE(approved_at, ?),
                approved_by = ?
            WHERE id = ?
            """,
            (now_iso, admin.id, user_id),
        )
        user_pid, ai_pid = await db.ensure_user_portfolios_in_tx(
            conn,
            user_id,
            initial_balance_usd=settings.default_initial_balance_usd,
        )
        updated_cur = await conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        updated = await updated_cur.fetchone()

    return {
        "ok": True,
        "user": _serialize_user(dict(updated)),
        "portfolios": {"user": user_pid, "ai": ai_pid},
    }


@router.post("/users/{user_id}/reject")
async def reject_user(
    user_id: int,
    request: Request,
    admin: AuthUser = Depends(require_admin),
) -> dict[str, Any]:
    if user_id == admin.id:
        raise AppError(
            detail="Yönetici kendi hesabını reddedemez.",
            status_code=400,
            code="CANNOT_REJECT_SELF",
        )

    db = request.app.state.db
    async with db.transaction() as conn:
        cur = await conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        existing = await cur.fetchone()
        if existing is None:
            raise NotFoundError(f"Kullanıcı bulunamadı: {user_id}")

        await conn.execute(
            "UPDATE users SET status = 'rejected' WHERE id = ?",
            (user_id,),
        )
        updated_cur = await conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        updated = await updated_cur.fetchone()

    return {
        "ok": True,
        "user": _serialize_user(dict(updated)),
    }
