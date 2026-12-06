from __future__ import annotations

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.portfolio.summary import _sanitize_csv_cell


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_symbol",
    [
        "../etc/passwd",
        "AAPL/..",
        "..AAPL",
        "-BAD",
        "AAPL..IS",
        "AAPL?x=1",
        "AAPL#frag",
    ],
)
async def test_path_traversal_and_invalid_symbols_rejected(app_client, bad_symbol: str) -> None:
    client, app = app_client

    r_order = await client.post(
        "/api/spot/order",
        json={"symbol": bad_symbol, "action": "BUY", "amount_usd": 50.0},
    )
    assert r_order.status_code == 422

    r_wl = await client.post("/api/spot/watchlist", json={"symbol": bad_symbol})
    assert r_wl.status_code == 422

    # Yahoo feed directly rejects invalid symbols without making HTTP requests
    fetched = await app.state.yahoo_feed.fetch_symbol(bad_symbol, force=True)
    assert fetched is None


@pytest.mark.asyncio
async def test_watchlist_max_50_symbol_limit(app_client) -> None:
    client, app = app_client
    # Seeded default watchlist has 43 symbols; fill up to 100
    existing = await app.state.db.fetchall("SELECT symbol FROM watchlist_symbols")
    to_add = 100 - len(existing)
    for i in range(to_add):
        resp = await client.post("/api/spot/watchlist", json={"symbol": f"TST{i:02d}"})
        assert resp.status_code == 201

    # 101st symbol must be rejected with 400
    over = await client.post("/api/spot/watchlist", json={"symbol": "OVER101"})
    assert over.status_code == 400
    assert over.json()["code"] == "WATCHLIST_LIMIT_REACHED"


@pytest.mark.asyncio
async def test_csv_formula_injection_sanitization(app_client) -> None:
    client, app = app_client

    # Direct helper checks
    assert _sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert _sanitize_csv_cell("+1+1") == "'+1+1"
    assert _sanitize_csv_cell("-2+3") == "'-2+3"
    assert _sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert _sanitize_csv_cell("\t=1") == "'\t=1"
    assert _sanitize_csv_cell("\r=1") == "'\r=1"
    assert _sanitize_csv_cell("AAPL") == "AAPL"
    assert _sanitize_csv_cell(-12.5) == -12.5

    # End-to-end CSV export check with formula-like text in DB
    async with app.state.db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO trades (
                asset_type, symbol, action, side, currency, quantity,
                price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                close_reason, ref_id, created_at
            ) VALUES ('US_STOCK', '=EVIL', 'BUY', 'LONG', 'USD', 1.0,
                      10.0, 1.0, 10.0, 0.01, 0.0, '@SUM(A1)', 1, '2026-12-06T00:00:00Z')
            """
        )

    csv_resp = await client.get("/api/trades/export.csv")
    assert csv_resp.status_code == 200
    text = csv_resp.content.decode("utf-8-sig")
    assert "'=EVIL" in text
    assert "'@SUM(A1)" in text


@pytest.mark.asyncio
async def test_security_headers_and_prod_docs_disabled(tmp_path) -> None:
    settings = Settings(
        app_env="production",
        database_path=str(tmp_path / "prod_test.db"),
        static_dir=str(tmp_path / "no_static"),
        enable_live_feeds=False,
    )
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
            h = await client.get("/api/health")
            assert h.status_code == 200
            assert h.headers.get("x-content-type-options") == "nosniff"

            docs = await client.get("/docs")
            assert docs.status_code == 404
            redoc = await client.get("/redoc")
            assert redoc.status_code == 404


@pytest.mark.asyncio
async def test_backtest_lock_returns_429_when_busy(app_client) -> None:
    client, _ = app_client
    from app.routers import backtest as bt_router

    await bt_router._backtest_lock.acquire()
    try:
        resp = await client.post(
            "/api/backtest/run",
            json={"symbol": "BTCUSDT", "interval": "1m", "days": 2},
        )
        assert resp.status_code == 429
        assert resp.json()["code"] == "BACKTEST_BUSY"
    finally:
        bt_router._backtest_lock.release()
