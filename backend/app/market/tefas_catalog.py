"""TEFAS Toplu Fon Katalogu ve Bellek Ici Onbellek Servisi.

Resmi TEFAS JSON API (/api/funds/fonGetiriBazliBilgiGetir ve
/api/funds/fonGnlBlgSiraliGetir) uzerinden tum YAT, EMK ve BYF fonlarinin
donemsel getirilerini, risk degerlerini, guncel fiyatlarini, gunluk degisimlerini,
portfoy buyukluklerini ve yatirimci sayilarini birlestirir.

Atif / Referanslar:
- API payload semalari ve Akamai TSPD / rate-limit kaliplari MIT lisansli
  maku-cpu/fonlar-mcp ve eneshikmetkayim/Tefas-API ile Apache-2.0 lisansli
  saidsurucu/borsapy depolarindaki belgelenmis uclardan uyarlanmistir.
- CLAUDE.md bellek kisiti (mem_limit: 384m) geregi pandas/numpy kullanilmaz;
  saf Python + @dataclass(slots=True) + orjson + curl_cffi/httpx + aiosqlite.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass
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

TEFAS_RETURNS_URL = "https://www.tefas.gov.tr/api/funds/fonGetiriBazliBilgiGetir"
TEFAS_BULK_PRICE_URL = "https://www.tefas.gov.tr/api/funds/fonGnlBlgSiraliGetir"
TEFAS_WARMUP_URL = "https://www.tefas.gov.tr/tr"

VALID_FUND_TYPES: tuple[str, ...] = ("YAT", "EMK", "BYF")

# Hem kisa hem uzun siralama anahtarlarini canonical dataclass alanina esler
SORT_FIELD_MAP: dict[str, str] = {
    "return_1m": "return_1m_pct",
    "return_1m_pct": "return_1m_pct",
    "return_3m": "return_3m_pct",
    "return_3m_pct": "return_3m_pct",
    "return_6m": "return_6m_pct",
    "return_6m_pct": "return_6m_pct",
    "return_ytd": "return_ytd_pct",
    "return_ytd_pct": "return_ytd_pct",
    "return_1y": "return_1y_pct",
    "return_1y_pct": "return_1y_pct",
    "return_3y": "return_3y_pct",
    "return_3y_pct": "return_3y_pct",
    "return_5y": "return_5y_pct",
    "return_5y_pct": "return_5y_pct",
    "daily_change": "daily_change_pct",
    "daily_change_pct": "daily_change_pct",
    "change_1d_pct": "daily_change_pct",
    "price": "price_try",
    "price_try": "price_try",
    "aum": "aum_try",
    "aum_try": "aum_try",
    "fund_size_try": "aum_try",
    "investors": "investor_count",
    "investor_count": "investor_count",
    "risk": "risk_level",
    "risk_level": "risk_level",
    "risk_value": "risk_level",
    "symbol": "symbol",
    "code": "symbol",
}

_TR_CHAR_TABLE = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
        "Â": "a",
        "â": "a",
        "Î": "i",
        "î": "i",
        "Û": "u",
        "û": "u",
    }
)

_PRIORITY_LEADER_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Hisse Senedi", ("hisse",)),
    ("Para Piyasası", ("para piyasasi",)),
    ("Kıymetli Madenler", ("kiymetli maden", "altin")),
    ("Borçlanma Araçları", ("borclanma",)),
)


_PARTICIPATION_RE = re.compile(r"\b(?:katilim|faizsiz)\b")


def normalize_tr_search_key(text: str | None) -> str:
    """Turkce karakterleri ASCII karsiliklarina katlayarak kucuk harfli arama anahtari uretir."""
    if not text:
        return ""
    folded = text.translate(_TR_CHAR_TABLE).lower().replace("\u0307", "")
    return " ".join(folded.split())


def is_participation_fund(title: str | None, category: str | None = None) -> bool:
    """Fon unvani veya kategorisinde 'katilim' / 'faizsiz' gecip gecmedigini doner."""
    key = normalize_tr_search_key(f"{category or ''} {title or ''}")
    return bool(key and _PARTICIPATION_RE.search(key))


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        return f if f == f else None  # NaN guard
    s = str(val).strip().replace(",", ".")
    if not s:
        return None
    try:
        f = float(s)
        return f if f == f else None
    except ValueError:
        return None


def _safe_int(val: Any, min_val: int | None = None, max_val: int | None = None) -> int | None:
    f = _safe_float(val)
    if f is None:
        return None
    iv = int(round(f))
    if min_val is not None and iv < min_val:
        return None
    if max_val is not None and iv > max_val:
        return None
    return iv


def _normalize_date_str(raw: Any) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    if len(s) >= 10 and s[2] == "." and s[5] == ".":
        parts = s[:10].split(".")
        return f"{parts[2]}-{parts[1]}-{parts[0]}"
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s[:10]


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    s = raw.strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


@dataclass(slots=True)
class TefasCatalogEntry:
    symbol: str
    fund_type: str
    title: str
    search_key: str
    category: str | None
    tefas_traded: bool
    risk_level: int | None
    price_try: float | None
    prev_price_try: float | None
    daily_change_pct: float | None
    price_date: str | None
    aum_try: float | None
    investor_count: int | None
    return_1m_pct: float | None
    return_3m_pct: float | None
    return_6m_pct: float | None
    return_ytd_pct: float | None
    return_1y_pct: float | None
    return_3y_pct: float | None
    return_5y_pct: float | None
    updated_at: str
    is_participation: bool = False

    def is_tradable(self) -> bool:
        """YAT ve BYF fonlarinda guncel fiyat > 0 ise al/sat mumkun; EMK daima False."""
        if self.fund_type == "EMK":
            return False
        if self.fund_type not in ("YAT", "BYF"):
            return False
        return self.price_try is not None and self.price_try > 0

    def to_screener_dict(
        self,
        *,
        in_watchlist: bool = False,
        held_quantity: float = 0.0,
    ) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "code": self.symbol,
            "fund_type": self.fund_type,
            "title": self.title,
            "category": self.category,
            "tefas_traded": self.tefas_traded,
            "risk_level": self.risk_level,
            "risk_value": self.risk_level,
            "price_try": self.price_try,
            "prev_price_try": self.prev_price_try,
            "daily_change_pct": self.daily_change_pct,
            "change_1d_pct": self.daily_change_pct,
            "price_date": self.price_date,
            "aum_try": self.aum_try,
            "fund_size_try": self.aum_try,
            "investor_count": self.investor_count,
            "return_1m_pct": self.return_1m_pct,
            "return_3m_pct": self.return_3m_pct,
            "return_6m_pct": self.return_6m_pct,
            "return_ytd_pct": self.return_ytd_pct,
            "return_1y_pct": self.return_1y_pct,
            "return_3y_pct": self.return_3y_pct,
            "return_5y_pct": self.return_5y_pct,
            "in_watchlist": in_watchlist,
            "held_quantity": round(held_quantity, 8) if held_quantity > 0 else 0.0,
            "tradable": self.is_tradable(),
            "is_participation": self.is_participation,
            "updated_at": self.updated_at,
        }


class TefasCatalogService:
    """Tum TEFAS fonlarini ceken, SQLite WAL'da saklayan ve bellekten servis eden servis."""

    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self._entries: list[TefasCatalogEntry] = []
        self._by_symbol: dict[str, TefasCatalogEntry] = {}
        self._updated_at_iso: str | None = None
        self._loaded_at_mono: float = 0.0
        self._is_stale: bool = False
        self._refreshing: bool = False
        self._last_manual_refresh_mono: float = 0.0
        self._refresh_lock = asyncio.Lock()
        self._bg_refresh_task: asyncio.Task[Any] | None = None
        self._loop_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        # Testlerde hizli calismasi icin overridable gecikme ayarlari
        self._retry_base_delay_sec: float = 2.0
        self._max_retries: int = 3

    @property
    def count(self) -> int:
        return len(self._entries)

    @property
    def updated_at(self) -> str | None:
        return self._updated_at_iso

    @property
    def is_stale(self) -> bool:
        if self._is_stale:
            return True
        if not self._entries:
            return True
        return self.is_expired()

    @property
    def is_refreshing(self) -> bool:
        return self._refreshing

    def is_expired(self) -> bool:
        if not self._entries or not self._updated_at_iso:
            return True
        dt = _parse_iso_utc(self._updated_at_iso)
        if dt is None:
            return True
        age_sec = (datetime.now(timezone.utc) - dt).total_seconds()
        return age_sec >= float(self.settings.tefas_catalog_ttl_sec)

    def get_entry(self, symbol: str) -> TefasCatalogEntry | None:
        return self._by_symbol.get((symbol or "").upper().strip())

    def get_fund_type(self, symbol: str) -> str | None:
        entry = self.get_entry(symbol)
        return entry.fund_type if entry is not None else None

    def is_participation(self, symbol: str) -> bool:
        entry = self.get_entry(symbol)
        return bool(entry.is_participation) if entry is not None else False

    def set_entries_for_test(
        self,
        entries: list[TefasCatalogEntry],
        *,
        updated_at: str | None = None,
        is_stale: bool = False,
    ) -> None:
        self._entries = list(entries)
        self._by_symbol = {e.symbol: e for e in self._entries}
        self._updated_at_iso = updated_at or (entries[0].updated_at if entries else utc_now_iso())
        self._loaded_at_mono = time.monotonic()
        self._is_stale = is_stale

    async def load_from_db(self) -> int:
        """SQLite tefas_fund_catalog tablosunu aninda bellege yukler (0 ag istegi)."""
        try:
            rows = await self.db.fetchall("SELECT * FROM tefas_fund_catalog ORDER BY symbol ASC")
        except Exception as exc:
            logger.debug("TEFAS catalog DB load skipped: %s", exc)
            return 0

        entries: list[TefasCatalogEntry] = []
        latest_updated: str | None = None
        for r in rows:
            sym = str(r["symbol"]).upper().strip()
            title = str(r["title"] or sym)
            cat = str(r["category"]) if r.get("category") else None
            skey = str(r.get("search_key") or "") or normalize_tr_search_key(f"{sym} {title} {cat or ''}")
            upd = str(r.get("updated_at") or utc_now_iso())
            if latest_updated is None or upd > latest_updated:
                latest_updated = upd
            entries.append(
                TefasCatalogEntry(
                    symbol=sym,
                    fund_type=str(r.get("fund_type") or "YAT").upper(),
                    title=title,
                    search_key=skey,
                    category=cat,
                    tefas_traded=bool(int(r.get("tefas_traded") if r.get("tefas_traded") is not None else 1)),
                    risk_level=_safe_int(r.get("risk_level"), 1, 7),
                    price_try=_safe_float(r.get("price_try")),
                    prev_price_try=_safe_float(r.get("prev_price_try")),
                    daily_change_pct=_safe_float(r.get("daily_change_pct")),
                    price_date=str(r["price_date"]) if r.get("price_date") else None,
                    aum_try=_safe_float(r.get("aum_try")),
                    investor_count=_safe_int(r.get("investor_count"), 0),
                    return_1m_pct=_safe_float(r.get("return_1m_pct")),
                    return_3m_pct=_safe_float(r.get("return_3m_pct")),
                    return_6m_pct=_safe_float(r.get("return_6m_pct")),
                    return_ytd_pct=_safe_float(r.get("return_ytd_pct")),
                    return_1y_pct=_safe_float(r.get("return_1y_pct")),
                    return_3y_pct=_safe_float(r.get("return_3y_pct")),
                    return_5y_pct=_safe_float(r.get("return_5y_pct")),
                    updated_at=upd,
                    is_participation=is_participation_fund(title, cat),
                )
            )

        self._entries = entries
        self._by_symbol = {e.symbol: e for e in entries}
        self._updated_at_iso = latest_updated
        self._loaded_at_mono = time.monotonic()
        self._is_stale = False
        if entries:
            logger.info("TEFAS catalog loaded from SQLite: %d funds (updated_at=%s)", len(entries), latest_updated)
        return len(entries)

    # --- HTTP Katmani (Akamai TSPD & 429 Korumali) ---

    @staticmethod
    def _default_headers(referer: str) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Origin": "https://www.tefas.gov.tr",
            "Referer": referer,
        }

    async def _warmup_cookies(self, session: Any | None = None) -> None:
        """Akamai TSPD cookie isitma icin /tr ana sayfasina hafif GET istegi."""
        try:
            if session is not None:
                await session.get(TEFAS_WARMUP_URL)
                return
            if HAS_CURL_CFFI and CurlAsyncSession is not None:
                async with CurlAsyncSession(impersonate="chrome", timeout=15, verify=True) as s:
                    await s.get(TEFAS_WARMUP_URL)
                return
            async with httpx.AsyncClient(timeout=15.0, verify=True, follow_redirects=True) as client:
                await client.get(TEFAS_WARMUP_URL)
        except Exception as exc:
            logger.debug("TEFAS cookie warmup failed: %s", exc)

    async def _http_post_raw(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        session: Any | None = None,
    ) -> tuple[int, dict[str, Any] | None, bool]:
        """Tek HTTP POST istegi. Donus: (status_code, json_dict_or_none, is_html_challenge)."""
        if session is not None:
            resp = await session.post(url, json=payload, headers=headers)
            return self._decode_response(resp.status_code, resp.content, resp.headers.get("content-type", ""))

        if HAS_CURL_CFFI and CurlAsyncSession is not None:
            async with CurlAsyncSession(impersonate="chrome", timeout=20, verify=True) as s:
                resp = await s.post(url, json=payload, headers=headers)
                return self._decode_response(resp.status_code, resp.content, resp.headers.get("content-type", ""))

        async with httpx.AsyncClient(timeout=20.0, headers=headers, verify=True) as client:
            resp = await client.post(url, json=payload)
            return self._decode_response(resp.status_code, resp.content, resp.headers.get("content-type", ""))

    @staticmethod
    def _decode_response(
        status_code: int,
        content: bytes,
        content_type: str,
    ) -> tuple[int, dict[str, Any] | None, bool]:
        ct = (content_type or "").lower()
        stripped = (content or b"").strip()
        if status_code == 200:
            if "text/html" in ct or not stripped or stripped.startswith(b"<"):
                return 200, None, True
            try:
                parsed = orjson.loads(stripped)
                if isinstance(parsed, dict):
                    return 200, parsed, False
                return 200, None, True
            except Exception:
                return 200, None, True
        return status_code, None, False

    async def _post_with_retry(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        session: Any | None = None,
    ) -> dict[str, Any] | None:
        warmed = False
        for attempt in range(self._max_retries):
            try:
                status, data, is_challenge = await self._http_post_raw(url, payload, headers, session=session)
            except Exception as exc:
                logger.warning("TEFAS catalog HTTP error (attempt %d/%d): %s", attempt + 1, self._max_retries, exc)
                if attempt + 1 < self._max_retries:
                    await asyncio.sleep(self._retry_base_delay_sec * (2**attempt))
                continue

            is_throttled = status == 429
            if data is not None:
                err_code = str(data.get("errorCode") or "")
                err_msg = str(data.get("errorMessage") or "")
                if "ERR-224" in err_code or "throttl" in err_msg.lower():
                    is_throttled = True

            if is_challenge or is_throttled:
                logger.warning(
                    "TEFAS catalog %s (status=%s, attempt=%d/%d)",
                    "Akamai HTML challenge" if is_challenge else "rate-limit 429",
                    status,
                    attempt + 1,
                    self._max_retries,
                )
                if is_challenge and not warmed:
                    await self._warmup_cookies(session=session)
                    warmed = True
                if attempt + 1 < self._max_retries:
                    await asyncio.sleep(self._retry_base_delay_sec * (2**attempt))
                continue

            if status == 200 and data is not None:
                return data

            if status >= 500 and attempt + 1 < self._max_retries:
                await asyncio.sleep(self._retry_base_delay_sec * (2**attempt))
                continue

            return None
        return None

    async def _sleep_between_requests(self) -> None:
        delay = float(self.settings.tefas_catalog_request_delay_sec)
        if delay <= 0:
            return
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
        except asyncio.TimeoutError:
            pass

    # --- Asama 1 & Asama 2 Veri Cekimi ---

    async def _fetch_returns_batch(
        self,
        fund_type: str,
        islem: int,
        session: Any | None = None,
    ) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {
            "dil": "TR",
            "fonTipi": fund_type,
            "kurucuKodu": None,
            "sfonTurKod": None,
            "fonTurAciklama": None,
            "islem": islem,
            "fonTurKod": None,
            "fonGrubu": None,
            "donemGetiri1a": "1",
            "donemGetiri3a": "1",
            "donemGetiri6a": "1",
            "donemGetiri1y": "1",
            "donemGetiriyb": "1",
            "donemGetiri3y": "1",
            "donemGetiri5y": "1",
            "basTarih": None,
            "bitTarih": None,
            "calismaTipi": 2,
            "getiriOrani": "1",
        }
        headers = self._default_headers(
            f"https://www.tefas.gov.tr/tr/fon-getirileri?fundType={fund_type}&listingTab=return"
        )
        data = await self._post_with_retry(TEFAS_RETURNS_URL, payload, headers, session=session)
        if not data:
            return []
        rows = data.get("resultList")
        if not isinstance(rows, list):
            return []
        return [r for r in rows if isinstance(r, dict)]

    async def _fetch_bulk_prices_for_day(
        self,
        fund_type: str,
        day_str: str,
        session: Any | None = None,
    ) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {
            "fonTipi": fund_type,
            "fonKodu": None,
            "aramaMetni": None,
            "fonTurKod": None,
            "fonGrubu": None,
            "sfonTurKod": None,
            "basTarih": day_str,
            "bitTarih": day_str,
            "basSira": 1,
            "bitSira": 100000,
            "fonTurAciklama": None,
            "dil": "TR",
            "kurucuKod": None,
        }
        headers = self._default_headers("https://www.tefas.gov.tr/tr/fon-verileri")
        data = await self._post_with_retry(TEFAS_BULK_PRICE_URL, payload, headers, session=session)
        if not data:
            return []
        err_msg = str(data.get("errorMessage") or "")
        if "index 0 out of bounds" in err_msg.lower():
            return []
        rows = data.get("resultList")
        if not isinstance(rows, list):
            return []
        return [r for r in rows if isinstance(r, dict)]

    async def _fetch_recent_prices_for_type(
        self,
        fund_type: str,
        *,
        reference_date: datetime | None = None,
        max_lookback_days: int = 10,
        session: Any | None = None,
    ) -> dict[str, list[tuple[str, float, float | None, int | None]]]:
        """Her fon icin son 2 gecerli is gunu fiyat/buyukluk/yatirimci bilgisini toplar.

        Donus: {symbol: [(price_date_iso, price_try, aum_try, investor_count), ...]}
        """
        # TRT (UTC+3) bugunku tarihinden geriye dogru tara
        base_dt = reference_date or (datetime.now(timezone.utc) + timedelta(hours=3))
        per_fund: dict[str, list[tuple[str, float, float | None, int | None]]] = {}
        valid_days_found = 0

        for offset in range(max_lookback_days):
            if valid_days_found >= 2 or self._stop_event.is_set():
                break
            target_dt = base_dt - timedelta(days=offset)
            # Hafta sonlarini (Cumartesi=5, Pazar=6) atla
            if target_dt.weekday() >= 5:
                continue
            day_str = target_dt.strftime("%Y%m%d")
            rows = await self._fetch_bulk_prices_for_day(fund_type, day_str, session=session)
            if rows:
                valid_days_found += 1
                for r in rows:
                    sym = str(r.get("fonKodu") or r.get("FONKODU") or "").upper().strip()
                    if not sym:
                        continue
                    price = _safe_float(r.get("fiyat") if "fiyat" in r else r.get("FIYAT"))
                    if price is None or price <= 0:
                        continue
                    pdate = _normalize_date_str(r.get("tarih") or r.get("TARIH")) or target_dt.strftime("%Y-%m-%d")
                    aum = _safe_float(r.get("portfoyBuyukluk"))
                    investors = _safe_int(r.get("kisiSayisi"), 0)
                    per_fund.setdefault(sym, []).append((pdate, round(price, 6), aum, investors))
            if valid_days_found < 2:
                await self._sleep_between_requests()

        return per_fund

    @staticmethod
    def merge_catalog_data(
        return_batches: list[tuple[str, int, list[dict[str, Any]]]],
        prices_by_type: dict[str, dict[str, list[tuple[str, float, float | None, int | None]]]],
        *,
        now_iso: str | None = None,
    ) -> list[TefasCatalogEntry]:
        """Asama 1 (getiriler) ve Asama 2 (son 2 is gunu fiyat) sonuclarini birlestirir."""
        upd = now_iso or utc_now_iso()
        merged: dict[str, TefasCatalogEntry] = {}

        for fund_type, islem, rows in return_batches:
            price_map = prices_by_type.get(fund_type, {})
            for r in rows:
                sym = str(r.get("fonKodu") or r.get("FONKODU") or "").upper().strip()
                if not sym:
                    continue
                # Ayni sembol islem=1 olarak zaten eklendiyse islem=0 ile ezme
                if sym in merged and islem == 0:
                    continue
                title = str(r.get("fonUnvan") or r.get("FONUNVAN") or sym).strip() or sym
                raw_cat = r.get("fonTurAciklama")
                category = str(raw_cat).strip() if raw_cat is not None and str(raw_cat).strip() else None
                tefas_flag = r.get("tefasDurum")
                tefas_traded = bool(tefas_flag) if tefas_flag is not None else (islem == 1)
                risk_level = _safe_int(r.get("riskDegeri"), 1, 7)

                price_try: float | None = None
                prev_price_try: float | None = None
                daily_change_pct: float | None = None
                price_date: str | None = None
                aum_try: float | None = None
                investor_count: int | None = None

                obs = price_map.get(sym)
                if obs:
                    # Tarihe gore artan sirala ve ayni tarihteki mukerrerleri tekillestir
                    dedup: dict[str, tuple[str, float, float | None, int | None]] = {}
                    for item in obs:
                        dedup[item[0]] = item
                    ordered = sorted(dedup.values(), key=lambda x: x[0])
                    latest = ordered[-1]
                    price_date = latest[0]
                    price_try = latest[1]
                    aum_try = latest[2]
                    investor_count = latest[3]
                    if len(ordered) >= 2:
                        prev_price_try = ordered[-2][1]
                        if prev_price_try > 0:
                            daily_change_pct = round(((price_try - prev_price_try) / prev_price_try) * 100.0, 2)

                search_key = normalize_tr_search_key(f"{sym} {title} {category or ''}")
                merged[sym] = TefasCatalogEntry(
                    symbol=sym,
                    fund_type=fund_type,
                    title=title,
                    search_key=search_key,
                    category=category,
                    tefas_traded=tefas_traded,
                    risk_level=risk_level,
                    price_try=price_try,
                    prev_price_try=prev_price_try,
                    daily_change_pct=daily_change_pct,
                    price_date=price_date,
                    aum_try=aum_try,
                    investor_count=investor_count,
                    return_1m_pct=_safe_float(r.get("getiri1a")),
                    return_3m_pct=_safe_float(r.get("getiri3a")),
                    return_6m_pct=_safe_float(r.get("getiri6a")),
                    return_ytd_pct=_safe_float(r.get("getiriyb")),
                    return_1y_pct=_safe_float(r.get("getiri1y")),
                    return_3y_pct=_safe_float(r.get("getiri3y")),
                    return_5y_pct=_safe_float(r.get("getiri5y")),
                    updated_at=upd,
                    is_participation=is_participation_fund(title, category),
                )

        return sorted(merged.values(), key=lambda e: e.symbol)

    async def _persist_entries(self, entries: list[TefasCatalogEntry]) -> None:
        if not entries:
            return
        rows = [
            (
                e.symbol,
                e.fund_type,
                e.title,
                e.search_key,
                e.category,
                1 if e.tefas_traded else 0,
                e.risk_level,
                e.price_try,
                e.prev_price_try,
                e.daily_change_pct,
                e.price_date,
                e.aum_try,
                e.investor_count,
                e.return_1m_pct,
                e.return_3m_pct,
                e.return_6m_pct,
                e.return_ytd_pct,
                e.return_1y_pct,
                e.return_3y_pct,
                e.return_5y_pct,
                e.updated_at,
            )
            for e in entries
        ]
        sql = """
            INSERT INTO tefas_fund_catalog (
                symbol, fund_type, title, search_key, category, tefas_traded, risk_level,
                price_try, prev_price_try, daily_change_pct, price_date, aum_try, investor_count,
                return_1m_pct, return_3m_pct, return_6m_pct, return_ytd_pct,
                return_1y_pct, return_3y_pct, return_5y_pct, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol) DO UPDATE SET
                fund_type = excluded.fund_type,
                title = excluded.title,
                search_key = excluded.search_key,
                category = excluded.category,
                tefas_traded = excluded.tefas_traded,
                risk_level = excluded.risk_level,
                price_try = COALESCE(excluded.price_try, tefas_fund_catalog.price_try),
                prev_price_try = COALESCE(excluded.prev_price_try, tefas_fund_catalog.prev_price_try),
                daily_change_pct = COALESCE(excluded.daily_change_pct, tefas_fund_catalog.daily_change_pct),
                price_date = COALESCE(excluded.price_date, tefas_fund_catalog.price_date),
                aum_try = COALESCE(excluded.aum_try, tefas_fund_catalog.aum_try),
                investor_count = COALESCE(excluded.investor_count, tefas_fund_catalog.investor_count),
                return_1m_pct = excluded.return_1m_pct,
                return_3m_pct = excluded.return_3m_pct,
                return_6m_pct = excluded.return_6m_pct,
                return_ytd_pct = excluded.return_ytd_pct,
                return_1y_pct = excluded.return_1y_pct,
                return_3y_pct = excluded.return_3y_pct,
                return_5y_pct = excluded.return_5y_pct,
                updated_at = excluded.updated_at
        """
        async with self.db.transaction() as conn:
            await conn.executemany(sql, rows)

    async def refresh_now(self, *, force: bool = False) -> dict[str, Any]:
        """Single-flight katalog yenileme. Hata durumunda mevcut veriyi korur ve stale=True yapar."""
        if not force and not self.is_expired():
            return {
                "status": "fresh",
                "count": len(self._entries),
                "updated_at": self._updated_at_iso,
                "is_stale": self.is_stale,
            }

        async with self._refresh_lock:
            # Kilidi aldiktan sonra baska bir cagri yenilemis olabilir (single-flight)
            if not force and not self.is_expired():
                return {
                    "status": "fresh",
                    "count": len(self._entries),
                    "updated_at": self._updated_at_iso,
                    "is_stale": self.is_stale,
                }

            self._refreshing = True
            try:
                entries = await self._fetch_full_catalog()
                if entries:
                    await self._persist_entries(entries)
                    self._entries = entries
                    self._by_symbol = {e.symbol: e for e in entries}
                    self._updated_at_iso = entries[0].updated_at
                    self._loaded_at_mono = time.monotonic()
                    self._is_stale = False
                    logger.info("TEFAS catalog refreshed: %d funds", len(entries))
                    return {
                        "status": "refreshed",
                        "count": len(entries),
                        "updated_at": self._updated_at_iso,
                        "is_stale": False,
                    }

                # Hic veri alinamadi -> mevcut katalogu koru, stale=True isaretle
                self._is_stale = True
                logger.warning("TEFAS catalog refresh returned 0 funds; keeping existing %d entries (stale=True)", len(self._entries))
                return {
                    "status": "failed_kept_stale",
                    "count": len(self._entries),
                    "updated_at": self._updated_at_iso,
                    "is_stale": True,
                }
            except Exception as exc:
                self._is_stale = True
                logger.warning("TEFAS catalog refresh error: %s", exc)
                return {
                    "status": "error_kept_stale",
                    "count": len(self._entries),
                    "updated_at": self._updated_at_iso,
                    "is_stale": True,
                }
            finally:
                self._refreshing = False

    async def _fetch_full_catalog(self) -> list[TefasCatalogEntry]:
        return_targets: list[tuple[str, int]] = [
            ("YAT", 1),
            ("EMK", 1),
            ("BYF", 1),
            ("YAT", 0),
        ]
        return_batches: list[tuple[str, int, list[dict[str, Any]]]] = []
        prices_by_type: dict[str, dict[str, list[tuple[str, float, float | None, int | None]]]] = {}

        async def _run_with_session(session: Any | None) -> None:
            for idx, (ftype, islem) in enumerate(return_targets):
                if self._stop_event.is_set():
                    break
                rows = await self._fetch_returns_batch(ftype, islem, session=session)
                if rows:
                    return_batches.append((ftype, islem, rows))
                if idx + 1 < len(return_targets):
                    await self._sleep_between_requests()

            # Asama 1'de hic fon gelmediyse Asama 2'ye bosuna istek atma
            if not return_batches:
                return

            fetched_types = list(dict.fromkeys(ft for ft, _, _ in return_batches))
            for ftype in fetched_types:
                if self._stop_event.is_set():
                    break
                await self._sleep_between_requests()
                prices_by_type[ftype] = await self._fetch_recent_prices_for_type(ftype, session=session)

        if HAS_CURL_CFFI and CurlAsyncSession is not None:
            async with CurlAsyncSession(impersonate="chrome", timeout=20, verify=True) as session:
                await _run_with_session(session)
        else:
            await _run_with_session(None)

        if not return_batches:
            return []

        return self.merge_catalog_data(return_batches, prices_by_type, now_iso=utc_now_iso())

    def trigger_background_refresh(self, *, force: bool = False) -> bool:
        """Bloklamadan arka planda yenileme tetikler (enable_live_feeds aciksa)."""
        if not self.settings.enable_live_feeds or not self.settings.tefas_catalog_enabled:
            return False
        if self._refreshing or (self._bg_refresh_task is not None and not self._bg_refresh_task.done()):
            return False
        if not force and not self.is_expired():
            return False

        async def _runner() -> None:
            try:
                await self.refresh_now(force=force)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("TEFAS background refresh error: %s", exc)

        self._bg_refresh_task = asyncio.create_task(_runner(), name="tefas_catalog_bg_refresh")
        return True

    def check_manual_refresh_cooldown(self) -> float:
        """Admin manuel yenileme icin kalan cooldown saniyesini doner (0 ise izin var)."""
        cooldown = float(self.settings.tefas_catalog_refresh_cooldown_sec)
        if cooldown <= 0 or self._last_manual_refresh_mono <= 0:
            return 0.0
        elapsed = time.monotonic() - self._last_manual_refresh_mono
        return max(0.0, cooldown - elapsed)

    def mark_manual_refresh(self) -> None:
        self._last_manual_refresh_mono = time.monotonic()

    # --- Arka Plan Yasam Dongusu ---

    async def run_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                if self.is_expired():
                    await self.refresh_now(force=False)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("TEFAS catalog periodic loop error: %s", exc)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=max(60.0, float(self.settings.tefas_catalog_ttl_sec)),
                )
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._loop_task = asyncio.create_task(self.run_forever(), name="tefas_catalog_loop")
        return self._loop_task

    async def stop(self) -> None:
        self._stop_event.set()
        for task in (self._bg_refresh_task, self._loop_task):
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self._bg_refresh_task = None
        self._loop_task = None

    # --- Bellek Ici Sorgulama, Siralama, Sayfalama ve Kategori Liderleri ---

    def _compute_category_leaders(self, pool: list[TefasCatalogEntry]) -> list[dict[str, Any]]:
        """Secenek B ust 4 kategori lideri kartini hesaplar."""
        # Sadece TEFAS'ta islem goren YAT fonlari (yoksa tum pool) uzerinden lider sec
        preferred = [e for e in pool if e.tefas_traded and e.fund_type == "YAT" and e.category]
        source = preferred if preferred else [e for e in pool if e.category]
        if not source:
            return []

        def _score(e: TefasCatalogEntry) -> tuple[int, float]:
            if e.return_1y_pct is not None:
                return (2, e.return_1y_pct)
            if e.return_1m_pct is not None:
                return (1, e.return_1m_pct)
            return (0, float("-inf"))

        leaders: list[dict[str, Any]] = []
        used_categories: set[str] = set()

        for short_label, keywords in _PRIORITY_LEADER_GROUPS:
            candidates = [
                e for e in source
                if any(kw in normalize_tr_search_key(e.category) for kw in keywords)
            ]
            if not candidates:
                continue
            best = max(candidates, key=_score)
            used_categories.add(best.category or "")
            leaders.append(
                {
                    "short_label": short_label,
                    "category": best.category,
                    "symbol": best.symbol,
                    "code": best.symbol,
                    "title": best.title,
                    "fund_type": best.fund_type,
                    "price_try": best.price_try,
                    "daily_change_pct": best.daily_change_pct,
                    "return_1m_pct": best.return_1m_pct,
                    "return_1y_pct": best.return_1y_pct,
                    "risk_level": best.risk_level,
                }
            )

        if len(leaders) < 4:
            by_cat: dict[str, list[TefasCatalogEntry]] = {}
            for e in source:
                if e.category and e.category not in used_categories:
                    by_cat.setdefault(e.category, []).append(e)
            extra_best = [max(items, key=_score) for items in by_cat.values()]
            extra_best.sort(key=_score, reverse=True)
            for best in extra_best:
                if len(leaders) >= 4:
                    break
                cat_name = best.category or ""
                short = cat_name.replace(" Şemsiye Fonu", "").replace(" Fonu", "").strip() or cat_name
                leaders.append(
                    {
                        "short_label": short,
                        "category": cat_name,
                        "symbol": best.symbol,
                        "code": best.symbol,
                        "title": best.title,
                        "fund_type": best.fund_type,
                        "price_try": best.price_try,
                        "daily_change_pct": best.daily_change_pct,
                        "return_1m_pct": best.return_1m_pct,
                        "return_1y_pct": best.return_1y_pct,
                        "risk_level": best.risk_level,
                    }
                )

        return leaders

    def query(
        self,
        *,
        q: str | None = None,
        fund_type: str = "YAT",
        category: str | None = None,
        include_non_tefas: bool = False,
        min_risk: int | None = None,
        max_risk: int | None = None,
        sort_by: str = "return_1y",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 50,
        watchlist_symbols: set[str] | None = None,
        held_quantities: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        ft = (fund_type or "YAT").upper().strip()
        sort_attr = SORT_FIELD_MAP.get((sort_by or "return_1y").strip().lower(), "return_1y_pct")
        desc = (sort_dir or "desc").strip().lower() != "asc"
        wl = watchlist_symbols or set()
        held = held_quantities or {}

        # 1. TEFAS islem kapsami
        tefas_traded_count = sum(1 for e in self._entries if e.tefas_traded)
        non_tefas_count = len(self._entries) - tefas_traded_count

        if include_non_tefas:
            scope_entries = self._entries
        else:
            scope_entries = [e for e in self._entries if e.tefas_traded]

        # 2. Tip sayimlari (mevcut include_non_tefas kapsaminda)
        type_counts: dict[str, int] = {"YAT": 0, "EMK": 0, "BYF": 0, "KATILIM": 0}
        for e in scope_entries:
            if e.fund_type in ("YAT", "EMK", "BYF"):
                type_counts[e.fund_type] += 1
            if e.is_participation:
                type_counts["KATILIM"] += 1

        # 3. Fon tipi filtresi
        if ft == "KATILIM":
            typed_entries = [e for e in scope_entries if e.is_participation]
        elif ft != "ALL":
            typed_entries = [e for e in scope_entries if e.fund_type == ft]
        else:
            typed_entries = scope_entries

        # 4. Secili tip kapsamindaki kategoriler ve sayilari
        cat_counts: dict[str, int] = {}
        for e in typed_entries:
            if e.category:
                cat_counts[e.category] = cat_counts.get(e.category, 0) + 1
        categories_list = [
            {"name": name, "count": cnt}
            for name, cnt in sorted(cat_counts.items(), key=lambda x: (-x[1], x[0]))
        ]

        # 5. Kategori, risk ve arama filtresi
        filtered = typed_entries
        if category:
            norm_cat = normalize_tr_search_key(category)
            filtered = [
                e for e in filtered
                if e.category is not None and (
                    e.category == category or normalize_tr_search_key(e.category) == norm_cat
                )
            ]

        if min_risk is not None:
            filtered = [e for e in filtered if e.risk_level is not None and e.risk_level >= min_risk]
        if max_risk is not None:
            filtered = [e for e in filtered if e.risk_level is not None and e.risk_level <= max_risk]

        if q:
            norm_q = normalize_tr_search_key(q)
            if norm_q:
                tokens = norm_q.split()

                def _matches_tokens(skey: str) -> bool:
                    padded = f" {skey}"
                    for tok in tokens:
                        if len(tok) <= 2:
                            if f" {tok}" not in padded:
                                return False
                        elif tok not in skey:
                            return False
                    return True

                filtered = [e for e in filtered if _matches_tokens(e.search_key)]

        # 6. Siralama (None degerler her iki yonde de sona atilir)
        non_null = [e for e in filtered if getattr(e, sort_attr) is not None]
        nulls = [e for e in filtered if getattr(e, sort_attr) is None]
        if sort_attr == "symbol":
            non_null.sort(key=lambda e: e.symbol, reverse=desc)
        else:
            non_null.sort(key=lambda e: (getattr(e, sort_attr), e.symbol), reverse=desc)
        ordered = non_null + nulls

        # 7. Sayfalama
        total = len(ordered)
        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        start = (page - 1) * page_size
        end = start + page_size
        page_entries = ordered[start:end]

        items = [
            e.to_screener_dict(
                in_watchlist=(e.symbol in wl),
                held_quantity=held.get(e.symbol, 0.0),
            )
            for e in page_entries
        ]

        category_leaders = self._compute_category_leaders(self._entries)

        return {
            "items": items,
            "total": total,
            "total_count": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "categories": categories_list,
            "type_counts": type_counts,
            "counts_by_type": type_counts,
            "category_leaders": category_leaders,
            "updated_at": self._updated_at_iso,
            "stale": self.is_stale,
            "refreshing": self._refreshing,
            "meta": {
                "updated_at": self._updated_at_iso,
                "is_stale": self.is_stale,
                "refreshing": self._refreshing,
                "tefas_traded_count": tefas_traded_count,
                "non_tefas_count": non_tefas_count,
                "total_catalog_count": len(self._entries),
            },
        }
