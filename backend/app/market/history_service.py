from __future__ import annotations

import asyncio
import bisect
import logging
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote as url_quote

import httpx
import orjson

from app.config import Settings
from app.db.database import Database
from app.market.store import TROY_OUNCE_GRAMS, MarketStore
from app.market.technical_feed import (
    BINANCE_KLINES_URL,
    YAHOO_CHART_URL,
    parse_binance_klines,
    parse_yahoo_chart_candles,
)
from app.market.tefas_feed import (
    TEFAS_API_URL,
    TefasFeedClient,
    _parse_tefas_date,
    _parse_tefas_float,
    is_valid_tefas_code,
)
from app.market.yahoo_feed import infer_stock_meta

try:
    from curl_cffi.requests import AsyncSession as CurlAsyncSession  # type: ignore

    HAS_CURL_CFFI = True
except Exception:  # pragma: no cover - fallback path
    CurlAsyncSession = None
    HAS_CURL_CFFI = False

logger = logging.getLogger(__name__)

VALID_HISTORY_RANGES: tuple[str, ...] = ("1d", "1w", "1m", "3m", "6m", "1y", "5y")
MAX_HISTORY_CACHE_ENTRIES = 128
SHORT_RANGE_TTL_SEC = 120.0
LONG_RANGE_TTL_SEC = 900.0

YAHOO_RANGE_PARAMS: dict[str, dict[str, str]] = {
    "1d": {"range": "1d", "interval": "5m"},
    "1w": {"range": "5d", "interval": "15m"},
    "1m": {"range": "1mo", "interval": "1d"},
    "3m": {"range": "3mo", "interval": "1d"},
    "6m": {"range": "6mo", "interval": "1d"},
    "1y": {"range": "1y", "interval": "1d"},
    "5y": {"range": "5y", "interval": "1wk"},
}

BINANCE_RANGE_PARAMS: dict[str, tuple[str, int]] = {
    "1d": ("5m", 288),
    "1w": ("1h", 168),
    "1m": ("4h", 180),
    "3m": ("1d", 90),
    "6m": ("1d", 180),
    "1y": ("1d", 365),
    "5y": ("1w", 260),
}

TEFAS_RANGE_DAYS: dict[str, int] = {
    "1d": 10,
    "1w": 14,
    "1m": 28,
    "3m": 95,
    "6m": 185,
    "1y": 370,
    "5y": 365 * 5,
}
TEFAS_CHUNK_DAYS = 28
TEFAS_MAX_CHUNKS = 13
TEFAS_CHUNK_DELAY_SEC = 0.25
TEFAS_RETRY_BASE_DELAY_SEC = 0.6
TEFAS_MAX_RETRIES = 2
TEFAS_MAX_SERIES_SEC = 20.0

INTEREST_SYMBOLS: frozenset[str] = frozenset(
    {"VAULT_USD", "VAULT_TRY", "USD_VAULT", "TRY_VAULT", "INTEREST_USD", "INTEREST_TRY"}
)
GOLD_ONS_SYMBOLS: frozenset[str] = frozenset({"XAUUSD", "XAU_ONS", "GC=F"})
GOLD_GRAM_SYMBOLS: frozenset[str] = frozenset({"XAUTRY_GR", "XAU_GRAM"})


def _to_pos_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if (math.isfinite(f) and f > 0.0) else None


