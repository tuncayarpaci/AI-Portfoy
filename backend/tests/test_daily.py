from datetime import datetime, timedelta

import pytest

from app.auth.deps import AuthUser, require_active_user
from app.db import database
from app.portfolio import summary


async def read_daily(client):
    response = await client.get("/api/portfolio/daily")
    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
async def test_missing_quotes_do_not_create_or_replace_daily_opening(app_client):
    client, app = app_client
    assert (await client.post("/api/spot/order", json={
        "symbol": "AAPL", "action": "BUY", "quantity": 1,
    })).status_code == 201
    db = app.state.db
    quote = app.state.yahoo_feed.get_cached("AAPL")
    quote.is_stale = True
    unavailable = await client.get("/api/portfolio/daily")
    assert unavailable.status_code == 503 and "AAPL" in unavailable.json()["detail"]
    assert not await db.fetchone("SELECT * FROM daily_openings")
    quote.is_stale = False
    quote.price_local = 230
    # USD hisse ve boş TRY kasası için kur zorunlu değil.
    app.state.market_store.get("USDTTRY").price = 0
    first = await read_daily(client)
    assert first["pnl_usd"] == 0
    quote.price_local = 0
    assert (await client.get("/api/portfolio/daily")).status_code == 503
    quote.price_local = 235
    result = await read_daily(client)
    assert result["since"] == first["since"]
    assert result["pnl_usd"] == 5


@pytest.mark.asyncio
async def test_unlisted_tefas_uses_current_catalog_price_over_stale_cache(app_client, monkeypatch):
    client, app = app_client
    db = app.state.db
    monkeypatch.setattr(summary, "_istanbul_now", lambda: "2026-12-28T09:30:00+03:00")
    async with db.transaction() as conn:
        # Pazartesi sabahı henüz yeni fiyat gelmedi, cuma fiyatı kullanılır.
        await conn.execute("""
            INSERT INTO tefas_fund_catalog(symbol, title, search_key, price_try, price_date, updated_at)
            VALUES('ZZZ', 'Fon', 'fon', 35, '2026-12-25', '2026-12-28T06:00:00Z')
        """)
    buy = await client.post("/api/spot/order", json={"symbol": "ZZZ", "action": "BUY", "quantity": 10})
    assert buy.status_code == 201
    assert (await read_daily(client))["pnl_usd"] == 0
    async with db.transaction() as conn:
        await conn.execute("UPDATE tefas_fund_catalog SET price_try=42 WHERE symbol='ZZZ'")
    assert (await read_daily(client))["contributions"] == [{"symbol": "ZZZ", "pnl_usd": 2.0}]
    for value, price_date, updated in [
        (42, "2026-12-24", "2026-12-28T06:00:00Z"),
        (42, "2026-12-28", "2026-12-20T06:00:00Z"),
        (0, "2026-12-28", "2026-12-28T06:00:00Z"),
    ]:
        async with db.transaction() as conn:
            await conn.execute(
                "UPDATE tefas_fund_catalog SET price_try=?, price_date=?, updated_at=? WHERE symbol='ZZZ'",
                (value, price_date, updated),
            )
        result = await client.get("/api/portfolio/daily")
        assert result.status_code == 503 and "ZZZ" in result.json()["detail"]


@pytest.mark.asyncio
async def test_unpriced_vault_does_not_block_other_openings(app_client, monkeypatch):
    client, app = app_client
    db = app.state.db
    async with db.transaction() as conn:
        await conn.execute("INSERT INTO users (id, email, status) VALUES (2, 'user@example.org', 'active')")
    await db.ensure_user_portfolios(2)
    assert (await client.post("/api/interest/deposit", json={"currency": "TRY", "amount_usd": 200})).status_code == 200
    rate = app.state.market_store.get("USDTTRY")
    rate.price = 0
    assert (await client.get("/api/portfolio/daily")).status_code == 503
    svc = app.state.summary_service
    original = svc.record_equity_snapshot

    async def one_pass():
        svc._stop_event.set()
        await original()

    monkeypatch.setattr(svc, "record_equity_snapshot", one_pass)
    await svc.run_snapshot_loop()
    assert await db.fetchall("SELECT portfolio_id FROM daily_openings") == [{"portfolio_id": "U2:USER"}]
    rate.price = 35
    assert (await read_daily(client))["pnl_usd"] == 0
    rate.price = 0
    assert (await client.get("/api/portfolio/daily")).status_code == 503


