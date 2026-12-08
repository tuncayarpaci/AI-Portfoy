from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Any

MA_PERIODS: tuple[int, ...] = (5, 10, 20, 50, 100, 200)
MIN_CANDLES_FOR_SUMMARY = 15

SIGNAL_LABELS_TR: dict[str, str] = {
    "STRONG_BUY": "Güçlü Al",
    "BUY": "Al",
    "NEUTRAL": "Nötr",
    "SELL": "Sat",
    "STRONG_SELL": "Güçlü Sat",
}


@dataclass(frozen=True)
class Candle:
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    ts: int = 0


def _is_finite_pos(v: float) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0.0


def _clean_candles(candles: list[Candle]) -> list[Candle]:
    valid: list[Candle] = []
    for c in candles or []:
        if (
            _is_finite_pos(c.close)
            and _is_finite_pos(c.high)
            and _is_finite_pos(c.low)
            and c.high >= c.low
        ):
            valid.append(c)
    return valid


def compute_sma(values: list[float], period: int) -> float | None:
    """Compute Simple Moving Average over the last `period` values."""
    if period <= 0 or len(values) < period:
        return None
    window = values[-period:]
    if not all(math.isfinite(v) for v in window):
        return None
    val = statistics.fmean(window)
    return val if math.isfinite(val) else None


def _compute_ema_series(values: list[float], period: int) -> list[float]:
    """Compute EMA series starting from index `period - 1` (seeded with initial SMA)."""
    if period <= 0 or len(values) < period:
        return []
    if not all(math.isfinite(v) for v in values):
        return []
    k = 2.0 / (period + 1.0)
    ema = statistics.fmean(values[:period])
    series = [ema]
    for v in values[period:]:
        ema = (v * k) + (ema * (1.0 - k))
        series.append(ema)
    return series


def compute_ema(values: list[float], period: int) -> float | None:
    """Compute Exponential Moving Average over `values`."""
    series = _compute_ema_series(values, period)
    if not series:
        return None
    val = series[-1]
    return val if math.isfinite(val) else None


def compute_rsi(closes: list[float], period: int = 14) -> float | None:
    """Compute Wilder's Relative Strength Index (0..100)."""
    if period <= 0 or len(closes) < period + 1:
        return None
    if not all(math.isfinite(v) for v in closes):
        return None

    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i - 1]
        if delta > 0.0:
            gains.append(delta)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(-delta)

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(gains)):
        avg_gain = ((avg_gain * (period - 1)) + gains[i]) / period
        avg_loss = ((avg_loss * (period - 1)) + losses[i]) / period

    if avg_loss == 0.0:
        rsi = 50.0 if avg_gain == 0.0 else 100.0
    else:
        rs = avg_gain / avg_loss
        rsi = 100.0 - (100.0 / (1.0 + rs))

    rsi = max(0.0, min(100.0, rsi))
    return round(rsi, 2)


