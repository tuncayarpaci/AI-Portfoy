from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, status

from app.db.database import utc_now_iso
from app.schemas import AutoTradeToggleRequest, OptionOrderRequest

router = APIRouter(prefix="/api/options", tags=["options"])


@router.post("/order", status_code=status.HTTP_201_CREATED)
async def create_option_order(
    body: OptionOrderRequest,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.options_engine.place_order(
        symbol=body.symbol,
        side=body.side,
        stake_usd=body.stake_usd,
        use_kelly=body.use_kelly,
        is_auto=False,
    )


@router.post("/close/{position_id}")
async def close_option_position(
    position_id: int,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.options_engine.close_position(
        position_id=position_id,
        close_reason="MANUAL_EARLY",
    )


@router.put("/auto-trade")
async def toggle_auto_trade(
    body: AutoTradeToggleRequest,
    request: Request,
) -> dict[str, Any]:
    now_iso = utc_now_iso()
    async with request.app.state.db.transaction() as conn:
        await conn.execute(
            "UPDATE portfolio_settings SET auto_trade_enabled = ?, updated_at = ? WHERE id = 1",
            (1 if body.enabled else 0, now_iso),
        )
    return {
        "auto_trade_enabled": body.enabled,
        "updated_at": now_iso,
    }
