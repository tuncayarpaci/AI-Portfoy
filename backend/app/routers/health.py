from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    state = request.app.state
    journal_mode = await state.db.get_journal_mode()
    uptime_sec = int(time.monotonic() - state.started_at_mono)
    store = state.market_store
    yahoo = state.yahoo_feed
    fundamentals = getattr(state, "fundamentals_service", None)

    return {
        "status": "ok",
        "uptime_sec": uptime_sec,
        "db": {
            "ok": True,
            "journal_mode": journal_mode,
        },
        "binance_ws": {
            "status": store.ws_status,
            "connected": store.ws_status == "CONNECTED",
            "last_msg_age_ms": store.last_msg_age_ms(),
            "reconnect_count": store.reconnect_count,
            "last_error": store.last_error,
        },
        "yahoo_feed": {
            "cached_symbols": yahoo.cached_count,
            "rate_limited": yahoo.is_rate_limited,
        },
        "fundamentals_cache": {
            "cached_entries": fundamentals.cached_count if fundamentals is not None else 0,
        },
    }
