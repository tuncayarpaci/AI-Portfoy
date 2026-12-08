# MIT License Attribution:
# Source endpoint patterns, BIST financial table mappings (XI_29 / UFRS),
# ratio calculation formulas, TCMB inflation table parsing and TEFAS allocation
# conventions are adapted from saidsurucu/borsa-mcp
# (https://github.com/saidsurucu/borsa-mcp, commit e3b45b22dafa703135afa84a1dc92973603a56f1),
# Copyright (c) 2025 saidsurucu.
# Rewritten in pure Python (httpx / curl_cffi / html.parser / orjson) with SSL verification enabled.

from __future__ import annotations

import asyncio
import html
import logging
import math
import random
import re
import time
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote as url_quote
from urllib.parse import urljoin, urlparse

import httpx
import orjson

from app.config import Settings
from app.db.database import Database, utc_now_iso
from app.market.tefas_feed import TefasFeedClient, is_valid_tefas_code

try:
    from curl_cffi.requests import AsyncSession as CurlAsyncSession  # type: ignore

    HAS_CURL_CFFI = True
except Exception:  # pragma: no cover - fallback path
    CurlAsyncSession = None
    HAS_CURL_CFFI = False

logger = logging.getLogger(__name__)

# --- External source URLs ---
ISYATIRIM_MALI_TABLO_URL = (
    "https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
)
YAHOO_QUOTE_SUMMARY_URL = (
    "https://query1.finance.yahoo.com/v10/finance/quoteSummary/{symbol}"
)
KAP_DISCLOSURES_URL = "https://www.kap.org.tr/tr/api/memberDisclosureQuery"
TCMB_TUFE_URL = (
    "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/"
    "Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari"
)
TR_BOND_YIELDS_URL = "https://www.isyatirim.com.tr/tr-tr/analiz/Sayfalar/default.aspx"

ALLOWED_DISCLOSURE_HOSTS: frozenset[str] = frozenset(
    {
        "kap.org.tr",
        "www.kap.org.tr",
        "isyatirim.com.tr",
        "www.isyatirim.com.tr",
        "tefas.gov.tr",
        "www.tefas.gov.tr",
    }
)

MAX_MEM_ENTRIES = 200
MAX_KAP_PER_SYMBOL = 5
NEG_CACHE_TTL_SEC = 300.0
CACHE_PRUNE_DAYS = 7

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_WHITESPACE_RE = re.compile(r"\s+")
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"```+", re.IGNORECASE),
    re.compile(r"<\|[^|>]{1,40}\|>", re.IGNORECASE),
    re.compile(
        r"\bIGNORE\s+(?:ALL\s+)?(?:PREVIOUS|ABOVE|PRIOR|EARLIER)(?:\s+INSTRUCTIONS?)?\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:SYSTEM|ASSISTANT|USER|DEVELOPER)\s*:", re.IGNORECASE),
    re.compile(
        r"\b(?:DIS_HABER_VERISI|DIŞ_HABER_VERİSİ|MAKRO_OZET|TEMEL_VE_KAP)\b",
        re.IGNORECASE,
    ),
)
_SYMBOL_RE = re.compile(r"^[A-Z0-9]{1,12}([.-][A-Z0-9]{1,4})?$")
_TURKISH_NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")


class _TextStripParser(HTMLParser):
    """Lightweight stdlib HTML-to-text stripper that drops <script> and <style> content."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in ("script", "style"):
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in ("script", "style") and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data:
            self._chunks.append(data)

    def get_text(self) -> str:
        return " ".join(self._chunks)


def sanitize_kap_title(raw: str, max_len: int = 90) -> str:
    """Strip HTML, control chars and prompt-injection markers; truncate to max_len."""
    if not isinstance(raw, str) or not raw:
        return ""
    limit = max(1, int(max_len))

    # Decode single- and double-encoded HTML entities BEFORE tag stripping
    decoded = html.unescape(html.unescape(raw))

    parser = _TextStripParser()
    try:
        parser.feed(decoded)
        parser.close()
        text = parser.get_text()
    except Exception:
        text = re.sub(r"<[^>]+>", " ", decoded)

    text = html.unescape(text)
    text = text.replace("<", " ").replace(">", " ")
    text = _CONTROL_CHARS_RE.sub(" ", text)

    for pat in _INJECTION_PATTERNS:
        text = pat.sub(" ", text)

    text = _WHITESPACE_RE.sub(" ", text).strip()
    if len(text) > limit:
        text = text[:limit].rstrip()
    return text


def is_allowed_disclosure_url(url: str) -> bool:
    """Allow only https:// URLs targeting the strict disclosure host allowlist."""
    if not isinstance(url, str):
        return False
    candidate = url.strip()
    if not candidate or len(candidate) > 512:
        return False
    if _CONTROL_CHARS_RE.search(candidate) or any(ch.isspace() for ch in candidate):
        return False

    try:
        parsed = urlparse(candidate)
        port = parsed.port
    except ValueError:
        return False

    if parsed.scheme.lower() != "https":
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_DISCLOSURE_HOSTS:
        return False
    if port is not None and port != 443:
        return False
    return True


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, dict) and "raw" in val:
        val = val["raw"]
    if isinstance(val, (int, float)):
        f = float(val)
        return f if math.isfinite(f) else None
    s = str(val).strip()
    if not s:
        return None
    # Handle Turkish formatting like "1.234,56" or "42,15"
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    s = s.replace("%", "").strip()
    try:
        f = float(s)
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def _parse_iso_age_sec(iso_str: str | None) -> float | None:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
    except ValueError:
        return None


def _normalize_symbol(symbol: str) -> str:
    return symbol.upper().strip()


def _bist_code(symbol: str) -> str:
    sym = _normalize_symbol(symbol)
    return sym[:-3] if sym.endswith(".IS") else sym


# --- Pure-Python Parsers ---

