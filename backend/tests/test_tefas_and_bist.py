from __future__ import annotations

import math
import time

import pytest

from app.market.tefas_catalog import TefasCatalogEntry, normalize_tr_search_key
from app.market.tefas_feed import (
    TEFAS_ALLOCATION_URL,
    TefasQuote,
    is_valid_tefas_code,
    parse_bulk_tefas_allocations,
)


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


@pytest.mark.asyncio
async def test_bulk_tefas_allocations_aum_and_spot_watchlist_enrichment(app_client) -> None:
    client, app = app_client
    tefas = app.state.tefas_feed
    catalog = app.state.tefas_catalog
    db = app.state.db

    # 1. parse_tefas_payload extracts portfoyBuyukluk -> aum_try and kisiSayisi -> investor_count
    parsed_quote = tefas.parse_tefas_payload(
        "AFT",
        {
            "resultList": [
                {
                    "fonKodu": "AFT",
                    "fonUnvan": "Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu",
                    "tarih": "09.12.2026",
                    "fiyat": 3.40,
                    "portfoyBuyukluk": 8_100_000_000.0,
                    "kisiSayisi": 140000,
                },
                {
                    "fonKodu": "AFT",
                    "fonUnvan": "Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu",
                    "tarih": "10.12.2026",
                    "fiyat": 3.55,
                    "portfoyBuyukluk": 8_450_123_456.789,
                    "kisiSayisi": 142580,
                },
            ]
        },
    )
    assert parsed_quote is not None
    assert parsed_quote.aum_try == 8_450_123_456.79
    assert parsed_quote.investor_count == 142580
    tefas.set_quote(parsed_quote)

    no_aum_quote = tefas.parse_tefas_payload(
        "MAC",
        {
            "resultList": [
                {
                    "fonKodu": "MAC",
                    "fonUnvan": "Marmara Capital Hisse Senedi Fonu",
                    "tarih": "10.12.2026",
                    "fiyat": 42.10,
                    "portfoyBuyukluk": 0,
                    "kisiSayisi": 0,
                }
            ]
        },
    )
    assert no_aum_quote is not None
    assert no_aum_quote.aum_try is None
    assert no_aum_quote.investor_count is None
    tefas.set_quote(no_aum_quote)

    # Seed catalog entry for MAC & TCA to verify risk_level, category and catalog AUM fallback
    await catalog._persist_entries(
        [
            TefasCatalogEntry(
                symbol="MAC",
                fund_type="YAT",
                title="Marmara Capital Hisse Senedi Fonu",
                search_key=normalize_tr_search_key("MAC Marmara Capital Hisse Senedi Fonu"),
                category="Hisse Senedi Şemsiye Fonu",
                tefas_traded=True,
                risk_level=6,
                price_try=42.10,
                prev_price_try=41.50,
                daily_change_pct=1.45,
                price_date="2026-12-10",
                aum_try=3_250_000_000.0,
                investor_count=48200,
                return_1m_pct=6.5,
                return_3m_pct=14.2,
                return_6m_pct=28.0,
                return_ytd_pct=45.0,
                return_1y_pct=72.4,
                return_3y_pct=210.0,
                return_5y_pct=520.0,
                updated_at="2026-12-10T10:00:00Z",
            ),
            TefasCatalogEntry(
                symbol="TCA",
                fund_type="YAT",
                title="Ziraat Portföy Altın Katılım Fonu",
                search_key=normalize_tr_search_key("TCA Ziraat Portföy Altın Katılım Fonu"),
                category="Kıymetli Madenler Şemsiye Fonu",
                tefas_traded=True,
                risk_level=5,
                price_try=12.80,
                prev_price_try=12.60,
                daily_change_pct=1.59,
                price_date="2026-12-10",
                aum_try=6_100_000_000.0,
                investor_count=91500,
                return_1m_pct=4.1,
                return_3m_pct=11.0,
                return_6m_pct=24.0,
                return_ytd_pct=39.0,
                return_1y_pct=64.0,
                return_3y_pct=190.0,
                return_5y_pct=410.0,
                updated_at="2026-12-10T10:00:00Z",
                is_participation=True,
            ),
        ]
    )
    await catalog.load_from_db()

    # 2. Pure parser test for bulk dagilimSiraliGetirT payload across multiple funds
    bulk_payload = {
        "resultList": [
            {"fonKodu": "AFT", "tarih": "09.12.2026", "yhs": 75.0, "tr": 25.0},
            {"fonKodu": "AFT", "tarih": "10.12.2026", "yhs": 82.4, "yyf": 10.6, "tr": 7.0},
            {"fonKodu": "AFA", "tarih": "10.12.2026", "yhs": 91.2, "vint": 8.8},
            {"fonKodu": "TCA", "tarih": "10.12.2026", "km": 74.5, "kmkks": 25.5},
            {"fonKodu": "MAC", "tarih": "10.12.2026", "hs": 94.0, "vm": 2.5, "vdm": 3.5},
            {"fonKodu": "EMPTY", "tarih": "10.12.2026", "hs": 0.0},
            {"fonKodu": "../BAD", "tarih": "10.12.2026", "hs": 100.0},
        ]
    }
    parsed_bulk = parse_bulk_tefas_allocations(bulk_payload)
    assert set(parsed_bulk.keys()) == {"AFT", "AFA", "TCA", "MAC"}
    assert parsed_bulk["AFT"] == (
        [
            {"label": "Yabancı Hisse", "pct": 82.4},
            {"label": "Yatırım Fonları Katılma Payları", "pct": 10.6},
            {"label": "Ters Repo", "pct": 7.0},
        ],
        "2026-12-10",
    )
    assert parsed_bulk["MAC"] == (
        [
            {"label": "Hisse Senedi", "pct": 94.0},
            {"label": "Vadeli Mevduat", "pct": 6.0},
        ],
        "2026-12-10",
    )

    # 3. refresh_bulk_allocations_once fetches once per fund_type and persists watchlist funds to SQLite
    bulk_calls: list[dict] = []

    async def mock_bulk_post(url: str, payload: dict, _headers: dict):
        assert url == TEFAS_ALLOCATION_URL
        bulk_calls.append(dict(payload))
        if payload["fonTipi"] == "YAT":
            return 200, bulk_payload
        return 200, {"resultList": []}

    tefas._http_post_json = mock_bulk_post
    tefas._bulk_alloc_type_delay_sec = 0.0
    count = await tefas.refresh_bulk_allocations_once(fund_types=("YAT",))
    assert count == 4
    assert len(bulk_calls) == 1
    assert bulk_calls[0]["fonKod"] is None
    assert bulk_calls[0]["fonKodu"] is None
    assert bulk_calls[0]["basSira"] == 1
    assert bulk_calls[0]["bitSira"] == 10000

    # Second call within 1-hour TTL must hit RAM cache without network
    count_cached = await tefas.refresh_bulk_allocations_once(fund_types=("YAT",))
    assert count_cached == 4
    assert len(bulk_calls) == 1

    # Verify SQLite fundamentals_cache persistence for watchlist TEFAS funds
    fc_rows = await db.fetchall(
        "SELECT symbol, allocation_json FROM fundamentals_cache WHERE asset_class = 'TEFAS_FUND'"
    )
    fc_syms = {r["symbol"] for r in fc_rows}
    assert {"AFA", "AFT", "TCA", "MAC"}.issubset(fc_syms)

    # 4. GET /api/spot/watchlist & GET /api/spot/quotes include allocation, allocation_date, aum_try, investor_count, risk_level, category
    wl_resp = await client.get("/api/spot/watchlist")
    assert wl_resp.status_code == 200
    wl_data = wl_resp.json()
    funds_by_sym = {f["symbol"]: f for f in wl_data["funds"]}
    assets_tefas_by_sym = {
        a["symbol"]: a for a in wl_data["assets"] if a["asset_type"] == "TEFAS_FUND"
    }

    for code in ("AFA", "AFT", "TCA", "MAC"):
        assert code in funds_by_sym
        assert funds_by_sym[code]["allocation"] == assets_tefas_by_sym[code]["allocation"]
        assert len(funds_by_sym[code]["allocation"]) >= 2
        assert funds_by_sym[code]["allocation_date"] == "2026-12-10"

    # AFT gets AUM & investor_count directly from TefasQuote (fonGnlBlgSiraliGetir)
    assert funds_by_sym["AFT"]["aum_try"] == 8_450_123_456.79
    assert funds_by_sym["AFT"]["investor_count"] == 142580

    # MAC (TefasQuote had 0 -> None) falls back cleanly to catalog AUM, investor_count, risk_level & category
    assert funds_by_sym["MAC"]["aum_try"] == 3_250_000_000.0
    assert funds_by_sym["MAC"]["investor_count"] == 48200
    assert funds_by_sym["MAC"]["risk_level"] == 6
    assert funds_by_sym["MAC"]["category"] == "Hisse Senedi Şemsiye Fonu"

    # TCA participation & gold allocation
    assert funds_by_sym["TCA"]["is_participation"] is True
    assert funds_by_sym["TCA"]["allocation"][0] == {"label": "Kıymetli Maden / Altın", "pct": 74.5}

    # 5. Simulate cold restart (clear RAM _alloc_cache + legacy list JSON in fundamentals_cache for PPN)
    tefas._alloc_cache.clear()
    async with db.transaction() as conn:
        await conn.execute(
            """
            INSERT OR REPLACE INTO fundamentals_cache (symbol, asset_class, allocation_json, source, updated_at)
            VALUES ('PPN', 'TEFAS_FUND', '[{"label":"Para Piyasası","pct":65.0},{"label":"Ters Repo","pct":35.0}]', 'TEFAS', '2026-12-10T10:00:00Z')
            """
        )

    quotes_resp = await client.get("/api/spot/quotes")
    assert quotes_resp.status_code == 200
    q_funds = {f["symbol"]: f for f in quotes_resp.json()["funds"]}
    assert q_funds["AFT"]["allocation"][0] == {"label": "Yabancı Hisse", "pct": 82.4}
    assert q_funds["AFT"]["allocation_date"] == "2026-12-10"
    assert q_funds["PPN"]["allocation"] == [
        {"label": "Para Piyasası", "pct": 65.0},
        {"label": "Ters Repo", "pct": 35.0},
    ]
    assert q_funds["PPN"]["allocation_date"] is None
