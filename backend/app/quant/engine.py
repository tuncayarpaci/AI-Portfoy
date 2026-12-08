from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from typing import Any, Literal

from app.db.database import Database, utc_now_iso
from app.errors import AppError, ConflictError, MarketUnavailableError, NotFoundError
from app.market.store import OPTION_SYMBOLS, MarketStore
from app.quant.pricing import evaluate_option_pricing

logger = logging.getLogger(__name__)


class OptionsEngine:
    """Digital option paper trading engine: manual orders, early close, TP/SL, settlement, auto-trade."""

    def __init__(self, db: Database, store: MarketStore) -> None:
        self.db = db
        self.store = store
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def _quote_for_symbol(
        self, symbol: str, settings_row: dict[str, Any], now_ms: int
    ) -> tuple[Any, Any]:
        sym = symbol.upper().strip()
        if sym not in OPTION_SYMBOLS:
            raise AppError(f"Desteklenmeyen opsiyon sembolü: {sym}", status_code=400, code="INVALID_SYMBOL")
        state = self.store.get(sym)
        if state is None or state.price <= 0:
            raise MarketUnavailableError(f"{sym} için canlı fiyat verisi henüz hazır değil")
        state.ensure_window(now_ms)
        tau_sec = max(0.0, (state.window_end_ms - now_ms) / 1000.0)
        q = evaluate_option_pricing(
            spot=state.price,
            strike=state.strike_price or state.price,
            tau_sec=tau_sec,
            sigma_annual=state.sigma_annual(),
            obi=state.obi,
            cvd_1m_usd=state.cvd_1m_usd(now_ms),
            momentum_15s_bps=state.momentum_15s_bps(now_ms),
            spot_spread_pct=state.spot_spread_pct,
            min_edge_bps=float(settings_row["min_edge_bps"]),
            bankroll_usd=float(settings_row["cash_usd"]),
            kelly_fraction=float(settings_row["kelly_fraction"]),
            max_stake_usd=float(settings_row["max_window_risk_usd"]),
        )
        return state, q

    async def place_order(
        self,
        symbol: str,
        side: Literal["UP", "DOWN"],
        stake_usd: float | None = None,
        use_kelly: bool = False,
        is_auto: bool = False,
        now_ms: int | None = None,
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        pf_row = await self.db.get_portfolio(pid)
        settings_row = dict(await self.db.get_settings(user_id=1))
        settings_row["cash_usd"] = float(pf_row["cash_usd"])
        state, q = self._quote_for_symbol(symbol, settings_row, ts)

        tau_sec = max(0.0, (state.window_end_ms - ts) / 1000.0)
        if tau_sec < 30.0:
            raise AppError(
                "15dk pencerenin son 30 saniyesinde yeni opsiyon emri açılamaz",
                status_code=400,
                code="WINDOW_CLOSING",
            )

        ask_price = q.clob.up_ask if side == "UP" else q.clob.dn_ask
        if use_kelly:
            stake = q.kelly_stake_usd
            if stake <= 0:
                stake = float(settings_row["default_trade_usd"])
        elif stake_usd is not None:
            stake = round(float(stake_usd), 2)
        else:
            stake = round(float(settings_row["default_trade_usd"]), 2)

        if stake <= 0:
            raise AppError("İşlem tutarı pozitif olmalıdır", status_code=400, code="INVALID_STAKE")

        quantity = round(stake / ask_price, 6)
        now_iso = utc_now_iso()

        try:
            async with self.db.transaction() as conn:
                if is_auto:
                    open_cnt_row = await (
                        await conn.execute(
                            "SELECT COUNT(*) AS cnt FROM option_positions WHERE portfolio_id = ? AND status = 'OPEN'",
                            (pid,),
                        )
                    ).fetchone()
                    if int(open_cnt_row["cnt"]) >= int(settings_row["max_open_positions"]):
                        raise ConflictError("Maksimum açık pozisyon limitine ulaşıldı")

                    risk_row = await (
                        await conn.execute(
                            """
                            SELECT COALESCE(SUM(stake_usd), 0.0) AS risk
                            FROM option_positions
                            WHERE portfolio_id = ? AND status = 'OPEN' AND window_end_ms = ?
                            """,
                            (pid, state.window_end_ms),
                        )
                    ).fetchone()
                    if float(risk_row["risk"]) + stake > float(settings_row["max_window_risk_usd"]) + 1e-9:
                        raise ConflictError("Pencere risk limiti aşıldı")

                cash_after = await self.db.debit_cash_in_tx(conn, stake, portfolio_id=pid)
                cur = await conn.execute(
                    """
                    INSERT INTO option_positions (
                        portfolio_id, symbol, side, status, is_auto, stake_usd, entry_price, quantity,
                        strike_price, window_start_ms, window_end_ms, tp_pct, sl_pct, opened_at
                    ) VALUES (?, ?, ?, 'OPEN', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        state.symbol,
                        side,
                        1 if is_auto else 0,
                        stake,
                        ask_price,
                        quantity,
                        state.strike_price,
                        state.window_start_ms,
                        state.window_end_ms,
                        float(settings_row["tp_pct"]),
                        float(settings_row["sl_pct"]),
                        now_iso,
                    ),
                )
                pos_id = int(cur.lastrowid)
                await conn.execute(
                    """
                    INSERT INTO trades (
                        portfolio_id, asset_type, symbol, action, side, currency, quantity,
                        price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                        close_reason, ref_id, created_at
                    ) VALUES (?, 'OPTION', ?, ?, ?, 'USD', ?, ?, 1.0, ?, 0.0, 0.0, NULL, ?, ?)
                    """,
                    (
                        pid,
                        state.symbol,
                        "AUTO_BUY" if is_auto else "BUY",
                        side,
                        quantity,
                        ask_price,
                        stake,
                        pos_id,
                        now_iso,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError("Bu pencerede aynı sembol için zaten otomatik işlem mevcut") from exc

        return {
            "position_id": pos_id,
            "symbol": state.symbol,
            "side": side,
            "is_auto": is_auto,
            "strike_price": round(state.strike_price, 4),
            "entry_price": ask_price,
            "quantity": quantity,
            "stake_usd": stake,
            "window_start_ms": state.window_start_ms,
            "window_end_ms": state.window_end_ms,
            "cash_after_usd": round(cash_after, 2),
        }

    async def close_position(
        self,
        position_id: int,
        close_reason: str = "MANUAL_EARLY",
        close_price_override: float | None = None,
        now_ms: int | None = None,
        portfolio_id: str | None = None,
    ) -> dict[str, Any]:
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        if portfolio_id is not None:
            pid = portfolio_id.upper()
            pos = await self.db.fetchone(
                "SELECT * FROM option_positions WHERE id = ? AND portfolio_id = ?",
                (position_id, pid),
            )
        else:
            pos = await self.db.fetchone(
                "SELECT * FROM option_positions WHERE id = ?",
                (position_id,),
            )
        if pos is None:
            raise NotFoundError(f"Opsiyon pozisyonu bulunamadı: #{position_id}")
        if pos["status"] != "OPEN":
            raise ConflictError(f"Opsiyon pozisyonu zaten kapalı: #{position_id}")

        pos_pid = str(pos["portfolio_id"]).upper()
        if close_price_override is not None:
            bid_price = round(float(close_price_override), 4)
        else:
            settings_row = await self.db.get_settings(user_id=1)
            _, q = self._quote_for_symbol(str(pos["symbol"]), settings_row, ts)
            bid_price = q.clob.up_bid if pos["side"] == "UP" else q.clob.dn_bid

        qty = float(pos["quantity"])
        stake = float(pos["stake_usd"])
        proceeds = round(qty * bid_price, 4)
        realized_pnl = round(proceeds - stake, 4)
        now_iso = utc_now_iso()

        async with self.db.transaction() as conn:
            cur = await conn.execute(
                """
                UPDATE option_positions
                SET status = 'CLOSED', close_price = ?, payout_usd = ?,
                    realized_pnl_usd = ?, close_reason = ?, closed_at = ?
                WHERE id = ? AND portfolio_id = ? AND status = 'OPEN'
                """,
                (bid_price, proceeds, realized_pnl, close_reason, now_iso, position_id, pos_pid),
            )
            if cur.rowcount != 1:
                raise ConflictError(f"Opsiyon pozisyonu zaten kapatılmış: #{position_id}")

            cash_after = await self.db.credit_cash_in_tx(conn, proceeds, portfolio_id=pos_pid)
            await conn.execute(
                """
                INSERT INTO trades (
                    portfolio_id, asset_type, symbol, action, side, currency, quantity,
                    price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                    close_reason, ref_id, created_at
                ) VALUES (?, 'OPTION', ?, 'CLOSE', ?, 'USD', ?, ?, 1.0, ?, 0.0, ?, ?, ?, ?)
                """,
                (
                    pos_pid,
                    pos["symbol"],
                    pos["side"],
                    qty,
                    bid_price,
                    proceeds,
                    realized_pnl,
                    close_reason,
                    position_id,
                    now_iso,
                ),
            )

        return {
            "position_id": position_id,
            "symbol": pos["symbol"],
            "side": pos["side"],
            "close_price": bid_price,
            "proceeds_usd": round(proceeds, 2),
            "realized_pnl_usd": round(realized_pnl, 2),
            "close_reason": close_reason,
            "cash_after_usd": round(cash_after, 2),
        }

    async def settle_expired_positions(self, now_ms: int | None = None) -> list[dict[str, Any]]:
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        expired = await self.db.fetchall(
            """
            SELECT * FROM option_positions
            WHERE status = 'OPEN' AND window_end_ms <= ?
            ORDER BY id ASC
            """,
            (ts,),
        )
        results: list[dict[str, Any]] = []
        now_iso = utc_now_iso()

        for pos in expired:
            sym = str(pos["symbol"])
            state = self.store.get(sym)
            spot_end = state.price if (state and state.price > 0) else float(pos["strike_price"])
            strike = float(pos["strike_price"])
            side = str(pos["side"])
            won = (spot_end >= strike) if side == "UP" else (spot_end < strike)

            settle_price = 1.0 if won else 0.0
            qty = float(pos["quantity"])
            stake = float(pos["stake_usd"])
            payout = round(qty * settle_price, 4)
            realized_pnl = round(payout - stake, 4)
            reason = "SETTLED_WIN" if won else "SETTLED_LOSS"

            pos_pid = str(pos["portfolio_id"]).upper()
            async with self.db.transaction() as conn:
                cur = await conn.execute(
                    """
                    UPDATE option_positions
                    SET status = 'SETTLED', close_price = ?, payout_usd = ?,
                        realized_pnl_usd = ?, close_reason = ?, closed_at = ?
                    WHERE id = ? AND status = 'OPEN'
                    """,
                    (settle_price, payout, realized_pnl, reason, now_iso, pos["id"]),
                )
                if cur.rowcount != 1:
                    continue
                if payout > 0:
                    await self.db.credit_cash_in_tx(conn, payout, portfolio_id=pos_pid)
                await conn.execute(
                    """
                    INSERT INTO trades (
                        portfolio_id, asset_type, symbol, action, side, currency, quantity,
                        price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                        close_reason, ref_id, created_at
                    ) VALUES (?, 'OPTION', ?, 'SETTLE', ?, 'USD', ?, ?, 1.0, ?, 0.0, ?, ?, ?, ?)
                    """,
                    (
                        pos_pid,
                        sym,
                        side,
                        qty,
                        settle_price,
                        payout,
                        realized_pnl,
                        reason,
                        pos["id"],
                        now_iso,
                    ),
                )
            results.append(
                {
                    "position_id": pos["id"],
                    "symbol": sym,
                    "side": side,
                    "won": won,
                    "payout_usd": round(payout, 2),
                    "realized_pnl_usd": round(realized_pnl, 2),
                    "close_reason": reason,
                }
            )
        return results

    async def check_tp_sl(self, now_ms: int | None = None) -> list[dict[str, Any]]:
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        open_rows = await self.db.fetchall(
            """
            SELECT * FROM option_positions
            WHERE status = 'OPEN' AND window_end_ms > ?
            ORDER BY id ASC
            """,
            (ts,),
        )
        if not open_rows:
            return []

        settings_row = await self.db.get_settings()
        closed: list[dict[str, Any]] = []
        for pos in open_rows:
            sym = str(pos["symbol"])
            state = self.store.get(sym)
            if state is None or state.price <= 0:
                continue
            _, q = self._quote_for_symbol(sym, settings_row, ts)
            bid = q.clob.up_bid if pos["side"] == "UP" else q.clob.dn_bid
            entry = float(pos["entry_price"])
            if entry <= 0:
                continue
            pnl_pct = ((bid - entry) / entry) * 100.0
            tp_pct = float(pos["tp_pct"])
            sl_pct = float(pos["sl_pct"])
            if pnl_pct >= tp_pct:
                res = await self.close_position(
                    int(pos["id"]), close_reason="TP_HIT", close_price_override=bid, now_ms=ts
                )
                closed.append(res)
            elif pnl_pct <= -sl_pct:
                res = await self.close_position(
                    int(pos["id"]), close_reason="SL_HIT", close_price_override=bid, now_ms=ts
                )
                closed.append(res)
        return closed

    async def evaluate_auto_trade(self, now_ms: int | None = None) -> list[dict[str, Any]]:
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        settings_row = await self.db.get_settings()
        if not int(settings_row["auto_trade_enabled"]):
            return []

        opened: list[dict[str, Any]] = []
        max_open = int(settings_row["max_open_positions"])
        max_window_risk = float(settings_row["max_window_risk_usd"])
        max_spread_pct = float(settings_row["max_spread_pct"])

        open_rows = await self.db.fetchall(
            "SELECT symbol, window_end_ms, stake_usd, is_auto FROM option_positions WHERE portfolio_id = 'USER' AND status = 'OPEN'"
        )
        open_count = len(open_rows)
        if open_count >= max_open:
            return []

        for sym in OPTION_SYMBOLS:
            if open_count >= max_open:
                break
            state = self.store.get(sym)
            if state is None or state.price <= 0:
                continue
            state.ensure_window(ts)
            tau_sec = max(0.0, (state.window_end_ms - ts) / 1000.0)
            if tau_sec < 45.0:
                continue

            # Only 1 auto trade per symbol per window
            already_auto = any(
                r["symbol"] == sym and int(r["window_end_ms"]) == state.window_end_ms and int(r["is_auto"]) == 1
                for r in open_rows
            )
            if already_auto:
                continue

            _, q = self._quote_for_symbol(sym, settings_row, ts)
            if q.signal == "NONE":
                continue
            if q.clob.spread_pct > max_spread_pct:
                continue

            window_risk_used = sum(
                float(r["stake_usd"]) for r in open_rows if int(r["window_end_ms"]) == state.window_end_ms
            )
            remaining_risk = max_window_risk - window_risk_used
            if remaining_risk < 1.0:
                continue

            stake = q.kelly_stake_usd if q.kelly_stake_usd >= 1.0 else float(settings_row["default_trade_usd"])
            stake = round(min(stake, remaining_risk, float(settings_row["cash_usd"])), 2)
            if stake < 1.0:
                continue

            try:
                res = await self.place_order(
                    symbol=sym,
                    side=q.signal,
                    stake_usd=stake,
                    use_kelly=False,
                    is_auto=True,
                    now_ms=ts,
                )
                opened.append(res)
                open_count += 1
                open_rows.append(
                    {
                        "symbol": sym,
                        "window_end_ms": state.window_end_ms,
                        "stake_usd": stake,
                        "is_auto": 1,
                    }
                )
            except (ConflictError, AppError) as exc:
                logger.debug("Auto-trade skipped for %s: %s", sym, exc.detail)

        return opened

    async def step_once(self, now_ms: int | None = None) -> None:
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        self.store.roll_windows(ts)
        await self.settle_expired_positions(ts)
        await self.check_tp_sl(ts)
        await self.evaluate_auto_trade(ts)

    async def run_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.step_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("OptionsEngine loop error: %s", exc)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._task = asyncio.create_task(self.run_forever(), name="quant_engine_loop")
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
