from __future__ import annotations

import math

from app.quant.pricing import (
    black_scholes_digital_up,
    compute_kelly_stake,
    compute_model_fair_value,
    compute_synthetic_clob,
    evaluate_option_pricing,
)


def test_black_scholes_atm_near_half() -> None:
    p = black_scholes_digital_up(spot=100_000.0, strike=100_000.0, tau_sec=450.0, sigma_annual=0.50)
    assert 0.49 <= p <= 0.51


def test_black_scholes_itm_and_otm_symmetry() -> None:
    p_up = black_scholes_digital_up(spot=101_000.0, strike=100_000.0, tau_sec=300.0, sigma_annual=0.50)
    p_dn = black_scholes_digital_up(spot=99_000.0, strike=100_000.0, tau_sec=300.0, sigma_annual=0.50)
    assert p_up > 0.75
    assert p_dn < 0.25
    assert math.isclose(p_up + p_dn, 1.0, abs_tol=0.03)


def test_black_scholes_tau_zero_and_sigma_floor_no_nan() -> None:
    p1 = black_scholes_digital_up(spot=100_500.0, strike=100_000.0, tau_sec=0.0, sigma_annual=0.0)
    p2 = black_scholes_digital_up(spot=99_500.0, strike=100_000.0, tau_sec=-5.0, sigma_annual=0.0)
    assert math.isfinite(p1) and 0.0 < p1 < 1.0
    assert math.isfinite(p2) and 0.0 < p2 < 1.0
    assert p1 > 0.90
    assert p2 < 0.10


def test_synthetic_clob_invariants() -> None:
    for bs_p in (0.01, 0.10, 0.50, 0.90, 0.99):
        for obi in (-1.0, 0.0, 1.0):
            clob = compute_synthetic_clob(bs_p_up=bs_p, obi=obi, sigma_annual=0.60, spot_spread_pct=0.05)
            assert 0.01 <= clob.up_bid < clob.up_ask <= 0.99
            assert 0.01 <= clob.dn_bid < clob.dn_ask <= 0.99
            assert clob.spread > 0


def test_model_fv_microstructure_direction() -> None:
    base = 0.50
    bullish = compute_model_fair_value(base, obi=0.8, cvd_1m_usd=200_000.0, momentum_15s_bps=20.0)
    bearish = compute_model_fair_value(base, obi=-0.8, cvd_1m_usd=-200_000.0, momentum_15s_bps=-20.0)
    assert bullish > base + 0.04
    assert bearish < base - 0.04


def test_quarter_kelly_sizing_and_cap() -> None:
    # No edge -> 0
    assert compute_kelly_stake(prob_win=0.50, ask_price=0.55, bankroll_usd=1000.0) == 0.0
    # Positive edge: full_kelly = (0.70 - 0.50) / (1 - 0.50) = 0.40; quarter = 0.10 -> $100
    stake = compute_kelly_stake(prob_win=0.70, ask_price=0.50, bankroll_usd=1000.0, kelly_fraction=0.25, max_stake_usd=200.0)
    assert math.isclose(stake, 100.0, abs_tol=0.01)
    # Capped at max_stake_usd
    capped = compute_kelly_stake(prob_win=0.70, ask_price=0.50, bankroll_usd=1000.0, kelly_fraction=0.25, max_stake_usd=40.0)
    assert capped == 40.0


def test_evaluate_option_pricing_generates_signal_on_strong_edge() -> None:
    snap = evaluate_option_pricing(
        spot=100_000.0,
        strike=100_000.0,
        tau_sec=450.0,
        sigma_annual=0.40,
        obi=0.95,
        cvd_1m_usd=300_000.0,
        momentum_15s_bps=35.0,
        min_edge_bps=250.0,
        bankroll_usd=1000.0,
    )
    assert snap.signal == "UP"
    assert snap.best_edge_bps >= 250.0
    assert snap.kelly_stake_usd > 0
