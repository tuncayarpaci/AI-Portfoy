from __future__ import annotations

import asyncio
import logging
import math
import time
from typing import Any
from urllib.parse import quote as url_quote

import httpx
import orjson

from app.config import Settings
from app.db.database import Database, utc_now_iso
from app.quant.technical import Candle, evaluate_technical_summary

try:
    from curl_cffi.requests import AsyncSession as CurlAsyncSession  # type: ignore

    HAS_CURL_CFFI = True
except Exception:  # pragma: no cover - fallback path
    CurlAsyncSession = None
    HAS_CURL_CFFI = False

logger = logging.getLogger(__name__)

BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

VALID_TIMEFRAMES: tuple[str, ...] = ("15m", "1h", "1d", "1w")
TIMEFRAME_TTL_SEC: dict[str, float] = {
    "15m": 300.0,
    "1h": 900.0,
    "1d": 3600.0,
    "1w": 3600.0,
}
YAHOO_TIMEFRAME_PARAMS: dict[str, dict[str, str]] = {
    "15m": {"interval": "15m", "range": "5d"},
    "1h": {"interval": "1h", "range": "1mo"},
    "1d": {"interval": "1d", "range": "1y"},
    "1w": {"interval": "1wk", "range": "5y"},
}
BINANCE_TIMEFRAME_MAP: dict[str, str] = {
    "15m": "15m",
    "1h": "1h",
    "1d": "1d",
    "1w": "1w",
}

BENCHMARK_MAP: dict[str, tuple[str, str]] = {
    "GOLD": ("GC=F", "Altın (Ons)"),
    "BIST100": ("XU100.IS", "BIST 100"),
    "SP500": ("^GSPC", "S&P 500"),
}
BENCHMARK_RANGE_PARAMS: dict[str, tuple[dict[str, str], int | None]] = {
    "1d": ({"interval": "15m", "range": "1d"}, 86_400),
    "7d": ({"interval": "1h", "range": "1mo"}, 7 * 86_400),
    "30d": ({"interval": "1d", "range": "1mo"}, 30 * 86_400),
    "all": ({"interval": "1d", "range": "3mo"}, None),
}

