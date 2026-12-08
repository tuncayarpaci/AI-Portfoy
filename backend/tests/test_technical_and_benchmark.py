from __future__ import annotations

import math
import time

import pytest

from app.market.fundamentals_feed import (
    FundamentalsService,
    parse_yahoo_chart_ranges,
    parse_yahoo_quote_summary,
)
from app.market.technical_feed import (
    TechnicalFeedService,
    normalize_benchmark_series,
    parse_binance_klines,
    parse_yahoo_chart_candles,
)
from app.quant.technical import (
    Candle,
    compute_classic_pivots,
    compute_ema,
    compute_macd,
    compute_rsi,
    compute_sma,
    compute_stochastic,
    evaluate_technical_summary,
)


def _make_trend_candles(count: int, start: float, step: float) -> list[Candle]:
    candles: list[Candle] = []
    base_ts = int(time.time()) - count * 3600
    for i in range(count):
        close = start + (i * step)
        open_p = close - (step * 0.5)
        high = max(open_p, close) + abs(step) * 0.6 + 0.5
        low = max(0.01, min(open_p, close) - abs(step) * 0.6 - 0.5)
        candles.append(
            Candle(
                open=round(open_p, 4),
                high=round(high, 4),
                low=round(low, 4),
                close=round(close, 4),
                volume=1000.0 + i,
                ts=base_ts + i * 3600,
            )
        )
    return candles


# --- 1. Pure-Python Technical Engine Unit Tests ---


def test_technical_engine_uptrend_strong_buy() -> None:
    candles = _make_trend_candles(count=210, start=100.0, step=1.2)
    summary = evaluate_technical_summary(candles)

    assert summary["insufficient_data"] is False
    assert summary["overall"]["signal"] in ("STRONG_BUY", "BUY")
    assert summary["overall"]["label_tr"] in ("Güçlü Al", "Al")
    assert summary["overall"]["buy"] > summary["overall"]["sell"]
    assert len(summary["moving_averages"]["items"]) == 6
    assert summary["moving_averages"]["summary"]["signal"] == "STRONG_BUY"

    pivots = summary["pivots"]
    assert pivots is not None
    assert pivots["s2"] < pivots["s1"] < pivots["pivot"] < pivots["r1"] < pivots["r2"]


def test_technical_engine_downtrend_strong_sell() -> None:
    candles = _make_trend_candles(count=210, start=500.0, step=-1.5)
    summary = evaluate_technical_summary(candles)

    assert summary["insufficient_data"] is False
    assert summary["overall"]["signal"] in ("STRONG_SELL", "SELL")
    assert summary["overall"]["label_tr"] in ("Güçlü Sat", "Sat")
    assert summary["overall"]["sell"] > summary["overall"]["buy"]
    assert summary["moving_averages"]["summary"]["signal"] == "STRONG_SELL"


def test_indicators_bounds_and_pivots() -> None:
    up_closes = [100.0 + i * 0.8 for i in range(60)]
    dn_closes = [200.0 - i * 0.8 for i in range(60)]
    flat_closes = [100.0] * 30

    assert compute_sma(up_closes, 10) is not None
    assert compute_ema(up_closes, 10) is not None
    assert compute_sma(up_closes[:5], 10) is None
    assert compute_ema(up_closes[:5], 10) is None

    rsi_up = compute_rsi(up_closes, 14)
    rsi_dn = compute_rsi(dn_closes, 14)
    rsi_flat = compute_rsi(flat_closes, 14)
    assert rsi_up is not None and 0.0 <= rsi_up <= 100.0 and rsi_up > 70.0
    assert rsi_dn is not None and 0.0 <= rsi_dn <= 100.0 and rsi_dn < 30.0
    assert rsi_flat == 50.0

    macd_up = compute_macd(up_closes)
    macd_dn = compute_macd(dn_closes)
    assert macd_up is not None and macd_up["macd"] > 0.0
    assert macd_dn is not None and macd_dn["macd"] < 0.0
    assert compute_macd(up_closes[:20]) is None

    stoch = compute_stochastic(_make_trend_candles(30, 100.0, 1.0))
    assert stoch is not None
    assert 0.0 <= stoch["k"] <= 100.0
    assert 0.0 <= stoch["d"] <= 100.0

    pivots = compute_classic_pivots(high=110.0, low=90.0, close=105.0)
    assert pivots["s2"] < pivots["s1"] < pivots["pivot"] < pivots["r1"] < pivots["r2"]
    assert math.isclose(pivots["pivot"], (110.0 + 90.0 + 105.0) / 3.0, abs_tol=1e-3)


