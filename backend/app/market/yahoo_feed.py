from __future__ import annotations

import asyncio
import logging
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote as url_quote

import httpx

from app.config import Settings
from app.db.database import Database, utc_now_iso

try:
    from curl_cffi.requests import AsyncSession as CurlAsyncSession  # type: ignore

    HAS_CURL_CFFI = True
except Exception:  # pragma: no cover - fallback path
    CurlAsyncSession = None
    HAS_CURL_CFFI = False

logger = logging.getLogger(__name__)

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YAHOO_SYMBOL_RE = re.compile(r"^[A-Z0-9]{1,10}([.-][A-Z0-9]{1,4})?$")


def is_valid_yahoo_symbol(symbol: str) -> bool:
    return bool(YAHOO_SYMBOL_RE.match(symbol.upper().strip()))


@dataclass
class StockQuote:
    symbol: str
    asset_type: str  # US_STOCK | BIST_STOCK
    display_name: str
    currency: str  # USD | TRY
    price_local: float
    prev_close: float
    change_pct: float
    sparkline: list[float] = field(default_factory=list)
    market_closed: bool = False
    is_stale: bool = False
    fetched_at_mono: float = 0.0
    fetched_at_iso: str | None = None
    day_low: float | None = None
    day_high: float | None = None
    week_52_low: float | None = None
    week_52_high: float | None = None


def infer_stock_meta(symbol: str) -> tuple[str, str]:
    sym = symbol.upper().strip()
    if sym.endswith(".IS"):
        return "BIST_STOCK", "TRY"
    return "US_STOCK", "USD"


