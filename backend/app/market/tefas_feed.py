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
import orjson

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
TEFAS_ALLOCATION_URL = "https://www.tefas.gov.tr/api/funds/dagilimSiraliGetirT"
TEFAS_BIREYSEL_INFO_URL = "https://www.tefas.gov.tr/api/funds/fonBilgiGetir"
TEFAS_CODE_RE = re.compile(r"^[A-Z0-9]{2,5}$")
TEFAS_CACHE_TTL_SEC = 900.0  # 15 minutes
TEFAS_MAX_HISTORY_SPAN_DAYS = 28  # TEFAS fonGnlBlgSiraliGetir rejects spans > 1 month

TEFAS_ALLOCATION_LABELS: dict[str, str] = {
    "hs": "Hisse Senedi",
    "yhs": "Yabancı Hisse",
    "dt": "Devlet Tahvili",
    "ost": "Özel Sektör Tahvili",
    "km": "Kıymetli Maden / Altın",
    "tr": "Ters Repo",
    "r": "Repo",
    "vm": "Vadeli Mevduat",
    "tpp": "Para Piyasası",
    "byf": "Borsa Yatırım Fonu",
    "fb": "Finansman Bonosu",
    "kks": "Kira Sertifikası",
    "kksd": "Döviz Kira Sertifikası",
    "kksyd": "Yabancı Kira Sertifikası",
    "ybyf": "Yabancı ETF",
    "yba": "Yabancı Borçlanma",
    "ypa": "Yabancı Para Piyasası",
    "db": "Döviz Ödemeli Bono",
    "vdmk": "VDMK",
    "vma": "Vadeli Mevduat (Altın)",
    "vmd": "Vadeli Mevduat (Döviz)",
    "vmtl": "Vadeli Mevduat (TL)",
    "fkb": "Fon Katılma Belgesi",
    "d": "Diğer",
    "bb": "Banka Bonosu",
    "bpp": "Borsa Para Piyasası",
    "btaa": "Borçlanma Aracı (Alış)",
    "btas": "Borçlanma Aracı (Satış)",
    "dot": "Dövize Endeksli Tahvil",
    "eut": "Eurobond",
    "gas": "Gümüş",
    "gsykb": "Girişim Sermayesi YF Katılma Payı",
    "gsyy": "Girişim Sermayesi Yatırım Ortaklığı",
    "gykb": "Gayrimenkul YF Katılma Payı",
    "gyy": "Gayrimenkul Yatırım Ortaklığı",
    "hb": "Hazine Bonosu",
    "kba": "Kamu Borçlanma Aracı",
    "kh": "Katılım Hesabı",
    "khau": "Katılma Hesabı (Altın)",
    "khd": "Katılma Hesabı (Döviz)",
    "khtl": "Katılma Hesabı (TL)",
    "kkstl": "Kamu Kira Sertifikası (TL)",
    "kmbyf": "Kıymetli Maden BYF",
    "kmkba": "Kıymetli Maden Kamu Borçlanma",
    "kmkks": "Kıymetli Maden Kira Sertifikası",
    "kibd": "Kira Sertifikası İhracı",
    "oksyd": "Özel Sektör Kira Sertifikası (YD)",
    "osdb": "Özel Sektör Dövize Endeksli Bono",
    "osks": "Özel Sektör Kira Sertifikası",
    "t": "Takasbank Para Piyasası",
    "vdm": "Vadeli Mevduat",
    "vint": "Vadeli İşlemler Nakit Teminatı",
    "vmau": "Vadeli Mevduat (Altın)",
    "ybkb": "Yabancı Kamu Borçlanma",
    "ybosb": "Yabancı Özel Sektör Borçlanma",
    "ymk": "Yabancı Menkul Kıymet",
    "yyf": "Yatırım Fonları Katılma Payları",
}


def _alloc_row_sort_key(item: dict[str, Any]) -> tuple[int, float, str]:
    dt = _parse_tefas_date(item.get("tarih") or item.get("TARIH"))
    if dt is not None:
        return (1, dt.timestamp(), "")
    return (0, 0.0, _date_sort_key(item))


