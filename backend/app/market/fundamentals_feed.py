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
from app.market.tefas_catalog import is_participation_fund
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
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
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
DISCOVER_CACHE_TTL_SEC = 6 * 3600.0  # 6 hours
MAX_DISCOVER_ITEMS_PER_CATEGORY = 50
VALID_DISCOVER_CATEGORIES: frozenset[str] = frozenset(
    {"all", "tefas_top", "bist_value", "momentum", "near_52w_low"}
)
NEAR_52W_LOW_THRESHOLD = 0.35

CURATED_TEFAS_DISCOVER: tuple[dict[str, str], ...] = (
    {"symbol": "AFT", "display_name": "Ak Portföy Yeni Teknolojiler Yabancı Hisse Fonu", "note": "ABD teknoloji ağırlıklı popüler TEFAS fonu"},
    {"symbol": "YAY", "display_name": "Yapı Kredi Portföy Yabancı Teknoloji Sektörü Fonu", "note": "Global teknoloji hisseleri TEFAS fonu"},
    {"symbol": "MAC", "display_name": "Marmara Capital Hisse Senedi (TL) Fonu", "note": "Değer odaklı BIST hisse senedi fonu"},
    {"symbol": "IIH", "display_name": "İstanbul Portföy Üçüncü Hisse Senedi Fonu", "note": "Aktif yönetilen BIST hisse senedi fonu"},
    {"symbol": "NNF", "display_name": "Hedef Portföy Birinci Hisse Senedi Fonu", "note": "Yüksek alfa hedefli BIST hisse fonu"},
    {"symbol": "TI2", "display_name": "İş Portföy BIST Banka Endeksi Hisse Fonu", "note": "BIST bankacılık sektörü odaklı TEFAS fonu"},
    {"symbol": "AFA", "display_name": "Ak Portföy Amerika Yabancı Hisse Senedi Fonu", "note": "Geniş ABD hisse piyasası TEFAS fonu"},
    {"symbol": "IPJ", "display_name": "İş Portföy Elektrikli Araçlar Karma Fon", "note": "Elektrikli araç ve enerji temalı TEFAS fonu"},
)

CURATED_BIST_DISCOVER: tuple[dict[str, str], ...] = (
    {"symbol": "THYAO.IS", "display_name": "Türk Hava Yolları", "note": "BIST 30 küresel havacılık lideri"},
    {"symbol": "GARAN.IS", "display_name": "Garanti BBVA", "note": "BIST 30 yüksek özsermaye kârlılıklı banka"},
    {"symbol": "AKBNK.IS", "display_name": "Akbank", "note": "BIST 30 özel bankacılık değer adayı"},
    {"symbol": "ISCTR.IS", "display_name": "İş Bankası (C)", "note": "BIST 30 geniş iştirak portföylü banka"},
    {"symbol": "YKBNK.IS", "display_name": "Yapı Kredi Bankası", "note": "BIST 30 özel bankacılık hissesi"},
    {"symbol": "TUPRS.IS", "display_name": "Tüpraş", "note": "BIST 30 rafineri ve enerji devi"},
    {"symbol": "KCHOL.IS", "display_name": "Koç Holding", "note": "BIST 30 sanayi ve finans holdingi"},
    {"symbol": "SAHOL.IS", "display_name": "Sabancı Holding", "note": "BIST 30 iskontolu holding adayı"},
    {"symbol": "BIMAS.IS", "display_name": "BİM Birleşik Mağazalar", "note": "BIST 30 defansif perakende lideri"},
    {"symbol": "ASELS.IS", "display_name": "Aselsan", "note": "BIST 30 savunma teknolojisi lideri"},
    {"symbol": "FROTO.IS", "display_name": "Ford Otosan", "note": "BIST 30 ihracat odaklı otomotiv lideri"},
    {"symbol": "EREGL.IS", "display_name": "Ereğli Demir Çelik", "note": "BIST 30 entegre çelik üreticisi"},
)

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

MAX_ABS_ROE_PCT = 250.0

_EQUITY_EXCLUDE_TOKENS: tuple[str, ...] = (
    "yöntemi",
    "yontemi",
    "yatırımlar",
    "yatirimlar",
    "azınlık",
    "azinlik",
    "kontrol gücü olmayan",
    "kontrol gucu olmayan",
    "non-controlling",
    "minority",
)
_EQUITY_EXACT_DESCS: frozenset[str] = frozenset(
    {
        "özkaynaklar",
        "ozkaynaklar",
        "toplam özkaynaklar",
        "toplam ozkaynaklar",
        "ana ortaklığa ait özkaynaklar",
        "ana ortakliga ait ozkaynaklar",
        "total equity",
        "total shareholders' equity",
        "shareholders equity",
    }
)
_NET_INCOME_EXCLUDE_TOKENS: tuple[str, ...] = (
    "vergi öncesi",
    "vergi oncesi",
    "faaliyet kâr",
    "faaliyet kar",
    "brüt kâr",
    "brut kar",
    "gross profit",
    "operating profit",
    "before tax",
    "kontrol gücü olmayan",
    "kontrol gucu olmayan",
    "non-controlling",
)
_NET_INCOME_EXACT_DESCS: frozenset[str] = frozenset(
    {
        "dönem kârı (zararı)",
        "donem kari (zarari)",
        "dönem net kar/zararı",
        "dönem net kârı (zararı)",
        "donem net kari (zarari)",
        "dönem kârı",
        "donem kari",
        "dönem net kârı",
        "donem net kari",
        "ana ortaklık payları",
        "ana ortaklik paylari",
        "net profit",
        "net income",
    }
)


def normalize_roe_pct(raw_roe_pct: float | None) -> float | None:
    """Reject non-finite or implausible outlier ROE values (|ROE| > 250%)."""
    if raw_roe_pct is None or not math.isfinite(raw_roe_pct):
        return None
    if abs(raw_roe_pct) > MAX_ABS_ROE_PCT:
        return None
    return round(raw_roe_pct, 2)


