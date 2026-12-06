from __future__ import annotations

import time
from pathlib import Path
from typing import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.market.store import current_window_bounds
from app.market.yahoo_feed import StockQuote


@pytest.fixture
async def app_client(tmp_path: Path) -> AsyncIterator[tuple[AsyncClient, object]]:
    db_file = tmp_path / "test_quant.db"
    settings = Settings(
        app_env="test",
        database_path=str(db_file),
        static_dir=str(tmp_path / "no_static"),
        enable_live_feeds=False,
    )
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        # Seed deterministic market data into in-memory store
        now_ms = int(time.time() * 1000)
        start_ms, _, _ = current_window_bounds(now_ms)
        store = app.state.market_store
        store.ws_status = "CONNECTED"
        store.update_book_ticker("BTCUSDT", 99990.0, 100010.0, now_ms=now_ms)
        store.set_window_strike("BTCUSDT", start_ms, 100000.0)
        store.update_book_ticker("ETHUSDT", 2999.0, 3001.0, now_ms=now_ms)
        store.set_window_strike("ETHUSDT", start_ms, 3000.0)
        store.update_book_ticker("SOLUSDT", 199.9, 200.1, now_ms=now_ms)
        store.set_window_strike("SOLUSDT", start_ms, 200.0)
        store.update_book_ticker("XRPUSDT", 2.499, 2.501, now_ms=now_ms)
        store.set_window_strike("XRPUSDT", start_ms, 2.5)
        store.update_book_ticker("PAXGUSDT", 3110.34768, 3110.34768, now_ms=now_ms)
        store.update_book_ticker("USDTTRY", 35.0, 35.0, now_ms=now_ms)

        # Seed deterministic Yahoo quotes
        app.state.yahoo_feed.set_quote(
            StockQuote(
                symbol="AAPL",
                asset_type="US_STOCK",
                display_name="Apple Inc.",
                currency="USD",
                price_local=200.0,
                prev_close=195.0,
                change_pct=2.56,
                sparkline=[195.0, 198.0, 200.0],
                market_closed=False,
                is_stale=False,
                fetched_at_mono=time.monotonic(),
            )
        )
        app.state.yahoo_feed.set_quote(
            StockQuote(
                symbol="THYAO.IS",
                asset_type="BIST_STOCK",
                display_name="Türk Hava Yolları",
                currency="TRY",
                price_local=350.0,
                prev_close=340.0,
                change_pct=2.94,
                sparkline=[340.0, 345.0, 350.0],
                market_closed=True,
                is_stale=False,
                fetched_at_mono=time.monotonic(),
            )
        )

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client, app
