from __future__ import annotations

import math

import pytest


@pytest.mark.asyncio
async def test_all_spendable_cash_uses_order_precision(app_client) -> None:
    client, app = app_client
    async with app.state.db.transaction() as conn:
        await conn.execute("UPDATE portfolios SET cash_usd = 2246.659987 WHERE id='USER'")
    summary = (await client.get("/api/portfolio/summary")).json()
    assert summary["cash_usd"] == 2246.66
    assert summary["spot_cash_usd"] == 2246.6599
    buy = await client.post(
        "/api/spot/order",
        json={"symbol": "XAUUSD", "action": "BUY", "amount_usd": summary["spot_cash_usd"]},
    )
    assert buy.status_code == 201
    assert (await client.get("/api/portfolio/summary")).json()["spot_cash_usd"] == 0
    positions = (await client.get("/api/positions")).json()["positions"]
    quantity = positions[0]["quantity"]
    assert quantity == buy.json()["quantity"]
    assert quantity != round(quantity, 6)
    sell = await client.post(
        "/api/spot/order",
        json={"symbol": "XAUUSD", "action": "SELL", "quantity": quantity},
    )
    assert sell.status_code == 201
    assert sell.json()["quantity"] == quantity
    assert (await client.get("/api/positions")).json()["positions"] == []


@pytest.mark.asyncio
async def test_gold_gram_calculation_and_spot_buy_sell(app_client) -> None:
    client, _ = app_client

    # PAXGUSDT = 3110.34768, USDTTRY = 35.0 -> XAUTRY_GR = 3500.0 TRY, XAUUSD = 3110.35 USD
    quotes_resp = await client.get("/api/spot/quotes")
    assert quotes_resp.status_code == 200
    quotes = quotes_resp.json()
    assert math.isclose(quotes["gold"]["gram"]["price_try"], 3500.0, abs_tol=0.05)
    assert math.isclose(quotes["gold"]["ons"]["price_usd"], 3110.35, abs_tol=0.05)

    # Buy $200 of XAUTRY_GR with 0.10% fee ($0.20 fee, $199.80 net -> 1.998 grams at 3500 TRY & fx 35)
    buy_resp = await client.post(
        "/api/spot/order",
        json={"symbol": "XAUTRY_GR", "action": "BUY", "amount_usd": 200.0},
    )
    assert buy_resp.status_code == 201
    buy = buy_resp.json()
    assert buy["symbol"] == "XAUTRY_GR"
    assert buy["currency"] == "TRY"
    assert math.isclose(buy["fee_usd"], 0.20, abs_tol=0.01)
    assert math.isclose(buy["quantity"], 1.998, abs_tol=0.005)
    assert math.isclose(buy["cash_after_usd"], 800.0, abs_tol=0.01)

    # Oversell must fail with 400
    oversell = await client.post(
        "/api/spot/order",
        json={"symbol": "XAUTRY_GR", "action": "SELL", "quantity": 5.0},
    )
    assert oversell.status_code == 400

    # Sell half
    sell_resp = await client.post(
        "/api/spot/order",
        json={"symbol": "XAUTRY_GR", "action": "SELL", "quantity": 0.999},
    )
    assert sell_resp.status_code == 201
    sell = sell_resp.json()
    assert sell["action"] == "SELL"
    assert sell["cash_after_usd"] > 899.0


@pytest.mark.asyncio
async def test_bist_stock_try_to_usd_and_market_closed_warning(app_client) -> None:
    client, _ = app_client

    # THYAO.IS is 350 TRY, fx = 35.0 -> $10/share, market_closed=True
    buy_resp = await client.post(
        "/api/spot/order",
        json={"symbol": "THYAO.IS", "action": "BUY", "amount_usd": 100.0},
    )
    assert buy_resp.status_code == 201
    data = buy_resp.json()
    assert data["symbol"] == "THYAO.IS"
    assert data["currency"] == "TRY"
    assert data["market_closed_warning"] is True
    assert math.isclose(data["quantity"], 9.99, abs_tol=0.02)

    # Cannot remove THYAO.IS from watchlist while position is open (409)
    del_resp = await client.delete("/api/spot/watchlist/THYAO.IS")
    assert del_resp.status_code == 409

    # Add and remove custom symbol (live feeds disabled -> added cleanly)
    add_resp = await client.post("/api/spot/watchlist", json={"symbol": "PETKM.IS", "display_name": "Petkim"})
    assert add_resp.status_code == 201
    assert add_resp.json()["currency"] == "TRY"

    del_ok = await client.delete("/api/spot/watchlist/PETKM.IS")
    assert del_ok.status_code == 200


