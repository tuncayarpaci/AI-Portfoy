from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

OPTION_SYMBOLS: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT")
BINANCE_SYMBOLS: tuple[str, ...] = (
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "PAXGUSDT",
    "USDTTRY",
)
TROY_OUNCE_GRAMS: float = 31.1034768
WINDOW_MS: int = 15 * 60 * 1000  # 15 minutes
SPARKLINE_LEN: int = 40
SECONDS_PER_YEAR: float = 31_536_000.0


def current_window_bounds(now_ms: int | None = None) -> tuple[int, int, float]:
    ts = now_ms if now_ms is not None else int(time.time() * 1000)
    start_ms = (ts // WINDOW_MS) * WINDOW_MS
    end_ms = start_ms + WINDOW_MS
    tau_sec = max(0.0, (end_ms - ts) / 1000.0)
    return start_ms, end_ms, tau_sec


@dataclass
class SymbolMarketState:
    symbol: str
    price: float = 0.0
    best_bid: float = 0.0
    best_ask: float = 0.0
    open_24h: float = 0.0
    obi: float = 0.0
    last_update_ms: int = 0

    window_start_ms: int = 0
    window_end_ms: int = 0
    strike_price: float = 0.0

    # Ring buffers (bounded memory)
    agg_trades: deque[tuple[int, float]] = field(default_factory=lambda: deque(maxlen=4000))
    price_ticks: deque[tuple[int, float]] = field(default_factory=lambda: deque(maxlen=600))
    sparkline: deque[float] = field(default_factory=lambda: deque(maxlen=SPARKLINE_LEN))
    _last_spark_ms: int = 0
    _last_sec_bucket: int = 0
    _sec_returns: deque[float] = field(default_factory=lambda: deque(maxlen=120))
    _prev_sec_price: float = 0.0

    def ensure_window(self, now_ms: int) -> None:
        start_ms, end_ms, _ = current_window_bounds(now_ms)
        if self.window_start_ms != start_ms:
            self.window_start_ms = start_ms
            self.window_end_ms = end_ms
            if self.price > 0:
                self.strike_price = self.price

    def set_strike(self, window_start_ms: int, strike_price: float) -> None:
        if strike_price <= 0:
            return
        self.window_start_ms = window_start_ms
        self.window_end_ms = window_start_ms + WINDOW_MS
        self.strike_price = strike_price

    def record_price(self, price: float, now_ms: int) -> None:
        if price <= 0:
            return
        self.price = price
        if self.open_24h <= 0:
            self.open_24h = price
        self.last_update_ms = now_ms
        self.ensure_window(now_ms)
        if self.strike_price <= 0:
            self.strike_price = price

        self.price_ticks.append((now_ms, price))

        # 1-second return sampling for realized volatility
        sec_bucket = now_ms // 1000
        if sec_bucket != self._last_sec_bucket:
            if self._prev_sec_price > 0 and self._last_sec_bucket > 0:
                dt = max(1, sec_bucket - self._last_sec_bucket)
                if dt <= 10:
                    log_ret = math.log(price / self._prev_sec_price) / math.sqrt(dt)
                    self._sec_returns.append(log_ret)
            self._prev_sec_price = price
            self._last_sec_bucket = sec_bucket

        # Sparkline: sample at most once per 2 seconds (40 points ~ 80s) or on initial fill
        if not self.sparkline or (now_ms - self._last_spark_ms) >= 2000:
            self.sparkline.append(round(price, 6))
            self._last_spark_ms = now_ms

    @property
    def spot_spread_pct(self) -> float:
        if self.best_bid > 0 and self.best_ask > 0 and self.best_ask >= self.best_bid:
            mid = (self.best_bid + self.best_ask) / 2.0
            if mid > 0:
                return ((self.best_ask - self.best_bid) / mid) * 100.0
        return 0.0

    @property
    def change_24h_pct(self) -> float:
        if self.open_24h > 0 and self.price > 0:
            return ((self.price - self.open_24h) / self.open_24h) * 100.0
        return 0.0

    def cvd_1m_usd(self, now_ms: int | None = None) -> float:
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        cutoff = ts - 60_000
        while self.agg_trades and self.agg_trades[0][0] < cutoff:
            self.agg_trades.popleft()
        return sum(v for _, v in self.agg_trades)

    def momentum_15s_bps(self, now_ms: int | None = None) -> float:
        if self.price <= 0 or not self.price_ticks:
            return 0.0
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        cutoff = ts - 90_000
        while self.price_ticks and self.price_ticks[0][0] < cutoff:
            self.price_ticks.popleft()
        if not self.price_ticks:
            return 0.0
        target = ts - 15_000
        ref_price = self.price_ticks[0][1]
        for tick_ts, tick_price in self.price_ticks:
            if tick_ts <= target:
                ref_price = tick_price
            else:
                break
        if ref_price <= 0:
            return 0.0
        return ((self.price - ref_price) / ref_price) * 10_000.0

    def vol_1s_bps(self) -> float:
        n = len(self._sec_returns)
        if n < 2:
            return 0.0
        mean = sum(self._sec_returns) / n
        var = sum((r - mean) ** 2 for r in self._sec_returns) / (n - 1)
        return math.sqrt(max(0.0, var)) * 10_000.0

    def sigma_annual(self, floor: float = 0.35) -> float:
        n = len(self._sec_returns)
        if n < 5:
            return floor
        mean = sum(self._sec_returns) / n
        var = sum((r - mean) ** 2 for r in self._sec_returns) / (n - 1)
        sigma_1s = math.sqrt(max(0.0, var))
        sigma_yr = sigma_1s * math.sqrt(SECONDS_PER_YEAR)
        return max(floor, min(sigma_yr, 3.0))


class MarketStore:
    """In-memory asyncio-safe market state store."""

    def __init__(self) -> None:
        self.symbols: dict[str, SymbolMarketState] = {
            sym: SymbolMarketState(symbol=sym) for sym in BINANCE_SYMBOLS
        }
        self.ws_status: str = "DISCONNECTED"  # CONNECTED | RECONNECTING | DISCONNECTED
        self.reconnect_count: int = 0
        self.last_msg_ts_ms: int = 0
        self.last_error: str | None = None

    def get(self, symbol: str) -> SymbolMarketState | None:
        return self.symbols.get(symbol.upper())

    def update_book_ticker(
        self, symbol: str, bid: float, ask: float, now_ms: int | None = None
    ) -> None:
        sym = symbol.upper()
        state = self.symbols.get(sym)
        if state is None or bid <= 0 or ask <= 0:
            return
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        state.best_bid = bid
        state.best_ask = ask
        mid = (bid + ask) / 2.0
        state.record_price(mid, ts)
        self.last_msg_ts_ms = ts

    def update_depth5(
        self,
        symbol: str,
        bids: list[list[Any]],
        asks: list[list[Any]],
        now_ms: int | None = None,
    ) -> None:
        sym = symbol.upper()
        state = self.symbols.get(sym)
        if state is None:
            return
        bid_vol = sum(float(level[1]) for level in bids[:5] if len(level) >= 2)
        ask_vol = sum(float(level[1]) for level in asks[:5] if len(level) >= 2)
        total = bid_vol + ask_vol
        state.obi = max(-1.0, min(1.0, (bid_vol - ask_vol) / total)) if total > 0 else 0.0
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        state.last_update_ms = ts
        self.last_msg_ts_ms = ts

    def update_agg_trade(
        self,
        symbol: str,
        price: float,
        qty: float,
        is_buyer_maker: bool,
        now_ms: int | None = None,
    ) -> None:
        sym = symbol.upper()
        state = self.symbols.get(sym)
        if state is None or price <= 0 or qty <= 0:
            return
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        notional = price * qty
        signed = -notional if is_buyer_maker else notional
        state.agg_trades.append((ts, signed))
        if state.best_bid <= 0 or state.best_ask <= 0:
            state.record_price(price, ts)
        self.last_msg_ts_ms = ts

    def update_ticker_snapshot(
        self,
        symbol: str,
        price: float,
        open_24h: float | None = None,
        now_ms: int | None = None,
    ) -> None:
        sym = symbol.upper()
        state = self.symbols.get(sym)
        if state is None or price <= 0:
            return
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        if open_24h and open_24h > 0:
            state.open_24h = open_24h
        if state.best_bid <= 0:
            state.best_bid = price
        if state.best_ask <= 0:
            state.best_ask = price
        state.record_price(price, ts)
        self.last_msg_ts_ms = ts

    def set_window_strike(self, symbol: str, window_start_ms: int, strike_price: float) -> None:
        state = self.symbols.get(symbol.upper())
        if state is not None:
            state.set_strike(window_start_ms, strike_price)

    def roll_windows(self, now_ms: int | None = None) -> None:
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        for state in self.symbols.values():
            state.ensure_window(ts)

    @property
    def usd_try_rate(self) -> float:
        rate = self.symbols["USDTTRY"].price
        return rate if rate > 0 else 0.0

    @property
    def xau_usd(self) -> float:
        return self.symbols["PAXGUSDT"].price

    @property
    def xau_try_gram(self) -> float:
        ons = self.xau_usd
        fx = self.usd_try_rate
        if ons > 0 and fx > 0:
            return (ons * fx) / TROY_OUNCE_GRAMS
        return 0.0

    @property
    def xau_usd_gram(self) -> float:
        ons = self.xau_usd
        if ons > 0:
            return ons / TROY_OUNCE_GRAMS
        return 0.0

    def gold_quotes(self) -> dict[str, Any]:
        paxg = self.symbols["PAXGUSDT"]
        usdttry = self.symbols["USDTTRY"]
        ons_usd = round(self.xau_usd, 2) if self.xau_usd > 0 else 0.0
        gram_try = round(self.xau_try_gram, 2) if self.xau_try_gram > 0 else 0.0
        gram_usd = round(self.xau_usd_gram, 4) if self.xau_usd_gram > 0 else 0.0
        gram_change = round(paxg.change_24h_pct + usdttry.change_24h_pct, 2)
        return {
            "ons": {
                "symbol": "XAUUSD",
                "price_usd": ons_usd,
                "change_24h_pct": round(paxg.change_24h_pct, 2),
                "source": "Binance 7/24: PAXGUSDT",
                "sparkline": list(paxg.sparkline),
            },
            "gram": {
                "symbol": "XAUTRY_GR",
                "price_try": gram_try,
                "price_usd": gram_usd,
                "change_24h_pct": gram_change,
                "source": "Binance 7/24: PAXG×USDTTRY/31.1035",
                "sparkline": [
                    round((p * self.usd_try_rate) / TROY_OUNCE_GRAMS, 2)
                    for p in paxg.sparkline
                ]
                if self.usd_try_rate > 0
                else [],
            },
        }

    def last_msg_age_ms(self, now_ms: int | None = None) -> int | None:
        if self.last_msg_ts_ms <= 0:
            return None
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        return max(0, ts - self.last_msg_ts_ms)
