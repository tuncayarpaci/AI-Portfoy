from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, status

from app.auth.deps import AuthUser, require_active_user, require_admin
from app.db.database import resolve_portfolio_id, utc_now_iso
from app.schemas import AutoTradeToggleRequest, OptionOrderRequest

router = APIRouter(prefix="/api/options", tags=["options"])


@router.post("/order", status_code=status.HTTP_201_CREATED)
async def create_option_order(
    body: OptionOrderRequest,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    user_pid = resolve_portfolio_id(user.id, "USER")
    return await request.app.state.options_engine.place_order(
        symbol=body.symbol,
        side=body.side,
        stake_usd=body.stake_usd,
        use_kelly=body.use_kelly,
        is_auto=False,
        portfolio_id=user_pid,
    )


@router.post("/close/{position_id}")
async def close_option_position(
    position_id: int,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    user_pid = resolve_portfolio_id(user.id, "USER")
    return await request.app.state.options_engine.close_position(
        position_id=position_id,
        close_reason="MANUAL_EARLY",
        portfolio_id=user_pid,
    )


@router.put("/auto-trade")
async def toggle_auto_trade(
    body: AutoTradeToggleRequest,
    request: Request,
    _admin: AuthUser = Depends(require_admin),
) -> dict[str, Any]:
    now_iso = utc_now_iso()
    async with request.app.state.db.transaction() as conn:
        await conn.execute(
            "UPDATE portfolio_settings SET auto_trade_enabled = ?, updated_at = ? WHERE user_id = 1",
            (1 if body.enabled else 0, now_iso),
        )
    return {
        "auto_trade_enabled": body.enabled,
        "updated_at": now_iso,
    }
