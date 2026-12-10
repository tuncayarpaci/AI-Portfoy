from __future__ import annotations

import math
import time
from typing import Any

import pytest

from app.market.history_service import (
    BINANCE_RANGE_PARAMS,
    MAX_HISTORY_CACHE_ENTRIES,
    VALID_HISTORY_RANGES,
    YAHOO_RANGE_PARAMS,
    build_history_response,
    compute_xautry_gram_points,
    normalize_history_points,
)
from app.market.store import TROY_OUNCE_GRAMS
from app.market.tefas_feed import TefasQuote
from app.market.yahoo_feed import StockQuote


def _make_yahoo_payload(
    timestamps: list[int],
    closes: list[float],
    currency: str = "TRY",
) -> dict[str, Any]:
    return {
        "chart": {
            "result": [
                {
                    "meta": {"currency": currency, "regularMarketPrice": closes[-1]},
                    "timestamp": timestamps,
                    "indicators": {
                        "quote": [
                            {
                                "open": [round(c * 0.99, 4) for c in closes],
                                "high": [round(c * 1.02, 4) for c in closes],
                                "low": [round(c * 0.98, 4) for c in closes],
                                "close": closes,
                                "volume": [1000] * len(closes),
                            }
                        ]
                    },
                }
            ]
        }
    }


