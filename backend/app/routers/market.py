from __future__ import annotations

import asyncio
import time
from typing import Any

import orjson
from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect

from app.market.store import OPTION_SYMBOLS, current_window_bounds
from app.quant.pricing import build_symbol_market_view
from app.routers.duel import compute_duel_leader

router = APIRouter(tags=["market"])
MAX_WS_CONNECTIONS = 20
_active_ws_count = 0


async def build_market_tick_payload(app_state: Any) -> dict[str, Any]:
    now_ms = int(time.time() * 1000)
    store = app_state.market_store
    db = app_state.db
    summary_svc = app_state.summary_service

    store.roll_windows(now_ms)
    settings_row = await db.get_settings()
    start_ms, end_ms, tau_sec = current_window_bounds(now_ms)

    open_opts = await db.fetchall(
        "SELECT window_end_ms, stake_usd FROM option_positions WHERE status = 'OPEN'"
    )
    open_count = len(open_opts)
    window_risk_used = sum(
        float(r["stake_usd"]) for r in open_opts if int(r["window_end_ms"]) == end_ms
    )

    options_data: dict[str, Any] = {}
    for sym in OPTION_SYMBOLS:
        sym_state = store.get(sym)
        if sym_state is not None:
            options_data[sym] = build_symbol_market_view(
                sym_state,
                settings_row,
                now_ms=now_ms,
                open_positions_count=open_count,
                window_risk_used_usd=window_risk_used,
            )

    gold = store.gold_quotes()
    portfolio_summary = await summary_svc.get_summary(portfolio_id="USER")
    ai_summary = await summary_svc.get_summary(portfolio_id="AI")
    user_eq = float(portfolio_summary["equity_usd"])
    ai_eq = float(ai_summary["equity_usd"])
    duel_brief = {
        "user_equity_usd": round(user_eq, 2),
        "ai_equity_usd": round(ai_eq, 2),
        "leader": compute_duel_leader(user_eq, ai_eq),
        "spread_pct": round(
            float(portfolio_summary["total_return_pct"]) - float(ai_summary["total_return_pct"]),
            2,
        ),
    }

    return {
        "type": "market_tick",
        "ts_ms": now_ms,
        "ws_status": store.ws_status,
        "binance_connected": store.ws_status == "CONNECTED",
        "ws_latency_ms": store.last_msg_age_ms(now_ms),
        "usd_try": round(store.usd_try_rate, 4),
        "gold": {
            "ons_usd": gold["ons"]["price_usd"],
            "gram_try": gold["gram"]["price_try"],
            "gram_usd": gold["gram"]["price_usd"],
            "change_24h_pct": gold["ons"]["change_24h_pct"],
        },
        "window": {
            "start_ms": start_ms,
            "end_ms": end_ms,
            "tau_sec": round(tau_sec, 1),
        },
        "options": options_data,
        "portfolio": portfolio_summary,
        "duel": duel_brief,
    }


@router.get("/api/market/snapshot")
async def market_snapshot(request: Request) -> dict[str, Any]:
    return await build_market_tick_payload(request.app.state)


@router.websocket("/ws/market")
async def ws_market(websocket: WebSocket) -> None:
    global _active_ws_count
    if _active_ws_count >= MAX_WS_CONNECTIONS:
        await websocket.close(code=1013, reason="Too many active WebSocket connections")
        return
    await websocket.accept()
    _active_ws_count += 1
    interval_sec = max(0.2, request_interval(websocket))
    try:
        while True:
            payload = await build_market_tick_payload(websocket.app.state)
            await websocket.send_text(orjson.dumps(payload).decode("utf-8"))
            await asyncio.sleep(interval_sec)
    except (WebSocketDisconnect, asyncio.CancelledError):
        return
    finally:
        _active_ws_count = max(0, _active_ws_count - 1)


def request_interval(websocket: WebSocket) -> float:
    return float(websocket.app.state.settings.ws_broadcast_interval_ms) / 1000.0
