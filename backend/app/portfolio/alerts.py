from __future__ import annotations

import asyncio
import logging
import math
import re
from typing import Any

from app.config import Settings
from app.db.database import Database, utc_now_iso
from app.errors import AppError
from app.market.store import MarketStore
from app.market.technical_feed import TechnicalFeedService
from app.market.tefas_feed import TefasFeedClient
from app.market.yahoo_feed import YahooFeedClient

logger = logging.getLogger(__name__)

VALID_CONDITIONS: frozenset[str] = frozenset(
    {
        "PRICE_ABOVE",
        "PRICE_BELOW",
        "TECH_STRONG_BUY",
        "TECH_STRONG_SELL",
    }
)
PRICE_CONDITIONS: frozenset[str] = frozenset({"PRICE_ABOVE", "PRICE_BELOW"})
TECH_CONDITIONS: frozenset[str] = frozenset({"TECH_STRONG_BUY", "TECH_STRONG_SELL"})

MAX_ACTIVE_ALERTS = 50
MAX_NOTE_LEN = 120
EVAL_INTERVAL_SEC = 15.0

_ALERT_SYMBOL_RE = re.compile(r"^[A-Z0-9]{1,12}([.=_-][A-Z0-9]{1,4})?$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")


def _sanitize_note(raw: str | None) -> str:
    if not raw or not isinstance(raw, str):
        return ""
    cleaned = _CONTROL_CHARS_RE.sub(" ", raw).strip()
    if len(cleaned) > MAX_NOTE_LEN:
        cleaned = cleaned[:MAX_NOTE_LEN].rstrip()
    return cleaned


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "symbol": str(row["symbol"]),
        "condition": str(row["condition"]),
        "target_value": float(row["target_value"]) if row["target_value"] is not None else None,
        "status": str(row["status"]),
        "triggered_at": row["triggered_at"],
        "triggered_price": float(row["triggered_price"]) if row["triggered_price"] is not None else None,
        "note": str(row["note"] or ""),
        "created_at": str(row["created_at"]),
    }


