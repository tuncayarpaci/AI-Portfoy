from __future__ import annotations

import asyncio
import logging
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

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

TEFAS_API_URL = "https://www.tefas.gov.tr/api/funds/fonGnlBlgSiraliGetir"
TEFAS_CODE_RE = re.compile(r"^[A-Z0-9]{2,5}$")
TEFAS_CACHE_TTL_SEC = 900.0  # 15 minutes


def is_valid_tefas_code(symbol: str) -> bool:
    return bool(TEFAS_CODE_RE.match(symbol.upper().strip()))


@dataclass
class TefasQuote:
    symbol: str
    display_name: str
    price_local: float
    prev_close: float
    change_pct: float
    sparkline: list[float] = field(default_factory=list)
    is_stale: bool = False
    fetched_at_mono: float = 0.0
    fetched_at_iso: str | None = None


def _parse_tefas_float(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _date_sort_key(item: dict[str, Any]) -> str:
    raw = str(item.get("tarih") or item.get("TARIH") or "").strip()
    # Handle DD.MM.YYYY or YYYY-MM-DD or YYYYMMDD or epoch ms
    if "." in raw and len(raw) >= 10:
        parts = raw[:10].split(".")
        if len(parts) == 3:
            return f"{parts[2]}{parts[1]}{parts[0]}"
    return raw


class TefasFeedClient:
    """Official TEFAS JSON API client with 15-minute memory cache and SQLite fallback."""

    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self._cache: dict[str, TefasQuote] = {}
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def cached_count(self) -> int:
        return len(self._cache)

    def set_quote(self, quote: TefasQuote) -> None:
        self._cache[quote.symbol.upper()] = quote

    def get_cached(self, symbol: str) -> TefasQuote | None:
        return self._cache.get(symbol.upper())

    def _is_fresh(self, quote: TefasQuote) -> bool:
        return (time.monotonic() - quote.fetched_at_mono) < TEFAS_CACHE_TTL_SEC

    async def _http_post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> tuple[int, dict[str, Any] | None]:
        if HAS_CURL_CFFI and CurlAsyncSession is not None:
            async with CurlAsyncSession(impersonate="chrome", timeout=12) as session:
                resp = await session.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    return 200, resp.json()
                return resp.status_code, None

        async with httpx.AsyncClient(timeout=12.0, headers=headers) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                return 200, resp.json()
            return resp.status_code, None

    def parse_tefas_payload(
        self,
        symbol: str,
        payload: dict[str, Any],
        display_name: str | None = None,
    ) -> TefasQuote | None:
        sym = symbol.upper().strip()
        rows = payload.get("resultList") or payload.get("data") or []
        if not isinstance(rows, list) or not rows:
            return None

        # Filter rows with valid positive price
        valid_rows: list[dict[str, Any]] = []
        for r in rows:
            if not isinstance(r, dict):
                continue
            code = str(r.get("fonKodu") or r.get("FONKODU") or sym).upper().strip()
            if code != sym:
                continue
            p = _parse_tefas_float(r.get("fiyat") if "fiyat" in r else r.get("FIYAT"))
            if p > 0:
                valid_rows.append(r)

        if not valid_rows:
            return None

        valid_rows.sort(key=_date_sort_key)
        latest = valid_rows[-1]
        prev = valid_rows[-2] if len(valid_rows) >= 2 else latest

        price_local = _parse_tefas_float(latest.get("fiyat") if "fiyat" in latest else latest.get("FIYAT"))
        prev_close = _parse_tefas_float(prev.get("fiyat") if "fiyat" in prev else prev.get("FIYAT"))
        if price_local <= 0:
            return None
        if prev_close <= 0:
            prev_close = price_local

        change_pct = ((price_local - prev_close) / prev_close) * 100.0 if prev_close > 0 else 0.0
        unvan = str(latest.get("fonUnvan") or latest.get("FONUNVAN") or "").strip()
        name = display_name or unvan or sym
        spark = [
            round(_parse_tefas_float(r.get("fiyat") if "fiyat" in r else r.get("FIYAT")), 6)
            for r in valid_rows[-10:]
        ]

        return TefasQuote(
            symbol=sym,
            display_name=name,
            price_local=round(price_local, 6),
            prev_close=round(prev_close, 6),
            change_pct=round(change_pct, 2),
            sparkline=spark,
            is_stale=False,
            fetched_at_mono=time.monotonic(),
            fetched_at_iso=utc_now_iso(),
        )

    async def fetch_fund(
        self,
        symbol: str,
        display_name: str | None = None,
        force: bool = False,
        persist_to_db: bool = True,
    ) -> TefasQuote | None:
        sym = symbol.upper().strip()
        if not is_valid_tefas_code(sym):
            return None

        cached = self._cache.get(sym)
        if cached is not None and not force and self._is_fresh(cached):
            return cached

        now_utc = datetime.now(timezone.utc)
        d1 = now_utc - timedelta(days=10)
        d2 = now_utc
        payload: dict[str, Any] = {
            "fonTipi": "YAT",
            "fonKodu": sym,
            "aramaMetni": None,
            "fonTurKod": None,
            "fonGrubu": None,
            "sfonTurKod": None,
            "basTarih": d1.strftime("%Y%m%d"),
            "bitTarih": d2.strftime("%Y%m%d"),
            "basSira": 1,
            "bitSira": 10,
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

        try:
            status, data = await self._http_post_json(TEFAS_API_URL, payload, headers)
            if status == 200 and data:
                quote = self.parse_tefas_payload(sym, data, display_name=display_name)
                if quote is not None:
                    self._cache[sym] = quote
                    if persist_to_db:
                        await self._persist_price(quote)
                    return quote
        except Exception as exc:
            logger.warning("TEFAS fetch failed for %s: %s", sym, exc)

        return await self._fallback_quote(sym, display_name)

    async def _persist_price(self, quote: TefasQuote) -> None:
        try:
            async with self.db.transaction() as conn:
                await conn.execute(
                    """
                    UPDATE watchlist_symbols
                    SET last_price = ?, prev_close = ?, last_fetched_at = ?
                    WHERE symbol = ? AND data_source = 'TEFAS'
                    """,
                    (quote.price_local, quote.prev_close, quote.fetched_at_iso, quote.symbol),
                )
        except Exception as exc:
            logger.debug("TEFAS price persist skipped for %s: %s", quote.symbol, exc)

    async def _fallback_quote(self, symbol: str, display_name: str | None = None) -> TefasQuote | None:
        sym = symbol.upper().strip()
        cached = self._cache.get(sym)
        if cached is not None:
            cached.is_stale = True
            return cached

        row = await self.db.fetchone(
            "SELECT * FROM watchlist_symbols WHERE symbol = ? AND data_source = 'TEFAS'",
            (sym,),
        )
        if row and row.get("last_price"):
            price = float(row["last_price"])
            prev = float(row.get("prev_close") or price)
            chg = ((price - prev) / prev) * 100.0 if prev > 0 else 0.0
            quote = TefasQuote(
                symbol=sym,
                display_name=display_name or str(row["display_name"]),
                price_local=round(price, 6),
                prev_close=round(prev, 6),
                change_pct=round(chg, 2),
                sparkline=[round(price, 6)],
                is_stale=True,
                fetched_at_mono=0.0,
                fetched_at_iso=row.get("last_fetched_at"),
            )
            self._cache[sym] = quote
            return quote
        return None

    async def get_quote(self, symbol: str, allow_network: bool = True) -> TefasQuote | None:
        sym = symbol.upper().strip()
        cached = self._cache.get(sym)
        if cached is not None and (not allow_network or self._is_fresh(cached)):
            return cached
        if allow_network and self.settings.enable_live_feeds:
            return await self.fetch_fund(sym)
        return await self._fallback_quote(sym)

    async def refresh_tefas_once(self) -> None:
        rows = await self.db.fetchall(
            "SELECT symbol, display_name FROM watchlist_symbols WHERE data_source = 'TEFAS' ORDER BY created_at"
        )
        for row in rows:
            if self._stop_event.is_set():
                break
            sym = str(row["symbol"])
            name = str(row["display_name"])
            cached = self._cache.get(sym)
            if cached is not None and self._is_fresh(cached):
                continue
            await self.fetch_fund(sym, display_name=name)
            jitter = random.uniform(0.3, 1.0)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=jitter)
            except asyncio.TimeoutError:
                pass

    async def run_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.refresh_tefas_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("TEFAS refresh loop error: %s", exc)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=TEFAS_CACHE_TTL_SEC)
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._task = asyncio.create_task(self.run_forever(), name="tefas_refresh_loop")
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