@pytest.mark.asyncio
async def test_net_excludes_top_up_and_includes_fees_and_other(app_client):
    client, _ = app_client
    first = await read_daily(client)
    assert datetime.fromisoformat(first["since"]).utcoffset() == timedelta(hours=3)
    assert first["pnl_usd"] == 0
    assert (await client.post("/api/duel/top-up", json={"amount_usd": 5000})).status_code == 200
    assert await read_daily(client) == first
    buy = await client.post("/api/spot/order", json={"symbol": "AAPL", "action": "BUY", "amount_usd": 100})
    assert buy.status_code == 201
    result = await read_daily(client)
    assert result["contributions"] == [{"symbol": "AAPL", "pnl_usd": -0.1}]
    assert result["pnl_usd"] == -0.1
    await client.post("/api/interest/deposit", json={"currency": "USD", "amount_usd": 500})
    await client.post("/api/interest/accrue", json={"days": 10})
    result = await read_daily(client)
    assert result["other_usd"] > 0
    assert result["pnl_usd"] == pytest.approx(result["other_usd"] - 0.1)


@pytest.mark.asyncio
async def test_overnight_holding_partial_and_full_sale_then_reset(app_client, monkeypatch):
    client, app = app_client
    monkeypatch.setattr(summary, "_istanbul_now", lambda: "2026-12-30T23:59:59+03:00")
    await read_daily(client)
    assert (await client.post("/api/spot/order", json={
        "symbol": "AAPL", "action": "BUY", "quantity": 2,
    })).status_code == 201
    quote = app.state.yahoo_feed.get_cached("AAPL")
    quote.price_local = 250
    assert (await read_daily(client))["pnl_usd"] == 99.6
    monkeypatch.setattr(summary, "_istanbul_now", lambda: "2026-12-31T00:00:05+03:00")
    new_day = await read_daily(client)
    assert new_day["since"] == "2026-12-31T00:00:05+03:00"
    assert new_day["pnl_usd"] == 0
    assert (await app.state.db.fetchone("SELECT count(*) n FROM daily_openings"))["n"] == 1
    quote.price_local = 260
    for expected in (19.74, 19.48):
        sell = await client.post("/api/spot/order", json={"symbol": "AAPL", "action": "SELL", "quantity": 1})
        assert sell.status_code == 201
        result = await read_daily(client)
        assert result["contributions"] == [{"symbol": "AAPL", "pnl_usd": expected}]
        assert result["pnl_usd"] == expected
        assert result["other_usd"] == 0
    await client.post("/api/portfolio/reset", json={"initial_balance_usd": 1500, "confirm": True})
    assert await read_daily(client) == new_day


@pytest.mark.asyncio
async def test_daily_uses_authenticated_user(app_client):
    client, app = app_client
    db = app.state.db
    async with db.transaction() as conn:
        await conn.execute("INSERT INTO users (id, email, status) VALUES (2, 'second@example.org', 'active')")
    await db.ensure_user_portfolios(2)
    first = await read_daily(client)
    await client.post("/api/spot/order", json={"symbol": "AAPL", "action": "BUY", "amount_usd": 100})
    app.dependency_overrides[require_active_user] = lambda: AuthUser(
        2, "second@example.org", "Second", None, "user", "active"
    )
    second = (await client.get("/api/portfolio/daily?portfolio_id=USER&user_id=1")).json()
    assert second["pnl_usd"] == 0
    assert not second["contributions"]
    await client.post("/api/spot/order", json={"symbol": "XAUUSD", "action": "BUY", "amount_usd": 200})
    assert (await read_daily(client))["contributions"] == [{"symbol": "XAUUSD", "pnl_usd": -0.2}]
    app.dependency_overrides.clear()
    own = await read_daily(client)
    assert own["since"] == first["since"]
    assert own["contributions"] == [{"symbol": "AAPL", "pnl_usd": -0.1}]


@pytest.mark.asyncio
async def test_upgrade_from_v9_and_restart_preserve_portfolio_and_opening(tmp_path, monkeypatch):
    old = tmp_path / "v9"
    old.mkdir()
    for script in database.MIGRATIONS_DIR.glob("00*.sql"):
        (old / script.name).write_bytes(script.read_bytes())
    db = database.Database(str(tmp_path / "upgrade.db"))
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS_DIR", old)
        await db.connect()
        try:
            async with db.transaction() as conn:
                await conn.execute("UPDATE portfolios SET cash_usd=123.45 WHERE id='USER'")
        finally:
            await db.close()
    await db.connect()
    try:
        assert (await db.fetchone("SELECT cash_usd FROM portfolios WHERE id='USER'"))["cash_usd"] == 123.45
        async with db.transaction() as conn:
            await conn.execute(
                "INSERT INTO daily_openings VALUES ('USER', '2026-12-31T00:01:00+03:00', 42, '{}', 0)"
            )
    finally:
        await db.close()
    await db.connect()
    try:
        assert (await db.fetchone("SELECT total_return_usd FROM daily_openings WHERE portfolio_id='USER'"))[
            "total_return_usd"
        ] == 42
        assert not await db.fetchall("PRAGMA foreign_key_check")
    finally:
        await db.close()