def parse_isyatirim_financials(
    payload: dict[str, Any],
    price_try: float | None = None,
    periods: tuple[int, ...] | None = None,
) -> dict[str, float | None]:
    """Extract net income, equity, shares and compute ROE / P/E / P/B from Is Yatirim MaliTablo JSON."""
    rows = payload.get("value")
    if not isinstance(rows, list) or not rows:
        return {}

    val_keys = ("value1", "value2", "value3", "value4")

    def _row_values(row: dict[str, Any]) -> list[float | None]:
        return [_safe_float(row.get(k)) for k in val_keys]

    equity_row: list[float | None] | None = None
    equity_priority = 99
    net_income_row: list[float | None] | None = None
    net_income_priority = 99
    paid_capital_row: list[float | None] | None = None

    for row in rows:
        if not isinstance(row, dict):
            continue
        desc = str(row.get("itemDescTr") or row.get("itemDescEng") or "").strip().lower()
        code = str(row.get("itemCode") or "").strip().upper()
        vals = _row_values(row)
        if not any(v is not None for v in vals):
            continue

        # Paid-in capital
        if paid_capital_row is None and (
            code == "2NA"
            or "ödenmiş sermaye" in desc
            or "odenmis sermaye" in desc
            or "paid-in capital" in desc
        ):
            paid_capital_row = vals
            continue

        # Equity (exclude misleading lines like "Özkaynak Yöntemiyle Değerlenen Yatırımlar")
        if not any(tok in desc for tok in _EQUITY_EXCLUDE_TOKENS):
            if code in ("2N", "3B") or desc in _EQUITY_EXACT_DESCS:
                if equity_priority > 1:
                    equity_row = vals
                    equity_priority = 1
            elif (
                equity_priority > 2
                and ("özkaynaklar" in desc or "ozkaynaklar" in desc or "total equity" in desc)
            ):
                equity_row = vals
                equity_priority = 2

        # Net income (prefer exact/parent-share net profit, exclude operating/gross/pre-tax)
        if not any(tok in desc for tok in _NET_INCOME_EXCLUDE_TOKENS):
            if code in ("3Z", "3L", "3LA") or desc in _NET_INCOME_EXACT_DESCS:
                if net_income_priority > 1:
                    net_income_row = vals
                    net_income_priority = 1
            elif (
                net_income_priority > 2
                and (
                    "dönem kârı" in desc
                    or "donem kari" in desc
                    or "dönem net kar" in desc
                    or "net kâr" in desc
                    or "net profit" in desc
                    or "net income" in desc
                )
            ):
                net_income_row = vals
                net_income_priority = 2

    def _first_val(vals: list[float | None] | None) -> float | None:
        if not vals:
            return None
        for v in vals:
            if v is not None:
                return v
        return None

    # Prefer a common reporting period column where both net_income and equity exist
    equity: float | None = None
    net_income: float | None = None
    selected_col: int | None = None
    if equity_row is not None and net_income_row is not None:
        for idx in range(len(val_keys)):
            if equity_row[idx] is not None and net_income_row[idx] is not None:
                equity = equity_row[idx]
                net_income = net_income_row[idx]
                selected_col = idx
                break
    if equity is None:
        equity = _first_val(equity_row)
    if net_income is None:
        if net_income_row is not None:
            for idx, v in enumerate(net_income_row):
                if v is not None:
                    net_income = v
                    selected_col = idx
                    break
    paid_capital = _first_val(paid_capital_row)

    # Annualize interim net income when reporting period (< 12 months) is known
    annualized_net_income = net_income
    if (
        annualized_net_income is not None
        and periods is not None
        and selected_col is not None
        and selected_col < len(periods)
    ):
        p_months = periods[selected_col]
        if p_months in (3, 6, 9):
            annualized_net_income = annualized_net_income * (12.0 / float(p_months))

    out: dict[str, float | None] = {
        "pe_ratio": None,
        "pb_ratio": None,
        "roe_pct": None,
        "market_cap_try": None,
        "market_cap_usd": None,
    }

    if annualized_net_income is not None and equity is not None and equity > 0:
        out["roe_pct"] = normalize_roe_pct((annualized_net_income / equity) * 100.0)

    if price_try is not None and price_try > 0 and paid_capital is not None and paid_capital > 0:
        # BIST nominal share value is 1 TRY -> paid_capital approximates share count
        market_cap = price_try * paid_capital
        out["market_cap_try"] = round(market_cap, 2)
        if annualized_net_income is not None and annualized_net_income > 0:
            pe_val = market_cap / annualized_net_income
            if math.isfinite(pe_val) and 0 < pe_val <= 999.0:
                out["pe_ratio"] = round(pe_val, 2)
        if equity is not None and equity > 0:
            pb_val = market_cap / equity
            if math.isfinite(pb_val) and 0 < pb_val <= 999.0:
                out["pb_ratio"] = round(pb_val, 2)

    return out


def _normalize_analyst_consensus(raw: Any) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    key = raw.strip().lower().replace(" ", "_")
    if key in ("strong_buy", "buy"):
        return "BUY"
    if key in ("hold", "neutral"):
        return "HOLD"
    if key in ("underperform", "sell", "strong_sell"):
        return "SELL"
    return None


def _safe_pos_float(val: Any, digits: int = 4) -> float | None:
    f = _safe_float(val)
    if f is None or f <= 0.0:
        return None
    return round(f, digits)


def parse_yahoo_chart_ranges(payload: dict[str, Any]) -> dict[str, float | None]:
    """Extract day_low, day_high, week_52_low, week_52_high from Yahoo v8 chart meta."""
    if not isinstance(payload, dict):
        return {}
    chart = payload.get("chart") or {}
    results = chart.get("result") or []
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        return {}
    meta = results[0].get("meta") or {}
    if not isinstance(meta, dict):
        return {}
    return {
        "day_low": _safe_pos_float(meta.get("regularMarketDayLow")),
        "day_high": _safe_pos_float(meta.get("regularMarketDayHigh")),
        "week_52_low": _safe_pos_float(meta.get("fiftyTwoWeekLow")),
        "week_52_high": _safe_pos_float(meta.get("fiftyTwoWeekHigh")),
    }


