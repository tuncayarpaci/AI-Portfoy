from __future__ import annotations

import time

import pytest


def _mid_window_ms() -> int:
    """Return a timestamp safely in the middle of the current 15m window (tau ~ 450s)."""
    now_ms = int(time.time() * 1000)
    start_ms = (now_ms // 900_000) * 900_000
    return start_ms + 450_000


@pytest.mark.asyncio
async def test_manual_option_order_and_early_close(app_client) -> None:
    client, app = app_client
    mid_ms = _mid_window_ms()

    # Open manual UP position directly via engine at mid-window (deterministic tau)
    res = await app.state.options_engine.place_order(
        symbol="BTCUSDT",
        side="UP",
        stake_usd=50.0,
        now_ms=mid_ms,
    )
    assert res["symbol"] == "BTCUSDT"
    assert res["side"] == "UP"
    assert res["cash_after_usd"] == 950.0
    pos_id = res["position_id"]

    # Early close via REST
    close_resp = await client.post(f"/api/options/close/{pos_id}")
    assert close_resp.status_code == 200
    close_data = close_resp.json()
    assert close_data["close_reason"] == "MANUAL_EARLY"
    assert close_data["cash_after_usd"] > 950.0

    # Double close must be rejected atomically with 409
    dup_resp = await client.post(f"/api/options/close/{pos_id}")
    assert dup_resp.status_code == 409


@pytest.mark.asyncio
async def test_option_order_insufficient_funds(app_client) -> None:
    _, app = app_client
    mid_ms = _mid_window_ms()
    with pytest.raises(Exception) as exc_info:
        await app.state.options_engine.place_order(
            symbol="BTCUSDT",
            side="UP",
            stake_usd=5000.0,
            now_ms=mid_ms,
        )
    assert getattr(exc_info.value, "status_code", None) == 400


@pytest.mark.asyncio
async def test_option_tp_and_sl_triggers(app_client) -> None:
    _, app = app_client
    mid_ms = _mid_window_ms()
    store = app.state.market_store

    # Open UP at ATM (~0.51 ask)
    pos = await app.state.options_engine.place_order(
        symbol="ETHUSDT", side="UP", stake_usd=40.0, now_ms=mid_ms
    )
    # Surge spot well above strike so UP bid >> entry * 1.35 -> TP_HIT
    store.update_book_ticker("ETHUSDT", 3080.0, 3082.0, now_ms=mid_ms + 5000)
    closed = await app.state.options_engine.check_tp_sl(now_ms=mid_ms + 5000)
    assert len(closed) == 1
    assert closed[0]["position_id"] == pos["position_id"]
    assert closed[0]["close_reason"] == "TP_HIT"
    assert closed[0]["realized_pnl_usd"] > 0

    # Now open UP at ATM and crash price -> SL_HIT
    store.update_book_ticker("SOLUSDT", 199.9, 200.1, now_ms=mid_ms)
    pos2 = await app.state.options_engine.place_order(
        symbol="SOLUSDT", side="UP", stake_usd=40.0, now_ms=mid_ms
    )
    store.update_book_ticker("SOLUSDT", 194.0, 194.2, now_ms=mid_ms + 5000)
    closed2 = await app.state.options_engine.check_tp_sl(now_ms=mid_ms + 5000)
    assert len(closed2) == 1
    assert closed2[0]["position_id"] == pos2["position_id"]
    assert closed2[0]["close_reason"] == "SL_HIT"
    assert closed2[0]["realized_pnl_usd"] < 0


@pytest.mark.asyncio
async def test_option_settlement_win_and_loss(app_client) -> None:
    _, app = app_client
    mid_ms = _mid_window_ms()
    store = app.state.market_store

    p_win = await app.state.options_engine.place_order(
        symbol="BTCUSDT", side="UP", stake_usd=25.0, now_ms=mid_ms
    )
    p_loss = await app.state.options_engine.place_order(
        symbol="BTCUSDT", side="DOWN", stake_usd=25.0, now_ms=mid_ms
    )
    # Move spot above strike (100000) at settlement time
    end_ms = p_win["window_end_ms"]
    store.update_book_ticker("BTCUSDT", 100500.0, 100510.0, now_ms=end_ms + 1000)

    settled = await app.state.options_engine.settle_expired_positions(now_ms=end_ms + 1000)
    assert len(settled) == 2
    by_id = {s["position_id"]: s for s in settled}
    assert by_id[p_win["position_id"]]["close_reason"] == "SETTLED_WIN"
    assert by_id[p_win["position_id"]]["payout_usd"] > 25.0
    assert by_id[p_loss["position_id"]]["close_reason"] == "SETTLED_LOSS"
    assert by_id[p_loss["position_id"]]["payout_usd"] == 0.0


@pytest.mark.asyncio
async def test_auto_trade_off_by_default_and_respects_single_window_rule(app_client) -> None:
    client, app = app_client
    mid_ms = _mid_window_ms()
    store = app.state.market_store

    # Strong bullish microstructure for BTCUSDT near ATM (high OBI + CVD + 15s momentum)
    store.update_depth5("BTCUSDT", [["99990", "50"]], [["100010", "1"]], now_ms=mid_ms)
    store.update_agg_trade("BTCUSDT", 100000.0, 5.0, is_buyer_maker=False, now_ms=mid_ms)
    store.update_book_ticker("BTCUSDT", 99750.0, 99760.0, now_ms=mid_ms - 16_000)
    store.update_book_ticker("BTCUSDT", 100000.0, 100010.0, now_ms=mid_ms)

    # Auto-trade is OFF by default -> must open 0 positions
    opened_off = await app.state.options_engine.evaluate_auto_trade(now_ms=mid_ms)
    assert opened_off == []

    # Turn auto-trade ON via API
    toggle = await client.put("/api/options/auto-trade", json={"enabled": True})
    assert toggle.status_code == 200
    assert toggle.json()["auto_trade_enabled"] is True

    # First evaluation opens at most 1 auto position for BTCUSDT
    opened_1 = await app.state.options_engine.evaluate_auto_trade(now_ms=mid_ms)
    assert len(opened_1) >= 1
    assert any(o["symbol"] == "BTCUSDT" and o["is_auto"] is True for o in opened_1)

    # Second evaluation in same window must NOT open a duplicate auto position for BTCUSDT
    opened_2 = await app.state.options_engine.evaluate_auto_trade(now_ms=mid_ms + 1000)
    assert not any(o["symbol"] == "BTCUSDT" for o in opened_2)
