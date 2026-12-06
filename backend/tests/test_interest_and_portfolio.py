from __future__ import annotations

import math

import pytest


@pytest.mark.asyncio
async def test_health_wal_and_settings_validation(app_client) -> None:
    client, _ = app_client

    h = await client.get("/api/health")
    assert h.status_code == 200
    hd = h.json()
    assert hd["status"] == "ok"
    assert hd["db"]["journal_mode"] == "wal"

    s = await client.get("/api/portfolio/settings")
    assert s.status_code == 200
    sd = s.json()
    assert sd["cash_usd"] == 1000.0
    assert sd["auto_trade_enabled"] is False
    assert sd["max_open_positions"] == 3

    # Invalid settings rejected with 422
    bad = await client.put("/api/portfolio/settings", json={"spot_fee_pct": 99.0})
    assert bad.status_code == 422

    # Valid update
    ok = await client.put("/api/portfolio/settings", json={"tp_pct": 40.0, "sl_pct": 20.0})
    assert ok.status_code == 200
    assert ok.json()["tp_pct"] == 40.0


@pytest.mark.asyncio
async def test_interest_usd_and_try_deposit_accrue_withdraw(app_client) -> None:
    client, _ = app_client

    # Deposit $200 into USD vault (4.5%) and $100 into TRY vault (40.0%, fx=35 -> 3500 TRY)
    d1 = await client.post("/api/interest/deposit", json={"currency": "USD", "amount_usd": 200.0})
    assert d1.status_code == 200
    assert d1.json()["cash_after_usd"] == 800.0

    d2 = await client.post("/api/interest/deposit", json={"currency": "TRY", "amount_usd": 100.0})
    assert d2.status_code == 200
    assert math.isclose(d2.json()["deposited_local"], 3500.0, abs_tol=0.01)
    assert d2.json()["cash_after_usd"] == 700.0

    # Update TRY rate to 45%
    r_upd = await client.put("/api/interest/rate", json={"currency": "TRY", "annual_rate_pct": 45.0})
    assert r_upd.status_code == 200
    assert r_upd.json()["annual_rate_pct"] == 45.0

    # Accrue 10 days
    acc = await client.post("/api/interest/accrue", json={"days": 10})
    assert acc.status_code == 200
    acc_data = acc.json()
    assert acc_data["days_accrued"] == 10
    assert acc_data["accrued_total_usd"] > 0

    # Over-withdraw must fail with 400
    bad_w = await client.post("/api/interest/withdraw", json={"currency": "USD", "amount_local": 5000.0})
    assert bad_w.status_code == 400

    # Withdraw all from USD vault -> cash increases by principal + accrued > 900
    w_all = await client.post("/api/interest/withdraw", json={"currency": "USD", "withdraw_all": True})
    assert w_all.status_code == 200
    assert w_all.json()["cash_after_usd"] > 900.0


@pytest.mark.asyncio
async def test_portfolio_summary_csv_export_and_reset(app_client) -> None:
    client, _ = app_client

    # Create diverse portfolio: Gold + Interest + US Stock
    assert (await client.post("/api/spot/order", json={"symbol": "XAUUSD", "action": "BUY", "amount_usd": 100.0})).status_code == 201
    assert (await client.post("/api/spot/order", json={"symbol": "AAPL", "action": "BUY", "amount_usd": 100.0})).status_code == 201
    assert (await client.post("/api/interest/deposit", json={"currency": "USD", "amount_usd": 150.0})).status_code == 200

    summary_resp = await client.get("/api/portfolio/summary")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    # Cash $650 + Gold ~$99.90 + Stock ~$99.90 + Interest $150 = ~$999.80
    assert math.isclose(summary["equity_usd"], 999.80, abs_tol=0.5)
    alloc_sum = sum(seg["pct"] for seg in summary["allocation"])
    assert 99.5 <= alloc_sum <= 100.5

    # Positions endpoint returns open spots
    pos_resp = await client.get("/api/positions?status=open&asset_type=all")
    assert pos_resp.status_code == 200
    assert len(pos_resp.json()["positions"]) == 2

    # CSV export includes UTF-8 BOM and headers
    csv_resp = await client.get("/api/trades/export.csv")
    assert csv_resp.status_code == 200
    raw_bytes = csv_resp.content
    assert raw_bytes.startswith(b"\xef\xbb\xbf")
    text = raw_bytes.decode("utf-8-sig")
    assert "asset_type,symbol,action" in text
    assert "XAUUSD" in text
    assert "AAPL" in text

    # Portfolio reset clears everything cleanly
    reset_resp = await client.post("/api/portfolio/reset", json={"initial_balance_usd": 2500.0, "confirm": True})
    assert reset_resp.status_code == 200
    assert reset_resp.json()["cash_usd"] == 2500.0

    after_summary = (await client.get("/api/portfolio/summary")).json()
    assert after_summary["equity_usd"] == 2500.0
    assert after_summary["cash_usd"] == 2500.0
    assert (await client.get("/api/trades")).json()["total"] == 0

    # Market snapshot includes options, gold and portfolio summary
    snap_resp = await client.get("/api/market/snapshot")
    assert snap_resp.status_code == 200
    snap = snap_resp.json()
    assert snap["type"] == "market_tick"
    assert "BTCUSDT" in snap["options"]
    assert snap["portfolio"]["equity_usd"] == 2500.0
