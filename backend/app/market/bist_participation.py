"""BIST Katilim Endeksi (XKTUM, XK100, XK050, XK030) Bilesen Servisi.

Birincil kaynak: Borsa Istanbul resmi hisse-endeks CSV dosyasi
(https://www.borsaistanbul.com/datum/hisse_endeks_ds.csv).

Atif / Referanslar:
- CSV kaynak URL'si ve '.E' -> '.IS' sembol esleme kalibi Apache-2.0 lisansli
  saidsurucu/borsapy projesinden uyarlanmistir.
- CLAUDE.md bellek kisiti (mem_limit: 384m) geregi pandas/numpy kullanilmaz;
  saf Python (csv + io.StringIO + httpx + aiosqlite).
"""
from __future__ import annotations

import asyncio
import csv
import io
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import Settings
from app.db.database import Database, utc_now_iso

logger = logging.getLogger(__name__)

BIST_INDEX_CSV_URL = "https://www.borsaistanbul.com/datum/hisse_endeks_ds.csv"
DEFAULT_TTL_SEC = 24 * 3600.0  # 24 saat

# Deterministik gosterim sirasiyla takip edilen BIST Katilim endeksleri
PARTICIPATION_INDICES: tuple[str, ...] = ("XKTUM", "XK100", "XK050", "XK030")
PARTICIPATION_INDEX_SET: frozenset[str] = frozenset(PARTICIPATION_INDICES)

# Ag erisilemez ve SQLite bos oldugunda kullanilacak minimal statik XKTUM fallback kumesi.
# Ilk canli cekimde veya DB yuklemesinde tamamen canli veriyle degistirilir.
STATIC_XKTUM_FALLBACK: frozenset[str] = frozenset(
    {
        "AKSA.IS",
        "ALARK.IS",
        "ARCLK.IS",
        "ASELS.IS",
        "ASTOR.IS",
        "BIMAS.IS",
        "BRSAN.IS",
        "CIMSA.IS",
        "ENKAI.IS",
        "EREGL.IS",
        "EUPWR.IS",
        "FROTO.IS",
        "GESAN.IS",
        "GUBRF.IS",
        "HEKTS.IS",
        "KONTR.IS",
        "KRDMD.IS",
        "LOGO.IS",
        "MAVI.IS",
        "MGROS.IS",
        "MPARK.IS",
        "NUHCM.IS",
        "OYAKC.IS",
        "PETKM.IS",
        "SASA.IS",
        "TCELL.IS",
        "TOASO.IS",
        "TTKOM.IS",
        "TUPRS.IS",
        "VESTL.IS",
    }
)

_HEADER_TR_TABLE = str.maketrans(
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
    }
)
_BIST_CODE_RE = re.compile(r"^[A-Z0-9]{2,10}$")


def _norm_header(cell: str) -> str:
    return " ".join(cell.translate(_HEADER_TR_TABLE).lower().replace("\u0307", "").split())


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


def normalize_bist_symbol(symbol: str | None) -> str:
    """BIST hisse kodunu canonical '.IS' formatina normalize eder (orn. 'ASELS.E' / 'ASELS' -> 'ASELS.IS')."""
    raw = (symbol or "").strip().upper()
    if not raw:
        return ""
    if raw.endswith(".IS"):
        return raw
    if raw.endswith(".E"):
        base = raw[:-2].strip()
        return f"{base}.IS" if base else ""
    if "." not in raw:
        return f"{raw}.IS"
    return raw


