from __future__ import annotations

import math

import pytest

from app.quant.backtest import simulate_walk_forward_backtest


def _make_synthetic_candles(num_windows: int = 24) -> list[dict[str, float]]:
    """Generate deterministic 1m candles with realistic noise and ATM microstructure signals."""
    candles: list[dict[str, float]] = []
    base_ms = 1_733_443_200_000  # aligned to 15m boundary
    price = 100_000.0
    for w in range(num_windows):
        direction = 1.0 if (w % 3 != 0) else -1.0
        w_open = price
        for m in range(15):
            open_ms = base_ms + (w * 15 + m) * 60_000
            o = price
            if m < 6:
                # Oscillate near window open so midpoint stays near ATM with realistic vol
                step = (90.0 if (m % 2 == 0) else -90.0)
                c = max(1000.0, o + step)
            elif m == 6:
                # Midpoint evaluation bar: strong momentum back near/past ATM
                c = w_open + direction * 35.0
            else:
                step = direction * (35.0 + (m % 3) * 15.0)
                c = max(1000.0, o + step)
            h = max(o, c) + 25.0
            lo = min(o, c) - 25.0
            vol = 120.0
            taker_buy = vol * (0.95 if direction > 0 else 0.05)
            candles.append(
                {
                    "open_ms": float(open_ms),
                    "open": o,
                    "high": h,
                    "low": lo,
                    "close": c,
                    "volume": vol,
                    "taker_buy_vol": taker_buy,
                }
            )
            price = c
    return candles


def test_backtest_deterministic_and_is_oos_split() -> None:
    candles = _make_synthetic_candles(num_windows=20)
    r1 = simulate_walk_forward_backtest(
        candles,
        initial_balance_usd=1000.0,
        min_edge_bps=100.0,
        kelly_fraction=0.25,
    )
    r2 = simulate_walk_forward_backtest(
        candles,
        initial_balance_usd=1000.0,
        min_edge_bps=100.0,
        kelly_fraction=0.25,
    )
    assert r1 == r2
    assert r1["windows_evaluated"] == 20
    assert r1["in_sample"]["trades"] > 0
    assert r1["out_of_sample"]["trades"] > 0
    assert len(r1["equity_curve"]) >= 2
    assert math.isfinite(r1["combined"]["sharpe"])
    assert r1["combined"]["max_drawdown_pct"] >= 0.0


@pytest.mark.asyncio
async def test_backtest_api_persists_and_lists_runs(app_client, monkeypatch) -> None:
    client, _ = app_client
    synthetic = _make_synthetic_candles(num_windows=16)

    async def fake_fetch_klines(*_args, **_kwargs):
        return synthetic

    monkeypatch.setattr("app.quant.backtest.fetch_binance_klines", fake_fetch_klines)

    run_resp = await client.post(
        "/api/backtest/run",
        json={
            "symbol": "BTCUSDT",
            "interval": "1m",
            "days": 2,
            "initial_balance_usd": 1000.0,
            "min_edge_bps": 100.0,
            "kelly_fraction": 0.25,
        },
    )
    assert run_resp.status_code == 200
    data = run_resp.json()
    run_id = data["run_id"]
    assert data["symbol"] == "BTCUSDT"
    assert data["candles_used"] == len(synthetic)
    assert "in_sample" in data and "out_of_sample" in data

    list_resp = await client.get("/api/backtest/runs")
    assert list_resp.status_code == 200
    runs = list_resp.json()["runs"]
    assert any(r["run_id"] == run_id for r in runs)

    detail_resp = await client.get(f"/api/backtest/runs/{run_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["run_id"] == run_id