def _select_latest_allocation_row(
    payload: dict[str, Any],
    symbol: str | None = None,
) -> dict[str, Any] | None:
    rows = payload.get("resultList") or payload.get("data") or []
    if not isinstance(rows, list) or not rows:
        return None
    valid = [r for r in rows if isinstance(r, dict)]
    if not valid:
        return None

    if symbol is not None:
        sym = symbol.upper().strip()
        if sym:
            has_fund_code = any(
                bool(str(r.get("fonKodu") or r.get("FONKODU") or "").strip())
                for r in valid
            )
            if has_fund_code:
                valid = [
                    r
                    for r in valid
                    if str(r.get("fonKodu") or r.get("FONKODU") or "").upper().strip() == sym
                ]
                if not valid:
                    return None

    valid.sort(key=_alloc_row_sort_key)
    return valid[-1]


def _row_to_allocation_items(row: dict[str, Any]) -> list[dict[str, Any]]:
    totals: dict[str, float] = {}
    for raw_key, raw_val in row.items():
        key = str(raw_key).strip().lower()
        label = TEFAS_ALLOCATION_LABELS.get(key)
        if not label:
            continue
        pct = _parse_tefas_float(raw_val)
        if pct > 0:
            totals[label] = totals.get(label, 0.0) + pct

    items: list[dict[str, Any]] = [
        {"label": label, "pct": round(pct, 2)}
        for label, pct in totals.items()
        if round(pct, 2) > 0
    ]
    items.sort(key=lambda x: x["pct"], reverse=True)
    return items


def parse_tefas_allocation(
    payload: dict[str, Any],
    symbol: str | None = None,
) -> list[dict[str, Any]]:
    """Parse TEFAS dagilimSiraliGetirT JSON into sorted [{label, pct}] (pct > 0)."""
    latest = _select_latest_allocation_row(payload, symbol=symbol)
    if latest is None:
        return []
    return _row_to_allocation_items(latest)


def parse_bulk_tefas_allocations(
    payload: dict[str, Any],
) -> dict[str, tuple[list[dict[str, Any]], str | None]]:
    """Parse bulk TEFAS dagilimSiraliGetirT JSON into {symbol: ([{label, pct}], YYYY-MM-DD)}."""
    rows = payload.get("resultList") or payload.get("data") or []
    if not isinstance(rows, list) or not rows:
        return {}

    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        sym = str(r.get("fonKodu") or r.get("FONKODU") or "").upper().strip()
        if not sym or not is_valid_tefas_code(sym):
            continue
        grouped.setdefault(sym, []).append(r)

    result: dict[str, tuple[list[dict[str, Any]], str | None]] = {}
    for sym, sym_rows in grouped.items():
        sym_rows.sort(key=_alloc_row_sort_key)
        latest = sym_rows[-1]
        items = _row_to_allocation_items(latest)
        if not items:
            continue
        dt = _parse_tefas_date(latest.get("tarih") or latest.get("TARIH"))
        alloc_date = dt.strftime("%Y-%m-%d") if dt is not None else None
        result[sym] = (items, alloc_date)
    return result


def extract_tefas_allocation_date(
    payload: dict[str, Any],
    symbol: str | None = None,
) -> str | None:
    """Extract YYYY-MM-DD date string from the selected latest TEFAS allocation row."""
    latest = _select_latest_allocation_row(payload, symbol=symbol)
    if latest is None:
        return None
    dt = _parse_tefas_date(latest.get("tarih") or latest.get("TARIH"))
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%d")