class AlertService:
    """Pure-Python SQLite price & cached technical signal alert service (zero extra HTTP storms)."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        market_store: MarketStore,
        yahoo_feed: YahooFeedClient,
        technical_service: TechnicalFeedService,
        tefas_feed: TefasFeedClient | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.market_store = market_store
        self.yahoo_feed = yahoo_feed
        self.technical_service = technical_service
        self.tefas_feed = tefas_feed

        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def _resolve_current_price(self, symbol: str) -> float | None:
        sym = symbol.upper().strip()
        if sym == "XAUUSD":
            val = self.market_store.xau_usd
            return float(val) if val > 0 else None
        if sym == "XAUTRY_GR":
            val = self.market_store.xau_try_gram
            return float(val) if val > 0 else None

        ms = self.market_store.get(sym)
        if ms is not None and ms.price > 0:
            return float(ms.price)

        yq = self.yahoo_feed.get_cached(sym)
        if yq is not None and yq.price_local > 0:
            return float(yq.price_local)

        if self.tefas_feed is not None:
            tq = self.tefas_feed.get_cached(sym)
            if tq is not None and tq.price_local > 0:
                return float(tq.price_local)

        return None

    def _resolve_cached_technical_signal(self, symbol: str) -> str | None:
        sym = symbol.upper().strip()
        cached = self.technical_service._cache.get((sym, "1d"))
        if cached is None:
            return None
        record = cached[1]
        if not isinstance(record, dict) or record.get("insufficient_data"):
            return None
        overall = record.get("overall")
        if not isinstance(overall, dict):
            return None
        sig = overall.get("signal")
        return str(sig).upper() if sig else None

    async def list_alerts(self, user_id: int = 1) -> dict[str, Any]:
        rows = await self.db.fetchall(
            """
            SELECT id, symbol, condition, target_value, status,
                   triggered_at, triggered_price, note, created_at
            FROM price_alerts
            WHERE user_id = ?
            ORDER BY
                CASE status
                    WHEN 'TRIGGERED' THEN 0
                    WHEN 'ACTIVE' THEN 1
                    ELSE 2
                END,
                id DESC
            """,
            (user_id,),
        )
        alerts = [_row_to_dict(r) for r in rows]
        active_count = sum(1 for a in alerts if a["status"] == "ACTIVE")
        triggered_count = sum(1 for a in alerts if a["status"] == "TRIGGERED")
        return {
            "alerts": alerts,
            "active_count": active_count,
            "triggered_count": triggered_count,
        }

    async def create_alert(
        self,
        symbol: str,
        condition: str,
        target_value: float | None = None,
        note: str = "",
        user_id: int = 1,
    ) -> dict[str, Any]:
        sym = (symbol or "").strip().upper()
        if not sym or not _ALERT_SYMBOL_RE.match(sym):
            raise AppError(
                "Geçersiz sembol formatı",
                status_code=400,
                code="INVALID_SYMBOL",
            )

        cond = (condition or "").strip().upper()
        if cond not in VALID_CONDITIONS:
            raise AppError(
                "Geçersiz alarm koşulu. Geçerli değerler: PRICE_ABOVE, PRICE_BELOW, TECH_STRONG_BUY, TECH_STRONG_SELL",
                status_code=400,
                code="INVALID_CONDITION",
            )

        clean_target: float | None = None
        if cond in PRICE_CONDITIONS:
            if (
                target_value is None
                or isinstance(target_value, bool)
                or not math.isfinite(float(target_value))
                or float(target_value) <= 0.0
            ):
                raise AppError(
                    "Fiyat alarmları için 0'dan büyük hedef değer zorunludur",
                    status_code=400,
                    code="INVALID_TARGET_VALUE",
                )
            clean_target = round(float(target_value), 6)
        else:
            clean_target = None

        clean_note = _sanitize_note(note)
        now = utc_now_iso()

        async with self.db.transaction() as conn:
            cnt_cur = await conn.execute(
                "SELECT COUNT(*) AS cnt FROM price_alerts WHERE user_id = ? AND status = 'ACTIVE'",
                (user_id,),
            )
            cnt_row = await cnt_cur.fetchone()
            active_cnt = int(cnt_row["cnt"]) if cnt_row is not None else 0
            if active_cnt >= MAX_ACTIVE_ALERTS:
                raise AppError(
                    f"Maksimum {MAX_ACTIVE_ALERTS} aktif alarm sınırına ulaşıldı",
                    status_code=400,
                    code="ALERT_LIMIT_REACHED",
                )

            cur = await conn.execute(
                """
                INSERT INTO price_alerts (user_id, symbol, condition, target_value, status, note, created_at)
                VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)
                """,
                (user_id, sym, cond, clean_target, clean_note, now),
            )
            alert_id = int(cur.lastrowid)

        row = await self.db.fetchone(
            """
            SELECT id, symbol, condition, target_value, status,
                   triggered_at, triggered_price, note, created_at
            FROM price_alerts WHERE id = ? AND user_id = ?
            """,
            (alert_id, user_id),
        )
        return _row_to_dict(row)

    async def delete_alert(self, alert_id: int, user_id: int = 1) -> dict[str, Any]:
        async with self.db.transaction() as conn:
            cur = await conn.execute(
                "DELETE FROM price_alerts WHERE id = ? AND user_id = ?",
                (alert_id, user_id),
            )
            if cur.rowcount == 0:
                raise AppError(
                    "Alarm bulunamadı",
                    status_code=404,
                    code="ALERT_NOT_FOUND",
                )
        return {"deleted": True, "id": alert_id}

    async def acknowledge_alert(self, alert_id: int, user_id: int = 1) -> dict[str, Any]:
        existing = await self.db.fetchone(
            """
            SELECT id, symbol, condition, target_value, status,
                   triggered_at, triggered_price, note, created_at
            FROM price_alerts WHERE id = ? AND user_id = ?
            """,
            (alert_id, user_id),
        )
        if existing is None:
            raise AppError(
                "Alarm bulunamadı",
                status_code=404,
                code="ALERT_NOT_FOUND",
            )

        if str(existing["status"]) == "TRIGGERED":
            async with self.db.transaction() as conn:
                await conn.execute(
                    "UPDATE price_alerts SET status = 'ACKNOWLEDGED' WHERE id = ? AND user_id = ? AND status = 'TRIGGERED'",
                    (alert_id, user_id),
                )
            updated = await self.db.fetchone(
                """
                SELECT id, symbol, condition, target_value, status,
                       triggered_at, triggered_price, note, created_at
                FROM price_alerts WHERE id = ? AND user_id = ?
                """,
                (alert_id, user_id),
            )
            return _row_to_dict(updated)

        return _row_to_dict(existing)

    async def evaluate_active_alerts(self) -> int:
        """Evaluate all ACTIVE alerts against in-memory prices and cached 1d technical signals."""
        rows = await self.db.fetchall(
            """
            SELECT id, symbol, condition, target_value
            FROM price_alerts
            WHERE status = 'ACTIVE'
            """
        )
        if not rows:
            return 0

        to_trigger: list[tuple[int, float | None]] = []
        for row in rows:
            alert_id = int(row["id"])
            sym = str(row["symbol"]).upper()
            cond = str(row["condition"]).upper()
            target = float(row["target_value"]) if row["target_value"] is not None else None

            price = self._resolve_current_price(sym)
            matched = False

            if cond == "PRICE_ABOVE":
                if price is not None and target is not None and price >= target:
                    matched = True
            elif cond == "PRICE_BELOW":
                if price is not None and target is not None and price <= target:
                    matched = True
            elif cond == "TECH_STRONG_BUY":
                if self._resolve_cached_technical_signal(sym) == "STRONG_BUY":
                    matched = True
            elif cond == "TECH_STRONG_SELL":
                if self._resolve_cached_technical_signal(sym) == "STRONG_SELL":
                    matched = True

            if matched:
                trig_price = round(price, 6) if price is not None else None
                to_trigger.append((alert_id, trig_price))

        if not to_trigger:
            return 0

        now = utc_now_iso()
        triggered_count = 0
        async with self.db.transaction() as conn:
            for alert_id, trig_price in to_trigger:
                cur = await conn.execute(
                    """
                    UPDATE price_alerts
                    SET status = 'TRIGGERED', triggered_at = ?, triggered_price = ?
                    WHERE id = ? AND status = 'ACTIVE'
                    """,
                    (now, trig_price, alert_id),
                )
                if cur.rowcount > 0:
                    triggered_count += 1
        return triggered_count

    async def _run_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.evaluate_active_alerts()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Alert evaluation loop error: %s", exc)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=EVAL_INTERVAL_SEC)
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None] | None:
        if not self.settings.enable_live_feeds:
            return None
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_forever(), name="alert_evaluation_loop")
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
