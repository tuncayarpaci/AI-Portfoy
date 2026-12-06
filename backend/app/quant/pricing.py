from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

SECONDS_PER_YEAR: float = 31_536_000.0
DEFAULT_T_FLOOR_SEC: float = 10.0
DEFAULT_SIGMA_FLOOR: float = 0.15


def clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def black_scholes_digital_up(
    spot: float,
    strike: float,
    tau_sec: float,
    sigma_annual: float,
    t_floor_sec: float = DEFAULT_T_FLOOR_SEC,
    sigma_floor: float = DEFAULT_SIGMA_FLOOR,
) -> float:
    """Black-Scholes digital call N(d2) with r=0, tau->0 and sigma_floor guards."""
    if spot <= 0.0 or strike <= 0.0:
        return 0.5
    t_eff = max(float(tau_sec), t_floor_sec) / SECONDS_PER_YEAR
    sigma = max(float(sigma_annual), sigma_floor)
    denom = sigma * math.sqrt(t_eff)
    if denom <= 0.0 or not math.isfinite(denom):
        return 1.0 if spot >= strike else 0.0
    d2 = (math.log(spot / strike) - 0.5 * sigma * sigma * t_eff) / denom
    if not math.isfinite(d2):
        return 1.0 if spot >= strike else 0.0
    return clamp(norm_cdf(d2), 0.005, 0.995)


def compute_model_fair_value(
    bs_p_up: float,
    obi: float = 0.0,
    cvd_1m_usd: float = 0.0,
    momentum_15s_bps: float = 0.0,
) -> float:
    """Adjust Black-Scholes N(d2) with microstructure alpha (OBI, 1m CVD, 15s momentum)."""
    obi_term = 0.035 * clamp(obi, -1.0, 1.0)
    cvd_term = 0.020 * math.tanh(cvd_1m_usd / 150_000.0)
    mom_term = 0.025 * math.tanh(momentum_15s_bps / 25.0)
    return clamp(bs_p_up + obi_term + cvd_term + mom_term, 0.02, 0.98)


@dataclass(frozen=True)
class SyntheticClob:
    up_bid: float
    up_ask: float
    dn_bid: float
    dn_ask: float
    spread: float
    spread_pct: float


def compute_synthetic_clob(
    bs_p_up: float,
    obi: float = 0.0,
    sigma_annual: float = 0.45,
    spot_spread_pct: float = 0.02,
) -> SyntheticClob:
    """Build synthetic binary CLOB quotes with guaranteed 0.01 <= bid < ask <= 0.99."""
    clob_mid = clamp(bs_p_up + 0.008 * clamp(obi, -1.0, 1.0), 0.02, 0.98)
    vol_adj = max(0.0, (sigma_annual - 0.35) * 0.015)
    half_spread = clamp(0.012 + vol_adj + (spot_spread_pct / 200.0), 0.008, 0.05)

    up_bid = round(clamp(clob_mid - half_spread, 0.01, 0.98), 4)
    up_ask = round(clamp(clob_mid + half_spread, up_bid + 0.005, 0.99), 4)
    if up_ask <= up_bid:
        up_ask = round(min(0.99, up_bid + 0.01), 4)
        up_bid = round(max(0.01, up_ask - 0.01), 4)

    dn_bid = round(clamp(1.0 - up_ask, 0.01, 0.98), 4)
    dn_ask = round(clamp(1.0 - up_bid, dn_bid + 0.005, 0.99), 4)
    if dn_ask <= dn_bid:
        dn_ask = round(min(0.99, dn_bid + 0.01), 4)
        dn_bid = round(max(0.01, dn_ask - 0.01), 4)

    spread = round(up_ask - up_bid, 4)
    spread_pct = round(spread * 100.0, 2)
    return SyntheticClob(
        up_bid=up_bid,
        up_ask=up_ask,
        dn_bid=dn_bid,
        dn_ask=dn_ask,
        spread=spread,
        spread_pct=spread_pct,
    )


def compute_kelly_stake(
    prob_win: float,
    ask_price: float,
    bankroll_usd: float,
    kelly_fraction: float = 0.25,
    max_stake_usd: float = 100.0,
) -> float:
    """Quarter-Kelly stake sizing for binary contract paying $1 with cost `ask_price`."""
    if bankroll_usd <= 0.0 or ask_price <= 0.01 or ask_price >= 0.99:
        return 0.0
    if prob_win <= ask_price:
        return 0.0
    full_kelly = (prob_win - ask_price) / (1.0 - ask_price)
    adj_fraction = clamp(full_kelly * clamp(kelly_fraction, 0.01, 1.0), 0.0, 0.25)
    stake = min(bankroll_usd * adj_fraction, max_stake_usd)
    if stake < 1.0:
        return 0.0
    return round(stake, 2)


@dataclass(frozen=True)
class OptionQuoteSnapshot:
    bs_p_up: float
    model_fv_up: float
    model_fv_dn: float
    clob: SyntheticClob
    edge_up_bps: float
    edge_dn_bps: float
    signal: Literal["UP", "DOWN", "NONE"]
    best_edge_bps: float
    kelly_stake_usd: float