def test_technical_engine_insufficient_candles() -> None:
    short = _make_trend_candles(count=10, start=100.0, step=1.0)
    summary = evaluate_technical_summary(short)
    assert summary["insufficient_data"] is True
    assert summary["overall"]["signal"] == "NEUTRAL"
    assert summary["overall"]["label_tr"] == "Nötr"
    assert summary["moving_averages"]["items"] == []
    assert summary["indicators"]["items"] == []

    empty = evaluate_technical_summary([])
    assert empty["insufficient_data"] is True
    assert empty["pivots"] is None


def test_kline_and_chart_parsers() -> None:
    raw_binance = [
        [1700000000000, "100.0", "105.0", "98.0", "103.0", "50.5"],
        [1700003600000, "103.0", "108.0", "101.0", "107.0", "62.0"],
    ]
    b_candles = parse_binance_klines(raw_binance)
    assert len(b_candles) == 2
    assert b_candles[0].close == 103.0
    assert b_candles[1].ts == 1700003600

    raw_yahoo = {
        "chart": {
            "result": [
                {
                    "timestamp": [1700000000, 1700003600],
                    "indicators": {
                        "quote": [
                            {
                                "open": [200.0, 202.0],
                                "high": [205.0, 206.0],
                                "low": [199.0, 201.0],
                                "close": [202.0, 205.0],
                                "volume": [1000, 1200],
                            }
                        ]
                    },
                }
            ]
        }
    }
    y_candles = parse_yahoo_chart_candles(raw_yahoo)
    assert len(y_candles) == 2
    assert y_candles[1].close == 205.0


# --- 2. GET /api/market/technical/{symbol} Endpoint Tests ---


@pytest.mark.asyncio
async def test_market_technical_endpoint_mock_and_security(app_client) -> None:
    client, app = app_client
    tech_svc: TechnicalFeedService = app.state.technical_service

    calls = {"count": 0, "urls": []}

    async def mock_get_json(url: str, params=None):
        calls["count"] += 1
        calls["urls"].append(url)
        if "binance.com" in url:
            base_ts = int(time.time()) * 1000 - 60 * 3600 * 1000
            klines = []
            for i in range(60):
                p = 90000.0 + i * 150.0
                klines.append([base_ts + i * 3600 * 1000, str(p - 50), str(p + 100), str(p - 100), str(p), "10.0"])
            return 200, klines
        return 404, None

    tech_svc._http_get_json = mock_get_json  # type: ignore[method-assign]

    # 1. Valid tracked crypto symbol -> Binance mock OHLC -> BUY / STRONG_BUY
    resp = await client.get("/api/market/technical/BTCUSDT?timeframe=1d")
    assert resp.status_code == 200
    body = resp.json()
    assert body["symbol"] == "BTCUSDT"
    assert body["timeframe"] == "1d"
    assert body["insufficient_data"] is False
    assert body["overall"]["signal"] in ("STRONG_BUY", "BUY")
    assert body["pivots"] is not None
    assert body["timeframe_badges"]["1d"] == body["overall"]["signal"]
    assert body["timeframe_badges"]["15m"] is None
    assert calls["count"] == 1

    # 2. Second request hits RAM cache without extra HTTP call
    resp2 = await client.get("/api/market/technical/BTCUSDT?timeframe=1d")
    assert resp2.status_code == 200
    assert calls["count"] == 1

    # 3. Invalid timeframe -> 400
    bad_tf = await client.get("/api/market/technical/BTCUSDT?timeframe=3m")
    assert bad_tf.status_code == 400
    assert bad_tf.json()["code"] == "INVALID_TIMEFRAME"

    # 4. Invalid symbol -> 400
    bad_sym = await client.get("/api/market/technical/BAD$SYM!?timeframe=1d")
    assert bad_sym.status_code == 400
    assert bad_sym.json()["code"] == "INVALID_SYMBOL"

    # 5. Untracked symbol (not in watchlist / open positions / core options) -> NO external HTTP call
    untracked = await client.get("/api/market/technical/UNTRACKED99?timeframe=1d")
    assert untracked.status_code == 200
    u_body = untracked.json()
    assert u_body["insufficient_data"] is True
    assert u_body["overall"]["signal"] == "NEUTRAL"
    assert calls["count"] == 1