def parse_isyatirim_financials(
    payload: dict[str, Any],
    price_try: float | None = None,
) -> dict[str, float | None]:
    """Extract net income, equity, shares and compute ROE / P/E / P/B from Is Yatirim MaliTablo JSON."""
    rows = payload.get("value")
    if not isinstance(rows, list) or not rows:
        return {}

    def _latest_row_val(row: dict[str, Any]) -> float | None:
        for key in ("value1", "value2", "value3", "value4"):
            v = _safe_float(row.get(key))
            if v is not None:
                return v
        return None

    net_income: float | None = None
    equity: float | None = None
    paid_capital: float | None = None

    for row in rows:
        if not isinstance(row, dict):
            continue
        desc = str(row.get("itemDescTr") or row.get("itemDescEng") or "").strip().lower()
        code = str(row.get("itemCode") or "").strip().upper()
        val = _latest_row_val(row)
        if val is None:
            continue

        if equity is None and (
            code in ("2N", "3B")
            or "özkaynak" in desc
            or "ozkaynak" in desc
            or "total equity" in desc
        ):
            equity = val
        elif net_income is None and (
            code in ("3L", "3Z")
            or "dönem kârı" in desc
            or "donem kari" in desc
            or "net kâr" in desc
            or "net profit" in desc
            or "net income" in desc
        ):
            net_income = val
        elif paid_capital is None and (
            "ödenmiş sermaye" in desc
            or "odenmis sermaye" in desc
            or "paid-in capital" in desc
        ):
            paid_capital = val

    out: dict[str, float | None] = {
        "pe_ratio": None,
        "pb_ratio": None,
        "roe_pct": None,
        "market_cap_try": None,
        "market_cap_usd": None,
    }

    if net_income is not None and equity is not None and equity > 0:
        out["roe_pct"] = round((net_income / equity) * 100.0, 2)

    if price_try is not None and price_try > 0 and paid_capital is not None and paid_capital > 0:
        # BIST nominal share value is 1 TRY -> paid_capital approximates share count
        market_cap = price_try * paid_capital
        out["market_cap_try"] = round(market_cap, 2)
        if net_income is not None and net_income > 0:
            out["pe_ratio"] = round(market_cap / net_income, 2)
        if equity is not None and equity > 0:
            out["pb_ratio"] = round(market_cap / equity, 2)

    return out


def parse_yahoo_quote_summary(payload: dict[str, Any]) -> dict[str, float | None]:
    """Parse Yahoo Finance v10 quoteSummary JSON into fundamental ratios."""
    qs = payload.get("quoteSummary") or {}
    results = qs.get("result") or []
    if not isinstance(results, list) or not results:
        return {}
    res = results[0] if isinstance(results[0], dict) else {}
    summary_detail = res.get("summaryDetail") or {}
    key_stats = res.get("defaultKeyStatistics") or {}
    fin_data = res.get("financialData") or {}
    price_block = res.get("price") or {}

    pe = _safe_float(summary_detail.get("trailingPE")) or _safe_float(key_stats.get("forwardPE"))
    pb = _safe_float(key_stats.get("priceToBook"))
    roe_raw = _safe_float(fin_data.get("returnOnEquity"))
    roe_pct = round(roe_raw * 100.0, 2) if roe_raw is not None else None

    mcap = _safe_float(price_block.get("marketCap")) or _safe_float(summary_detail.get("marketCap"))
    currency = str(price_block.get("currency") or summary_detail.get("currency") or "").upper()

    mcap_try = round(mcap, 2) if (mcap is not None and currency == "TRY") else None
    mcap_usd = round(mcap, 2) if (mcap is not None and currency == "USD") else None

    return {
        "pe_ratio": round(pe, 2) if pe is not None else None,
        "pb_ratio": round(pb, 2) if pb is not None else None,
        "roe_pct": roe_pct,
        "market_cap_try": mcap_try,
        "market_cap_usd": mcap_usd,
    }


class _KapHtmlParser(HTMLParser):
    """Minimal stdlib HTMLParser for extracting anchor-based KAP disclosure headlines."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, str | None]] = []
        self._in_a = False
        self._current_href: str | None = None
        self._current_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr_map = {k.lower(): v for k, v in attrs}
            href = attr_map.get("href") or ""
            if "/bildirim/" in href.lower() or "kap.org.tr" in href.lower():
                self._in_a = True
                self._current_href = href
                self._current_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._in_a:
            raw_title = " ".join(self._current_text).strip()
            if raw_title:
                self.items.append({"title": raw_title, "href": self._current_href})
            self._in_a = False
            self._current_href = None
            self._current_text = []

    def handle_data(self, data: str) -> None:
        if self._in_a and data:
            self._current_text.append(data)


def parse_kap_html(
    html_text: str,
    base_url: str = "https://www.kap.org.tr",
    limit: int = MAX_KAP_PER_SYMBOL,
) -> list[dict[str, Any]]:
    """Parse KAP disclosure HTML links safely with title sanitization and URL allowlist."""
    if not html_text:
        return []
    parser = _KapHtmlParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        return []

    results: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for item in parser.items:
        title = sanitize_kap_title(str(item.get("title") or ""), max_len=90)
        if not title or title in seen_titles:
            continue
        seen_titles.add(title)
        href = str(item.get("href") or "").strip()
        full_url = urljoin(base_url, href) if href else ""
        safe_url = full_url if is_allowed_disclosure_url(full_url) else None
        results.append(
            {
                "title": title,
                "published_at": None,
                "url": safe_url,
            }
        )
        if len(results) >= limit:
            break
    return results


def parse_kap_json(
    payload: Any,
    limit: int = MAX_KAP_PER_SYMBOL,
) -> list[dict[str, Any]]:
    """Parse KAP memberDisclosureQuery JSON list into sanitized disclosure dicts."""
    if isinstance(payload, dict):
        rows = payload.get("data") or payload.get("disclosures") or []
    elif isinstance(payload, list):
        rows = payload
    else:
        return []

    results: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_title = (
            row.get("title")
            or row.get("subject")
            or row.get("summary")
            or row.get("disclosureTitle")
            or ""
        )
        title = sanitize_kap_title(str(raw_title), max_len=90)
        if not title:
            continue

        published_at = str(
            row.get("publishDate")
            or row.get("published_at")
            or row.get("disclosureDate")
            or ""
        ).strip() or None

        raw_url = str(row.get("url") or "").strip()
        if not raw_url and row.get("disclosureIndex"):
            idx = str(row["disclosureIndex"]).strip()
            if idx.isdigit():
                raw_url = f"https://www.kap.org.tr/tr/Bildirim/{idx}"
        safe_url = raw_url if is_allowed_disclosure_url(raw_url) else None

        results.append(
            {
                "title": title,
                "published_at": published_at,
                "url": safe_url,
            }
        )
        if len(results) >= limit:
            break
    return results


class _TableRowParser(HTMLParser):
    """Stdlib HTMLParser extracting <tr><td>...</td></tr> rows as text lists."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._in_tr = False
        self._in_cell = False
        self._cur_row: list[str] = []
        self._cur_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._in_tr = True
            self._cur_row = []
        elif t in ("td", "th") and self._in_tr:
            self._in_cell = True
            self._cur_cell = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._in_cell:
            self._cur_row.append(" ".join("".join(self._cur_cell).split()))
            self._in_cell = False
            self._cur_cell = []
        elif t == "tr" and self._in_tr:
            if any(cell for cell in self._cur_row):
                self.rows.append(self._cur_row)
            self._in_tr = False
            self._cur_row = []

    def handle_data(self, data: str) -> None:
        if self._in_cell and data:
            self._cur_cell.append(data)