def _detect_columns(header_rows: list[list[str]]) -> tuple[int | None, int | None, int | None]:
    """TR/EN baslik satirlarindan (symbol_col, index_col, date_col) indekslerini bulur."""
    sym_col: int | None = None
    idx_col: int | None = None
    date_col: int | None = None

    sym_keys = ("bulten kodu", "pay kodu", "hisse kodu", "stock code", "share code", "ticker", "symbol", "sembol")
    idx_keys = ("endeks kodu", "index code", "endeks", "index")
    date_keys = ("tarih", "date", "bulten tarihi", "as_of_date")

    for row in header_rows:
        for i, cell in enumerate(row):
            norm = _norm_header(cell)
            if not norm:
                continue
            if sym_col is None and any(k in norm for k in sym_keys):
                sym_col = i
            if idx_col is None and any(k in norm for k in idx_keys) and "adi" not in norm and "name" not in norm:
                idx_col = i
            if date_col is None and any(k in norm for k in date_keys):
                date_col = i

    return sym_col, idx_col, date_col


def parse_bist_index_csv(csv_text: str) -> tuple[dict[str, frozenset[str]], str | None]:
    """Borsa Istanbul hisse_endeks_ds.csv icerigini ayrir ve katilim endeks bilesenlerini doner.

    Format:
    - Ayirici: ';'
    - 1. satir: TR baslik, 2. satir: EN baslik (her ikisi veri olarak atlanir)
    - '.E' uzantili pay kodlari '.IS' formatina donusturulur (ASELS.E -> ASELS.IS)
    """
    if not csv_text or not csv_text.strip():
        return {}, None

    cleaned = csv_text.lstrip("\ufeff")
    reader = csv.reader(io.StringIO(cleaned), delimiter=";")
    rows = [r for r in reader if r and any(c.strip() for c in r)]
    if len(rows) <= 2:
        return {}, None

    # 1. satir TR baslik, 2. satir EN baslik
    header_rows = rows[:2]
    data_rows = rows[2:]
    sym_col, idx_col, date_col = _detect_columns(header_rows)

    buckets: dict[str, set[str]] = {code: set() for code in PARTICIPATION_INDICES}
    as_of_date: str | None = None

    for row in data_rows:
        row_idx_code: str | None = None
        row_sym_raw: str | None = None

        if idx_col is not None and idx_col < len(row):
            cand = row[idx_col].strip().upper()
            if cand in PARTICIPATION_INDEX_SET:
                row_idx_code = cand
        if row_idx_code is None:
            for cell in row:
                cand = cell.strip().upper()
                if cand in PARTICIPATION_INDEX_SET:
                    row_idx_code = cand
                    break

        if row_idx_code is None:
            continue

        if sym_col is not None and sym_col < len(row):
            row_sym_raw = row[sym_col].strip().upper()
        else:
            for cell in row:
                c = cell.strip().upper()
                if c.endswith(".E") or c.endswith(".IS"):
                    row_sym_raw = c
                    break
            if row_sym_raw is None and row:
                row_sym_raw = row[0].strip().upper()

        if not row_sym_raw:
            continue

        norm_sym = normalize_bist_symbol(row_sym_raw)
        if not norm_sym.endswith(".IS"):
            continue
        base_code = norm_sym[:-3]
        if not _BIST_CODE_RE.match(base_code):
            continue

        buckets[row_idx_code].add(norm_sym)

        if as_of_date is None and date_col is not None and date_col < len(row):
            d_raw = row[date_col].strip()
            if d_raw:
                as_of_date = d_raw[:10]

    result = {code: frozenset(syms) for code, syms in buckets.items() if syms}
    return result, as_of_date