def normalize_history_points(
    raw_points: list[dict[str, Any]],
    precision: int = 4,
) -> list[dict[str, Any]]:
    """Deduplicate by integer Unix timestamp (ascending), keeping valid positive OHLC points."""
    by_ts: dict[int, dict[str, Any]] = {}
    for pt in raw_points:
        if not isinstance(pt, dict):
            continue
        raw_ts = pt.get("time")
        if raw_ts is None or isinstance(raw_ts, bool):
            continue
        try:
            ts = int(raw_ts)
        except (TypeError, ValueError):
            continue
        if ts <= 0:
            continue

        val = _to_pos_float(pt.get("value"))
        c = _to_pos_float(pt.get("close"))
        if val is None and c is None:
            continue
        if val is None:
            val = c
        if c is None:
            c = val
        assert val is not None and c is not None

        o = _to_pos_float(pt.get("open")) or c
        h = _to_pos_float(pt.get("high")) or max(o, c)
        l_val = _to_pos_float(pt.get("low")) or min(o, c)
        if h < l_val:
            h, l_val = l_val, h
        h = max(h, o, c)
        l_val = min(l_val, o, c)

        by_ts[ts] = {
            "time": ts,
            "value": round(val, precision),
            "open": round(o, precision),
            "high": round(h, precision),
            "low": round(l_val, precision),
            "close": round(c, precision),
        }
    return [by_ts[k] for k in sorted(by_ts.keys())]


def build_history_response(
    *,
    symbol: str,
    range_str: str,
    currency: str,
    asset_class: str,
    source: str,
    points: list[dict[str, Any]],
    note: str | None = None,
    precision: int = 4,
) -> dict[str, Any]:
    norm = normalize_history_points(points, precision=precision)
    if not norm:
        return {
            "symbol": symbol,
            "range": range_str,
            "currency": currency,
            "asset_class": asset_class,
            "source": source,
            "points": [],
            "change_abs": None,
            "change_pct": None,
            "period_high": None,
            "period_low": None,
            "last_price": None,
            "note": note,
        }

    first_val = norm[0]["value"]
    last_val = norm[-1]["value"]
    change_abs = round(last_val - first_val, precision)
    change_pct = round(((last_val - first_val) / first_val) * 100.0, 2) if first_val > 0 else 0.0
    period_high = round(max(p["high"] for p in norm), precision)
    period_low = round(min(p["low"] for p in norm), precision)
    return {
        "symbol": symbol,
        "range": range_str,
        "currency": currency,
        "asset_class": asset_class,
        "source": source,
        "points": norm,
        "change_abs": change_abs,
        "change_pct": change_pct,
        "period_high": period_high,
        "period_low": period_low,
        "last_price": last_val,
        "note": note,
    }


def candles_to_points(candles: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "time": int(c.ts),
            "value": float(c.close),
            "open": float(c.open),
            "high": float(c.high),
            "low": float(c.low),
            "close": float(c.close),
        }
        for c in candles
        if getattr(c, "ts", 0) > 0 and getattr(c, "close", 0.0) > 0.0
    ]


def build_tefas_date_windows(
    total_days: int,
    now_utc: datetime | None = None,
    *,
    chunk_days: int = TEFAS_CHUNK_DAYS,
    max_chunks: int = TEFAS_MAX_CHUNKS,
) -> tuple[list[tuple[datetime, datetime]], bool]:
    """Split a TEFAS history lookback into <= chunk_days windows (newest first).

    TEFAS /api/funds/fonGnlBlgSiraliGetir rejects spans > 1 month, so every window
    strictly satisfies (end_dt - start_dt).days <= chunk_days.
    Returns (windows, truncated).
    """
    end_ref = now_utc or datetime.now(timezone.utc)
    safe_chunk = max(1, min(int(chunk_days), 28))
    safe_max_chunks = max(1, int(max_chunks))
    windows: list[tuple[datetime, datetime]] = []
    cursor_end = end_ref
    remaining = max(0, int(total_days))

    while remaining > 0 and len(windows) < safe_max_chunks:
        span = min(safe_chunk, remaining)
        cursor_start = cursor_end - timedelta(days=span)
        windows.append((cursor_start, cursor_end))
        cursor_end = cursor_start - timedelta(days=1)
        remaining -= span + 1

    return windows, remaining > 0