# --- 3. Fundamentals Ranges & Analyst Target Price Tests ---


def test_parse_yahoo_ranges_and_analyst_targets() -> None:
    payload = {
        "quoteSummary": {
            "result": [
                {
                    "summaryDetail": {
                        "trailingPE": {"raw": 28.5},
                        "dayLow": {"raw": 197.2},
                        "dayHigh": {"raw": 202.8},
                        "fiftyTwoWeekLow": {"raw": 164.08},
                        "fiftyTwoWeekHigh": {"raw": 237.23},
                        "currency": "USD",
                    },
                    "defaultKeyStatistics": {"priceToBook": {"raw": 45.1}},
                    "financialData": {
                        "returnOnEquity": {"raw": 1.45},
                        "currentPrice": {"raw": 200.0},
                        "targetMeanPrice": {"raw": 240.0},
                        "recommendationKey": "buy",
                        "numberOfAnalystOpinions": {"raw": 42},
                    },
                    "price": {"marketCap": {"raw": 3_100_000_000_000}, "currency": "USD"},
                }
            ]
        }
    }
    parsed = parse_yahoo_quote_summary(payload)
    assert parsed["day_low"] == 197.2
    assert parsed["day_high"] == 202.8
    assert parsed["week_52_low"] == 164.08
    assert parsed["week_52_high"] == 237.23
    assert parsed["target_mean_price"] == 240.0
    assert parsed["target_upside_pct"] == 20.0
    assert parsed["analyst_consensus"] == "BUY"
    assert parsed["analyst_count"] == 42

    chart_payload = {
        "chart": {
            "result": [
                {
                    "meta": {
                        "regularMarketDayLow": 196.5,
                        "regularMarketDayHigh": 203.1,
                        "fiftyTwoWeekLow": 164.0,
                        "fiftyTwoWeekHigh": 238.0,
                    }
                }
            ]
        }
    }
    ranges = parse_yahoo_chart_ranges(chart_payload)
    assert ranges["day_low"] == 196.5
    assert ranges["day_high"] == 203.1
    assert ranges["week_52_low"] == 164.0
    assert ranges["week_52_high"] == 238.0


@pytest.mark.asyncio
async def test_market_fundamentals_endpoint_includes_ranges_and_targets(app_client) -> None:
    client, app = app_client
    svc: FundamentalsService = app.state.fundamentals_service

    async def mock_get_json(url: str, params=None, headers=None):
        if "quoteSummary" in url:
            return 200, {
                "quoteSummary": {
                    "result": [
                        {
                            "summaryDetail": {
                                "trailingPE": {"raw": 30.0},
                                "dayLow": {"raw": 198.0},
                                "dayHigh": {"raw": 203.5},
                                "fiftyTwoWeekLow": {"raw": 165.0},
                                "fiftyTwoWeekHigh": {"raw": 240.0},
                                "currency": "USD",
                            },
                            "defaultKeyStatistics": {"priceToBook": {"raw": 42.0}},
                            "financialData": {
                                "returnOnEquity": {"raw": 1.2},
                                "currentPrice": {"raw": 200.0},
                                "targetMeanPrice": {"raw": 230.0},
                                "recommendationKey": "strong_buy",
                                "numberOfAnalystOpinions": {"raw": 38},
                            },
                            "price": {"marketCap": {"raw": 3_000_000_000_000}, "currency": "USD"},
                        }
                    ]
                }
            }
        return 404, None

    svc._http_get_json = mock_get_json  # type: ignore[method-assign]

    resp = await client.get("/api/market/fundamentals/AAPL")
    assert resp.status_code == 200
    body = resp.json()
    assert body["symbol"] == "AAPL"
    assert body["pe_ratio"] == 30.0
    assert body["day_low"] == 198.0
    assert body["day_high"] == 203.5
    assert body["week_52_low"] == 165.0
    assert body["week_52_high"] == 240.0
    assert body["target_mean_price"] == 230.0
    assert body["target_upside_pct"] == 15.0
    assert body["analyst_consensus"] == "BUY"
    assert body["analyst_count"] == 38