def parse_tcmb_tufe_html(html_text: str) -> dict[str, Any] | None:
    """Parse TCMB TUFE table HTML to extract latest YoY (and optional MoM) CPI inflation."""
    if not html_text:
        return None
    parser = _TableRowParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        return None

    period_re = re.compile(r"^\d{2}-\d{4}$|^\d{4}-\d{2}$|^\d{2}\.\d{4}$")
    for row in parser.rows:
        if len(row) < 2:
            continue
        first = row[0].strip()
        if not period_re.match(first):
            continue
        yoy = _safe_float(row[1])
        mom = _safe_float(row[2]) if len(row) >= 3 else None
        if yoy is not None:
            return {
                "tufe_yoy_pct": round(yoy, 2),
                "tufe_mom_pct": round(mom, 2) if mom is not None else None,
                "period": first,
                "source": "TCMB",
            }
    return None


def parse_tr_bond_yields_html(html_text: str) -> dict[str, float | None]:
    """Best-effort parser for TR 2Y and 10Y benchmark bond yields from HTML tables/snippets."""
    if not html_text:
        return {"tr_bond_2y_pct": None, "tr_bond_10y_pct": None}
    parser = _TableRowParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        return {"tr_bond_2y_pct": None, "tr_bond_10y_pct": None}

    y2: float | None = None
    y10: float | None = None
    for row in parser.rows:
        joined = " ".join(row).lower()
        nums = [
            _safe_float(m.group(0))
            for cell in row[1:]
            for m in _TURKISH_NUM_RE.finditer(cell)
        ]
        nums = [n for n in nums if n is not None and 0.0 < n < 150.0]
        if not nums:
            continue
        if y2 is None and ("2 y" in joined or "2y" in joined or "2 yıllık" in joined or "gösterge" in joined):
            y2 = round(nums[0], 2)
        elif y10 is None and ("10 y" in joined or "10y" in joined or "10 yıllık" in joined):
            y10 = round(nums[0], 2)
    return {"tr_bond_2y_pct": y2, "tr_bond_10y_pct": y10}


# --- FundamentalsService ---