def parse_yahoo_quote_summary(payload: dict[str, Any]) -> dict[str, Any]:
    """Parse Yahoo Finance v10 quoteSummary JSON into fundamental ratios, ranges and analyst targets."""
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
    roe_pct = normalize_roe_pct(roe_raw * 100.0) if roe_raw is not None else None

    mcap = _safe_float(price_block.get("marketCap")) or _safe_float(summary_detail.get("marketCap"))
    currency = str(price_block.get("currency") or summary_detail.get("currency") or "").upper()

    mcap_try = round(mcap, 2) if (mcap is not None and currency == "TRY") else None
    mcap_usd = round(mcap, 2) if (mcap is not None and currency == "USD") else None

    day_low = _safe_pos_float(summary_detail.get("dayLow")) or _safe_pos_float(
        price_block.get("regularMarketDayLow")
    )
    day_high = _safe_pos_float(summary_detail.get("dayHigh")) or _safe_pos_float(
        price_block.get("regularMarketDayHigh")
    )
    week_52_low = _safe_pos_float(summary_detail.get("fiftyTwoWeekLow"))
    week_52_high = _safe_pos_float(summary_detail.get("fiftyTwoWeekHigh"))

    target_mean = _safe_pos_float(fin_data.get("targetMeanPrice"))
    current_price = _safe_pos_float(fin_data.get("currentPrice")) or _safe_pos_float(
        price_block.get("regularMarketPrice")
    )
    target_upside_pct: float | None = None
    if target_mean is not None and current_price is not None and current_price > 0.0:
        upside = ((target_mean - current_price) / current_price) * 100.0
        if math.isfinite(upside):
            target_upside_pct = round(upside, 2)

    analyst_consensus = _normalize_analyst_consensus(fin_data.get("recommendationKey"))
    raw_count = _safe_float(fin_data.get("numberOfAnalystOpinions"))
    analyst_count = int(raw_count) if (raw_count is not None and raw_count > 0) else None

    return {
        "pe_ratio": round(pe, 2) if pe is not None else None,
        "pb_ratio": round(pb, 2) if pb is not None else None,
        "roe_pct": roe_pct,
        "market_cap_try": mcap_try,
        "market_cap_usd": mcap_usd,
        "day_low": day_low,
        "day_high": day_high,
        "week_52_low": week_52_low,
        "week_52_high": week_52_high,
        "target_mean_price": target_mean,
        "target_upside_pct": target_upside_pct,
        "analyst_consensus": analyst_consensus,
        "analyst_count": analyst_count,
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
        yahoo_feed: Any = None,
        market_store: Any = None,
        tefas_catalog: Any = None,
        bist_participation: Any = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.tefas_feed = tefas_feed
        self.yahoo_feed = yahoo_feed
        self.market_store = market_store
        self.tefas_catalog = tefas_catalog
        self.bist_participation = bist_participation

        self._fundamentals_mem: dict[str, tuple[float, dict[str, Any]]] = {}
        self._kap_mem: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._macro_mem: tuple[float, dict[str, Any]] | None = None
        self._discover_mem: dict[str, tuple[float, str, list[dict[str, Any]]]] = {}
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
        try:
            cat_row = await self.db.fetchone(
                "SELECT 1 AS ok FROM tefas_fund_catalog WHERE symbol = ?",
                (sym,),
            )
            if cat_row is not None:
                return "TEFAS_FUND"
        except Exception:
            pass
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
        allocation_date: str | None = None
        aum_try: float | None = None
        investor_count: int | None = None
        raw_alloc = row.get("allocation_json")
        if raw_alloc:
            try:
                parsed = orjson.loads(raw_alloc)
                if isinstance(parsed, list):
                    allocation = parsed
                elif isinstance(parsed, dict):
                    items = parsed.get("items")
                    if isinstance(items, list):
                        allocation = items
                    raw_ad = parsed.get("allocation_date")
                    if isinstance(raw_ad, str) and raw_ad:
                        allocation_date = raw_ad
                    raw_aum = parsed.get("aum_try")
                    if isinstance(raw_aum, (int, float)) and not isinstance(raw_aum, bool):
                        aum_try = float(raw_aum)
                    raw_inv = parsed.get("investor_count")
                    if isinstance(raw_inv, (int, float)) and not isinstance(raw_inv, bool):
                        investor_count = int(raw_inv)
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
            "allocation_date": allocation_date,
            "aum_try": aum_try,
            "investor_count": investor_count,
            "source": row.get("source"),
            "updated_at": row.get("updated_at"),
            "is_stale": False,
        }

    async def _write_fundamentals_db(self, record: dict[str, Any]) -> None:
        alloc_list = record.get("allocation") or []
        alloc_date = record.get("allocation_date")
        aum_try = record.get("aum_try")
        investor_count = record.get("investor_count")
        has_tefas_meta = (
            alloc_date is not None or aum_try is not None or investor_count is not None
        )
        if has_tefas_meta:
            alloc_json: str | None = orjson.dumps(
                {
                    "items": alloc_list,
                    "allocation_date": alloc_date,
                    "aum_try": aum_try,
                    "investor_count": investor_count,
                }
            ).decode("utf-8")
        elif alloc_list:
            alloc_json = orjson.dumps(alloc_list).decode("utf-8")
        else:
            alloc_json = None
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
        periods = (12, 12, 9, 6)
        for group in ("XI_29", "UFRS"):
            params = {
                "companyCode": code,
                "exchange": "TRY",
                "financialGroup": group,
                "year1": now_year,
                "period1": periods[0],
                "year2": now_year - 1,
                "period2": periods[1],
                "year3": now_year - 1,
                "period3": periods[2],
                "year4": now_year - 1,
                "period4": periods[3],
            }
            try:
                status, data = await self._http_get_json(ISYATIRIM_MALI_TABLO_URL, params=params)
                if status == 200 and isinstance(data, dict):
                    parsed = parse_isyatirim_financials(data, price_try=price_try, periods=periods)
                    if any(v is not None for v in parsed.values()):
                        ratios = parsed
                        source_parts.append(f"ISYATIRIM_{group}")
                        break
            except Exception as exc:
                logger.debug("IsYatirim fetch failed for %s (%s): %s", symbol, group, exc)

        # 2. Yahoo Finance quoteSummary fallback / enrichment for missing ratios
        if (
            not ratios
            or ratios.get("pe_ratio") is None
            or ratios.get("pb_ratio") is None
            or ratios.get("roe_pct") is None
        ):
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
            "day_low": ratios.get("day_low"),
            "day_high": ratios.get("day_high"),
            "week_52_low": ratios.get("week_52_low"),
            "week_52_high": ratios.get("week_52_high"),
            "target_mean_price": ratios.get("target_mean_price"),
            "target_upside_pct": ratios.get("target_upside_pct"),
            "analyst_consensus": ratios.get("analyst_consensus"),
            "analyst_count": ratios.get("analyst_count"),
            "allocation": [],
            "source": "+".join(source_parts) or "BIST",
            "updated_at": utc_now_iso(),
            "is_stale": False,
        }

    async def _fetch_us_fundamentals(self, symbol: str) -> dict[str, Any] | None:
        ratios: dict[str, Any] = {}
        url = YAHOO_QUOTE_SUMMARY_URL.format(symbol=url_quote(symbol, safe=""))
        try:
            status, data = await self._http_get_json(
                url,
                params={"modules": "summaryDetail,defaultKeyStatistics,financialData,price"},
            )
            if status == 200 and isinstance(data, dict):
                ratios = parse_yahoo_quote_summary(data)
        except Exception as exc:
            logger.debug("Yahoo US fundamentals failed for %s: %s", symbol, exc)

        # Best-effort chart meta fallback/enrichment for 52w & intraday ranges (free chart API)
        if any(
            ratios.get(k) is None
            for k in ("day_low", "day_high", "week_52_low", "week_52_high")
        ):
            chart_url = YAHOO_CHART_URL.format(symbol=url_quote(symbol, safe=""))
            try:
                c_status, c_data = await self._http_get_json(
                    chart_url,
                    params={"range": "1d", "interval": "1d"},
                )
                if c_status == 200 and isinstance(c_data, dict):
                    ranges = parse_yahoo_chart_ranges(c_data)
                    for k, v in ranges.items():
                        if ratios.get(k) is None and v is not None:
                            ratios[k] = v
            except Exception as exc:
                logger.debug("Yahoo chart range fallback failed for %s: %s", symbol, exc)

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
                "day_low": ratios.get("day_low"),
                "day_high": ratios.get("day_high"),
                "week_52_low": ratios.get("week_52_low"),
                "week_52_high": ratios.get("week_52_high"),
                "target_mean_price": ratios.get("target_mean_price"),
                "target_upside_pct": ratios.get("target_upside_pct"),
                "analyst_consensus": ratios.get("analyst_consensus"),
                "analyst_count": ratios.get("analyst_count"),
                "allocation": [],
                "source": "YAHOO",
                "updated_at": utc_now_iso(),
                "is_stale": False,
            }
        return None

    async def _fetch_tefas_detail(self, symbol: str) -> dict[str, Any] | None:
        if self.tefas_feed is None:
            return None
        try:
            fund_type: str | None = None
            try:
                cat_row = await self.db.fetchone(
                    "SELECT fund_type FROM tefas_fund_catalog WHERE symbol = ?",
                    (symbol.upper().strip(),),
                )
                if cat_row and cat_row.get("fund_type"):
                    fund_type = str(cat_row["fund_type"]).upper().strip()
            except Exception:
                fund_type = None
            async with self._http_sem:
                detail = await self.tefas_feed.fetch_fund_detail(symbol, fund_type=fund_type)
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
                "allocation_date": detail.get("allocation_date"),
                "aum_try": detail.get("aum_try"),
                "investor_count": detail.get("investor_count"),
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

    # --- Smart Discover (TEFAS Top & BIST Value, 6h RAM cache, Semaphore(4) guarded) ---

    async def _watchlist_symbol_map(self) -> dict[str, dict[str, Any]]:
        rows = await self.db.fetchall(
            "SELECT symbol, display_name, asset_type, currency, last_price, prev_close FROM watchlist_symbols"
        )
        return {str(r["symbol"]).upper(): dict(r) for r in rows}

    def _build_tefas_reason(self, item: dict[str, Any], fallback_note: str) -> str:
        parts: list[str] = []
        if item.get("return_1y_pct") is not None:
            parts.append(f"1Y {float(item['return_1y_pct']):+.1f}%")
        if item.get("return_3m_pct") is not None:
            parts.append(f"3A {float(item['return_3m_pct']):+.1f}%")
        if item.get("return_1m_pct") is not None:
            parts.append(f"1A {float(item['return_1m_pct']):+.1f}%")
        if parts:
            return f"{' | '.join(parts)} — {fallback_note}"
        return fallback_note

    def _build_bist_reason(self, item: dict[str, Any], fallback_note: str) -> str:
        parts: list[str] = []
        if item.get("pe_ratio") is not None and float(item["pe_ratio"]) > 0:
            parts.append(f"F/K {float(item['pe_ratio']):.1f}x")
        if item.get("pb_ratio") is not None and float(item["pb_ratio"]) > 0:
            parts.append(f"PD/DD {float(item['pb_ratio']):.1f}x")
        if item.get("roe_pct") is not None:
            parts.append(f"ROE %{float(item['roe_pct']):.1f}")
        if parts:
            return f"{', '.join(parts)} — {fallback_note}"
        return fallback_note

    async def _build_tefas_discover_items(
        self,
        wl_map: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        pool: dict[str, dict[str, str]] = {
            entry["symbol"]: dict(entry) for entry in CURATED_TEFAS_DISCOVER
        }
        # Include any user-added TEFAS funds from watchlist or fundamentals_cache
        for sym, row in wl_map.items():
            if str(row.get("asset_type") or "").upper() == "TEFAS_FUND" and sym not in pool:
                pool[sym] = {
                    "symbol": sym,
                    "display_name": str(row.get("display_name") or sym),
                    "note": "İzleme listenizdeki TEFAS fonu",
                }
        cached_rows = await self.db.fetchall(
            """
            SELECT symbol, return_1m_pct, return_3m_pct, return_1y_pct
            FROM fundamentals_cache
            WHERE asset_class = 'TEFAS_FUND'
            """
        )
        db_fund_map: dict[str, dict[str, Any]] = {}
        for r in cached_rows:
            s = str(r["symbol"]).upper()
            db_fund_map[s] = dict(r)
            if s not in pool and is_valid_tefas_code(s):
                pool[s] = {"symbol": s, "display_name": s, "note": "Önbellekteki TEFAS fonu"}

        # Best-effort bounded live enrichment (only when live feeds enabled; never storms API)
        symbols_list = list(pool.keys())
        missing_live = [
            s
            for s in symbols_list
            if s not in db_fund_map and s not in self._fundamentals_mem
        ][:4]
        live_map: dict[str, dict[str, Any]] = {}
        if (
            missing_live
            and self.settings.enable_live_feeds
            and self.settings.fundamentals_enabled
        ):
            try:
                live_map = await self.get_fundamentals_bulk(missing_live, timeout_sec=3.0)
            except Exception as exc:
                logger.debug("Discover TEFAS enrichment skipped: %s", exc)

        items: list[dict[str, Any]] = []
        for sym, meta in pool.items():
            wl = wl_map.get(sym)
            mem_entry = self._fundamentals_mem.get(sym)
            fd = live_map.get(sym) or (mem_entry[1] if mem_entry else None) or db_fund_map.get(sym) or {}

            price_local: float | None = None
            change_pct: float | None = None
            display_name = meta["display_name"]

            if self.tefas_feed is not None:
                tq = self.tefas_feed.get_cached(sym)
                if tq is not None:
                    price_local = round(float(tq.price_local), 6)
                    change_pct = round(float(tq.change_pct), 2)
                    if tq.display_name and tq.display_name != sym:
                        display_name = tq.display_name
            if price_local is None and wl and wl.get("last_price"):
                p = _safe_float(wl.get("last_price"))
                prev = _safe_float(wl.get("prev_close")) or p
                if p is not None and p > 0:
                    price_local = round(p, 6)
                    if prev is not None and prev > 0:
                        change_pct = round(((p - prev) / prev) * 100.0, 2)

            item: dict[str, Any] = {
                "symbol": sym,
                "display_name": display_name,
                "market": "TEFAS",
                "market_hint": "TEFAS",
                "currency": "TRY",
                "price_local": price_local,
                "change_pct": change_pct,
                "pe_ratio": None,
                "pb_ratio": None,
                "roe_pct": None,
                "return_1m_pct": _safe_float(fd.get("return_1m_pct")),
                "return_3m_pct": _safe_float(fd.get("return_3m_pct")),
                "return_1y_pct": _safe_float(fd.get("return_1y_pct")),
                "in_watchlist": sym in wl_map,
                "reason_tr": "",
            }
            item["reason_tr"] = self._build_tefas_reason(item, meta["note"])
            items.append(item)

        def _tefas_sort_key(it: dict[str, Any]) -> tuple[int, float, float, float, str]:
            r1y = it["return_1y_pct"]
            r3m = it["return_3m_pct"]
            r1m = it["return_1m_pct"]
            has_ret = 0 if any(v is not None for v in (r1y, r3m, r1m)) else 1
            return (
                has_ret,
                -(r1y if r1y is not None else -1e9),
                -(r3m if r3m is not None else -1e9),
                -(r1m if r1m is not None else -1e9),
                it["symbol"],
            )

        items.sort(key=_tefas_sort_key)
        return items[:MAX_DISCOVER_ITEMS_PER_CATEGORY]

    async def _build_bist_discover_items(
        self,
        wl_map: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        pool: dict[str, dict[str, str]] = {
            entry["symbol"]: dict(entry) for entry in CURATED_BIST_DISCOVER
        }
        cached_rows = await self.db.fetchall(
            """
            SELECT symbol, pe_ratio, pb_ratio, roe_pct
            FROM fundamentals_cache
            WHERE asset_class = 'BIST_STOCK'
            """
        )
        db_fund_map: dict[str, dict[str, Any]] = {}
        for r in cached_rows:
            s = str(r["symbol"]).upper()
            db_fund_map[s] = dict(r)
            if s not in pool and s.endswith(".IS"):
                wl_name = (wl_map.get(s) or {}).get("display_name")
                pool[s] = {
                    "symbol": s,
                    "display_name": str(wl_name or s[:-3]),
                    "note": "BIST hissesi",
                }

        symbols_list = list(pool.keys())
        missing_live = [
            s
            for s in symbols_list
            if s not in db_fund_map and s not in self._fundamentals_mem
        ][:4]
        live_map: dict[str, dict[str, Any]] = {}
        if (
            missing_live
            and self.settings.enable_live_feeds
            and self.settings.fundamentals_enabled
        ):
            try:
                live_map = await self.get_fundamentals_bulk(missing_live, timeout_sec=3.0)
            except Exception as exc:
                logger.debug("Discover BIST enrichment skipped: %s", exc)

        items: list[dict[str, Any]] = []
        for sym, meta in pool.items():
            wl = wl_map.get(sym)
            mem_entry = self._fundamentals_mem.get(sym)
            fd = live_map.get(sym) or (mem_entry[1] if mem_entry else None) or db_fund_map.get(sym) or {}

            price_local: float | None = None
            change_pct: float | None = None
            if wl and wl.get("last_price"):
                p = _safe_float(wl.get("last_price"))
                prev = _safe_float(wl.get("prev_close")) or p
                if p is not None and p > 0:
                    price_local = round(p, 2)
                    if prev is not None and prev > 0:
                        change_pct = round(((p - prev) / prev) * 100.0, 2)

            pe_val = _safe_float(fd.get("pe_ratio"))
            pb_val = _safe_float(fd.get("pb_ratio"))
            roe_val = normalize_roe_pct(_safe_float(fd.get("roe_pct")))

            item: dict[str, Any] = {
                "symbol": sym,
                "display_name": meta["display_name"],
                "market": "BIST",
                "market_hint": "BIST",
                "currency": "TRY",
                "price_local": price_local,
                "change_pct": change_pct,
                "pe_ratio": round(pe_val, 2) if pe_val is not None else None,
                "pb_ratio": round(pb_val, 2) if pb_val is not None else None,
                "roe_pct": roe_val,
                "return_1m_pct": None,
                "return_3m_pct": None,
                "return_1y_pct": None,
                "in_watchlist": sym in wl_map,
                "reason_tr": "",
            }
            item["reason_tr"] = self._build_bist_reason(item, meta["note"])
            items.append(item)

        def _bist_sort_key(it: dict[str, Any]) -> tuple[int, float, float, str]:
            pe = it["pe_ratio"]
            roe = it["roe_pct"]
            has_pos_pe = 0 if (pe is not None and pe > 0) else 1
            return (
                has_pos_pe,
                pe if (pe is not None and pe > 0) else 1e9,
                -(roe if roe is not None else -1e9),
                it["symbol"],
            )

        items.sort(key=_bist_sort_key)
        return items[:MAX_DISCOVER_ITEMS_PER_CATEGORY]

    @staticmethod
    def _infer_market_tag(symbol: str, asset_type: str | None = None) -> tuple[str, str]:
        at = (asset_type or "").upper()
        sym = symbol.upper()
        if at == "TEFAS_FUND":
            return "TEFAS", "TRY"
        if at == "BIST_STOCK" or sym.endswith(".IS"):
            return "BIST", "TRY"
        if at == "CRYPTO_SPOT" or sym.endswith("USDT"):
            return "CRYPTO", "USD"
        if at == "GOLD" or sym in ("XAUUSD", "XAUTRY_GR"):
            return "GOLD", "TRY" if sym == "XAUTRY_GR" else "USD"
        if at == "WORLD_STOCK":
            return "WORLD", "USD"
        if at == "COMMODITY":
            return "COMMODITY", "USD"
        return "US", "USD"

    async def _build_momentum_discover_items(
        self,
        wl_map: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Collect positive daily / 1M momentum leaders from in-memory & DB caches (zero extra HTTP)."""
        db_rows = await self.db.fetchall(
            """
            SELECT symbol, asset_class, pe_ratio, pb_ratio, roe_pct,
                   return_1m_pct, return_3m_pct, return_1y_pct
            FROM fundamentals_cache
            """
        )
        fund_map: dict[str, dict[str, Any]] = {
            str(r["symbol"]).upper(): dict(r) for r in db_rows
        }
        for sym, (_, rec) in self._fundamentals_mem.items():
            if isinstance(rec, dict):
                merged = dict(fund_map.get(sym, {}))
                merged.update({k: v for k, v in rec.items() if v is not None})
                fund_map[sym] = merged

        candidates: dict[str, dict[str, Any]] = {}

        def _upsert(
            symbol: str,
            display_name: str,
            asset_type: str | None,
            currency: str | None,
            price_local: float | None,
            change_pct: float | None,
        ) -> None:
            sym = symbol.upper().strip()
            if not sym or sym == "USDTTRY":
                return
            fd = fund_map.get(sym) or {}
            wl = wl_map.get(sym) or {}
            market_tag, default_curr = self._infer_market_tag(
                sym, asset_type or fd.get("asset_class") or wl.get("asset_type")
            )
            r1m = _safe_float(fd.get("return_1m_pct"))
            r3m = _safe_float(fd.get("return_3m_pct"))
            r1y = _safe_float(fd.get("return_1y_pct"))
            chg = round(float(change_pct), 2) if change_pct is not None and math.isfinite(change_pct) else None

            if (chg is None or chg <= 0.0) and (r1m is None or r1m <= 0.0):
                return

            parts: list[str] = []
            if chg is not None and chg > 0.0:
                parts.append(f"Günlük +%{chg:.2f}")
            if r1m is not None and r1m > 0.0:
                parts.append(f"1A +%{r1m:.1f}")
            reason = f"{', '.join(parts)} — Pozitif momentum lideri"

            pe_val = _safe_float(fd.get("pe_ratio"))
            pb_val = _safe_float(fd.get("pb_ratio"))
            roe_val = normalize_roe_pct(_safe_float(fd.get("roe_pct")))

            candidates[sym] = {
                "symbol": sym,
                "display_name": display_name or str(wl.get("display_name") or sym),
                "market": market_tag,
                "market_hint": market_tag,
                "currency": (currency or default_curr).upper(),
                "price_local": round(float(price_local), 6) if (price_local is not None and price_local > 0) else None,
                "change_pct": chg,
                "pe_ratio": round(pe_val, 2) if pe_val is not None else None,
                "pb_ratio": round(pb_val, 2) if pb_val is not None else None,
                "roe_pct": roe_val,
                "return_1m_pct": round(r1m, 2) if r1m is not None else None,
                "return_3m_pct": round(r3m, 2) if r3m is not None else None,
                "return_1y_pct": round(r1y, 2) if r1y is not None else None,
                "in_watchlist": sym in wl_map,
                "reason_tr": reason,
            }

        # 1. Yahoo cached quotes (US / BIST / ETF)
        if self.yahoo_feed is not None and hasattr(self.yahoo_feed, "_cache"):
            for yq in list(self.yahoo_feed._cache.values()):
                if yq.price_local > 0:
                    _upsert(
                        yq.symbol,
                        yq.display_name,
                        yq.asset_type,
                        yq.currency,
                        yq.price_local,
                        yq.change_pct,
                    )

        # 2. Binance / MarketStore live crypto & gold
        if self.market_store is not None and hasattr(self.market_store, "symbols"):
            for sym, st in self.market_store.symbols.items():
                if sym == "USDTTRY" or st.price <= 0:
                    continue
                target_sym = "XAUUSD" if sym == "PAXGUSDT" else sym
                wl_name = (wl_map.get(target_sym) or {}).get("display_name") or target_sym
                _upsert(
                    target_sym,
                    str(wl_name),
                    "GOLD" if target_sym == "XAUUSD" else "CRYPTO_SPOT",
                    "USD",
                    st.price,
                    st.change_24h_pct,
                )

        # 3. TEFAS cached quotes
        if self.tefas_feed is not None and hasattr(self.tefas_feed, "_cache"):
            for tq in list(self.tefas_feed._cache.values()):
                if tq.price_local > 0:
                    _upsert(
                        tq.symbol,
                        tq.display_name,
                        "TEFAS_FUND",
                        "TRY",
                        tq.price_local,
                        tq.change_pct,
                    )

        # 4. Fundamentals cache entries with positive 1M return not yet added
        for sym, fd in fund_map.items():
            if sym in candidates:
                continue
            r1m = _safe_float(fd.get("return_1m_pct"))
            if r1m is not None and r1m > 0.0:
                wl = wl_map.get(sym) or {}
                p = _safe_float(wl.get("last_price"))
                prev = _safe_float(wl.get("prev_close")) or p
                chg = ((p - prev) / prev) * 100.0 if (p and prev and prev > 0) else None
                _upsert(
                    sym,
                    str(wl.get("display_name") or sym),
                    fd.get("asset_class") or wl.get("asset_type"),
                    wl.get("currency"),
                    p,
                    chg,
                )

        # 5. Watchlist DB last_price/prev_close fallback
        for sym, wl in wl_map.items():
            if sym in candidates:
                continue
            p = _safe_float(wl.get("last_price"))
            prev = _safe_float(wl.get("prev_close"))
            if p and prev and prev > 0 and p > prev:
                chg = ((p - prev) / prev) * 100.0
                _upsert(
                    sym,
                    str(wl.get("display_name") or sym),
                    wl.get("asset_type"),
                    wl.get("currency"),
                    p,
                    chg,
                )

        items = list(candidates.values())

        def _momentum_sort_key(it: dict[str, Any]) -> tuple[float, float, str]:
            chg = it["change_pct"] if it["change_pct"] is not None else 0.0
            r1m = it["return_1m_pct"] if it["return_1m_pct"] is not None else 0.0
            # Combine daily momentum and scaled 1M return
            score = max(chg, 0.0) * 2.0 + max(r1m, 0.0) * 0.5
            return (-score, -chg, it["symbol"])

        items.sort(key=_momentum_sort_key)
        return items[:MAX_DISCOVER_ITEMS_PER_CATEGORY]

    async def _build_near_52w_low_discover_items(
        self,
        wl_map: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Find assets trading in the bottom 35% of their 52-week range (zero extra HTTP)."""
        items: list[dict[str, Any]] = []
        seen: set[str] = set()

        def _consider(
            sym: str,
            display_name: str,
            asset_type: str | None,
            currency: str | None,
            price: float | None,
            change_pct: float | None,
            w52_low: float | None,
            w52_high: float | None,
        ) -> None:
            s = sym.upper().strip()
            if not s or s in seen:
                return
            if (
                price is None
                or w52_low is None
                or w52_high is None
                or price <= 0.0
                or w52_low <= 0.0
                or w52_high <= w52_low
            ):
                return
            pos_ratio = (price - w52_low) / (w52_high - w52_low)
            if not math.isfinite(pos_ratio) or pos_ratio > NEAR_52W_LOW_THRESHOLD:
                return

            seen.add(s)
            pos_pct = round(max(0.0, min(100.0, pos_ratio * 100.0)), 1)
            mem_entry = self._fundamentals_mem.get(s)
            fd = mem_entry[1] if mem_entry else {}
            wl = wl_map.get(s) or {}
            market_tag, default_curr = self._infer_market_tag(s, asset_type or wl.get("asset_type"))
            pe_val = _safe_float(fd.get("pe_ratio"))
            pb_val = _safe_float(fd.get("pb_ratio"))
            roe_val = normalize_roe_pct(_safe_float(fd.get("roe_pct")))

            items.append(
                {
                    "symbol": s,
                    "display_name": display_name or str(wl.get("display_name") or s),
                    "market": market_tag,
                    "market_hint": market_tag,
                    "currency": (currency or default_curr).upper(),
                    "price_local": round(float(price), 4),
                    "change_pct": round(float(change_pct), 2) if change_pct is not None else None,
                    "pe_ratio": round(pe_val, 2) if pe_val is not None else None,
                    "pb_ratio": round(pb_val, 2) if pb_val is not None else None,
                    "roe_pct": roe_val,
                    "return_1m_pct": _safe_float(fd.get("return_1m_pct")),
                    "return_3m_pct": _safe_float(fd.get("return_3m_pct")),
                    "return_1y_pct": _safe_float(fd.get("return_1y_pct")),
                    "week_52_low": round(float(w52_low), 4),
                    "week_52_high": round(float(w52_high), 4),
                    "range_52w_pos_pct": pos_pct,
                    "in_watchlist": s in wl_map,
                    "reason_tr": (
                        f"52H bandının alt %{pos_pct:.0f} bölgesinde "
                        f"(Dip {w52_low:.2f} / Zirve {w52_high:.2f}) — 52H dip fırsatı"
                    ),
                }
            )

        if self.yahoo_feed is not None and hasattr(self.yahoo_feed, "_cache"):
            for yq in list(self.yahoo_feed._cache.values()):
                mem_fd = (self._fundamentals_mem.get(yq.symbol.upper()) or (0.0, {}))[1]
                w_low = yq.week_52_low if yq.week_52_low is not None else _safe_float(mem_fd.get("week_52_low"))
                w_high = yq.week_52_high if yq.week_52_high is not None else _safe_float(mem_fd.get("week_52_high"))
                _consider(
                    yq.symbol,
                    yq.display_name,
                    yq.asset_type,
                    yq.currency,
                    yq.price_local,
                    yq.change_pct,
                    w_low,
                    w_high,
                )

        for sym, (_, rec) in list(self._fundamentals_mem.items()):
            if sym in seen or not isinstance(rec, dict):
                continue
            w_low = _safe_float(rec.get("week_52_low"))
            w_high = _safe_float(rec.get("week_52_high"))
            wl = wl_map.get(sym) or {}
            p = _safe_float(wl.get("last_price"))
            prev = _safe_float(wl.get("prev_close")) or p
            chg = ((p - prev) / prev) * 100.0 if (p and prev and prev > 0) else None
            _consider(
                sym,
                str(wl.get("display_name") or sym),
                rec.get("asset_class") or wl.get("asset_type"),
                wl.get("currency"),
                p,
                chg,
                w_low,
                w_high,
            )

        items.sort(key=lambda it: (it["range_52w_pos_pct"], it["symbol"]))
        return items[:MAX_DISCOVER_ITEMS_PER_CATEGORY]

    async def _get_cached_static_discover(
        self,
        cat: str,
        wl_map: dict[str, dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], bool, str]:
        now_mono = time.monotonic()
        cached_entry = self._discover_mem.get(cat)
        if cached_entry is not None and (now_mono - cached_entry[0]) < DISCOVER_CACHE_TTL_SEC:
            _, updated_at, raw_items = cached_entry
            return [{**it, "in_watchlist": it["symbol"] in wl_map} for it in raw_items], True, updated_at

        lock = self._get_lock(f"discover:{cat}")
        async with lock:
            cached_entry = self._discover_mem.get(cat)
            if cached_entry is not None and (time.monotonic() - cached_entry[0]) < DISCOVER_CACHE_TTL_SEC:
                _, updated_at, raw_items = cached_entry
                return [{**it, "in_watchlist": it["symbol"] in wl_map} for it in raw_items], True, updated_at

            if cat == "tefas_top":
                built = await self._build_tefas_discover_items(wl_map)
            else:
                built = await self._build_bist_discover_items(wl_map)
            updated_at = utc_now_iso()
            self._discover_mem[cat] = (time.monotonic(), updated_at, built)
            return [{**it, "in_watchlist": it["symbol"] in wl_map} for it in built], False, updated_at

    @staticmethod
    def _build_strategy_cards(
        tefas_count: int,
        bist_count: int,
        momentum_count: int,
        near_low_count: int,
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": "tefas_top",
                "title_tr": "TEFAS Yıldızları",
                "subtitle_tr": "1Y/3A getirisi önde gelen popüler TEFAS fonları",
                "risk_level": "Düşük",
                "count": tefas_count,
            },
            {
                "id": "bist_value",
                "title_tr": "BIST Değer Adayları",
                "subtitle_tr": "Düşük F/K ve yüksek özsermaye kârlılıklı BIST hisseleri",
                "risk_level": "Orta",
                "count": bist_count,
            },
            {
                "id": "momentum",
                "title_tr": "Yüksek Momentum",
                "subtitle_tr": "Günlük ve 1A pozitif ivmesi güçlü yükselen varlıklar",
                "risk_level": "Yüksek",
                "count": momentum_count,
            },
            {
                "id": "near_52w_low",
                "title_tr": "52 Hafta Dip Fırsatı",
                "subtitle_tr": "52 haftalık fiyat aralığının alt %35 bandındaki varlıklar",
                "risk_level": "Orta",
                "count": near_low_count,
            },
        ]

    def _enrich_discover_participation(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        enriched: list[dict[str, Any]] = []
        for it in items:
            sym = str(it.get("symbol") or "").upper().strip()
            market_tag = str(it.get("market") or "").upper()
            is_part = False
            part_indices: list[str] = []
            if market_tag == "BIST" or sym.endswith(".IS"):
                if self.bist_participation is not None:
                    is_part = bool(self.bist_participation.is_participation_stock(sym))
                    part_indices = list(self.bist_participation.get_participation_indices(sym))
            elif market_tag == "TEFAS":
                cat_entry = self.tefas_catalog.get_entry(sym) if self.tefas_catalog is not None else None
                if cat_entry is not None:
                    is_part = bool(cat_entry.is_participation)
                else:
                    is_part = is_participation_fund(it.get("display_name"), None)
            enriched.append(
                {
                    **it,
                    "is_participation": is_part,
                    "participation_indices": part_indices,
                }
            )
        return enriched

    async def get_discover_list(self, category: str = "all") -> dict[str, Any]:
        """Return smart TEFAS / BIST / Momentum / 52W-Low discover items with strategy cards."""
        cat = (category or "all").strip().lower()
        if cat not in VALID_DISCOVER_CATEGORIES:
            raise ValueError(f"Invalid discover category: {cat}")

        wl_map = await self._watchlist_symbol_map()

        tefas_items, tefas_cached, tefas_updated = await self._get_cached_static_discover("tefas_top", wl_map)
        bist_items, bist_cached, bist_updated = await self._get_cached_static_discover("bist_value", wl_map)
        momentum_items = await self._build_momentum_discover_items(wl_map)
        near_low_items = await self._build_near_52w_low_discover_items(wl_map)

        strategies = self._build_strategy_cards(
            tefas_count=len(tefas_items),
            bist_count=len(bist_items),
            momentum_count=len(momentum_items),
            near_low_count=len(near_low_items),
        )

        if cat == "tefas_top":
            items, cached, updated_at = tefas_items, tefas_cached, tefas_updated
        elif cat == "bist_value":
            items, cached, updated_at = bist_items, bist_cached, bist_updated
        elif cat == "momentum":
            items, cached, updated_at = momentum_items, False, utc_now_iso()
        elif cat == "near_52w_low":
            items, cached, updated_at = near_low_items, False, utc_now_iso()
        else:
            items = tefas_items + bist_items
            cached = tefas_cached and bist_cached
            updated_at = max(tefas_updated, bist_updated)

        items = self._enrich_discover_participation(items)

        return {
            "category": cat,
            "count": len(items),
            "cached": cached,
            "updated_at": updated_at,
            "strategies": strategies,
            "items": items,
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
