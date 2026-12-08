from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, status

from app.auth.deps import AuthUser, require_active_user, require_admin
from app.db.database import resolve_portfolio_id
from app.schemas import SpotOrderRequest, WatchlistAddRequest

router = APIRouter(prefix="/api/spot", tags=["spot"])


@router.get("/quotes")
async def get_spot_quotes(
    request: Request,
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    return await request.app.state.spot_service.get_quotes()


@router.get("/watchlist")
async def get_spot_watchlist(
    request: Request,
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    return await request.app.state.spot_service.get_quotes()


@router.post("/watchlist", status_code=status.HTTP_201_CREATED)
async def add_watchlist_symbol(
    body: WatchlistAddRequest,
    request: Request,
    _user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    return await request.app.state.spot_service.add_watchlist_symbol(
        symbol=body.symbol,
        display_name=body.display_name,
        market_hint=body.market_hint,
    )


@router.delete("/watchlist/{symbol}")
async def delete_watchlist_symbol(
    symbol: str,
    request: Request,
    _admin: AuthUser = Depends(require_admin),
) -> dict[str, Any]:
    return await request.app.state.spot_service.remove_watchlist_symbol(symbol)


@router.post("/order", status_code=status.HTTP_201_CREATED)
async def create_spot_order(
    body: SpotOrderRequest,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    user_pid = resolve_portfolio_id(user.id, "USER")
    return await request.app.state.spot_service.execute_order(
        symbol=body.symbol,
        action=body.action,
        amount_usd=body.amount_usd,
        quantity=body.quantity,
        portfolio_id=user_pid,
    )