class BistParticipationService:
    """BIST Katilim Endeksleri (XKTUM, XK100, XK050, XK030) bellek ici + SQLite onbellek servisi."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        *,
        ttl_sec: float = DEFAULT_TTL_SEC,
    ) -> None:
        self.settings = settings
        self.db = db
        self.ttl_sec = float(ttl_sec)

        self._indices: dict[str, frozenset[str]] = {"XKTUM": STATIC_XKTUM_FALLBACK}
        self._symbol_to_indices: dict[str, tuple[str, ...]] = {}
        self._rebuild_reverse_index()

        self._as_of_date: str | None = None
        self._updated_at_iso: str | None = None
        self._loaded_at_mono: float = 0.0
        self._is_stale: bool = True
        self._using_fallback: bool = True

        self._refresh_lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._loop_task: asyncio.Task[None] | None = None

    def _rebuild_reverse_index(self) -> None:
        rev: dict[str, list[str]] = {}
        for idx_code in PARTICIPATION_INDICES:
            members = self._indices.get(idx_code)
            if not members:
                continue
            for sym in members:
                rev.setdefault(sym, []).append(idx_code)
        self._symbol_to_indices = {sym: tuple(codes) for sym, codes in rev.items()}

    @property
    def is_stale(self) -> bool:
        if self._is_stale or self._using_fallback:
            return True
        return self.is_expired()

    @property
    def using_fallback(self) -> bool:
        return self._using_fallback

    @property
    def updated_at(self) -> str | None:
        return self._updated_at_iso

    @property
    def as_of_date(self) -> str | None:
        return self._as_of_date

    @property
    def total_symbols(self) -> int:
        return len(self._symbol_to_indices)

    def is_expired(self) -> bool:
        if self._using_fallback or not self._updated_at_iso:
            return True
        dt = _parse_iso_utc(self._updated_at_iso)
        if dt is None:
            return True
        age_sec = (datetime.now(timezone.utc) - dt).total_seconds()
        return age_sec >= self.ttl_sec

    def is_participation_stock(self, symbol: str | None) -> bool:
        """Verilen BIST sembolunun (ASELS.IS veya ASELS) katilim endekslerinde olup olmadigini doner."""
        norm = normalize_bist_symbol(symbol)
        if not norm:
            return False
        return norm in self._symbol_to_indices

    def get_participation_indices(self, symbol: str | None) -> list[str]:
        """Verilen BIST sembolunun dahil oldugu katilim endeks kodlarini (orn. ['XKTUM', 'XK030']) doner."""
        norm = normalize_bist_symbol(symbol)
        if not norm:
            return []
        return list(self._symbol_to_indices.get(norm, ()))

    def set_constituents_for_test(
        self,
        indices: dict[str, set[str] | frozenset[str]],
        *,
        as_of_date: str | None = None,
        updated_at: str | None = None,
        is_stale: bool = False,
    ) -> None:
        normalized: dict[str, frozenset[str]] = {}
        for idx_code, syms in indices.items():
            code = idx_code.strip().upper()
            if code in PARTICIPATION_INDEX_SET:
                norm_syms = frozenset(normalize_bist_symbol(s) for s in syms if normalize_bist_symbol(s))
                if norm_syms:
                    normalized[code] = norm_syms
        self._indices = normalized
        self._rebuild_reverse_index()
        self._as_of_date = as_of_date
        self._updated_at_iso = updated_at or utc_now_iso()
        self._loaded_at_mono = time.monotonic()
        self._using_fallback = False
        self._is_stale = is_stale

    async def load_from_db(self) -> int:
        """SQLite bist_index_constituents tablosunu 0 ag istegiyle bellege yukler."""
        try:
            rows = await self.db.fetchall(
                "SELECT index_code, symbol, as_of_date, updated_at FROM bist_index_constituents"
            )
        except Exception as exc:
            logger.debug("BIST participation DB load skipped: %s", exc)
            return 0

        if not rows:
            # SQLite bos -> statik fallback korunur, is_stale=True
            return 0

        buckets: dict[str, set[str]] = {}
        latest_updated: str | None = None
        as_of_date: str | None = None

        for r in rows:
            idx_code = str(r["index_code"]).strip().upper()
            if idx_code not in PARTICIPATION_INDEX_SET:
                continue
            sym = normalize_bist_symbol(str(r["symbol"]))
            if not sym:
                continue
            buckets.setdefault(idx_code, set()).add(sym)
            upd = str(r.get("updated_at") or "")
            if upd and (latest_updated is None or upd > latest_updated):
                latest_updated = upd
            if as_of_date is None and r.get("as_of_date"):
                as_of_date = str(r["as_of_date"])

        if not buckets:
            return 0

        self._indices = {code: frozenset(syms) for code, syms in buckets.items()}
        self._rebuild_reverse_index()
        self._as_of_date = as_of_date
        self._updated_at_iso = latest_updated or utc_now_iso()
        self._loaded_at_mono = time.monotonic()
        self._using_fallback = False
        self._is_stale = False
        logger.info(
            "BIST participation constituents loaded from SQLite: %d unique symbols across %d indices",
            len(self._symbol_to_indices),
            len(self._indices),
        )
        return len(self._symbol_to_indices)

    async def _fetch_csv_text(self) -> str | None:
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; QuantPaperTerminal/1.0)",
            "Accept": "text/csv,text/plain,*/*",
        }
        async with httpx.AsyncClient(timeout=15.0, verify=True, follow_redirects=True, headers=headers) as client:
            resp = await client.get(BIST_INDEX_CSV_URL)
            if resp.status_code != 200:
                logger.warning("BIST participation CSV HTTP status=%d", resp.status_code)
                return None
            return resp.content.decode("utf-8-sig", errors="replace")

    async def _persist_to_db(
        self,
        indices: dict[str, frozenset[str]],
        as_of_date: str | None,
        updated_at: str,
    ) -> None:
        rows: list[tuple[str, str, str | None, str]] = []
        for idx_code, syms in indices.items():
            for sym in sorted(syms):
                rows.append((idx_code, sym, as_of_date, updated_at))
        if not rows:
            return
        async with self.db.transaction() as conn:
            await conn.execute("DELETE FROM bist_index_constituents")
            await conn.executemany(
                """
                INSERT INTO bist_index_constituents (index_code, symbol, as_of_date, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                rows,
            )

    async def refresh_now(self, *, force: bool = False) -> dict[str, Any]:
        """Single-flight BIST katilim endeksi yenileme."""
        if not force and not self.is_expired():
            return {
                "status": "fresh",
                "count": self.total_symbols,
                "updated_at": self._updated_at_iso,
                "is_stale": self.is_stale,
            }

        async with self._refresh_lock:
            if not force and not self.is_expired():
                return {
                    "status": "fresh",
                    "count": self.total_symbols,
                    "updated_at": self._updated_at_iso,
                    "is_stale": self.is_stale,
                }

            try:
                csv_text = await self._fetch_csv_text()
                if csv_text:
                    parsed, as_of_date = parse_bist_index_csv(csv_text)
                    if parsed:
                        now_iso = utc_now_iso()
                        await self._persist_to_db(parsed, as_of_date, now_iso)
                        self._indices = parsed
                        self._rebuild_reverse_index()
                        self._as_of_date = as_of_date
                        self._updated_at_iso = now_iso
                        self._loaded_at_mono = time.monotonic()
                        self._using_fallback = False
                        self._is_stale = False
                        logger.info(
                            "BIST participation refreshed: %d unique symbols across %d indices",
                            self.total_symbols,
                            len(self._indices),
                        )
                        return {
                            "status": "refreshed",
                            "count": self.total_symbols,
                            "updated_at": self._updated_at_iso,
                            "is_stale": False,
                        }

                self._is_stale = True
                logger.warning("BIST participation refresh returned empty data; keeping existing set (stale=True)")
                return {
                    "status": "failed_kept_stale",
                    "count": self.total_symbols,
                    "updated_at": self._updated_at_iso,
                    "is_stale": True,
                }
            except Exception as exc:
                self._is_stale = True
                logger.warning("BIST participation refresh error: %s", exc)
                return {
                    "status": "error_kept_stale",
                    "count": self.total_symbols,
                    "updated_at": self._updated_at_iso,
                    "is_stale": True,
                }

    async def run_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                if self.is_expired():
                    await self.refresh_now(force=False)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("BIST participation periodic loop error: %s", exc)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=max(300.0, self.ttl_sec),
                )
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._loop_task = asyncio.create_task(self.run_forever(), name="bist_participation_loop")
        return self._loop_task

    async def stop(self) -> None:
        self._stop_event.set()
        if self._loop_task is not None and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        self._loop_task = None