@pytest.mark.asyncio
async def test_yahoo_payload_parse_and_429_stale_fallback(app_client) -> None:
    _, app = app_client
    yahoo = app.state.yahoo_feed

    sample_payload = {
        "chart": {
            "result": [
                {
                    "meta": {
                        "regularMarketPrice": 142.5,
                        "chartPreviousClose": 140.0,
                        "currency": "USD",
                        "shortName": "NVIDIA Corp.",
                        "marketState": "REGULAR",
                    },
                    "indicators": {"quote": [{"close": [140.0, 141.2, 142.5]}]},
                }
            ]
        }
    }
    parsed = yahoo.parse_chart_payload("NVDA", sample_payload)
    assert parsed is not None
    assert parsed.price_local == 142.5
    assert parsed.market_closed is False
    assert parsed.is_stale is False
    yahoo.set_quote(parsed)

    # Simulate 429 rate limit -> fallback returns cached quote with is_stale=True
    async def mock_429(_url, _params):
        return 429, None

    yahoo._http_get_json = mock_429
    fallback = await yahoo.fetch_symbol("NVDA", force=True)
    assert fallback is not None
    assert fallback.is_stale is True
    assert yahoo.is_rate_limited is True


@pytest.mark.asyncio
async def test_spot_sell_clears_sub_cent_dust_position(app_client) -> None:
    client, app = app_client

    # Buy $123.45 of XAUUSD (~3110.35 USD/oz) -> 8-decimal quantity with non-zero 7th/8th decimals
    buy_resp = await client.post(
        "/api/spot/order",
        json={"symbol": "XAUUSD", "action": "BUY", "amount_usd": 123.45},
    )
    assert buy_resp.status_code == 201
    old_qty = float(buy_resp.json()["quantity"])

    # Simulate frontend sending 6-decimal truncated quantity (leaves < $0.01 dust)
    truncated_qty = math.floor(old_qty * 1_000_000) / 1_000_000
    assert old_qty - truncated_qty > 1e-8

    sell_resp = await client.post(
        "/api/spot/order",
        json={"symbol": "XAUUSD", "action": "SELL", "quantity": truncated_qty},
    )
    assert sell_resp.status_code == 201
    sell = sell_resp.json()
    assert math.isclose(sell["quantity"], old_qty, abs_tol=1e-8)

    # Row must be completely removed from spot_positions
    row = await app.state.db.fetchone(
        "SELECT * FROM spot_positions WHERE portfolio_id = 'USER' AND symbol = 'XAUUSD'"
    )
    assert row is None

    pos_resp = await client.get("/api/positions", params={"status": "open"})
    assert pos_resp.status_code == 200
    assert pos_resp.json()["positions"] == []

    sum_resp = await client.get("/api/portfolio/summary")
    assert sum_resp.status_code == 200
    assert sum_resp.json()["win_rate"]["open_count"] == 0


@pytest.mark.asyncio
async def test_existing_dust_spot_position_hidden_from_positions_and_summary(app_client) -> None:
    client, app = app_client

    # Open one normal spot position
    buy_resp = await client.post(
        "/api/spot/order",
        json={"symbol": "THYAO.IS", "action": "BUY", "amount_usd": 100.0},
    )
    assert buy_resp.status_code == 201

    # Inject a legacy sub-cent dust row directly into DB (~$0.0016 at 3110.35 USD/oz)
    async with app.state.db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO spot_positions (
                portfolio_id, symbol, asset_type, currency, quantity, avg_cost_local,
                avg_cost_usd, cost_basis_usd, entry_fx_rate, opened_at, updated_at
            ) VALUES ('USER', 'XAUUSD', 'GOLD', 'USD', 0.0000005, 3110.35, 3110.35, 0.0016, 1.0, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """
        )

    pos_resp = await client.get("/api/positions", params={"status": "open"})
    assert pos_resp.status_code == 200
    symbols = [p["symbol"] for p in pos_resp.json()["positions"]]
    assert symbols == ["THYAO.IS"]

    sum_resp = await client.get("/api/portfolio/summary")
    assert sum_resp.status_code == 200
    assert sum_resp.json()["win_rate"]["open_count"] == 1
