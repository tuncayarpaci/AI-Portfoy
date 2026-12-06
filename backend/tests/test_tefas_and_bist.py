from __future__ import annotations

import math
import time

import pytest

from app.market.tefas_feed import TefasQuote, is_valid_tefas_code


@pytest.mark.asyncio
async def test_migration_003_seeds_bist_16_and_tefas_10(app_client) -> None:
    client, app = app_client
    db = app.state.db

    bist = await db.fetchall("SELECT symbol FROM watchlist_symbols WHERE asset_type = 'BIST_STOCK'")
    tefas = await db.fetchall("SELECT symbol, data_source, currency FROM watchlist_symbols WHERE asset_type = 'TEFAS_FUND'")
    assert len(bist) == 16
    assert len(tefas) == 10
    assert all(r["data_source"] == "TEFAS" and r["currency"] == "TRY" for r in tefas)

    bist_syms = {r["symbol"] for r in bist}
    for expected in ("EREGL.IS", "TUPRS.IS", "SISE.IS", "SAHOL.IS", "ISCTR.IS", "YKBNK.IS", "FROTO.IS", "TCELL.IS", "SASA.IS", "PGSUS.IS"):
        assert expected in bist_syms

    tefas_syms = {r["symbol"] for r in tefas}
    for expected in ("AFT", "YAY", "MAC", "TCD", "IIH", "NNF", "PPN", "TI1", "TCA", "AFA"):
        assert expected in tefas_syms

    fk = await db.fetchall("PRAGMA foreign_key_check;")
    assert fk == []

    quotes = (await client.get("/api/spot/quotes")).json()
    assert len(quotes["funds"]) == 10
    assert len(quotes["assets"]) == 43


@pytest.mark.asyncio
async def test_tefas_mock_api_add_and_try_to_usd_spot_trade(app_client) -> None:
    client, app = app_client
    tefas = app.state.tefas_feed

    # SSRF / regex validation
    assert is_valid_tefas_code("AFT") is True
    assert is_valid_tefas_code("TI1") is True
    assert is_valid_tefas_code("../EVIL") is False
    assert is_valid_tefas_code("TOOLONG") is False

    # Mock TEFAS HTTP POST response for custom fund GMR
    async def mock_tefas_post(_url, payload, _headers):
        code = payload["fonKodu"]
        return 200, {
            "resultList": [
                {"fonKodu": code, "fonUnvan": "Inveo Portföy İkinci Hisse Senedi Fonu", "tarih": "04.12.2026", "fiyat": 3.40},
                {"fonKodu": code, "fonUnvan": "Inveo Portföy İkinci Hisse Senedi Fonu", "tarih": "05.12.2026", "fiyat": 3.50},
            ]
        }

    tefas._http_post_json = mock_tefas_post

    # Add custom TEFAS fund via market_hint="TEFAS"
    add_resp = await client.post(
        "/api/spot/watchlist",
        json={"symbol": "GMR", "market_hint": "TEFAS"},
    )
    assert add_resp.status_code == 201
    added = add_resp.json()
    assert added["symbol"] == "GMR"
    assert added["asset_type"] == "TEFAS_FUND"
    assert added["data_source"] == "TEFAS"
    assert added["currency"] == "TRY"
    assert math.isclose(added["price_local"], 3.50, abs_tol=1e-4)
    assert "Inveo" in added["display_name"]

    # Seed AFT quote (3.50 TRY; fx = 35.0 -> $0.10/share) and execute BUY + SELL
    tefas.set_quote(
        TefasQuote(
            symbol="AFT",
            display_name="Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu",
            price_local=3.50,
            prev_close=3.40,
            change_pct=2.94,
            sparkline=[3.40, 3.50],
            is_stale=False,
            fetched_at_mono=time.monotonic(),
        )
    )

    buy_resp = await client.post(
        "/api/spot/order",
        json={"symbol": "AFT", "action": "BUY", "amount_usd": 100.0},
    )
    assert buy_resp.status_code == 201
    buy = buy_resp.json()
    assert buy["asset_type"] == "TEFAS_FUND"
    assert buy["currency"] == "TRY"
    assert math.isclose(buy["quantity"], 999.0, abs_tol=1.0)
    assert math.isclose(buy["cash_after_usd"], 900.0, abs_tol=0.05)

    # Summary includes funds_usd and allocation["funds"]
    summary = (await client.get("/api/portfolio/summary")).json()
    assert summary["funds_usd"] > 99.0
    funds_alloc = next(a for a in summary["allocation"] if a["key"] == "funds")
    assert funds_alloc["label"] == "TEFAS Fonları"
    assert funds_alloc["value_usd"] > 99.0

    # Positions filtered by TEFAS_FUND
    pos_resp = await client.get("/api/positions?status=open&asset_type=TEFAS_FUND")
    assert pos_resp.status_code == 200
    assert len(pos_resp.json()["positions"]) == 1
    assert pos_resp.json()["positions"][0]["symbol"] == "AFT"

    # Sell half
    sell_resp = await client.post(
        "/api/spot/order",
        json={"symbol": "AFT", "action": "SELL", "amount_usd": 50.0},
    )
    assert sell_resp.status_code == 201
    assert sell_resp.json()["action"] == "SELL"
    assert sell_resp.json()["cash_after_usd"] > 949.0


@pytest.mark.asyncio
async def test_smart_watchlist_bist_hint_appends_is_suffix(app_client) -> None:
    client, _ = app_client

    # market_hint="BIST" automatically appends .IS to PETKM -> PETKM.IS
    add_resp = await client.post(
        "/api/spot/watchlist",
        json={"symbol": "PETKM", "display_name": "Petkim", "market_hint": "BIST"},
    )
    assert add_resp.status_code == 201
    data = add_resp.json()
    assert data["symbol"] == "PETKM.IS"
    assert data["asset_type"] == "BIST_STOCK"
    assert data["currency"] == "TRY"
    assert data["data_source"] == "YAHOO"

    # Cleanup
    del_resp = await client.delete("/api/spot/watchlist/PETKM.IS")
    assert del_resp.status_code == 200