def _make_binance_klines(timestamps_sec: list[int], closes: list[float]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for ts, c in zip(timestamps_sec, closes):
        rows.append(
            [
                ts * 1000,
                f"{c * 0.99:.4f}",
                f"{c * 1.02:.4f}",
                f"{c * 0.98:.4f}",
                f"{c:.4f}",
                "123.45",
            ]
        )
    return rows


# --- 1. Pure-Python Helper Unit Tests ---


def test_normalize_and_build_history_dedup_and_stats() -> None:
    raw = [
        {"time": 1730000300, "value": 105.0, "open": 103.0, "high": 106.0, "low": 102.0, "close": 105.0},
        {"time": 1730000100, "value": 100.0, "open": 99.0, "high": 101.0, "low": 98.0, "close": 100.0},
        # Duplicate timestamp -> last wins
        {"time": 1730000100, "value": 102.0, "open": 100.0, "high": 103.0, "low": 99.5, "close": 102.0},
        # Invalid points filtered out
        {"time": 0, "value": 50.0},
        {"time": 1730000200, "value": -10.0},
        {"time": 1730000250, "value": None},
    ]
    norm = normalize_history_points(raw)
    assert [p["time"] for p in norm] == [1730000100, 1730000300]
    assert norm[0]["value"] == 102.0
    assert norm[1]["value"] == 105.0

    resp = build_history_response(
        symbol="ASELS.IS",
        range_str="1m",
        currency="TRY",
        asset_class="BIST_STOCK",
        source="yahoo",
        points=raw,
    )
    assert resp["symbol"] == "ASELS.IS"
    assert resp["last_price"] == 105.0
    assert resp["change_abs"] == 3.0
    assert resp["change_pct"] == round((3.0 / 102.0) * 100.0, 2)
    assert resp["period_high"] == 106.0
    assert resp["period_low"] == 99.5
    assert resp["note"] is None


def test_compute_xautry_gram_nearest_fx_and_fallback() -> None:
    ons = [
        {"time": 1700000000, "value": 2000.0, "open": 1990.0, "high": 2010.0, "low": 1980.0, "close": 2000.0},
        {"time": 1700003600, "value": 2050.0, "open": 2000.0, "high": 2060.0, "low": 1995.0, "close": 2050.0},
        {"time": 1700007200, "value": 2100.0, "open": 2050.0, "high": 2110.0, "low": 2040.0, "close": 2100.0},
    ]
    fx = [
        {"time": 1700000100, "value": 34.0, "open": 34.0, "high": 34.0, "low": 34.0, "close": 34.0},
        {"time": 1700007000, "value": 35.0, "open": 35.0, "high": 35.0, "low": 35.0, "close": 35.0},
    ]
    pts, used_fb = compute_xautry_gram_points(ons, fx, fallback_fx=36.0)
    assert used_fb is False
    assert len(pts) == 3
    # Point 0 nearest to 1700000100 (fx=34.0)
    assert math.isclose(pts[0]["value"], round(2000.0 * 34.0 / TROY_OUNCE_GRAMS, 2), abs_tol=0.02)
    # Point 1 (1700003600): |3600-100|=3500 vs |7000-3600|=3400 -> nearest is fx=35.0
    assert math.isclose(pts[1]["value"], round(2050.0 * 35.0 / TROY_OUNCE_GRAMS, 2), abs_tol=0.02)
    # Point 2 nearest to 1700007000 (fx=35.0)
    assert math.isclose(pts[2]["value"], round(2100.0 * 35.0 / TROY_OUNCE_GRAMS, 2), abs_tol=0.02)

    # Fallback when TRY=X is empty
    pts_fb, used_fb2 = compute_xautry_gram_points(ons, [], fallback_fx=35.0)
    assert used_fb2 is True
    assert len(pts_fb) == 3
    assert math.isclose(pts_fb[0]["value"], round(2000.0 * 35.0 / TROY_OUNCE_GRAMS, 2), abs_tol=0.02)

    # Empty when both TRY=X and fallback_fx are missing
    pts_empty, used_fb3 = compute_xautry_gram_points(ons, [], fallback_fx=0.0)
    assert used_fb3 is True
    assert pts_empty == []


# --- 2. Endpoint Tests (All Ranges, Assets, Cache, Validation) ---


@pytest.mark.asyncio
async def test_history_all_ranges_yahoo_bist(app_client, monkeypatch) -> None:
    client, app = app_client
    svc = app.state.history_service
    calls: list[tuple[str, dict[str, Any] | None]] = []

    async def fake_get_json(url: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
        calls.append((url, params))
        return 200, _make_yahoo_payload([1730000000, 1730086400, 1730172800], [60.0, 62.5, 64.5], currency="TRY")

    monkeypatch.setattr(svc, "_http_get_json", fake_get_json)

    for rng in VALID_HISTORY_RANGES:
        r = await client.get(f"/api/market/history/ASELS.IS?range={rng}")
        assert r.status_code == 200
        body = r.json()
        assert body["symbol"] == "ASELS.IS"
        assert body["range"] == rng
        assert body["currency"] == "TRY"
        assert body["asset_class"] == "BIST_STOCK"
        assert body["source"] == "yahoo"
        assert len(body["points"]) == 3
        assert body["last_price"] == 64.5
        assert body["change_abs"] == 4.5
        assert body["change_pct"] == 7.5
        assert body["period_high"] >= 64.5
        assert body["period_low"] <= 60.0
        assert body["note"] is None

    assert len(calls) == len(VALID_HISTORY_RANGES)
    for (_, params), rng in zip(calls, VALID_HISTORY_RANGES):
        assert params == YAHOO_RANGE_PARAMS[rng]


@pytest.mark.asyncio
async def test_history_invalid_range_and_symbol(app_client) -> None:
    client, _ = app_client

    r_bad_range = await client.get("/api/market/history/AAPL?range=2y")
    assert r_bad_range.status_code == 422

    r_bad_sym = await client.get("/api/market/history/INVALID$SYM?range=1m")
    assert r_bad_sym.status_code == 400
    assert r_bad_sym.json()["code"] == "INVALID_SYMBOL"


@pytest.mark.asyncio
async def test_history_gold_ons_and_gram_with_fallback(app_client, monkeypatch) -> None:
    client, app = app_client
    svc = app.state.history_service

    async def fake_get_json(url: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
        if "GC%3DF" in url:
            return 200, _make_yahoo_payload([1730000000, 1730086400], [2600.0, 2650.0], currency="USD")
        if "TRY%3DX" in url:
            return 200, _make_yahoo_payload([1730000000, 1730086400], [34.5, 35.0], currency="TRY")
        return 404, None

    monkeypatch.setattr(svc, "_http_get_json", fake_get_json)

    # XAUUSD -> GC=F
    r_ons = await client.get("/api/market/history/XAUUSD?range=1m")
    assert r_ons.status_code == 200
    b_ons = r_ons.json()
    assert b_ons["symbol"] == "XAUUSD"
    assert b_ons["currency"] == "USD"
    assert b_ons["asset_class"] == "GOLD"
    assert b_ons["source"] == "yahoo"
    assert b_ons["last_price"] == 2650.0

    # XAUTRY_GR -> GC=F * TRY=X / 31.1034768
    r_gr = await client.get("/api/market/history/XAUTRY_GR?range=1m")
    assert r_gr.status_code == 200
    b_gr = r_gr.json()
    assert b_gr["symbol"] == "XAUTRY_GR"
    assert b_gr["currency"] == "TRY"
    assert b_gr["asset_class"] == "GOLD"
    assert b_gr["note"] is None
    expected_last = round(2650.0 * 35.0 / TROY_OUNCE_GRAMS, 2)
    assert math.isclose(b_gr["last_price"], expected_last, abs_tol=0.05)

    # XAUTRY_GR with TRY=X failing -> fallback to market_store.usd_try_rate (35.0)
    async def fake_get_no_fx(url: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
        if "GC%3DF" in url:
            return 200, _make_yahoo_payload([1730000000, 1730086400], [2600.0, 2650.0], currency="USD")
        return 500, None

    monkeypatch.setattr(svc, "_http_get_json", fake_get_no_fx)
    r_gr_fb = await client.get("/api/market/history/XAUTRY_GR?range=3m")
    assert r_gr_fb.status_code == 200
    b_gr_fb = r_gr_fb.json()
    assert len(b_gr_fb["points"]) == 2
    assert b_gr_fb["note"] is not None
    assert "güncel kur" in b_gr_fb["note"].lower()
    assert math.isclose(b_gr_fb["last_price"], round(2650.0 * 35.0 / TROY_OUNCE_GRAMS, 2), abs_tol=0.05)


@pytest.mark.asyncio
async def test_history_crypto_binance_and_yahoo_fallback(app_client, monkeypatch) -> None:
    client, app = app_client
    svc = app.state.history_service
    seen_params: list[dict[str, Any]] = []

    async def fake_binance_ok(url: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
        if "binance.com" in url:
            seen_params.append(dict(params or {}))
            return 200, _make_binance_klines([1730000000, 1730003600, 1730007200], [98000.0, 99000.0, 100000.0])
        return 404, None

    monkeypatch.setattr(svc, "_http_get_json", fake_binance_ok)
    r_ok = await client.get("/api/market/history/BTCUSDT?range=1w")
    assert r_ok.status_code == 200
    b_ok = r_ok.json()
    assert b_ok["source"] == "binance"
    assert b_ok["asset_class"] == "CRYPTO_SPOT"
    assert b_ok["currency"] == "USD"
    assert b_ok["last_price"] == 100000.0
    expected_interval, expected_limit = BINANCE_RANGE_PARAMS["1w"]
    assert seen_params[-1] == {"symbol": "BTCUSDT", "interval": expected_interval, "limit": expected_limit}

    # Binance fails -> Yahoo ETH-USD fallback
    async def fake_binance_fail(url: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
        if "binance.com" in url:
            return 503, None
        if "ETH-USD" in url:
            return 200, _make_yahoo_payload([1730000000, 1730086400], [2900.0, 3050.0], currency="USD")
        return 404, None

    monkeypatch.setattr(svc, "_http_get_json", fake_binance_fail)
    r_fb = await client.get("/api/market/history/ETHUSDT?range=1m")
    assert r_fb.status_code == 200
    b_fb = r_fb.json()
    assert b_fb["source"] == "yahoo"
    assert b_fb["last_price"] == 3050.0
    assert b_fb["note"] is not None


@pytest.mark.asyncio
async def test_history_tefas_1d_and_5y_chunking(app_client, monkeypatch) -> None:
    client, app = app_client
    svc = app.state.history_service
    chunk_calls: list[dict[str, Any]] = []

    async def fake_post_json(
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> tuple[int, Any]:
        chunk_calls.append(dict(payload))
        bas = str(payload["basTarih"])
        bit = str(payload["bitTarih"])
        return 200, {
            "resultList": [
                {"fonKodu": payload["fonKodu"], "tarih": bas, "fiyat": "0,410000"},
                {"fonKodu": payload["fonKodu"], "tarih": bit, "fiyat": "0,450000"},
            ]
        }

    monkeypatch.setattr(svc, "_http_post_json", fake_post_json)

    # 1d -> single chunk + daily single price note
    r_1d = await client.get("/api/market/history/AFT?range=1d")
    assert r_1d.status_code == 200
    b_1d = r_1d.json()
    assert b_1d["asset_class"] == "TEFAS_FUND"
    assert b_1d["currency"] == "TRY"
    assert b_1d["source"] == "tefas"
    assert len(b_1d["points"]) >= 2
    assert b_1d["note"] is not None
    assert "TEFAS fonları günlük tek fiyat yayımlar" in b_1d["note"]
    assert len(chunk_calls) == 1

    # 5y -> multiple 90-day chunks + partial history note
    chunk_calls.clear()
    r_5y = await client.get("/api/market/history/AFT?range=5y")
    assert r_5y.status_code == 200
    b_5y = r_5y.json()
    assert len(chunk_calls) > 1
    assert len(b_5y["points"]) >= 2
    times = [p["time"] for p in b_5y["points"]]
    assert times == sorted(set(times))
    assert b_5y["note"] is not None


@pytest.mark.asyncio
async def test_history_interest_and_unsupported_return_empty_points_with_note(app_client, monkeypatch) -> None:
    client, app = app_client
    svc = app.state.history_service

    r_vault = await client.get("/api/market/history/VAULT_TRY?range=1m")
    assert r_vault.status_code == 200
    b_vault = r_vault.json()
    assert b_vault["asset_class"] == "INTEREST"
    assert b_vault["currency"] == "TRY"
    assert b_vault["points"] == []
    assert b_vault["note"]

    async def fake_empty(url: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
        return 404, None

    monkeypatch.setattr(svc, "_http_get_json", fake_empty)
    r_unknown = await client.get("/api/market/history/NOSUCH99?range=1m")
    assert r_unknown.status_code == 200
    b_unknown = r_unknown.json()
    assert b_unknown["points"] == []
    assert b_unknown["note"]


@pytest.mark.asyncio
async def test_history_cache_hit_and_max_entries(app_client, monkeypatch) -> None:
    client, app = app_client
    svc = app.state.history_service
    call_count = 0

    async def fake_get_json(url: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
        nonlocal call_count
        call_count += 1
        return 200, _make_yahoo_payload([1730000000, 1730086400], [190.0, 200.0], currency="USD")

    monkeypatch.setattr(svc, "_http_get_json", fake_get_json)

    r1 = await client.get("/api/market/history/AAPL?range=1m")
    r2 = await client.get("/api/market/history/AAPL?range=1m")
    assert r1.status_code == 200 and r2.status_code == 200
    assert call_count == 1  # Second request served from TTL cache

    # Bounded cache size <= MAX_HISTORY_CACHE_ENTRIES (128)
    for i in range(MAX_HISTORY_CACHE_ENTRIES + 20):
        svc._set_cached((f"SYM{i}", "1m"), 900.0, {"symbol": f"SYM{i}", "points": []})
    assert len(svc._cache) <= MAX_HISTORY_CACHE_ENTRIES


# --- 3. Portfolio Positions Sparkline & Duel Overview Tests ---


@pytest.mark.asyncio
async def test_positions_sparkline_from_inmemory_caches_and_duel_overview(app_client, monkeypatch) -> None:
    client, app = app_client

    # Seed extra sparkline points (> 24 to verify truncation) into in-memory caches
    store = app.state.market_store
    btc_state = store.get("BTCUSDT")
    assert btc_state is not None
    btc_state.sparkline.clear()
    for i in range(30):
        btc_state.sparkline.append(99000.0 + i * 10.0)

    paxg_state = store.get("PAXGUSDT")
    assert paxg_state is not None
    paxg_state.sparkline.clear()
    for i in range(15):
        paxg_state.sparkline.append(3100.0 + i)

    app.state.tefas_feed.set_quote(
        TefasQuote(
            symbol="AFT",
            display_name="Ak Portföy Yeni Teknolojiler",
            price_local=0.45,
            prev_close=0.44,
            change_pct=2.27,
            sparkline=[0.41, 0.42, 0.43, 0.44, 0.45],
            is_stale=False,
            fetched_at_mono=time.monotonic(),
        )
    )
    app.state.yahoo_feed.set_quote(
        StockQuote(
            symbol="AAPL",
            asset_type="US_STOCK",
            display_name="Apple Inc.",
            currency="USD",
            price_local=200.0,
            prev_close=195.0,
            change_pct=2.56,
            sparkline=[190.0 + i for i in range(28)],
            market_closed=False,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
        )
    )

    # Buy multiple asset classes into USER portfolio
    for sym, amt in (
        ("AAPL", 100.0),
        ("THYAO.IS", 100.0),
        ("BTCUSDT", 100.0),
        ("XAUUSD", 100.0),
        ("XAUTRY_GR", 100.0),
        ("AFT", 100.0),
    ):
        r = await client.post("/api/spot/order", json={"symbol": sym, "action": "BUY", "amount_usd": amt})
        assert r.status_code == 201, f"Order failed for {sym}: {r.text}"

    # Ensure NO external network calls are made when listing positions or fetching duel overview
    async def _forbid_network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("External network call must not happen during positions/duel overview")

    monkeypatch.setattr(app.state.yahoo_feed, "_http_get_json", _forbid_network)
    monkeypatch.setattr(app.state.tefas_feed, "_http_post_json", _forbid_network)

    # Clear THYAO.IS from Yahoo memory cache to test empty-cache fallback -> []
    app.state.yahoo_feed._cache.pop("THYAO.IS", None)

    pos_resp = await client.get("/api/positions?portfolio_id=USER")
    assert pos_resp.status_code == 200
    positions = pos_resp.json()["positions"]
    by_sym = {p["symbol"]: p for p in positions}

    assert set(by_sym.keys()) == {"AAPL", "THYAO.IS", "BTCUSDT", "XAUUSD", "XAUTRY_GR", "AFT"}
    assert len(by_sym["AAPL"]["sparkline"]) == 24
    assert by_sym["AAPL"]["sparkline"][-1] == 217.0
    assert len(by_sym["BTCUSDT"]["sparkline"]) == 24
    assert by_sym["BTCUSDT"]["sparkline"][-1] == 99290.0
    assert len(by_sym["XAUUSD"]["sparkline"]) == 15
    assert len(by_sym["XAUTRY_GR"]["sparkline"]) == 15
    assert by_sym["AFT"]["sparkline"] == [0.41, 0.42, 0.43, 0.44, 0.45]
    # Cache miss -> empty list, no crash
    assert by_sym["THYAO.IS"]["sparkline"] == []

    # Duel overview works cleanly with no network calls
    duel_resp = await client.get("/api/duel/overview")
    assert duel_resp.status_code == 200
    duel_body = duel_resp.json()
    assert duel_body["user"]["portfolio_id"] == "USER"
    assert duel_body["ai"]["portfolio_id"] == "AI"
    assert duel_body["user"]["equity_usd"] > 0
