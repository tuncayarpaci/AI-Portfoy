from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.auth.deps import AuthUser, require_active_user, require_admin
from app.db.database import resolve_portfolio_id, utc_now_iso
from app.errors import AppError
from app.schemas import PortfolioResetRequest, PortfolioSettingsUpdate

router = APIRouter(prefix="/api", tags=["portfolio"])


@router.get("/portfolio/summary")
async def portfolio_summary(
    request: Request,
    portfolio_id: Literal["USER", "AI"] = Query(default="USER"),
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    pid = resolve_portfolio_id(user.id, portfolio_id)
    return await request.app.state.summary_service.get_summary(portfolio_id=pid)


@router.get("/portfolio/daily")
async def portfolio_daily(
    request: Request,
    user: Annotated[AuthUser, Depends(require_active_user)],
) -> dict[str, Any]:
    return await request.app.state.summary_service.get_daily(resolve_portfolio_id(user.id))


@router.get("/portfolio/settings")
async def get_portfolio_settings(
    request: Request,
    _admin: AuthUser = Depends(require_admin),
) -> dict[str, Any]:
    row = await request.app.state.db.get_settings(user_id=1)
    return {
        "initial_balance_usd": float(row["initial_balance_usd"]),
        "cash_usd": float(row["cash_usd"]),
        "spot_fee_pct": float(row["spot_fee_pct"]),
        "auto_trade_enabled": bool(row["auto_trade_enabled"]),
        "max_open_positions": int(row["max_open_positions"]),
        "max_window_risk_usd": float(row["max_window_risk_usd"]),
        "kelly_fraction": float(row["kelly_fraction"]),
        "tp_pct": float(row["tp_pct"]),
        "sl_pct": float(row["sl_pct"]),
        "min_edge_bps": float(row["min_edge_bps"]),
        "max_spread_pct": float(row["max_spread_pct"]),
        "default_trade_usd": float(row["default_trade_usd"]),
        "updated_at": row["updated_at"],
    }


@router.put("/portfolio/settings")
async def update_portfolio_settings(
    body: PortfolioSettingsUpdate,
    request: Request,
    admin: AuthUser = Depends(require_admin),
) -> dict[str, Any]:
    updates = body.model_dump(exclude_none=True)
    if not updates:
        return await get_portfolio_settings(request, admin)

    if "auto_trade_enabled" in updates:
        updates["auto_trade_enabled"] = 1 if updates["auto_trade_enabled"] else 0
    updates["updated_at"] = utc_now_iso()

    allowed = {
        "spot_fee_pct",
        "auto_trade_enabled",
        "max_open_positions",
        "max_window_risk_usd",
        "kelly_fraction",
        "tp_pct",
        "sl_pct",
        "min_edge_bps",
        "max_spread_pct",
        "default_trade_usd",
        "updated_at",
    }
    cols = [k for k in updates if k in allowed]
    set_clause = ", ".join(f"{c} = ?" for c in cols)
    values = [updates[c] for c in cols]

    async with request.app.state.db.transaction() as conn:
        await conn.execute(
            f"UPDATE portfolio_settings SET {set_clause} WHERE user_id = 1",
            tuple(values),
        )

    return await get_portfolio_settings(request, admin)


@router.post("/portfolio/reset")
async def reset_portfolio(
    body: PortfolioResetRequest,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    if not body.confirm:
        raise AppError("Sıfırlama için confirm=true gereklidir", status_code=400, code="CONFIRM_REQUIRED")
    return await request.app.state.summary_service.reset_portfolio(
        body.initial_balance_usd,
        scope=body.scope,
        user_id=user.id,
    )


@router.get("/portfolio/equity-curve")
async def portfolio_equity_curve(
    request: Request,
    range: str = Query(default="7d", pattern="^(1d|7d|30d|all)$"),
    portfolio_id: Literal["USER", "AI"] = Query(default="USER"),
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    pid = resolve_portfolio_id(user.id, portfolio_id)
    return await request.app.state.summary_service.get_equity_curve(range, portfolio_id=pid)


@router.get("/positions")
async def list_positions(
    request: Request,
    status: str = Query(default="open", pattern="^(open|closed|all)$"),
    asset_type: str = Query(default="all"),
    portfolio_id: Literal["USER", "AI"] = Query(default="USER"),
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    pid = resolve_portfolio_id(user.id, portfolio_id)
    return await request.app.state.summary_service.get_positions(
        status=status,
        asset_type=asset_type,
        portfolio_id=pid,
    )


@router.get("/trades")
async def list_trades(
    request: Request,
    asset_type: str = Query(default="all"),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    portfolio_id: Literal["USER", "AI"] = Query(default="USER"),
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    pid = resolve_portfolio_id(user.id, portfolio_id)
    return await request.app.state.summary_service.get_trades(
        asset_type=asset_type,
        limit=limit,
        offset=offset,
        portfolio_id=pid,
    )


@router.get("/trades/export.csv")
async def export_trades_csv(
    request: Request,
    asset_type: str = Query(default="all"),
    portfolio_id: Literal["USER", "AI"] = Query(default="USER"),
    user: AuthUser = Depends(require_active_user),
) -> StreamingResponse:
    pid = resolve_portfolio_id(user.id, portfolio_id)
    csv_content = await request.app.state.summary_service.build_trades_csv(
        asset_type=asset_type,
        portfolio_id=pid,
    )
    return StreamingResponse(
        iter([csv_content.encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="quant_paper_trades.csv"'},
    )
