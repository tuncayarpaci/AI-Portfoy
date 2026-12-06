from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Query, Request

from app.errors import AppError, NotFoundError
from app.schemas import BacktestRunRequest

router = APIRouter(prefix="/api/backtest", tags=["backtest"])
_backtest_lock = asyncio.Lock()


@router.post("/run")
async def run_backtest(
    body: BacktestRunRequest,
    request: Request,
) -> dict[str, Any]:
    if _backtest_lock.locked():
        raise AppError(
            "Backtest zaten çalışıyor, lütfen bekleyin.",
            status_code=429,
            code="BACKTEST_BUSY",
        )
    async with _backtest_lock:
        return await request.app.state.backtest_service.run_and_save(
            symbol=body.symbol,
            interval=body.interval,
            days=body.days,
            initial_balance_usd=body.initial_balance_usd,
            min_edge_bps=body.min_edge_bps,
            kelly_fraction=body.kelly_fraction,
            max_spread_pct=body.max_spread_pct,
            max_trade_pct=body.max_trade_pct,
        )


@router.get("/runs")
async def list_backtest_runs(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    runs = await request.app.state.backtest_service.list_runs(limit=limit)
    return {"runs": runs}


@router.get("/runs/{run_id}")
async def get_backtest_run(
    run_id: int,
    request: Request,
) -> dict[str, Any]:
    run = await request.app.state.backtest_service.get_run(run_id)
    if run is None:
        raise NotFoundError(f"Backtest kaydı bulunamadı: #{run_id}")
    return run