def compute_macd(
    closes: list[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> dict[str, float] | None:
    """Compute MACD(12, 26, 9): macd line, signal line and histogram."""
    if fast <= 0 or slow <= fast or signal <= 0:
        return None
    if len(closes) < slow + signal - 1:
        return None
    if not all(math.isfinite(v) for v in closes):
        return None

    fast_series = _compute_ema_series(closes, fast)
    slow_series = _compute_ema_series(closes, slow)
    if not fast_series or not slow_series:
        return None

    # Align fast_series (starts at fast-1) with slow_series (starts at slow-1)
    offset = slow - fast
    macd_series = [
        fast_series[offset + i] - slow_series[i]
        for i in range(len(slow_series))
    ]
    signal_val = compute_ema(macd_series, signal)
    if signal_val is None:
        return None

    macd_val = macd_series[-1]
    hist = macd_val - signal_val
    if not (math.isfinite(macd_val) and math.isfinite(signal_val) and math.isfinite(hist)):
        return None

    return {
        "macd": round(macd_val, 4),
        "signal": round(signal_val, 4),
        "histogram": round(hist, 4),
    }


def compute_stochastic(
    candles: list[Candle],
    k_period: int = 14,
    d_period: int = 3,
) -> dict[str, float] | None:
    """Compute Stochastic Oscillator (%K, %D) in 0..100 range."""
    if k_period <= 0 or d_period <= 0 or len(candles) < k_period:
        return None

    # Compute %K for the trailing window needed to average %D
    start_idx = max(k_period - 1, len(candles) - d_period)
    k_values: list[float] = []
    for end_idx in range(start_idx, len(candles)):
        window = candles[end_idx - k_period + 1 : end_idx + 1]
        highest_high = max(c.high for c in window)
        lowest_low = min(c.low for c in window)
        close = window[-1].close
        span = highest_high - lowest_low
        if span <= 0.0:
            k_val = 50.0
        else:
            k_val = ((close - lowest_low) / span) * 100.0
        k_values.append(max(0.0, min(100.0, k_val)))

    if not k_values:
        return None

    k_last = k_values[-1]
    d_last = statistics.fmean(k_values[-d_period:])
    return {
        "k": round(k_last, 2),
        "d": round(d_last, 2),
    }


def compute_classic_pivots(high: float, low: float, close: float) -> dict[str, float]:
    """Compute classic floor pivot points (s2, s1, pivot, r1, r2)."""
    h = float(high)
    l_val = float(low)
    c = float(close)
    if h < l_val:
        h, l_val = l_val, h

    pivot = (h + l_val + c) / 3.0
    span = h - l_val
    r1 = (2.0 * pivot) - l_val
    s1 = (2.0 * pivot) - h
    r2 = pivot + span
    s2 = pivot - span

    return {
        "s2": round(s2, 4),
        "s1": round(s1, 4),
        "pivot": round(pivot, 4),
        "r1": round(r1, 4),
        "r2": round(r2, 4),
    }


def _classify_signal(buy: int, sell: int, neutral: int) -> str:
    total = buy + sell + neutral
    if total <= 0:
        return "NEUTRAL"
    score = (buy - sell) / float(total)
    if score >= 0.5:
        return "STRONG_BUY"
    if score >= 0.15:
        return "BUY"
    if score <= -0.5:
        return "STRONG_SELL"
    if score <= -0.15:
        return "SELL"
    return "NEUTRAL"


def _ma_vote(price: float, ma_val: float) -> str:
    if price > ma_val * 1.0005:
        return "BUY"
    if price < ma_val * 0.9995:
        return "SELL"
    return "NEUTRAL"


def evaluate_technical_summary(candles: list[Candle]) -> dict[str, Any]:
    """Evaluate MA5..200, RSI/MACD/STOCH, overall consensus and classic pivots."""
    valid = _clean_candles(candles)
    if len(valid) < MIN_CANDLES_FOR_SUMMARY:
        pivots = (
            compute_classic_pivots(valid[-1].high, valid[-1].low, valid[-1].close)
            if valid
            else None
        )
        return {
            "insufficient_data": True,
            "overall": {
                "signal": "NEUTRAL",
                "label_tr": SIGNAL_LABELS_TR["NEUTRAL"],
                "buy": 0,
                "sell": 0,
                "neutral": 0,
            },
            "moving_averages": {
                "items": [],
                "summary": {"signal": "NEUTRAL", "buy": 0, "sell": 0, "neutral": 0},
            },
            "indicators": {
                "items": [],
                "summary": {"signal": "NEUTRAL", "buy": 0, "sell": 0, "neutral": 0},
            },
            "pivots": pivots,
        }

    closes = [c.close for c in valid]
    last_close = closes[-1]

    # 1. Moving Averages (MA5, MA10, MA20, MA50, MA100, MA200)
    ma_items: list[dict[str, Any]] = []
    ma_buy = 0
    ma_sell = 0
    ma_neutral = 0

    for period in MA_PERIODS:
        if len(closes) < period:
            continue
        sma_val = compute_sma(closes, period)
        ema_val = compute_ema(closes, period)
        if sma_val is None or ema_val is None:
            continue
        sma_sig = _ma_vote(last_close, sma_val)
        ema_sig = _ma_vote(last_close, ema_val)
        for sig in (sma_sig, ema_sig):
            if sig == "BUY":
                ma_buy += 1
            elif sig == "SELL":
                ma_sell += 1
            else:
                ma_neutral += 1
        ma_items.append(
            {
                "period": period,
                "name": f"MA{period}",
                "sma": round(sma_val, 4),
                "sma_signal": sma_sig,
                "ema": round(ema_val, 4),
                "ema_signal": ema_sig,
            }
        )

    ma_summary = {
        "signal": _classify_signal(ma_buy, ma_sell, ma_neutral),
        "buy": ma_buy,
        "sell": ma_sell,
        "neutral": ma_neutral,
    }

    # 2. Oscillators / Indicators (RSI(14), MACD(12,26), STOCH(14,3))
    ind_items: list[dict[str, Any]] = []
    ind_buy = 0
    ind_sell = 0
    ind_neutral = 0

    rsi_val = compute_rsi(closes, 14)
    if rsi_val is not None:
        if rsi_val >= 70.0:
            rsi_sig = "OVERBOUGHT"
            ind_neutral += 1
        elif rsi_val <= 30.0:
            rsi_sig = "OVERSOLD"
            ind_neutral += 1
        elif rsi_val > 55.0:
            rsi_sig = "BUY"
            ind_buy += 1
        elif rsi_val < 45.0:
            rsi_sig = "SELL"
            ind_sell += 1
        else:
            rsi_sig = "NEUTRAL"
            ind_neutral += 1
        ind_items.append({"name": "RSI(14)", "value": rsi_val, "signal": rsi_sig})

    macd_res = compute_macd(closes, 12, 26, 9)
    if macd_res is not None:
        hist = macd_res["histogram"]
        if hist > 0.0:
            macd_sig = "BUY"
            ind_buy += 1
        elif hist < 0.0:
            macd_sig = "SELL"
            ind_sell += 1
        else:
            macd_sig = "NEUTRAL"
            ind_neutral += 1
        ind_items.append(
            {
                "name": "MACD(12,26)",
                "value": macd_res["macd"],
                "signal_line": macd_res["signal"],
                "histogram": hist,
                "signal": macd_sig,
            }
        )

    stoch_res = compute_stochastic(valid, 14, 3)
    if stoch_res is not None:
        k_val = stoch_res["k"]
        d_val = stoch_res["d"]
        if k_val >= 80.0:
            stoch_sig = "OVERBOUGHT"
            ind_neutral += 1
        elif k_val <= 20.0:
            stoch_sig = "OVERSOLD"
            ind_neutral += 1
        elif k_val > d_val:
            stoch_sig = "BUY"
            ind_buy += 1
        elif k_val < d_val:
            stoch_sig = "SELL"
            ind_sell += 1
        else:
            stoch_sig = "NEUTRAL"
            ind_neutral += 1
        ind_items.append(
            {
                "name": "STOCH(14,3)",
                "value": k_val,
                "d": d_val,
                "signal": stoch_sig,
            }
        )

    ind_summary = {
        "signal": _classify_signal(ind_buy, ind_sell, ind_neutral),
        "buy": ind_buy,
        "sell": ind_sell,
        "neutral": ind_neutral,
    }

    # 3. Overall Consensus
    total_buy = ma_buy + ind_buy
    total_sell = ma_sell + ind_sell
    total_neutral = ma_neutral + ind_neutral
    overall_sig = _classify_signal(total_buy, total_sell, total_neutral)

    # 4. Classic Pivots from last completed candle
    pivot_candle = valid[-2] if len(valid) >= 2 else valid[-1]
    pivots = compute_classic_pivots(pivot_candle.high, pivot_candle.low, pivot_candle.close)

    return {
        "insufficient_data": False,
        "overall": {
            "signal": overall_sig,
            "label_tr": SIGNAL_LABELS_TR[overall_sig],
            "buy": total_buy,
            "sell": total_sell,
            "neutral": total_neutral,
        },
        "moving_averages": {
            "items": ma_items,
            "summary": ma_summary,
        },
        "indicators": {
            "items": ind_items,
            "summary": ind_summary,
        },
        "pivots": pivots,
    }