def _parse_tefas_bireysel_info(
    payload: dict[str, Any],
    symbol: str,
) -> tuple[float | None, int | None]:
    """Extract (aum_try, investor_count) from TEFAS fonBilgiGetir when fonKodu == symbol and portBuyukluk > 0."""
    sym = symbol.upper().strip()
    candidates: list[dict[str, Any]] = []
    for key in ("fonBilgi", "resultList", "data"):
        sub = payload.get(key)
        if isinstance(sub, dict):
            candidates.append(sub)
        elif isinstance(sub, list):
            candidates.extend(r for r in sub if isinstance(r, dict))
    if "fonKodu" in payload or "FONKODU" in payload:
        candidates.append(payload)

    matching = [
        r
        for r in candidates
        if str(r.get("fonKodu") or r.get("FONKODU") or "").upper().strip() == sym
    ]
    if not matching:
        return None, None

    matching.sort(key=_alloc_row_sort_key)
    for row in reversed(matching):
        raw_port = (
            row.get("portBuyukluk")
            if row.get("portBuyukluk") is not None
            else row.get("PORTBUYUKLUK")
        )
        port_val = _parse_tefas_float(raw_port)
        if port_val <= 0:
            continue
        inv_count: int | None = None
        raw_inv = (
            row.get("yatirimciSayi")
            if row.get("yatirimciSayi") is not None
            else row.get("YATIRIMCISAYI")
        )
        if raw_inv is not None and not isinstance(raw_inv, bool):
            inv_val = _parse_tefas_float(raw_inv)
            if inv_val >= 0:
                inv_count = int(round(inv_val))
        return round(port_val, 2), inv_count

    return None, None


def parse_tefas_period_returns(
    symbol: str,
    payload: dict[str, Any],
) -> dict[str, float | None]:
    """Compute 1M / 3M / 1Y percentage returns from TEFAS price history rows."""
    sym = symbol.upper().strip()
    rows = payload.get("resultList") or payload.get("data") or []
    if not isinstance(rows, list) or not rows:
        return {"return_1m_pct": None, "return_3m_pct": None, "return_1y_pct": None}

    dated_prices: list[tuple[datetime, float]] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        code = str(r.get("fonKodu") or r.get("FONKODU") or sym).upper().strip()
        if code != sym:
            continue
        price = _parse_tefas_float(r.get("fiyat") if "fiyat" in r else r.get("FIYAT"))
        if price <= 0:
            continue
        dt = _parse_tefas_date(r.get("tarih") or r.get("TARIH"))
        if dt is not None:
            dated_prices.append((dt, price))

    if len(dated_prices) < 2:
        return {"return_1m_pct": None, "return_3m_pct": None, "return_1y_pct": None}

    dated_prices.sort(key=lambda pair: pair[0])
    latest_dt, latest_price = dated_prices[-1]

    def _calc_return(days_back: int, min_span_days: int) -> float | None:
        target = latest_dt - timedelta(days=days_back)
        # Pick the closest observation on or before target; otherwise earliest if span >= min_span_days
        candidates = [pair for pair in dated_prices if pair[0] <= target]
        if candidates:
            base_dt, base_price = candidates[-1]
        else:
            base_dt, base_price = dated_prices[0]
            if (latest_dt - base_dt).days < min_span_days:
                return None
        if base_price <= 0:
            return None
        return round(((latest_price - base_price) / base_price) * 100.0, 2)

    return {
        "return_1m_pct": _calc_return(30, 20),
        "return_3m_pct": _calc_return(90, 60),
        "return_1y_pct": _calc_return(365, 250),
    }


def _parse_tefas_date(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        ts = float(raw)
        if ts > 1e11:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (ValueError, OSError):
            return None
    s = str(raw).strip()
    if not s:
        return None
    if s.isdigit():
        if len(s) == 8:
            try:
                return datetime.strptime(s, "%Y%m%d").replace(tzinfo=timezone.utc)
            except ValueError:
                return None
        try:
            ts = float(s)
            if ts > 1e11:
                ts /= 1000.0
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (ValueError, OSError):
            return None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:10], fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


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
    aum_try: float | None = None
    investor_count: int | None = None