class FundamentalsService:
    """Pure-Python cached fundamentals, KAP disclosures, macro and TEFAS detail service."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        tefas_feed: TefasFeedClient | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.tefas_feed = tefas_feed

        self._fundamentals_mem: dict[str, tuple[float, dict[str, Any]]] = {}
        self._kap_mem: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._macro_mem: tuple[float, dict[str, Any]] | None = None
        self._neg_cache: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._http_sem = asyncio.Semaphore(4)

        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def cached_count(self) -> int:
        return len(self._fundamentals_mem) + len(self._kap_mem) + (1 if self._macro_mem else 0)

    def _get_lock(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            if len(self._locks) > MAX_MEM_ENTRIES * 2:
                idle_keys = [k for k, lk in self._locks.items() if not lk.locked()]
                for k in idle_keys:
                    self._locks.pop(k, None)
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def _is_neg_cached(self, key: str) -> bool:
        ts = self._neg_cache.get(key)
        if ts is None:
            return False
        if (time.monotonic() - ts) < NEG_CACHE_TTL_SEC:
            return True
        self._neg_cache.pop(key, None)
        return False

    def _set_neg_cache(self, key: str) -> None:
        if key not in self._neg_cache and len(self._neg_cache) >= MAX_MEM_ENTRIES * 2:
            oldest_key = next(iter(self._neg_cache))
            self._neg_cache.pop(oldest_key, None)
        self._neg_cache[key] = time.monotonic()

    def _set_mem(self, store: dict[str, tuple[float, Any]], key: str, value: Any) -> None:
        if key not in store and len(store) >= MAX_MEM_ENTRIES:
            oldest_key = next(iter(store))
            store.pop(oldest_key, None)
        store[key] = (time.monotonic(), value)

    def _http_timeout(self) -> float:
        return min(8.0, max(1.0, float(self.settings.fundamentals_timeout_sec)))

    async def _http_get_text(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, str | None]:
        req_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        }
        if headers:
            req_headers.update(headers)
        timeout = self._http_timeout()
        async with self._http_sem:
            async with httpx.AsyncClient(
                timeout=timeout,
                headers=req_headers,
                verify=True,
                follow_redirects=True,
            ) as client:
                resp = await client.get(url, params=params)
                if resp.status_code == 200:
                    return 200, resp.text
                return resp.status_code, None

    async def _http_get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any]:
        req_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        }
        if headers:
            req_headers.update(headers)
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

    # --- Asset classification ---

    async def _resolve_asset_class(self, symbol: str) -> str:
        sym = _normalize_symbol(symbol)
        row = await self.db.fetchone(
            "SELECT asset_type FROM watchlist_symbols WHERE symbol = ?",
            (sym,),
        )
        if row and row.get("asset_type"):
            return str(row["asset_type"])
        if sym.endswith(".IS"):
            return "BIST_STOCK"
        if is_valid_tefas_code(sym) and len(sym) == 3:
            return "TEFAS_FUND"
        if sym.endswith("USDT") or sym in ("XAUUSD", "XAUTRY_GR"):
            return "CRYPTO_SPOT"
        return "US_STOCK"

    # --- SQLite cache read / write ---

    async def _read_fundamentals_db(self, symbol: str) -> dict[str, Any] | None:
        row = await self.db.fetchone(
            "SELECT * FROM fundamentals_cache WHERE symbol = ?",
            (symbol,),
        )
        if not row:
            return None
        allocation: list[dict[str, Any]] = []
        raw_alloc = row.get("allocation_json")
        if raw_alloc:
            try:
                parsed = orjson.loads(raw_alloc)
                if isinstance(parsed, list):
                    allocation = parsed
            except Exception:
                allocation = []
        return {
            "symbol": str(row["symbol"]),
            "asset_class": row.get("asset_class"),
            "pe_ratio": row.get("pe_ratio"),
            "pb_ratio": row.get("pb_ratio"),
            "roe_pct": row.get("roe_pct"),
            "market_cap_try": row.get("market_cap_try"),
            "market_cap_usd": row.get("market_cap_usd"),
            "return_1m_pct": row.get("return_1m_pct"),
            "return_3m_pct": row.get("return_3m_pct"),
            "return_1y_pct": row.get("return_1y_pct"),
            "allocation": allocation,
            "source": row.get("source"),
            "updated_at": row.get("updated_at"),
            "is_stale": False,
        }

    async def _write_fundamentals_db(self, record: dict[str, Any]) -> None:
        alloc_json = (
            orjson.dumps(record.get("allocation") or []).decode("utf-8")
            if record.get("allocation")
            else None
        )
        now = record.get("updated_at") or utc_now_iso()
        async with self.db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO fundamentals_cache (
                    symbol, asset_class, pe_ratio, pb_ratio, roe_pct,
                    market_cap_try, market_cap_usd,
                    return_1m_pct, return_3m_pct, return_1y_pct,
                    allocation_json, source, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET
                    asset_class = excluded.asset_class,
                    pe_ratio = excluded.pe_ratio,
                    pb_ratio = excluded.pb_ratio,
                    roe_pct = excluded.roe_pct,
                    market_cap_try = excluded.market_cap_try,
                    market_cap_usd = excluded.market_cap_usd,
                    return_1m_pct = excluded.return_1m_pct,
                    return_3m_pct = excluded.return_3m_pct,
                    return_1y_pct = excluded.return_1y_pct,
                    allocation_json = excluded.allocation_json,
                    source = excluded.source,
                    updated_at = excluded.updated_at
                """,
                (
                    record["symbol"],
                    record.get("asset_class"),
                    record.get("pe_ratio"),
                    record.get("pb_ratio"),
                    record.get("roe_pct"),
                    record.get("market_cap_try"),
                    record.get("market_cap_usd"),
                    record.get("return_1m_pct"),
                    record.get("return_3m_pct"),
                    record.get("return_1y_pct"),
                    alloc_json,
                    record.get("source"),
                    now,
                ),
            )

    async def _read_kap_db(self, symbol: str) -> tuple[list[dict[str, Any]], str | None]:
        rows = await self.db.fetchall(
            """
            SELECT symbol, title, published_at, url, fetched_at
            FROM kap_disclosures_cache
            WHERE symbol = ?
            ORDER BY id ASC
            LIMIT ?
            """,
            (symbol, MAX_KAP_PER_SYMBOL),
        )
        if not rows:
            return [], None
        fetched_at = str(rows[0]["fetched_at"]) if rows[0].get("fetched_at") else None
        items = [
            {
                "symbol": str(r["symbol"]),
                "title": str(r["title"]),
                "published_at": r.get("published_at"),
                "url": r.get("url") if is_allowed_disclosure_url(str(r.get("url") or "")) else None,
                "fetched_at": r.get("fetched_at"),
            }
            for r in rows
        ]
        return items, fetched_at

    async def _write_kap_db(self, symbol: str, items: list[dict[str, Any]]) -> None:
        if not items:
            return
        now = utc_now_iso()
        async with self.db.transaction() as conn:
            await conn.execute(
                "DELETE FROM kap_disclosures_cache WHERE symbol = ?",
                (symbol,),
            )
            for item in items[:MAX_KAP_PER_SYMBOL]:
                title = sanitize_kap_title(str(item.get("title") or ""), max_len=90)
                if not title:
                    continue
                url = item.get("url")
                safe_url = url if (isinstance(url, str) and is_allowed_disclosure_url(url)) else None
                await conn.execute(
                    """
                    INSERT INTO kap_disclosures_cache (symbol, title, published_at, url, fetched_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (symbol, title, item.get("published_at"), safe_url, now),
                )

    async def _read_macro_db(self) -> tuple[dict[str, Any], str | None]:
        rows = await self.db.fetchall("SELECT key, value, unit, period, source, updated_at FROM macro_cache")
        if not rows:
            return {}, None
        summary: dict[str, Any] = {
            "tufe_yoy_pct": None,
            "tufe_mom_pct": None,
            "tr_bond_2y_pct": None,
            "tr_bond_10y_pct": None,
            "period": None,
            "source": None,
            "updated_at": None,
            "is_stale": False,
        }
        latest_ts: str | None = None
        sources: list[str] = []
        for r in rows:
            k = str(r["key"])
            if k in ("tufe_yoy_pct", "tufe_mom_pct", "tr_bond_2y_pct", "tr_bond_10y_pct"):
                summary[k] = r.get("value")
            if k == "tufe_yoy_pct" and r.get("period"):
                summary["period"] = r["period"]
            if r.get("source") and r["source"] not in sources:
                sources.append(str(r["source"]))
            ts = r.get("updated_at")
            if ts and (latest_ts is None or str(ts) > latest_ts):
                latest_ts = str(ts)
        summary["source"] = "+".join(sources) if sources else None
        summary["updated_at"] = latest_ts
        return summary, latest_ts

    async def _write_macro_db(self, summary: dict[str, Any]) -> None:
        now = summary.get("updated_at") or utc_now_iso()
        entries: list[tuple[str, float | None, str, str | None, str]] = [
            ("tufe_yoy_pct", summary.get("tufe_yoy_pct"), "%", summary.get("period"), "TCMB"),
            ("tufe_mom_pct", summary.get("tufe_mom_pct"), "%", summary.get("period"), "TCMB"),
            ("tr_bond_2y_pct", summary.get("tr_bond_2y_pct"), "%", None, "TR_BOND"),
            ("tr_bond_10y_pct", summary.get("tr_bond_10y_pct"), "%", None, "TR_BOND"),
        ]
        non_empty = [e for e in entries if e[1] is not None]
        if not non_empty:
            return
        async with self.db.transaction() as conn:
            for key, val, unit, period, source in non_empty:
                await conn.execute(
                    """
                    INSERT INTO macro_cache (key, value, unit, period, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value = excluded.value,
                        unit = excluded.unit,
                        period = excluded.period,
                        source = excluded.source,
                        updated_at = excluded.updated_at
                    """,
                    (key, val, unit, period, source, now),
                )

    # --- External fetchers (best-effort, never raise) ---

    async def _fetch_bist_fundamentals(self, symbol: str) -> dict[str, Any] | None:
        code = _bist_code(symbol)
        now_year = datetime.now(timezone.utc).year
        price_row = await self.db.fetchone(
            "SELECT last_price FROM watchlist_symbols WHERE symbol = ?",
            (symbol,),
        )
        price_try = _safe_float(price_row["last_price"]) if price_row else None

        ratios: dict[str, float | None] = {}
        source_parts: list[str] = []

        # 1. Is Yatirim MaliTablo (XI_29 industrial -> UFRS bank fallback)
        for group in ("XI_29", "UFRS"):
            params = {
                "companyCode": code,
                "exchange": "TRY",
                "financialGroup": group,
                "year1": now_year,
                "period1": 12,
                "year2": now_year - 1,
                "period2": 12,
                "year3": now_year - 1,
                "period3": 9,
                "year4": now_year - 1,
                "period4": 6,
            }
            try:
                status, data = await self._http_get_json(ISYATIRIM_MALI_TABLO_URL, params=params)
                if status == 200 and isinstance(data, dict):
                    parsed = parse_isyatirim_financials(data, price_try=price_try)
                    if any(v is not None for v in parsed.values()):
                        ratios = parsed
                        source_parts.append(f"ISYATIRIM_{group}")
                        break
            except Exception as exc:
                logger.debug("IsYatirim fetch failed for %s (%s): %s", symbol, group, exc)

        # 2. Yahoo Finance quoteSummary fallback / enrichment for missing ratios
        if not ratios or ratios.get("pe_ratio") is None or ratios.get("pb_ratio") is None:
            yahoo_sym = symbol if symbol.endswith(".IS") else f"{code}.IS"
            url = YAHOO_QUOTE_SUMMARY_URL.format(symbol=url_quote(yahoo_sym, safe=""))
            try:
                status, data = await self._http_get_json(
                    url,
                    params={"modules": "summaryDetail,defaultKeyStatistics,financialData,price"},
                )
                if status == 200 and isinstance(data, dict):
                    y_ratios = parse_yahoo_quote_summary(data)
                    if any(v is not None for v in y_ratios.values()):
                        for k, v in y_ratios.items():
                            if ratios.get(k) is None and v is not None:
                                ratios[k] = v
                        source_parts.append("YAHOO")
            except Exception as exc:
                logger.debug("Yahoo quoteSummary fetch failed for %s: %s", symbol, exc)

        if not any(v is not None for v in ratios.values()):
            return None

        return {
            "symbol": symbol,
            "asset_class": "BIST_STOCK",
            "pe_ratio": ratios.get("pe_ratio"),
            "pb_ratio": ratios.get("pb_ratio"),
            "roe_pct": ratios.get("roe_pct"),
            "market_cap_try": ratios.get("market_cap_try"),
            "market_cap_usd": ratios.get("market_cap_usd"),
            "return_1m_pct": None,
            "return_3m_pct": None,
            "return_1y_pct": None,
            "allocation": [],
            "source": "+".join(source_parts) or "BIST",
            "updated_at": utc_now_iso(),
            "is_stale": False,
        }

    async def _fetch_us_fundamentals(self, symbol: str) -> dict[str, Any] | None:
        url = YAHOO_QUOTE_SUMMARY_URL.format(symbol=url_quote(symbol, safe=""))
        try:
            status, data = await self._http_get_json(
                url,
                params={"modules": "summaryDetail,defaultKeyStatistics,financialData,price"},
            )
            if status == 200 and isinstance(data, dict):
                ratios = parse_yahoo_quote_summary(data)
                if any(v is not None for v in ratios.values()):
                    return {
                        "symbol": symbol,
                        "asset_class": "US_STOCK",
                        "pe_ratio": ratios.get("pe_ratio"),
                        "pb_ratio": ratios.get("pb_ratio"),
                        "roe_pct": ratios.get("roe_pct"),
                        "market_cap_try": ratios.get("market_cap_try"),
                        "market_cap_usd": ratios.get("market_cap_usd"),
                        "return_1m_pct": None,
                        "return_3m_pct": None,
                        "return_1y_pct": None,
                        "allocation": [],
                        "source": "YAHOO",
                        "updated_at": utc_now_iso(),
                        "is_stale": False,
                    }
        except Exception as exc:
            logger.debug("Yahoo US fundamentals failed for %s: %s", symbol, exc)
        return None

    async def _fetch_tefas_detail(self, symbol: str) -> dict[str, Any] | None:
        if self.tefas_feed is None:
            return None
        try:
            async with self._http_sem:
                detail = await self.tefas_feed.fetch_fund_detail(symbol)
            if not detail:
                return None
            return {
                "symbol": symbol,
                "asset_class": "TEFAS_FUND",
                "pe_ratio": None,
                "pb_ratio": None,
                "roe_pct": None,
                "market_cap_try": None,
                "market_cap_usd": None,
                "return_1m_pct": detail.get("return_1m_pct"),
                "return_3m_pct": detail.get("return_3m_pct"),
                "return_1y_pct": detail.get("return_1y_pct"),
                "allocation": detail.get("allocation") or [],
                "source": detail.get("source") or "TEFAS",
                "updated_at": utc_now_iso(),
                "is_stale": False,
            }
        except Exception as exc:
            logger.debug("TEFAS detail fetch failed for %s: %s", symbol, exc)
            return None

    async def _fetch_kap_for_symbol(self, symbol: str) -> list[dict[str, Any]]:
        code = _bist_code(symbol)
        # Try KAP JSON endpoint first, fall back to HTML page if needed
        try:
            status, data = await self._http_get_json(
                KAP_DISCLOSURES_URL,
                params={"stockCode": code, "limit": MAX_KAP_PER_SYMBOL},
            )
            if status == 200 and data:
                parsed = parse_kap_json(data, limit=MAX_KAP_PER_SYMBOL)
                if parsed:
                    now = utc_now_iso()
                    return [{"symbol": symbol, "fetched_at": now, **item} for item in parsed]
        except Exception as exc:
            logger.debug("KAP JSON fetch failed for %s: %s", symbol, exc)

        try:
            status, html_text = await self._http_get_text(
                f"https://www.kap.org.tr/tr/sirket-bilgileri/ozet/{url_quote(code, safe='')}"
            )
            if status == 200 and html_text:
                parsed = parse_kap_html(html_text, limit=MAX_KAP_PER_SYMBOL)
                if parsed:
                    now = utc_now_iso()
                    return [{"symbol": symbol, "fetched_at": now, **item} for item in parsed]
        except Exception as exc:
            logger.debug("KAP HTML fetch failed for %s: %s", symbol, exc)

        return []

    async def _fetch_macro_live(self) -> dict[str, Any] | None:
        result: dict[str, Any] = {
            "tufe_yoy_pct": None,
            "tufe_mom_pct": None,
            "tr_bond_2y_pct": None,
            "tr_bond_10y_pct": None,
            "period": None,
            "source": None,
            "updated_at": utc_now_iso(),
            "is_stale": False,
        }
        sources: list[str] = []

        try:
            status, html_text = await self._http_get_text(TCMB_TUFE_URL)
            if status == 200 and html_text:
                parsed = parse_tcmb_tufe_html(html_text)
                if parsed:
                    result["tufe_yoy_pct"] = parsed.get("tufe_yoy_pct")
                    result["tufe_mom_pct"] = parsed.get("tufe_mom_pct")
                    result["period"] = parsed.get("period")
                    sources.append("TCMB")
        except Exception as exc:
            logger.debug("TCMB TUFE fetch failed: %s", exc)

        try:
            status, html_text = await self._http_get_text(TR_BOND_YIELDS_URL)
            if status == 200 and html_text:
                bonds = parse_tr_bond_yields_html(html_text)
                if bonds.get("tr_bond_2y_pct") is not None or bonds.get("tr_bond_10y_pct") is not None:
                    result["tr_bond_2y_pct"] = bonds.get("tr_bond_2y_pct")
                    result["tr_bond_10y_pct"] = bonds.get("tr_bond_10y_pct")
                    sources.append("TR_BOND")
        except Exception as exc:
            logger.debug("TR bond yields fetch failed: %s", exc)

        if not sources:
            return None

        result["source"] = "+".join(sources)
        return result

    # --- Public API ---

    async def get_fundamentals(self, symbol: str, allow_fetch: bool = True) -> dict[str, Any]:
        """Return fundamentals for a symbol (RAM -> SQLite -> live fetch -> stale fallback)."""
        sym = _normalize_symbol(symbol)
        if not sym or not _SYMBOL_RE.match(sym):
            return {}

        ttl = float(self.settings.fundamentals_ttl_sec)
        now_mono = time.monotonic()

        # 1. Fresh RAM cache
        mem_entry = self._fundamentals_mem.get(sym)
        if mem_entry is not None and (now_mono - mem_entry[0]) < ttl:
            return dict(mem_entry[1])

        # 2. Fresh SQLite cache
        db_record = await self._read_fundamentals_db(sym)
        if db_record is not None:
            age = _parse_iso_age_sec(db_record.get("updated_at"))
            if age is not None and age < ttl:
                self._set_mem(self._fundamentals_mem, sym, db_record)
                return dict(db_record)

        stale_fallback: dict[str, Any] | None = None
        if mem_entry is not None:
            stale_fallback = {**mem_entry[1], "is_stale": True}
        elif db_record is not None:
            stale_fallback = {**db_record, "is_stale": True}

        if not allow_fetch or not self.settings.fundamentals_enabled:
            return dict(stale_fallback) if stale_fallback else {}

        neg_key = f"fund:{sym}"
        if self._is_neg_cached(neg_key):
            return dict(stale_fallback) if stale_fallback else {}

        # 3. Live fetch guarded by per-symbol lock
        lock = self._get_lock(neg_key)
        async with lock:
            # Re-check RAM and negative cache after acquiring lock
            mem_entry = self._fundamentals_mem.get(sym)
            if mem_entry is not None and (time.monotonic() - mem_entry[0]) < ttl:
                return dict(mem_entry[1])
            if self._is_neg_cached(neg_key):
                return dict(stale_fallback) if stale_fallback else {}

            asset_class = await self._resolve_asset_class(sym)
            fetched: dict[str, Any] | None = None
            if asset_class == "BIST_STOCK":
                fetched = await self._fetch_bist_fundamentals(sym)
            elif asset_class == "TEFAS_FUND":
                fetched = await self._fetch_tefas_detail(sym)
            elif asset_class in ("US_STOCK", "WORLD_STOCK"):
                fetched = await self._fetch_us_fundamentals(sym)

            if fetched is not None:
                self._neg_cache.pop(neg_key, None)
                self._set_mem(self._fundamentals_mem, sym, fetched)
                try:
                    await self._write_fundamentals_db(fetched)
                except Exception as exc:
                    logger.debug("Fundamentals DB write failed for %s: %s", sym, exc)
                return dict(fetched)

            self._set_neg_cache(neg_key)

        return dict(stale_fallback) if stale_fallback else {}

    async def get_fundamentals_bulk(
        self,
        symbols: list[str],
        timeout_sec: float = 3.0,
    ) -> dict[str, dict[str, Any]]:
        """Fast bulk read (cache-first, bounded by timeout_sec) for AiPortfolioManager."""
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in symbols or []:
            sym = _normalize_symbol(str(raw))
            if sym and _SYMBOL_RE.match(sym) and sym not in seen:
                seen.add(sym)
                cleaned.append(sym)
        if not cleaned:
            return {}

        results: dict[str, dict[str, Any]] = {}
        missing: list[str] = []

        # Phase 1: Instant RAM / SQLite cache check without network
        for sym in cleaned:
            cached = await self.get_fundamentals(sym, allow_fetch=False)
            if cached and not cached.get("is_stale"):
                results[sym] = cached
            else:
                if cached:
                    results[sym] = cached
                missing.append(sym)

        if not missing or not self.settings.fundamentals_enabled or timeout_sec <= 0:
            return results

        # Phase 2: Bounded concurrent refresh for missing/stale symbols
        budget = min(max(0.05, float(timeout_sec)), 8.0)

        async def _fetch_one(s: str) -> tuple[str, dict[str, Any]]:
            return s, await self.get_fundamentals(s, allow_fetch=True)

        tasks = [asyncio.create_task(_fetch_one(s)) for s in missing]
        try:
            done, pending = await asyncio.wait(tasks, timeout=budget)
            for t in pending:
                t.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            for t in done:
                if not t.cancelled() and t.exception() is None:
                    s, data = t.result()
                    if data:
                        results[s] = data
        except Exception as exc:
            logger.debug("get_fundamentals_bulk bounded wait error: %s", exc)
            for t in tasks:
                if not t.done():
                    t.cancel()

        return results

    async def get_kap_for_symbol(
        self,
        symbol: str,
        allow_fetch: bool = True,
    ) -> list[dict[str, Any]]:
        """Return up to 5 sanitized KAP disclosures for a single BIST symbol."""
        sym = _normalize_symbol(symbol)
        if not sym or not _SYMBOL_RE.match(sym):
            return []

        ttl = float(self.settings.fundamentals_kap_ttl_sec)
        now_mono = time.monotonic()

        mem_entry = self._kap_mem.get(sym)
        if mem_entry is not None and (now_mono - mem_entry[0]) < ttl:
            return list(mem_entry[1])

        db_items, fetched_at = await self._read_kap_db(sym)
        if db_items:
            age = _parse_iso_age_sec(fetched_at)
            if age is not None and age < ttl:
                self._set_mem(self._kap_mem, sym, db_items)
                return list(db_items)

        stale_items = list(mem_entry[1]) if mem_entry is not None else list(db_items)

        if not allow_fetch or not self.settings.fundamentals_enabled:
            return stale_items

        neg_key = f"kap:{sym}"
        if self._is_neg_cached(neg_key):
            return stale_items

        lock = self._get_lock(neg_key)
        async with lock:
            mem_entry = self._kap_mem.get(sym)
            if mem_entry is not None and (time.monotonic() - mem_entry[0]) < ttl:
                return list(mem_entry[1])
            if self._is_neg_cached(neg_key):
                return stale_items

            fetched = await self._fetch_kap_for_symbol(sym)
            if fetched:
                self._neg_cache.pop(neg_key, None)
                self._set_mem(self._kap_mem, sym, fetched)
                try:
                    await self._write_kap_db(sym, fetched)
                except Exception as exc:
                    logger.debug("KAP DB write failed for %s: %s", sym, exc)
                return list(fetched)

            self._set_neg_cache(neg_key)

        return stale_items

    async def get_recent_kap(
        self,
        symbols: list[str],
        limit_total: int = 8,
        allow_fetch: bool = True,
    ) -> list[dict[str, Any]]:
        """Collect recent sanitized KAP disclosures across given symbols, capped at limit_total."""
        if not symbols or limit_total <= 0:
            return []

        collected: list[dict[str, Any]] = []
        seen_symbols: set[str] = set()
        for raw in symbols:
            sym = _normalize_symbol(str(raw))
            if not sym or sym in seen_symbols or not _SYMBOL_RE.match(sym):
                continue
            seen_symbols.add(sym)
            items = await self.get_kap_for_symbol(sym, allow_fetch=allow_fetch)
            collected.extend(items)

        collected.sort(
            key=lambda it: str(it.get("published_at") or it.get("fetched_at") or ""),
            reverse=True,
        )
        return collected[:limit_total]

    async def get_macro_summary(self, allow_fetch: bool = True) -> dict[str, Any]:
        """Return macro summary (TCMB TUFE + TR 2Y/10Y bond yields) with stale fallback."""
        ttl = float(self.settings.fundamentals_macro_ttl_sec)
        now_mono = time.monotonic()

        if self._macro_mem is not None and (now_mono - self._macro_mem[0]) < ttl:
            return dict(self._macro_mem[1])

        db_summary, latest_ts = await self._read_macro_db()
        if db_summary and latest_ts:
            age = _parse_iso_age_sec(latest_ts)
            if age is not None and age < ttl:
                self._macro_mem = (now_mono, db_summary)
                return dict(db_summary)

        stale_fallback: dict[str, Any] | None = None
        if self._macro_mem is not None:
            stale_fallback = {**self._macro_mem[1], "is_stale": True}
        elif db_summary and any(
            db_summary.get(k) is not None
            for k in ("tufe_yoy_pct", "tr_bond_2y_pct", "tr_bond_10y_pct")
        ):
            stale_fallback = {**db_summary, "is_stale": True}

        if not allow_fetch or not self.settings.fundamentals_enabled:
            return dict(stale_fallback) if stale_fallback else {
                "tufe_yoy_pct": None,
                "tufe_mom_pct": None,
                "tr_bond_2y_pct": None,
                "tr_bond_10y_pct": None,
                "period": None,
                "source": None,
                "updated_at": None,
                "is_stale": False,
            }

        neg_key = "macro:global"
        if self._is_neg_cached(neg_key):
            if stale_fallback:
                return dict(stale_fallback)
            return {
                "tufe_yoy_pct": None,
                "tufe_mom_pct": None,
                "tr_bond_2y_pct": None,
                "tr_bond_10y_pct": None,
                "period": None,
                "source": None,
                "updated_at": None,
                "is_stale": False,
            }

        lock = self._get_lock(neg_key)
        async with lock:
            if self._macro_mem is not None and (time.monotonic() - self._macro_mem[0]) < ttl:
                return dict(self._macro_mem[1])
            if self._is_neg_cached(neg_key):
                return dict(stale_fallback) if stale_fallback else {
                    "tufe_yoy_pct": None,
                    "tufe_mom_pct": None,
                    "tr_bond_2y_pct": None,
                    "tr_bond_10y_pct": None,
                    "period": None,
                    "source": None,
                    "updated_at": None,
                    "is_stale": False,
                }

            fetched = await self._fetch_macro_live()
            if fetched is not None:
                self._neg_cache.pop(neg_key, None)
                # Merge with stale values if one of the two sub-sources failed
                if stale_fallback:
                    for key in ("tufe_yoy_pct", "tufe_mom_pct", "tr_bond_2y_pct", "tr_bond_10y_pct", "period"):
                        if fetched.get(key) is None and stale_fallback.get(key) is not None:
                            fetched[key] = stale_fallback[key]
                self._macro_mem = (time.monotonic(), fetched)
                try:
                    await self._write_macro_db(fetched)
                except Exception as exc:
                    logger.debug("Macro DB write failed: %s", exc)
                return dict(fetched)

            self._set_neg_cache(neg_key)

        if stale_fallback:
            return dict(stale_fallback)

        return {
            "tufe_yoy_pct": None,
            "tufe_mom_pct": None,
            "tr_bond_2y_pct": None,
            "tr_bond_10y_pct": None,
            "period": None,
            "source": None,
            "updated_at": None,
            "is_stale": False,
        }

    # --- Lightweight background refresh loop ---

    async def prune_stale_cache(self, max_age_days: int = CACHE_PRUNE_DAYS) -> None:
        """Delete fundamentals/KAP cache rows older than max_age_days or outside watchlist/open positions."""
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        async with self.db.transaction() as conn:
            await conn.execute(
                """
                DELETE FROM fundamentals_cache
                WHERE updated_at < ?
                   OR (
                       symbol NOT IN (SELECT symbol FROM watchlist_symbols)
                       AND symbol NOT IN (SELECT symbol FROM spot_positions WHERE quantity > 0)
                   )
                """,
                (cutoff_iso,),
            )
            await conn.execute(
                """
                DELETE FROM kap_disclosures_cache
                WHERE fetched_at < ?
                   OR (
                       symbol NOT IN (SELECT symbol FROM watchlist_symbols)
                       AND symbol NOT IN (SELECT symbol FROM spot_positions WHERE quantity > 0)
                   )
                """,
                (cutoff_iso,),
            )

    async def refresh_once(self) -> None:
        if not self.settings.fundamentals_enabled:
            return
        await self.get_macro_summary(allow_fetch=True)
        rows = await self.db.fetchall(
            """
            SELECT symbol, asset_type FROM watchlist_symbols
            WHERE asset_type IN ('BIST_STOCK', 'TEFAS_FUND')
            ORDER BY created_at
            """
        )
        for row in rows:
            if self._stop_event.is_set():
                break
            sym = str(row["symbol"])
            await self.get_fundamentals(sym, allow_fetch=True)
            if row["asset_type"] == "BIST_STOCK":
                await self.get_kap_for_symbol(sym, allow_fetch=True)
            jitter = random.uniform(0.5, 1.5)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=jitter)
            except asyncio.TimeoutError:
                pass
        try:
            await self.prune_stale_cache()
        except Exception as exc:
            logger.debug("Fundamentals cache prune failed: %s", exc)

    async def _run_forever(self) -> None:
        # Initial slight delay so startup stays fast and responsive
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=5.0)
            return
        except asyncio.TimeoutError:
            pass

        while not self._stop_event.is_set():
            try:
                await self.refresh_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Fundamentals refresh loop error: %s", exc)
            sleep_sec = max(60.0, float(self.settings.fundamentals_kap_ttl_sec))
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=sleep_sec)
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None] | None:
        if not self.settings.enable_live_feeds or not self.settings.fundamentals_enabled:
            return None
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_forever(), name="fundamentals_refresh_loop")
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