class YahooFeedClient:
    """Yahoo v8/finance/chart client with curl_cffi (+ httpx fallback), 90s TTL cache, jitter and DB fallback."""

    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self._cache: dict[str, StockQuote] = {}
        self._rate_limited_until: float = 0.0
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def is_rate_limited(self) -> bool:
        return time.monotonic() < self._rate_limited_until

    @property
    def cached_count(self) -> int:
        return len(self._cache)

    def set_quote(self, quote: StockQuote) -> None:
        self._cache[quote.symbol.upper()] = quote

    def get_cached(self, symbol: str) -> StockQuote | None:
        return self._cache.get(symbol.upper())

    def _is_fresh(self, quote: StockQuote) -> bool:
        ttl = (
            self.settings.yahoo_ttl_closed_sec
            if quote.market_closed
            else self.settings.yahoo_ttl_open_sec
        )
        return (time.monotonic() - quote.fetched_at_mono) < ttl

    async def _http_get_json(self, url: str, params: dict[str, str]) -> tuple[int, dict[str, Any] | None]:
        headers = {
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        }
        if HAS_CURL_CFFI and CurlAsyncSession is not None:
            async with CurlAsyncSession(impersonate="chrome", timeout=10) as session:
                resp = await session.get(url, params=params, headers=headers)
                if resp.status_code == 200:
                    return 200, resp.json()
                return resp.status_code, None

        async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:
            resp = await client.get(url, params=params)
            if resp.status_code == 200:
                return 200, resp.json()
            return resp.status_code, None

    def parse_chart_payload(
        self,
        symbol: str,
        payload: dict[str, Any],
        display_name: str | None = None,
        asset_type_override: str | None = None,
    ) -> StockQuote | None:
        chart = payload.get("chart") or {}
        results = chart.get("result") or []
        if not results:
            return None
        res = results[0]
        meta = res.get("meta") or {}
        price = float(meta.get("regularMarketPrice") or 0.0)
        prev_close = float(
            meta.get("chartPreviousClose")
            or meta.get("previousClose")
            or price
            or 0.0
        )

        indicators = res.get("indicators") or {}
        quote_list = indicators.get("quote") or []
        closes: list[float] = []
        if quote_list:
            raw_closes = quote_list[0].get("close") or []
            closes = [round(float(c), 4) for c in raw_closes if c is not None and float(c) > 0]

        if price <= 0 and closes:
            price = closes[-1]
        if price <= 0:
            return None
        if prev_close <= 0:
            prev_close = price

        change_pct = ((price - prev_close) / prev_close) * 100.0 if prev_close > 0 else 0.0

        # Market open/closed heuristic from tradingPeriods or marketState
        market_state = str(meta.get("marketState") or "").upper()
        if market_state:
            market_closed = market_state != "REGULAR"
        else:
            now_s = int(time.time())
            reg = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
            start_s = int(reg.get("start") or 0)
            end_s = int(reg.get("end") or 0)
            market_closed = not (start_s <= now_s <= end_s) if (start_s and end_s) else False

        sym = symbol.upper()
        asset_type, currency = infer_stock_meta(sym)
        if meta.get("currency"):
            curr = str(meta["currency"]).upper()
            if curr in ("USD", "TRY"):
                currency = curr
                asset_type = "BIST_STOCK" if currency == "TRY" else "US_STOCK"
        if asset_type_override:
            asset_type = asset_type_override

        name = display_name or str(meta.get("shortName") or meta.get("longName") or sym)
        spark = closes[-40:] if closes else [round(price, 4)]

        def _opt_pos(key: str) -> float | None:
            raw = meta.get(key)
            if raw is None or isinstance(raw, bool):
                return None
            try:
                val = float(raw)
            except (TypeError, ValueError):
                return None
            return round(val, 4) if val > 0.0 else None

        return StockQuote(
            symbol=sym,
            asset_type=asset_type,
            display_name=name,
            currency=currency,
            price_local=round(price, 4),
            prev_close=round(prev_close, 4),
            change_pct=round(change_pct, 2),
            sparkline=spark,
            market_closed=market_closed,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
            fetched_at_iso=utc_now_iso(),
            day_low=_opt_pos("regularMarketDayLow"),
            day_high=_opt_pos("regularMarketDayHigh"),
            week_52_low=_opt_pos("fiftyTwoWeekLow"),
            week_52_high=_opt_pos("fiftyTwoWeekHigh"),
        )

    async def fetch_symbol(
        self,
        symbol: str,
        display_name: str | None = None,
        force: bool = False,
        persist_to_db: bool = True,
        asset_type_override: str | None = None,
    ) -> StockQuote | None:
        sym = symbol.upper().strip()
        if not is_valid_yahoo_symbol(sym):
            return None
        cached = self._cache.get(sym)
        if cached is not None and not force and self._is_fresh(cached):
            return cached

        if asset_type_override is None:
            wl_row = await self.db.fetchone(
                "SELECT asset_type FROM watchlist_symbols WHERE symbol = ?",
                (sym,),
            )
            if wl_row and wl_row.get("asset_type") in ("WORLD_STOCK", "COMMODITY", "BIST_STOCK", "US_STOCK"):
                asset_type_override = str(wl_row["asset_type"])

        if self.is_rate_limited:
            return await self._fallback_quote(sym, display_name)

        url = YAHOO_CHART_URL.format(symbol=url_quote(sym, safe=""))
        try:
            status, data = await self._http_get_json(url, {"range": "1d", "interval": "5m"})
            if status == 429:
                self._rate_limited_until = time.monotonic() + 120.0
                logger.warning("Yahoo Finance 429 rate limit hit; backing off 120s")
                return await self._fallback_quote(sym, display_name)
            if status == 200 and data:
                quote = self.parse_chart_payload(
                    sym,
                    data,
                    display_name=display_name,
                    asset_type_override=asset_type_override,
                )
                if quote is not None:
                    self._cache[sym] = quote
                    if persist_to_db:
                        await self._persist_price(quote)
                    return quote
        except Exception as exc:
            logger.warning("Yahoo fetch failed for %s: %s", sym, exc)

        return await self._fallback_quote(sym, display_name)

    async def _persist_price(self, quote: StockQuote) -> None:
        try:
            async with self.db.transaction() as conn:
                await conn.execute(
                    """
                    UPDATE watchlist_symbols
                    SET last_price = ?, prev_close = ?, last_fetched_at = ?
                    WHERE symbol = ?
                    """,
                    (quote.price_local, quote.prev_close, quote.fetched_at_iso, quote.symbol),
                )
        except Exception as exc:
            logger.debug("Watchlist price persist skipped for %s: %s", quote.symbol, exc)

    async def _fallback_quote(self, symbol: str, display_name: str | None = None) -> StockQuote | None:
        sym = symbol.upper()
        cached = self._cache.get(sym)
        if cached is not None:
            cached.is_stale = True
            return cached

        row = await self.db.fetchone(
            "SELECT * FROM watchlist_symbols WHERE symbol = ?",
            (sym,),
        )
        if row and row.get("last_price"):
            price = float(row["last_price"])
            prev = float(row.get("prev_close") or price)
            chg = ((price - prev) / prev) * 100.0 if prev > 0 else 0.0
            quote = StockQuote(
                symbol=sym,
                asset_type=str(row["asset_type"]),
                display_name=display_name or str(row["display_name"]),
                currency=str(row["currency"]),
                price_local=round(price, 4),
                prev_close=round(prev, 4),
                change_pct=round(chg, 2),
                sparkline=[round(price, 4)],
                market_closed=True,
                is_stale=True,
                fetched_at_mono=0.0,
                fetched_at_iso=row.get("last_fetched_at"),
            )
            self._cache[sym] = quote
            return quote
        return None

    async def get_quote(self, symbol: str, allow_network: bool = True) -> StockQuote | None:
        sym = symbol.upper().strip()
        cached = self._cache.get(sym)
        if cached is not None and (not allow_network or self._is_fresh(cached)):
            return cached
        if allow_network and self.settings.enable_live_feeds:
            return await self.fetch_symbol(sym)
        return await self._fallback_quote(sym)

    async def refresh_watchlist_once(self) -> None:
        rows = await self.db.fetchall(
            "SELECT symbol, display_name, asset_type FROM watchlist_symbols WHERE data_source = 'YAHOO' ORDER BY created_at"
        )
        for row in rows:
            if self._stop_event.is_set():
                break
            sym = str(row["symbol"])
            name = str(row["display_name"])
            atype = str(row["asset_type"])
            cached = self._cache.get(sym)
            if cached is not None and self._is_fresh(cached):
                continue
            await self.fetch_symbol(sym, display_name=name, asset_type_override=atype)
            jitter = random.uniform(
                self.settings.yahoo_jitter_min_sec,
                self.settings.yahoo_jitter_max_sec,
            )
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=jitter)
            except asyncio.TimeoutError:
                pass

    async def run_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.refresh_watchlist_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Yahoo refresh loop error: %s", exc)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=max(15.0, float(self.settings.yahoo_ttl_open_sec)),
                )
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._task = asyncio.create_task(self.run_forever(), name="yahoo_refresh_loop")
        return self._task

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