def _is_tefas_throttle_payload(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    err_msg = str(payload.get("errorMessage") or payload.get("errorCode") or "").upper()
    if not err_msg:
        return False
    return (
        "ERR-224" in err_msg
        or "429" in err_msg
        or "TOO MANY" in err_msg
        or "RATE" in err_msg
        or "ÇOK FAZLA" in err_msg
        or "COK FAZLA" in err_msg
    )


def parse_tefas_history_points(symbol: str, payload: Any) -> list[dict[str, Any]]:
    """Parse TEFAS fonGnlBlgSiraliGetir response rows into OHLC-compatible point dicts."""
    if not isinstance(payload, dict):
        return []
    sym = symbol.upper().strip()
    rows = payload.get("resultList") or payload.get("data") or []
    if not isinstance(rows, list):
        return []

    pts: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        code = str(row.get("fonKodu") or row.get("FONKODU") or sym).upper().strip()
        if code != sym:
            continue
        price = _parse_tefas_float(row.get("fiyat") if "fiyat" in row else row.get("FIYAT"))
        if price <= 0.0 or not math.isfinite(price):
            continue
        dt = _parse_tefas_date(row.get("tarih") or row.get("TARIH"))
        if dt is None:
            continue
        ts = int(dt.timestamp())
        if ts <= 0:
            continue
        pts.append(
            {
                "time": ts,
                "value": price,
                "open": price,
                "high": price,
                "low": price,
                "close": price,
            }
        )
    return pts


def compute_xautry_gram_points(
    ons_points: list[dict[str, Any]],
    fx_points: list[dict[str, Any]],
    fallback_fx: float = 0.0,
) -> tuple[list[dict[str, Any]], bool]:
    """Convert GC=F USD/oz points to TRY/gram using nearest TRY=X timestamp.

    Returns (normalized_points, used_fallback_fx).
    """
    norm_ons = normalize_history_points(ons_points, precision=4)
    if not norm_ons:
        return [], False

    norm_fx = normalize_history_points(fx_points, precision=4)
    if norm_fx:
        fx_times = [p["time"] for p in norm_fx]
        fx_vals = [p["close"] for p in norm_fx]
        out: list[dict[str, Any]] = []
        for p in norm_ons:
            ts = p["time"]
            idx = bisect.bisect_left(fx_times, ts)
            if idx <= 0:
                rate = fx_vals[0]
            elif idx >= len(fx_times):
                rate = fx_vals[-1]
            else:
                before_dt = ts - fx_times[idx - 1]
                after_dt = fx_times[idx] - ts
                rate = fx_vals[idx - 1] if before_dt <= after_dt else fx_vals[idx]
            factor = rate / TROY_OUNCE_GRAMS
            out.append(
                {
                    "time": ts,
                    "value": p["value"] * factor,
                    "open": p["open"] * factor,
                    "high": p["high"] * factor,
                    "low": p["low"] * factor,
                    "close": p["close"] * factor,
                }
            )
        return normalize_history_points(out, precision=2), False

    if fallback_fx > 0.0 and math.isfinite(fallback_fx):
        factor = fallback_fx / TROY_OUNCE_GRAMS
        out = [
            {
                "time": p["time"],
                "value": p["value"] * factor,
                "open": p["open"] * factor,
                "high": p["high"] * factor,
                "low": p["low"] * factor,
                "close": p["close"] * factor,
            }
            for p in norm_ons
        ]
        return normalize_history_points(out, precision=2), True

    return [], True


class MarketHistoryService:
    """Memory-bounded pure-Python historical price service for Yahoo, Binance, Gold & TEFAS."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        market_store: MarketStore,
        tefas_feed: TefasFeedClient | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.market_store = market_store
        self.tefas_feed = tefas_feed
        self._cache: dict[tuple[str, str], tuple[float, float, dict[str, Any]]] = {}
        self._locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._http_sem = asyncio.Semaphore(4)
        self._tefas_chunk_delay_sec: float = TEFAS_CHUNK_DELAY_SEC
        self._tefas_retry_base_delay_sec: float = TEFAS_RETRY_BASE_DELAY_SEC
        self._tefas_max_retries: int = TEFAS_MAX_RETRIES
        self._tefas_max_series_sec: float = TEFAS_MAX_SERIES_SEC

    def _ttl_for_range(self, range_str: str) -> float:
        return SHORT_RANGE_TTL_SEC if range_str in ("1d", "1w") else LONG_RANGE_TTL_SEC

    def _get_lock(self, key: tuple[str, str]) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            if len(self._locks) > MAX_HISTORY_CACHE_ENTRIES * 2:
                idle = [k for k, lk in self._locks.items() if not lk.locked()]
                for k in idle:
                    self._locks.pop(k, None)
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def _get_cached(self, key: tuple[str, str]) -> dict[str, Any] | None:
        entry = self._cache.get(key)
        if entry is None:
            return None
        stored_mono, ttl_sec, payload = entry
        if (time.monotonic() - stored_mono) < ttl_sec:
            return payload
        self._cache.pop(key, None)
        return None

    def _set_cached(self, key: tuple[str, str], ttl_sec: float, payload: dict[str, Any]) -> None:
        now_mono = time.monotonic()
        if key not in self._cache and len(self._cache) >= MAX_HISTORY_CACHE_ENTRIES:
            expired = [k for k, (ts_m, ttl, _) in self._cache.items() if (now_mono - ts_m) >= ttl]
            for k in expired:
                self._cache.pop(k, None)
        if key not in self._cache and len(self._cache) >= MAX_HISTORY_CACHE_ENTRIES:
            oldest_key = next(iter(self._cache))
            self._cache.pop(oldest_key, None)
        self._cache[key] = (now_mono, ttl_sec, payload)

    def _http_timeout(self) -> float:
        return min(12.0, max(2.0, float(self.settings.fundamentals_timeout_sec)))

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

    async def _http_post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> tuple[int, Any]:
        timeout = self._http_timeout()
        async with self._http_sem:
            if HAS_CURL_CFFI and CurlAsyncSession is not None:
                async with CurlAsyncSession(
                    impersonate="chrome",
                    timeout=timeout,
                    verify=True,
                ) as session:
                    resp = await session.post(url, json=payload, headers=headers)
                    if resp.status_code == 200:
                        return 200, resp.json()
                    return resp.status_code, None

            async with httpx.AsyncClient(
                timeout=timeout,
                headers=headers,
                verify=True,
            ) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    return 200, orjson.loads(resp.content)
                return resp.status_code, None

    async def _fetch_yahoo_series(
        self,
        yahoo_symbol: str,
        range_str: str,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Fetch Yahoo v8/finance/chart candles; returns (points, meta_currency)."""
        params = YAHOO_RANGE_PARAMS[range_str]
        url = YAHOO_CHART_URL.format(symbol=url_quote(yahoo_symbol, safe=""))
        try:
            status, data = await self._http_get_json(url, params=params)
            if status != 200 or not isinstance(data, dict):
                return [], None
            candles = parse_yahoo_chart_candles(data)
            meta_currency: str | None = None
            results = (data.get("chart") or {}).get("result") or []
            if isinstance(results, list) and results and isinstance(results[0], dict):
                raw_curr = (results[0].get("meta") or {}).get("currency")
                if raw_curr:
                    meta_currency = str(raw_curr).upper()
            return candles_to_points(candles), meta_currency
        except Exception as exc:
            logger.warning("Yahoo history fetch failed for %s (%s): %s", yahoo_symbol, range_str, exc)
            return [], None

    async def _fetch_binance_series(
        self,
        symbol: str,
        range_str: str,
    ) -> list[dict[str, Any]]:
        interval, limit = BINANCE_RANGE_PARAMS[range_str]
        try:
            status, data = await self._http_get_json(
                BINANCE_KLINES_URL,
                params={"symbol": symbol, "interval": interval, "limit": limit},
            )
            if status != 200 or not data:
                return []
            candles = parse_binance_klines(data)
            return candles_to_points(candles)
        except Exception as exc:
            logger.warning("Binance klines fetch failed for %s (%s): %s", symbol, range_str, exc)
            return []

    async def _resolve_tefas_fund_type(self, symbol: str) -> str:
        try:
            row = await self.db.fetchone(
                "SELECT fund_type FROM tefas_fund_catalog WHERE symbol = ?",
                (symbol.upper().strip(),),
            )
            if row and row.get("fund_type"):
                ft = str(row["fund_type"]).upper().strip()
                if ft in ("YAT", "EMK", "BYF"):
                    return ft
        except Exception as exc:
            logger.debug("History TEFAS fund_type lookup skipped for %s: %s", symbol, exc)
        return "YAT"

    async def _fetch_tefas_chunk(
        self,
        symbol: str,
        start_dt: datetime,
        end_dt: datetime,
        fund_type: str = "YAT",
    ) -> tuple[list[dict[str, Any]], bool]:
        """Fetch a single TEFAS history window (<= 28 days) with short 429/ERR-224 backoff.

        Returns (points, throttled).
        """
        payload: dict[str, Any] = {
            "fonTipi": fund_type,
            "fonKodu": symbol,
            "aramaMetni": None,
            "fonTurKod": None,
            "fonGrubu": None,
            "sfonTurKod": None,
            "basTarih": start_dt.strftime("%Y%m%d"),
            "bitTarih": end_dt.strftime("%Y%m%d"),
            "basSira": 1,
            "bitSira": 120,
            "fonTurAciklama": None,
            "dil": "TR",
            "kurucuKod": None,
        }
        headers = {
            "Origin": "https://www.tefas.gov.tr",
            "Referer": "https://www.tefas.gov.tr/tr/fon-verileri",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        max_attempts = max(1, int(self._tefas_max_retries) + 1)
        for attempt in range(max_attempts):
            try:
                status, data = await self._http_post_json(TEFAS_API_URL, payload, headers)
            except Exception as exc:
                logger.debug(
                    "TEFAS history chunk failed for %s (%s-%s): %s",
                    symbol,
                    payload["basTarih"],
                    payload["bitTarih"],
                    exc,
                )
                return [], False

            throttled = status == 429 or (status == 200 and _is_tefas_throttle_payload(data))
            transient_err = status in (500, 502, 503, 504)
            if throttled or transient_err:
                if attempt < max_attempts - 1:
                    delay = max(0.0, self._tefas_retry_base_delay_sec * (2**attempt))
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                logger.warning(
                    "TEFAS history chunk throttled/failed for %s (%s-%s, status=%s)",
                    symbol,
                    payload["basTarih"],
                    payload["bitTarih"],
                    status,
                )
                return [], throttled

            if status == 200 and data:
                return parse_tefas_history_points(symbol, data), False
            return [], False
        return [], True

    async def _fetch_tefas_series(
        self,
        symbol: str,
        range_str: str,
    ) -> tuple[list[dict[str, Any]], str | None]:
        total_days = TEFAS_RANGE_DAYS[range_str]
        windows, truncated = build_tefas_date_windows(total_days)
        fund_type = await self._resolve_tefas_fund_type(symbol)

        all_pts: list[dict[str, Any]] = []
        started_mono = time.monotonic()
        for idx, (start_dt, end_dt) in enumerate(windows):
            if idx > 0:
                if (time.monotonic() - started_mono) >= self._tefas_max_series_sec:
                    truncated = True
                    break
                if self._tefas_chunk_delay_sec > 0:
                    await asyncio.sleep(self._tefas_chunk_delay_sec)

            pts, throttled = await self._fetch_tefas_chunk(
                symbol, start_dt, end_dt, fund_type=fund_type
            )
            if pts:
                all_pts.extend(pts)
            if throttled:
                if idx < len(windows) - 1:
                    truncated = True
                break

        norm = normalize_history_points(all_pts, precision=6)
        note: str | None = None
        if range_str == "1d":
            note = "TEFAS fonları günlük tek fiyat yayımlar; son mevcut iş günleri gösteriliyor."
        elif truncated and norm:
            note = "TEFAS geçmiş verisi API sınırları nedeniyle mevcut çekilebilen aralıkla gösteriliyor."
        elif not norm:
            note = "TEFAS geçmiş fiyat verisi alınamadı."

        return norm, note

    async def _resolve_asset_meta(self, symbol: str) -> tuple[str, str, str]:
        """Return (asset_class, currency, provider_kind)."""
        sym = symbol.upper().strip()
        if sym in INTEREST_SYMBOLS or sym.startswith("VAULT_"):
            curr = "TRY" if "TRY" in sym else "USD"
            return "INTEREST", curr, "INTEREST"
        if sym in GOLD_ONS_SYMBOLS:
            return "GOLD", "USD", "GOLD_ONS"
        if sym in GOLD_GRAM_SYMBOLS:
            return "GOLD", "TRY", "GOLD_GRAM"
        if sym.endswith("USDT") and len(sym) > 4:
            return "CRYPTO_SPOT", "USD", "CRYPTO"

        try:
            row = await self.db.fetchone(
                "SELECT asset_type, currency, data_source FROM watchlist_symbols WHERE symbol = ?",
                (sym,),
            )
            if row:
                atype = str(row["asset_type"] or "US_STOCK")
                curr = str(row["currency"] or "USD")
                ds = str(row.get("data_source") or "YAHOO").upper()
                if ds == "TEFAS" or atype == "TEFAS_FUND":
                    return "TEFAS_FUND", "TRY", "TEFAS"
                return atype, curr, "YAHOO"

            pos_row = await self.db.fetchone(
                "SELECT asset_type, currency FROM spot_positions WHERE symbol = ? LIMIT 1",
                (sym,),
            )
            if pos_row:
                atype = str(pos_row["asset_type"] or "US_STOCK")
                curr = str(pos_row["currency"] or "USD")
                if atype == "TEFAS_FUND":
                    return "TEFAS_FUND", "TRY", "TEFAS"
                return atype, curr, "YAHOO"

            cat_row = await self.db.fetchone(
                "SELECT 1 AS ok FROM tefas_fund_catalog WHERE symbol = ?",
                (sym,),
            )
            if cat_row is not None:
                return "TEFAS_FUND", "TRY", "TEFAS"
        except Exception as exc:
            logger.debug("History metadata lookup skipped for %s: %s", sym, exc)

        if self.tefas_feed is not None and self.tefas_feed.get_cached(sym) is not None:
            return "TEFAS_FUND", "TRY", "TEFAS"

        if sym.endswith(".IS"):
            return "BIST_STOCK", "TRY", "YAHOO"
        if sym.endswith("=F"):
            return "COMMODITY", "USD", "YAHOO"
        if sym.startswith("^"):
            return "INDEX", "USD", "YAHOO"

        inferred_type, inferred_curr = infer_stock_meta(sym)
        return inferred_type, inferred_curr, "YAHOO"

    async def get_history(self, symbol: str, range_str: str = "1m") -> dict[str, Any]:
        sym = symbol.upper().strip()
        rng = range_str.lower().strip()
        cache_key = (sym, rng)

        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        lock = self._get_lock(cache_key)
        async with lock:
            cached = self._get_cached(cache_key)
            if cached is not None:
                return cached

            asset_class, currency, kind = await self._resolve_asset_meta(sym)
            ttl_sec = self._ttl_for_range(rng)

            if kind == "INTEREST":
                resp = build_history_response(
                    symbol=sym,
                    range_str=rng,
                    currency=currency,
                    asset_class="INTEREST",
                    source="none",
                    points=[],
                    note="Faiz kasası için tarihsel piyasa fiyat grafiği bulunmamaktadır.",
                )
                self._set_cached(cache_key, ttl_sec, resp)
                return resp

            if kind == "GOLD_ONS":
                pts, _ = await self._fetch_yahoo_series("GC=F", rng)
                note = None if pts else "Altın (Ons) tarihsel verisi alınamadı."
                resp = build_history_response(
                    symbol=sym,
                    range_str=rng,
                    currency="USD",
                    asset_class="GOLD",
                    source="yahoo",
                    points=pts,
                    note=note,
                    precision=2,
                )
                if pts:
                    self._set_cached(cache_key, ttl_sec, resp)
                return resp

            if kind == "GOLD_GRAM":
                (ons_pts, _), (fx_pts, _) = await asyncio.gather(
                    self._fetch_yahoo_series("GC=F", rng),
                    self._fetch_yahoo_series("TRY=X", rng),
                )
                fallback_fx = float(self.market_store.usd_try_rate or 0.0)
                gram_pts, used_fallback = compute_xautry_gram_points(
                    ons_pts,
                    fx_pts,
                    fallback_fx=fallback_fx,
                )
                note: str | None = None
                if not gram_pts:
                    note = "Gram altın tarihsel verisi hesaplanamadı (ons veya USD/TRY kuru eksik)."
                elif used_fallback:
                    note = "USD/TRY tarihsel kuru alınamadığı için güncel kur kullanıldı."
                resp = build_history_response(
                    symbol=sym,
                    range_str=rng,
                    currency="TRY",
                    asset_class="GOLD",
                    source="yahoo",
                    points=gram_pts,
                    note=note,
                    precision=2,
                )
                if gram_pts:
                    self._set_cached(cache_key, ttl_sec, resp)
                return resp

            if kind == "CRYPTO":
                pts = await self._fetch_binance_series(sym, rng)
                source = "binance"
                note = None
                if not pts:
                    base = sym[:-4]
                    pts, _ = await self._fetch_yahoo_series(f"{base}-USD", rng)
                    if pts:
                        source = "yahoo"
                        note = "Binance geçmiş verisi alınamadığı için Yahoo Finance kullanıldı."
                    else:
                        note = f"{sym} için tarihsel kripto fiyat verisi alınamadı."
                resp = build_history_response(
                    symbol=sym,
                    range_str=rng,
                    currency="USD",
                    asset_class="CRYPTO_SPOT",
                    source=source,
                    points=pts,
                    note=note,
                    precision=4,
                )
                if pts:
                    self._set_cached(cache_key, ttl_sec, resp)
                return resp

            if kind == "TEFAS":
                pts, note = await self._fetch_tefas_series(sym, rng)
                resp = build_history_response(
                    symbol=sym,
                    range_str=rng,
                    currency="TRY",
                    asset_class="TEFAS_FUND",
                    source="tefas",
                    points=pts,
                    note=note,
                    precision=6,
                )
                if pts:
                    self._set_cached(cache_key, ttl_sec, resp)
                return resp

            # Default: Yahoo Finance (BIST / US / World / Commodity)
            pts, meta_curr = await self._fetch_yahoo_series(sym, rng)
            if pts:
                eff_curr = meta_curr if meta_curr in ("TRY", "USD", "EUR", "GBP") else currency
                resp = build_history_response(
                    symbol=sym,
                    range_str=rng,
                    currency=eff_curr,
                    asset_class=asset_class,
                    source="yahoo",
                    points=pts,
                    note=None,
                    precision=4,
                )
                self._set_cached(cache_key, ttl_sec, resp)
                return resp

            # Fallback: if symbol looks like a 3-char TEFAS code not yet in DB, try TEFAS
            if is_valid_tefas_code(sym) and len(sym) == 3:
                tefas_pts, tefas_note = await self._fetch_tefas_series(sym, rng)
                if tefas_pts:
                    resp = build_history_response(
                        symbol=sym,
                        range_str=rng,
                        currency="TRY",
                        asset_class="TEFAS_FUND",
                        source="tefas",
                        points=tefas_pts,
                        note=tefas_note,
                        precision=6,
                    )
                    self._set_cached(cache_key, ttl_sec, resp)
                    return resp

            return build_history_response(
                symbol=sym,
                range_str=rng,
                currency=currency,
                asset_class=asset_class,
                source="yahoo",
                points=[],
                note=f"{sym} için tarihsel fiyat verisi bulunamadı veya desteklenmiyor.",
            )