def _parse_tefas_float(val: Any) -> float:
    if val is None or isinstance(val, bool):
        return 0.0
    if isinstance(val, (int, float)):
        f = float(val)
        return f if f == f else 0.0
    s = str(val).strip().replace(",", ".")
    try:
        f = float(s)
        return f if f == f else 0.0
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
        self._alloc_cache: dict[str, tuple[list[dict[str, Any]], str | None]] = {}
        self._bulk_alloc_fetched_mono: float = 0.0
        self._bulk_alloc_lock = asyncio.Lock()
        self._bulk_alloc_bg_task: asyncio.Task[Any] | None = None
        self._bulk_alloc_type_delay_sec: float = 1.5
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def cached_count(self) -> int:
        return len(self._cache)

    def set_quote(self, quote: TefasQuote) -> None:
        self._cache[quote.symbol.upper()] = quote

    def get_cached(self, symbol: str) -> TefasQuote | None:
        return self._cache.get(symbol.upper())

    def get_cached_allocation(self, symbol: str) -> tuple[list[dict[str, Any]], str | None]:
        sym = symbol.upper().strip()
        entry = self._alloc_cache.get(sym)
        if entry is None:
            return [], None
        return list(entry[0]), entry[1]

    def set_cached_allocation(
        self,
        symbol: str,
        allocation: list[dict[str, Any]],
        allocation_date: str | None = None,
    ) -> None:
        sym = symbol.upper().strip()
        if not sym:
            return
        if allocation:
            self._alloc_cache[sym] = (list(allocation), allocation_date)
        else:
            self._alloc_cache.pop(sym, None)

    def _is_fresh(self, quote: TefasQuote) -> bool:
        return (time.monotonic() - quote.fetched_at_mono) < TEFAS_CACHE_TTL_SEC

    async def _http_post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> tuple[int, dict[str, Any] | None]:
        if HAS_CURL_CFFI and CurlAsyncSession is not None:
            async with CurlAsyncSession(impersonate="chrome", timeout=12, verify=True) as session:
                resp = await session.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    return 200, resp.json()
                return resp.status_code, None

        async with httpx.AsyncClient(timeout=12.0, headers=headers, verify=True) as client:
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

        raw_aum = (
            latest.get("portfoyBuyukluk")
            if latest.get("portfoyBuyukluk") is not None
            else latest.get("PORTFOYBUYUKLUK")
        )
        aum_val = _parse_tefas_float(raw_aum)
        aum_try = round(aum_val, 2) if aum_val > 0 else None

        raw_inv = (
            latest.get("kisiSayisi")
            if latest.get("kisiSayisi") is not None
            else latest.get("KISISAYISI")
        )
        inv_val = _parse_tefas_float(raw_inv)
        investor_count = int(round(inv_val)) if inv_val > 0 else None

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
            aum_try=aum_try,
            investor_count=investor_count,
        )

    async def _resolve_fund_type(self, symbol: str, fund_type: str | None = None) -> str:
        if fund_type:
            ft = fund_type.upper().strip()
            if ft in ("YAT", "EMK", "BYF"):
                return ft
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
            logger.debug("TEFAS fund_type lookup skipped for %s: %s", symbol, exc)
        return "YAT"

    async def fetch_fund(
        self,
        symbol: str,
        display_name: str | None = None,
        force: bool = False,
        persist_to_db: bool = True,
        fund_type: str | None = None,
    ) -> TefasQuote | None:
        sym = symbol.upper().strip()
        if not is_valid_tefas_code(sym):
            return None

        cached = self._cache.get(sym)
        if cached is not None and not force and self._is_fresh(cached):
            return cached

        resolved_type = await self._resolve_fund_type(sym, fund_type)
        now_utc = datetime.now(timezone.utc)
        d1 = now_utc - timedelta(days=10)
        d2 = now_utc
        payload: dict[str, Any] = {
            "fonTipi": resolved_type,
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

    async def fetch_fund_detail(
        self,
        symbol: str,
        fund_type: str | None = None,
    ) -> dict[str, Any] | None:
        """Fetch TEFAS 1M/3M/1Y returns (preferring catalog) and portfolio asset allocation."""
        sym = symbol.upper().strip()
        if not is_valid_tefas_code(sym):
            return None

        resolved_type = await self._resolve_fund_type(sym, fund_type)
        now_utc = datetime.now(timezone.utc)
        headers = {
            "Origin": "https://www.tefas.gov.tr",
            "Referer": "https://www.tefas.gov.tr/tr/fon-verileri",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        alloc_payload: dict[str, Any] = {
            "fonTipi": resolved_type,
            "fonKodu": sym,
            "aramaMetni": None,
            "fonTurKod": None,
            "fonGrubu": None,
            "sfonTurKod": None,
            "basTarih": (now_utc - timedelta(days=14)).strftime("%Y%m%d"),
            "bitTarih": now_utc.strftime("%Y%m%d"),
            "basSira": 1,
            "bitSira": 30,
            "fonTurAciklama": None,
            "dil": "TR",
            "kurucuKod": None,
            "sFonTurKod": "",
            "fonKod": sym,
            "fonGrup": "",
            "fonUnvanTip": "",
        }

        allocation: list[dict[str, Any]] = []
        allocation_date: str | None = None
        aum_try: float | None = None
        investor_count: int | None = None
        returns: dict[str, float | None] = {
            "return_1m_pct": None,
            "return_3m_pct": None,
            "return_1y_pct": None,
        }
        got_any = False

        # Prefer period returns already synced in tefas_fund_catalog (avoids TEFAS 1-month API limit)
        try:
            cat_row = await self.db.fetchone(
                "SELECT return_1m_pct, return_3m_pct, return_1y_pct, aum_try, investor_count FROM tefas_fund_catalog WHERE symbol = ?",
                (sym,),
            )
            if cat_row:
                for key in ("return_1m_pct", "return_3m_pct", "return_1y_pct"):
                    raw_val = cat_row.get(key)
                    if raw_val is not None:
                        returns[key] = float(raw_val)
                        got_any = True
                raw_aum = cat_row.get("aum_try")
                if raw_aum is not None and float(raw_aum) > 0:
                    aum_try = float(raw_aum)
                    got_any = True
                raw_inv = cat_row.get("investor_count")
                if raw_inv is not None:
                    investor_count = int(raw_inv)
        except Exception as exc:
            logger.debug("TEFAS catalog returns lookup skipped for %s: %s", sym, exc)

        try:
            status, data = await self._http_post_json(TEFAS_ALLOCATION_URL, alloc_payload, headers)
            if status == 200 and data:
                allocation = parse_tefas_allocation(data, symbol=sym)
                allocation_date = extract_tefas_allocation_date(data, symbol=sym)
                if allocation:
                    self.set_cached_allocation(sym, allocation, allocation_date)
                    got_any = True
        except Exception as exc:
            logger.debug("TEFAS allocation fetch failed for %s: %s", sym, exc)

        if not allocation:
            cached_alloc, cached_date = self.get_cached_allocation(sym)
            if cached_alloc:
                allocation = cached_alloc
                if allocation_date is None:
                    allocation_date = cached_date
                got_any = True

        if aum_try is None or aum_try <= 0:
            info_payload: dict[str, Any] = {
                "fonTipi": resolved_type,
                "fonKodu": sym,
                "fonKod": sym,
                "basTarih": (now_utc - timedelta(days=14)).strftime("%Y%m%d"),
                "bitTarih": now_utc.strftime("%Y%m%d"),
                "dil": "TR",
            }
            try:
                status, info_data = await self._http_post_json(
                    TEFAS_BIREYSEL_INFO_URL, info_payload, headers
                )
                if status == 200 and isinstance(info_data, dict):
                    parsed_aum, parsed_inv = _parse_tefas_bireysel_info(info_data, sym)
                    if parsed_aum is not None and parsed_aum > 0:
                        aum_try = parsed_aum
                        got_any = True
                        if investor_count is None and parsed_inv is not None:
                            investor_count = parsed_inv
            except Exception as exc:
                logger.debug("TEFAS bireysel info fetch failed for %s: %s", sym, exc)

        # Fallback only when catalog has no period returns: keep span <= 28 days (TEFAS 1-month cap)
        if not any(v is not None for v in returns.values()):
            hist_payload: dict[str, Any] = {
                "fonTipi": resolved_type,
                "fonKodu": sym,
                "aramaMetni": None,
                "fonTurKod": None,
                "fonGrubu": None,
                "sfonTurKod": None,
                "basTarih": (now_utc - timedelta(days=TEFAS_MAX_HISTORY_SPAN_DAYS)).strftime("%Y%m%d"),
                "bitTarih": now_utc.strftime("%Y%m%d"),
                "basSira": 1,
                "bitSira": 40,
                "fonTurAciklama": None,
                "dil": "TR",
                "kurucuKod": None,
            }
            try:
                status, data = await self._http_post_json(TEFAS_API_URL, hist_payload, headers)
                if status == 200 and data:
                    returns = parse_tefas_period_returns(sym, data)
                    if any(v is not None for v in returns.values()):
                        got_any = True
            except Exception as exc:
                logger.debug("TEFAS period returns fetch failed for %s: %s", sym, exc)

        if not got_any:
            return None

        return {
            "symbol": sym,
            "asset_class": "TEFAS_FUND",
            "return_1m_pct": returns["return_1m_pct"],
            "return_3m_pct": returns["return_3m_pct"],
            "return_1y_pct": returns["return_1y_pct"],
            "allocation": allocation,
            "allocation_date": allocation_date,
            "aum_try": aum_try,
            "investor_count": investor_count,
            "source": "TEFAS",
        }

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

        try:
            cat_row = await self.db.fetchone(
                "SELECT title, price_try, prev_price_try, daily_change_pct, updated_at FROM tefas_fund_catalog WHERE symbol = ?",
                (sym,),
            )
            if cat_row and cat_row.get("price_try") and float(cat_row["price_try"]) > 0:
                price = float(cat_row["price_try"])
                prev = float(cat_row.get("prev_price_try") or price)
                if cat_row.get("daily_change_pct") is not None:
                    chg = float(cat_row["daily_change_pct"])
                else:
                    chg = ((price - prev) / prev) * 100.0 if prev > 0 else 0.0
                quote = TefasQuote(
                    symbol=sym,
                    display_name=display_name or str(cat_row.get("title") or sym),
                    price_local=round(price, 6),
                    prev_close=round(prev, 6),
                    change_pct=round(chg, 2),
                    sparkline=[round(prev, 6), round(price, 6)] if prev != price else [round(price, 6)],
                    is_stale=True,
                    fetched_at_mono=0.0,
                    fetched_at_iso=cat_row.get("updated_at"),
                )
                self._cache[sym] = quote
                return quote
        except Exception as exc:
            logger.debug("TEFAS catalog fallback lookup skipped for %s: %s", sym, exc)
        return None

    async def get_quote(
        self,
        symbol: str,
        allow_network: bool = True,
        fund_type: str | None = None,
    ) -> TefasQuote | None:
        sym = symbol.upper().strip()
        cached = self._cache.get(sym)
        if cached is not None and (not allow_network or self._is_fresh(cached)):
            return cached
        if allow_network and self.settings.enable_live_feeds:
            return await self.fetch_fund(sym, fund_type=fund_type)
        return await self._fallback_quote(sym)

    async def _persist_watchlist_allocations(self) -> None:
        try:
            wl_rows = await self.db.fetchall(
                "SELECT symbol FROM watchlist_symbols WHERE data_source = 'TEFAS'"
            )
            target_syms = [
                str(r["symbol"]).upper().strip()
                for r in wl_rows
                if str(r["symbol"]).upper().strip() in self._alloc_cache
            ]
            if not target_syms:
                return

            existing_map: dict[str, tuple[float | None, int | None, bool, str | None]] = {}
            fc_rows = await self.db.fetchall(
                """
                SELECT symbol, return_1m_pct, return_3m_pct, return_1y_pct, allocation_json, updated_at
                FROM fundamentals_cache
                WHERE asset_class = 'TEFAS_FUND'
                """
            )
            for r in fc_rows:
                s = str(r["symbol"]).upper().strip()
                ex_aum: float | None = None
                ex_inv: int | None = None
                raw_alloc = r.get("allocation_json")
                if raw_alloc:
                    try:
                        parsed = orjson.loads(raw_alloc)
                        if isinstance(parsed, dict):
                            ra = parsed.get("aum_try")
                            if isinstance(ra, (int, float)) and not isinstance(ra, bool) and float(ra) > 0:
                                ex_aum = float(ra)
                            ri = parsed.get("investor_count")
                            if isinstance(ri, (int, float)) and not isinstance(ri, bool):
                                ex_inv = int(ri)
                    except Exception:
                        pass
                has_ret = any(
                    r.get(k) is not None
                    for k in ("return_1m_pct", "return_3m_pct", "return_1y_pct")
                )
                existing_map[s] = (ex_aum, ex_inv, has_ret, r.get("updated_at"))

            cat_map: dict[str, dict[str, Any]] = {}
            try:
                cat_rows = await self.db.fetchall(
                    """
                    SELECT symbol, return_1m_pct, return_3m_pct, return_1y_pct, aum_try, investor_count
                    FROM tefas_fund_catalog
                    """
                )
                for r in cat_rows:
                    cat_map[str(r["symbol"]).upper().strip()] = r
            except Exception:
                pass

            now_iso = utc_now_iso()
            async with self.db.transaction() as conn:
                for sym in target_syms:
                    alloc_items, alloc_date = self._alloc_cache[sym]
                    ex_aum, ex_inv, ex_has_ret, ex_upd = existing_map.get(
                        sym, (None, None, False, None)
                    )
                    cat = cat_map.get(sym)
                    q = self._cache.get(sym)

                    aum: float | None = None
                    if q is not None and q.aum_try is not None and q.aum_try > 0:
                        aum = q.aum_try
                    elif cat and cat.get("aum_try") is not None and float(cat["aum_try"]) > 0:
                        aum = round(float(cat["aum_try"]), 2)
                    else:
                        aum = ex_aum

                    inv: int | None = None
                    if q is not None and q.investor_count is not None:
                        inv = q.investor_count
                    elif cat and cat.get("investor_count") is not None:
                        inv = int(cat["investor_count"])
                    else:
                        inv = ex_inv

                    ret_1m = (
                        float(cat["return_1m_pct"])
                        if (cat and cat.get("return_1m_pct") is not None)
                        else None
                    )
                    ret_3m = (
                        float(cat["return_3m_pct"])
                        if (cat and cat.get("return_3m_pct") is not None)
                        else None
                    )
                    ret_1y = (
                        float(cat["return_1y_pct"])
                        if (cat and cat.get("return_1y_pct") is not None)
                        else None
                    )
                    has_any_ret = ex_has_ret or any(
                        v is not None for v in (ret_1m, ret_3m, ret_1y)
                    )
                    row_upd = now_iso if has_any_ret else ex_upd

                    if alloc_date is not None or aum is not None or inv is not None:
                        alloc_json = orjson.dumps(
                            {
                                "items": alloc_items,
                                "allocation_date": alloc_date,
                                "aum_try": aum,
                                "investor_count": inv,
                            }
                        ).decode("utf-8")
                    else:
                        alloc_json = orjson.dumps(alloc_items).decode("utf-8")

                    await conn.execute(
                        """
                        INSERT INTO fundamentals_cache (
                            symbol, asset_class,
                            return_1m_pct, return_3m_pct, return_1y_pct,
                            allocation_json, source, updated_at
                        ) VALUES (?, 'TEFAS_FUND', ?, ?, ?, ?, 'TEFAS', ?)
                        ON CONFLICT(symbol) DO UPDATE SET
                            asset_class = 'TEFAS_FUND',
                            return_1m_pct = COALESCE(excluded.return_1m_pct, fundamentals_cache.return_1m_pct),
                            return_3m_pct = COALESCE(excluded.return_3m_pct, fundamentals_cache.return_3m_pct),
                            return_1y_pct = COALESCE(excluded.return_1y_pct, fundamentals_cache.return_1y_pct),
                            allocation_json = excluded.allocation_json,
                            source = COALESCE(fundamentals_cache.source, excluded.source),
                            updated_at = COALESCE(excluded.updated_at, fundamentals_cache.updated_at)
                        """,
                        (sym, ret_1m, ret_3m, ret_1y, alloc_json, row_upd),
                    )
        except Exception as exc:
            logger.debug("TEFAS bulk allocation persist skipped: %s", exc)

    async def refresh_bulk_allocations_once(
        self,
        fund_types: tuple[str, ...] = ("YAT", "BYF"),
        force: bool = False,
    ) -> int:
        async with self._bulk_alloc_lock:
            if (
                not force
                and self._alloc_cache
                and self._bulk_alloc_fetched_mono > 0.0
                and (time.monotonic() - self._bulk_alloc_fetched_mono) < 3600.0
            ):
                return len(self._alloc_cache)

            headers = {
                "Origin": "https://www.tefas.gov.tr",
                "Referer": "https://www.tefas.gov.tr/tr/fon-verileri",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
            now_trt = datetime.now(timezone.utc) + timedelta(hours=3)
            fetched_any = False

            for idx, raw_ft in enumerate(fund_types):
                if self._stop_event.is_set():
                    break
                ft = str(raw_ft).upper().strip()
                if not ft:
                    continue
                if idx > 0 and self._bulk_alloc_type_delay_sec > 0:
                    try:
                        await asyncio.wait_for(
                            self._stop_event.wait(),
                            timeout=self._bulk_alloc_type_delay_sec,
                        )
                        break
                    except asyncio.TimeoutError:
                        pass

                for offset in range(7):
                    if self._stop_event.is_set():
                        break
                    target_dt = now_trt - timedelta(days=offset)
                    if target_dt.weekday() >= 5:
                        continue
                    day_str = target_dt.strftime("%Y%m%d")
                    payload: dict[str, Any] = {
                        "fonTipi": ft,
                        "fonKodu": None,
                        "aramaMetni": None,
                        "fonTurKod": None,
                        "fonGrubu": None,
                        "sfonTurKod": None,
                        "basTarih": day_str,
                        "bitTarih": day_str,
                        "basSira": 1,
                        "bitSira": 10000,
                        "fonTurAciklama": None,
                        "dil": "TR",
                        "kurucuKod": None,
                        "sFonTurKod": "",
                        "fonKod": None,
                        "fonGrup": "",
                        "fonUnvanTip": "",
                    }
                    try:
                        status, data = await self._http_post_json(
                            TEFAS_ALLOCATION_URL, payload, headers
                        )
                        if status == 200 and isinstance(data, dict):
                            parsed = parse_bulk_tefas_allocations(data)
                            if parsed:
                                self._alloc_cache.update(parsed)
                                fetched_any = True
                                break
                    except Exception as exc:
                        logger.warning(
                            "TEFAS bulk allocation fetch failed for %s (%s): %s",
                            ft,
                            day_str,
                            exc,
                        )

            if fetched_any:
                self._bulk_alloc_fetched_mono = time.monotonic()
                await self._persist_watchlist_allocations()

            return len(self._alloc_cache)

    def trigger_bulk_allocations_background(self) -> None:
        if not self.settings.enable_live_feeds:
            return
        if self._bulk_alloc_bg_task is not None and not self._bulk_alloc_bg_task.done():
            return

        async def _runner() -> None:
            try:
                await self.refresh_bulk_allocations_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("TEFAS background bulk allocation error: %s", exc)

        self._bulk_alloc_bg_task = asyncio.create_task(
            _runner(), name="tefas_bulk_alloc_bg"
        )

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
                await self.refresh_bulk_allocations_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("TEFAS bulk allocation refresh error: %s", exc)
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
        if self._bulk_alloc_bg_task is not None:
            self._bulk_alloc_bg_task.cancel()
            try:
                await self._bulk_alloc_bg_task
            except asyncio.CancelledError:
                pass
            self._bulk_alloc_bg_task = None
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