MAX_MEM_ENTRIES = 150
BENCHMARK_TTL_SEC = 900.0  # 15 minutes
BENCHMARK_MAX_ENTRIES = 32


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def parse_binance_klines(payload: Any) -> list[Candle]:
    """Parse Binance /api/v3/klines JSON array into Candle objects."""
    if not isinstance(payload, list):
        return []
    candles: list[Candle] = []
    for row in payload:
        if not isinstance(row, (list, tuple)) or len(row) < 6:
            continue
        ts_raw = _to_float(row[0])
        o = _to_float(row[1])
        h = _to_float(row[2])
        l_val = _to_float(row[3])
        c = _to_float(row[4])
        vol = _to_float(row[5]) or 0.0
        if o is None or h is None or l_val is None or c is None or c <= 0.0 or h < l_val:
            continue
        ts_sec = int(ts_raw // 1000) if ts_raw is not None else 0
        candles.append(Candle(open=o, high=h, low=l_val, close=c, volume=vol, ts=ts_sec))
    return candles


def parse_yahoo_chart_candles(payload: Any) -> list[Candle]:
    """Parse Yahoo Finance v8/finance/chart JSON payload into Candle objects."""
    if not isinstance(payload, dict):
        return []
    chart = payload.get("chart") or {}
    results = chart.get("result") or []
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        return []

    res = results[0]
    timestamps = res.get("timestamp") or []
    indicators = res.get("indicators") or {}
    quote_list = indicators.get("quote") or []
    if not quote_list or not isinstance(quote_list[0], dict):
        return []

    q = quote_list[0]
    opens = q.get("open") or []
    highs = q.get("high") or []
    lows = q.get("low") or []
    closes = q.get("close") or []
    volumes = q.get("volume") or []

    n = min(len(timestamps), len(closes))
    candles: list[Candle] = []
    for i in range(n):
        c = _to_float(closes[i])
        if c is None or c <= 0.0:
            continue
        o = _to_float(opens[i]) if i < len(opens) else None
        h = _to_float(highs[i]) if i < len(highs) else None
        l_val = _to_float(lows[i]) if i < len(lows) else None
        vol = _to_float(volumes[i]) if i < len(volumes) else 0.0

        o = o if (o is not None and o > 0.0) else c
        h = h if (h is not None and h > 0.0) else max(o, c)
        l_val = l_val if (l_val is not None and l_val > 0.0) else min(o, c)
        if h < l_val:
            h, l_val = l_val, h

        ts_raw = _to_float(timestamps[i])
        ts_sec = int(ts_raw) if ts_raw is not None else 0
        candles.append(Candle(open=o, high=h, low=l_val, close=c, volume=vol or 0.0, ts=ts_sec))
    return candles


def normalize_benchmark_series(
    points: list[tuple[int, float]],
    base_equity: float,
) -> list[dict[str, Any]]:
    """Normalize raw (ts_sec, close) points so the first point equals base_equity."""
    valid = [(ts, p) for ts, p in points if p > 0.0 and math.isfinite(p)]
    if not valid or not math.isfinite(base_equity) or base_equity <= 0.0:
        return []
    first_price = valid[0][1]
    return [
        {"time": int(ts), "value": round(base_equity * (price / first_price), 2)}
        for ts, price in valid
    ]


class TechnicalFeedService:
    """Pure-Python cached technical analysis & benchmark history service (verify=True, Semaphore(4))."""

    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self._cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
        self._benchmark_cache: dict[tuple[str, str], tuple[float, list[tuple[int, float]]]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._http_sem = asyncio.Semaphore(4)

    def _get_lock(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            if len(self._locks) > MAX_MEM_ENTRIES * 2:
                idle = [k for k, lk in self._locks.items() if not lk.locked()]
                for k in idle:
                    self._locks.pop(k, None)
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def _set_cache(self, key: tuple[str, str], value: dict[str, Any]) -> None:
        if key not in self._cache and len(self._cache) >= MAX_MEM_ENTRIES:
            oldest_key = next(iter(self._cache))
            self._cache.pop(oldest_key, None)
        self._cache[key] = (time.monotonic(), value)

    def _set_benchmark_cache(
        self,
        key: tuple[str, str],
        points: list[tuple[int, float]],
    ) -> None:
        if key not in self._benchmark_cache and len(self._benchmark_cache) >= BENCHMARK_MAX_ENTRIES:
            oldest_key = next(iter(self._benchmark_cache))
            self._benchmark_cache.pop(oldest_key, None)
        self._benchmark_cache[key] = (time.monotonic(), points)

    def _http_timeout(self) -> float:
        return min(8.0, max(1.0, float(self.settings.fundamentals_timeout_sec)))

    async def _http_get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> tuple[int, Any]:
        req_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        }
        timeout = self._http_timeout()
        async with self._http_sem:
            if HAS_CURL_CFFI and CurlAsyncSession is not None and "yahoo.com" in url:
                async with CurlAsyncSession(
                    impersonate="chrome",
                    timeout=timeout,
                    verify=True,
                ) as session:
                    resp = await session.get(url, params=params, headers=req_headers)
                    if resp.status_code == 200:
                        return 200, resp.json()
                    return resp.status_code, None

            async with httpx.AsyncClient(
                timeout=timeout,
                headers=req_headers,
                verify=True,
                follow_redirects=True,
            ) as client:
                resp = await client.get(url, params=params)
                if resp.status_code == 200:
                    return 200, orjson.loads(resp.content)
                return resp.status_code, None

    def _is_binance_symbol(self, symbol: str) -> bool:
        sym = symbol.upper()
        return sym.endswith("USDT") or sym in ("XAUUSD", "XAUTRY_GR")

    def _binance_symbol_for(self, symbol: str) -> str:
        sym = symbol.upper()
        if sym in ("XAUUSD", "XAUTRY_GR"):
            return "PAXGUSDT"
        return sym

    async def _fetch_candles(self, symbol: str, timeframe: str) -> list[Candle]:
        sym = symbol.upper().strip()
        try:
            if self._is_binance_symbol(sym):
                b_sym = self._binance_symbol_for(sym)
                status, data = await self._http_get_json(
                    BINANCE_KLINES_URL,
                    params={
                        "symbol": b_sym,
                        "interval": BINANCE_TIMEFRAME_MAP[timeframe],
                        "limit": 210,
                    },
                )
                if status == 200 and data:
                    return parse_binance_klines(data)
                return []

            url = YAHOO_CHART_URL.format(symbol=url_quote(sym, safe=""))
            status, data = await self._http_get_json(url, params=YAHOO_TIMEFRAME_PARAMS[timeframe])
            if status == 200 and data:
                return parse_yahoo_chart_candles(data)
        except Exception as exc:
            logger.debug("Technical candle fetch failed for %s (%s): %s", sym, timeframe, exc)
        return []

    def _build_timeframe_badges(
        self,
        symbol: str,
        current_tf: str,
        current_signal: str | None,
    ) -> dict[str, str | None]:
        badges: dict[str, str | None] = {}
        for tf in VALID_TIMEFRAMES:
            if tf == current_tf:
                badges[tf] = current_signal
                continue
            cached = self._cache.get((symbol, tf))
            if cached is not None:
                badges[tf] = (cached[1].get("overall") or {}).get("signal")
            else:
                badges[tf] = None
        return badges

    def _empty_response(self, symbol: str, timeframe: str, stale: bool = False) -> dict[str, Any]:
        summary = evaluate_technical_summary([])
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "overall": summary["overall"],
            "moving_averages": summary["moving_averages"],
            "indicators": summary["indicators"],
            "pivots": summary["pivots"],
            "timeframe_badges": self._build_timeframe_badges(symbol, timeframe, None),
            "updated_at": None,
            "stale": stale,
            "insufficient_data": True,
        }

    async def get_technical(
        self,
        symbol: str,
        timeframe: str = "1d",
        allow_fetch: bool = True,
    ) -> dict[str, Any]:
        sym = symbol.upper().strip()
        tf = timeframe.lower().strip()
        ttl = TIMEFRAME_TTL_SEC[tf]
        key = (sym, tf)
        now_mono = time.monotonic()

        cached = self._cache.get(key)
        if cached is not None and (now_mono - cached[0]) < ttl:
            rec = dict(cached[1])
            rec["stale"] = False
            sig = None if rec.get("insufficient_data") else (rec.get("overall") or {}).get("signal")
            rec["timeframe_badges"] = self._build_timeframe_badges(sym, tf, sig)
            return rec

        if not allow_fetch:
            if cached is not None:
                rec = dict(cached[1])
                rec["stale"] = True
                sig = None if rec.get("insufficient_data") else (rec.get("overall") or {}).get("signal")
                rec["timeframe_badges"] = self._build_timeframe_badges(sym, tf, sig)
                return rec
            return self._empty_response(sym, tf, stale=False)

        lock = self._get_lock(f"tech:{sym}:{tf}")
        async with lock:
            cached = self._cache.get(key)
            if cached is not None and (time.monotonic() - cached[0]) < ttl:
                rec = dict(cached[1])
                rec["stale"] = False
                sig = None if rec.get("insufficient_data") else (rec.get("overall") or {}).get("signal")
                rec["timeframe_badges"] = self._build_timeframe_badges(sym, tf, sig)
                return rec

            candles = await self._fetch_candles(sym, tf)
            if candles:
                summary = evaluate_technical_summary(candles)
                sig = None if summary["insufficient_data"] else summary["overall"]["signal"]
                record: dict[str, Any] = {
                    "symbol": sym,
                    "timeframe": tf,
                    "overall": summary["overall"],
                    "moving_averages": summary["moving_averages"],
                    "indicators": summary["indicators"],
                    "pivots": summary["pivots"],
                    "timeframe_badges": self._build_timeframe_badges(sym, tf, sig),
                    "updated_at": utc_now_iso(),
                    "stale": False,
                    "insufficient_data": summary["insufficient_data"],
                }
                self._set_cache(key, record)
                return dict(record)

            if cached is not None:
                rec = dict(cached[1])
                rec["stale"] = True
                sig = None if rec.get("insufficient_data") else (rec.get("overall") or {}).get("signal")
                rec["timeframe_badges"] = self._build_timeframe_badges(sym, tf, sig)
                return rec

            return self._empty_response(sym, tf, stale=False)

    async def get_benchmark_series(
        self,
        benchmark_key: str,
        range_str: str,
        base_equity: float,
    ) -> list[dict[str, Any]]:
        """Fetch & normalize Yahoo benchmark history with 15m RAM cache; never raises."""
        bm = benchmark_key.upper().strip()
        if bm not in BENCHMARK_MAP:
            return []
        yahoo_sym, _ = BENCHMARK_MAP[bm]
        rng = range_str.lower().strip()
        params, window_sec = BENCHMARK_RANGE_PARAMS.get(rng, ({"interval": "1d", "range": "1mo"}, None))
        cache_key = (bm, rng)

        now_mono = time.monotonic()
        cached = self._benchmark_cache.get(cache_key)
        if cached is not None and (now_mono - cached[0]) < BENCHMARK_TTL_SEC:
            return normalize_benchmark_series(cached[1], base_equity)

        lock = self._get_lock(f"bm:{bm}:{rng}")
        async with lock:
            cached = self._benchmark_cache.get(cache_key)
            if cached is not None and (time.monotonic() - cached[0]) < BENCHMARK_TTL_SEC:
                return normalize_benchmark_series(cached[1], base_equity)

            try:
                url = YAHOO_CHART_URL.format(symbol=url_quote(yahoo_sym, safe=""))
                status, data = await self._http_get_json(url, params=params)
                if status == 200 and data:
                    candles = parse_yahoo_chart_candles(data)
                    raw_points = [(c.ts, c.close) for c in candles if c.ts > 0 and c.close > 0]
                    if raw_points and window_sec is not None:
                        cutoff = int(time.time()) - window_sec
                        filtered = [pt for pt in raw_points if pt[0] >= cutoff]
                        if filtered:
                            raw_points = filtered
                    if raw_points:
                        self._set_benchmark_cache(cache_key, raw_points)
                        return normalize_benchmark_series(raw_points, base_equity)
            except Exception as exc:
                logger.debug("Benchmark fetch failed for %s (%s): %s", bm, rng, exc)

            if cached is not None:
                return normalize_benchmark_series(cached[1], base_equity)
            return []