def evaluate_option_pricing(
    spot: float,
    strike: float,
    tau_sec: float,
    sigma_annual: float,
    obi: float = 0.0,
    cvd_1m_usd: float = 0.0,
    momentum_15s_bps: float = 0.0,
    spot_spread_pct: float = 0.02,
    min_edge_bps: float = 250.0,
    bankroll_usd: float = 1000.0,
    kelly_fraction: float = 0.25,
    max_stake_usd: float = 100.0,
) -> OptionQuoteSnapshot:
    bs_p_up = black_scholes_digital_up(spot, strike, tau_sec, sigma_annual)
    model_up = compute_model_fair_value(bs_p_up, obi=obi, cvd_1m_usd=cvd_1m_usd, momentum_15s_bps=momentum_15s_bps)
    model_dn = round(1.0 - model_up, 6)
    clob = compute_synthetic_clob(bs_p_up, obi=obi, sigma_annual=sigma_annual, spot_spread_pct=spot_spread_pct)

    edge_up_bps = round((model_up - clob.up_ask) * 10_000.0, 1)
    edge_dn_bps = round((model_dn - clob.dn_ask) * 10_000.0, 1)

    signal: Literal["UP", "DOWN", "NONE"] = "NONE"
    best_edge_bps = max(edge_up_bps, edge_dn_bps, 0.0)
    kelly_stake = 0.0

    if edge_up_bps >= min_edge_bps and edge_up_bps >= edge_dn_bps:
        signal = "UP"
        best_edge_bps = edge_up_bps
        kelly_stake = compute_kelly_stake(
            prob_win=model_up,
            ask_price=clob.up_ask,
            bankroll_usd=bankroll_usd,
            kelly_fraction=kelly_fraction,
            max_stake_usd=max_stake_usd,
        )
    elif edge_dn_bps >= min_edge_bps and edge_dn_bps > edge_up_bps:
        signal = "DOWN"
        best_edge_bps = edge_dn_bps
        kelly_stake = compute_kelly_stake(
            prob_win=model_dn,
            ask_price=clob.dn_ask,
            bankroll_usd=bankroll_usd,
            kelly_fraction=kelly_fraction,
            max_stake_usd=max_stake_usd,
        )

    return OptionQuoteSnapshot(
        bs_p_up=round(bs_p_up, 4),
        model_fv_up=round(model_up, 4),
        model_fv_dn=round(model_dn, 4),
        clob=clob,
        edge_up_bps=edge_up_bps,
        edge_dn_bps=edge_dn_bps,
        signal=signal,
        best_edge_bps=round(best_edge_bps, 1),
        kelly_stake_usd=kelly_stake,
    )


def build_symbol_market_view(
    symbol_state: Any,
    settings_row: dict[str, Any],
    now_ms: int,
    open_positions_count: int = 0,
    window_risk_used_usd: float = 0.0,
) -> dict[str, Any]:
    """Serialize live option pricing & microstructure for WS/REST snapshot."""
    symbol_state.ensure_window(now_ms)
    tau_sec = max(0.0, (symbol_state.window_end_ms - now_ms) / 1000.0)
    price = symbol_state.price
    strike = symbol_state.strike_price or price
    diff_bps = ((price - strike) / strike) * 10_000.0 if (price > 0 and strike > 0) else 0.0
    cvd_1m = symbol_state.cvd_1m_usd(now_ms)
    mom_15s = symbol_state.momentum_15s_bps(now_ms)
    vol_1s = symbol_state.vol_1s_bps()
    sigma = symbol_state.sigma_annual()

    q = evaluate_option_pricing(
        spot=price,
        strike=strike,
        tau_sec=tau_sec,
        sigma_annual=sigma,
        obi=symbol_state.obi,
        cvd_1m_usd=cvd_1m,
        momentum_15s_bps=mom_15s,
        spot_spread_pct=symbol_state.spot_spread_pct,
        min_edge_bps=float(settings_row["min_edge_bps"]),
        bankroll_usd=float(settings_row["cash_usd"]),
        kelly_fraction=float(settings_row["kelly_fraction"]),
        max_stake_usd=float(settings_row["max_window_risk_usd"]),
    )

    shield_ok = True
    shield_reason: str | None = None
    if tau_sec < 30:
        shield_ok = False
        shield_reason = "SON_30SN"
    elif q.clob.spread_pct > float(settings_row["max_spread_pct"]):
        shield_ok = False
        shield_reason = "YUKSEK_SPREAD"
    elif open_positions_count >= int(settings_row["max_open_positions"]):
        shield_ok = False
        shield_reason = "MAX_ACIK_POZISYON"
    elif window_risk_used_usd >= float(settings_row["max_window_risk_usd"]):
        shield_ok = False
        shield_reason = "MAX_PENCERE_RISKI"

    return {
        "symbol": symbol_state.symbol,
        "price": round(price, 4),
        "strike": round(strike, 4),
        "diff_bps": round(diff_bps, 2),
        "tau_sec": round(tau_sec, 1),
        "window_start_ms": symbol_state.window_start_ms,
        "window_end_ms": symbol_state.window_end_ms,
        "bs_p_up": q.bs_p_up,
        "model_p_up": q.model_fv_up,
        "model_p_dn": q.model_fv_dn,
        "model_fv": q.model_fv_up,
        "clob": {
            "up_bid": q.clob.up_bid,
            "up_ask": q.clob.up_ask,
            "dn_bid": q.clob.dn_bid,
            "dn_ask": q.clob.dn_ask,
            "spread": q.clob.spread,
            "spread_pct": q.clob.spread_pct,
        },
        "micro": {
            "cvd_1m_usd": round(cvd_1m, 2),
            "obi": round(symbol_state.obi, 4),
            "mom_15s_bps": round(mom_15s, 2),
            "vol_1s_bps": round(vol_1s, 3),
            "sigma_annual": round(sigma, 4),
        },
        "signal": {
            "direction": q.signal,
            "edge_up_bps": q.edge_up_bps,
            "edge_dn_bps": q.edge_dn_bps,
            "net_edge_bps": q.best_edge_bps,
            "kelly_stake_usd": q.kelly_stake_usd,
            "shield_ok": shield_ok,
            "shield_reason": shield_reason,
        },
        "sparkline": list(symbol_state.sparkline),
    }