# --- 4. Arena Benchmark Comparison Tests ---


def test_normalize_benchmark_series_helper() -> None:
    raw = [(1700000000, 2000.0), (1700086400, 2100.0), (1700172800, 2200.0)]
    norm = normalize_benchmark_series(raw, base_equity=1000.0)
    assert len(norm) == 3
    assert norm[0] == {"time": 1700000000, "value": 1000.0}
    assert norm[1] == {"time": 1700086400, "value": 1050.0}
    assert norm[2] == {"time": 1700172800, "value": 1100.0}
    assert normalize_benchmark_series([], 1000.0) == []


@pytest.mark.asyncio
async def test_duel_equity_curve_benchmark_gold_and_errors(app_client) -> None:
    client, app = app_client
    tech_svc: TechnicalFeedService = app.state.technical_service

    # 1. Default benchmark=NONE stays 100% backwards compatible
    r_none = await client.get("/api/duel/equity-curve?range=7d")
    assert r_none.status_code == 200
    body_none = r_none.json()
    assert "user" in body_none and "ai" in body_none
    assert "benchmark_series" not in body_none

    # 2. Invalid benchmark -> 400
    r_bad = await client.get("/api/duel/equity-curve?range=7d&benchmark=DOGE")
    assert r_bad.status_code == 400
    assert r_bad.json()["code"] == "INVALID_BENCHMARK"

    # 3. benchmark=GOLD -> normalized starting at user's base_equity (1000.0)
    now_s = int(time.time())
    calls = {"count": 0}

    async def mock_gold_chart(url: str, params=None):
        calls["count"] += 1
        assert "GC%3DF" in url or "GC=F" in url
        return 200, {
            "chart": {
                "result": [
                    {
                        "timestamp": [now_s - 3 * 86400, now_s - 2 * 86400, now_s - 86400],
                        "indicators": {
                            "quote": [
                                {
                                    "open": [2500.0, 2600.0, 2700.0],
                                    "high": [2550.0, 2650.0, 2800.0],
                                    "low": [2480.0, 2580.0, 2680.0],
                                    "close": [2500.0, 2625.0, 2750.0],
                                    "volume": [100, 120, 130],
                                }
                            ]
                        },
                    }
                ]
            }
        }

    tech_svc._http_get_json = mock_gold_chart  # type: ignore[method-assign]

    r_gold = await client.get("/api/duel/equity-curve?range=7d&benchmark=GOLD")
    assert r_gold.status_code == 200
    body_gold = r_gold.json()
    assert body_gold["benchmark"] == "GOLD"
    assert body_gold["benchmark_label"] == "Altın (Ons)"
    series = body_gold["benchmark_series"]
    assert len(series) == 3
    user_base = float(body_gold["user"][0]["equity_usd"])
    assert series[0]["value"] == round(user_base, 2)
    assert series[1]["value"] == round(user_base * 1.05, 2)
    assert series[2]["value"] == round(user_base * 1.10, 2)
    assert calls["count"] == 1

    # Cached second call does not hit upstream again
    r_gold2 = await client.get("/api/duel/equity-curve?range=7d&benchmark=GOLD")
    assert r_gold2.status_code == 200
    assert calls["count"] == 1

    # 4. Upstream exception -> 200 OK with empty benchmark_series (never 500)
    async def mock_fail(url: str, params=None):
        raise RuntimeError("Yahoo unreachable")

    tech_svc._http_get_json = mock_fail  # type: ignore[method-assign]
    r_sp = await client.get("/api/duel/equity-curve?range=7d&benchmark=SP500")
    assert r_sp.status_code == 200
    body_sp = r_sp.json()
    assert body_sp["benchmark"] == "SP500"
    assert body_sp["benchmark_label"] == "S&P 500"
    assert body_sp["benchmark_series"] == []
