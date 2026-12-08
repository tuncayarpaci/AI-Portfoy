from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from typing import Any, Literal

from app.db.database import Database, utc_now_iso, utc_today_str
from app.errors import AppError, InsufficientFundsError, MarketUnavailableError, NotFoundError
from app.market.store import MarketStore

logger = logging.getLogger(__name__)


class InterestService:
    """USD and TRY money-market interest vault with daily compounding accrual."""

    def __init__(self, db: Database, store: MarketStore) -> None:
        self.db = db
        self.store = store
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def _fx_for_currency(self, currency: str) -> float:
        if currency == "USD":
            return 1.0
        fx = self.store.usd_try_rate
        if fx <= 0:
            raise MarketUnavailableError("TRY faiz kasası işlemi için canlı USDTTRY kuru hazır değil")
        return fx

    async def get_accounts(self, portfolio_id: str = "USER") -> dict[str, Any]:
        pid = portfolio_id.upper()
        fx = self.store.usd_try_rate
        rows = await self.db.fetchall(
            "SELECT * FROM interest_accounts WHERE portfolio_id = ? ORDER BY currency DESC",
            (pid,),
        )
        accounts: list[dict[str, Any]] = []
        for r in rows:
            curr = str(r["currency"])
            principal = float(r["principal_local"])
            accrued = float(r["accrued_interest_local"])
            total_local = principal + accrued
            rate = float(r["annual_rate_pct"])
            daily_yield_local = total_local * (rate / 100.0 / 365.0)
            if curr == "TRY":
                total_usd = (total_local / fx) if fx > 0 else 0.0
            else:
                total_usd = total_local
            accounts.append(
                {
                    "portfolio_id": pid,
                    "currency": curr,
                    "principal_local": round(principal, 4),
                    "accrued_interest_local": round(accrued, 4),
                    "total_local": round(total_local, 4),
                    "total_usd": round(total_usd, 2),
                    "annual_rate_pct": round(rate, 2),
                    "daily_yield_local": round(daily_yield_local, 4),
                    "last_accrual_date": r["last_accrual_date"],
                    "updated_at": r["updated_at"],
                }
            )

        ledger = await self.db.fetchall(
            """
            SELECT id, portfolio_id, currency, entry_type, amount_local, amount_usd, fx_rate,
                   rate_pct, accrual_date, is_simulated, note, created_at
            FROM interest_ledger
            WHERE portfolio_id = ?
            ORDER BY id DESC
            LIMIT 25
            """,
            (pid,),
        )
        return {
            "portfolio_id": pid,
            "usd_try_rate": round(fx, 4),
            "accounts": accounts,
            "recent_ledger": ledger,
        }

    async def deposit(
        self,
        currency: Literal["USD", "TRY"],
        amount_usd: float,
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        curr = currency.upper()
        fx = self._fx_for_currency(curr)
        amt_usd = round(float(amount_usd), 4)
        amt_local = round(amt_usd * fx, 4)
        now_iso = utc_now_iso()

        async with self.db.transaction() as conn:
            cash_after = await self.db.debit_cash_in_tx(conn, amt_usd, portfolio_id=pid)
            cur = await conn.execute(
                """
                UPDATE interest_accounts
                SET principal_local = ROUND(principal_local + ?, 6), updated_at = ?
                WHERE portfolio_id = ? AND currency = ?
                """,
                (amt_local, now_iso, pid, curr),
            )
            if cur.rowcount != 1:
                raise NotFoundError(f"Faiz kasası bulunamadı: {pid}/{curr}")

            l_cur = await conn.execute(
                """
                INSERT INTO interest_ledger (
                    portfolio_id, currency, entry_type, amount_local, amount_usd, fx_rate,
                    rate_pct, accrual_date, is_simulated, note, created_at
                ) VALUES (?, ?, 'DEPOSIT', ?, ?, ?, NULL, ?, 0, 'Kasaya yatırım', ?)
                """,
                (pid, curr, amt_local, amt_usd, fx, utc_today_str(), now_iso),
            )
            ledger_id = int(l_cur.lastrowid)
            await conn.execute(
                """
                INSERT INTO trades (
                    portfolio_id, asset_type, symbol, action, side, currency, quantity,
                    price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                    close_reason, ref_id, created_at
                ) VALUES (?, 'INTEREST', ?, 'DEPOSIT', 'LONG', ?, ?, 1.0, ?, ?, 0.0, 0.0, NULL, ?, ?)
                """,
                (pid, f"VAULT_{curr}", curr, amt_local, fx, amt_usd, ledger_id, now_iso),
            )

        return {
            "portfolio_id": pid,
            "currency": curr,
            "deposited_usd": round(amt_usd, 2),
            "deposited_local": round(amt_local, 2),
            "fx_rate": round(fx, 4),
            "cash_after_usd": round(cash_after, 2),
        }

    async def withdraw(
        self,
        currency: Literal["USD", "TRY"],
        amount_local: float | None = None,
        amount_usd: float | None = None,
        withdraw_all: bool = False,
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        curr = currency.upper()
        fx = self._fx_for_currency(curr)
        now_iso = utc_now_iso()

        async with self.db.transaction() as conn:
            acc = await (
                await conn.execute(
                    "SELECT * FROM interest_accounts WHERE portfolio_id = ? AND currency = ?",
                    (pid, curr),
                )
            ).fetchone()
            if acc is None:
                raise NotFoundError(f"Faiz kasası bulunamadı: {pid}/{curr}")

            principal = float(acc["principal_local"])
            accrued = float(acc["accrued_interest_local"])
            total_local = principal + accrued

            if total_local <= 0:
                raise InsufficientFundsError(f"{curr} faiz kasasında çekilebilir bakiye yok ({pid})")

            if withdraw_all:
                w_local = total_local
            elif amount_local is not None:
                w_local = round(float(amount_local), 6)
            else:
                w_local = round(float(amount_usd or 0.0) * fx, 6)

            if w_local <= 0:
                raise AppError("Çekim tutarı pozitif olmalıdır", status_code=400, code="INVALID_AMOUNT")
            if w_local > total_local + 1e-6:
                raise InsufficientFundsError(
                    f"Yetersiz kasa bakiyesi: istenen {w_local:.2f} {curr}, mevcut {total_local:.2f} {curr}"
                )

            w_local = min(w_local, total_local)
            from_accrued = min(accrued, w_local)
            from_principal = max(0.0, w_local - from_accrued)
            new_accrued = round(max(0.0, accrued - from_accrued), 6)
            new_principal = round(max(0.0, principal - from_principal), 6)

            w_usd = round(w_local / fx, 6)

            await conn.execute(
                """
                UPDATE interest_accounts
                SET principal_local = ?, accrued_interest_local = ?, updated_at = ?
                WHERE portfolio_id = ? AND currency = ?
                """,
                (new_principal, new_accrued, now_iso, pid, curr),
            )
            cash_after = await self.db.credit_cash_in_tx(conn, w_usd, portfolio_id=pid)
            l_cur = await conn.execute(
                """
                INSERT INTO interest_ledger (
                    portfolio_id, currency, entry_type, amount_local, amount_usd, fx_rate,
                    rate_pct, accrual_date, is_simulated, note, created_at
                ) VALUES (?, ?, 'WITHDRAW', ?, ?, ?, NULL, ?, 0, 'Kasadan çekim', ?)
                """,
                (pid, curr, round(w_local, 4), round(w_usd, 4), fx, utc_today_str(), now_iso),
            )
            ledger_id = int(l_cur.lastrowid)
            await conn.execute(
                """
                INSERT INTO trades (
                    portfolio_id, asset_type, symbol, action, side, currency, quantity,
                    price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                    close_reason, ref_id, created_at
                ) VALUES (?, 'INTEREST', ?, 'WITHDRAW', 'LONG', ?, ?, 1.0, ?, ?, 0.0, 0.0, NULL, ?, ?)
                """,
                (pid, f"VAULT_{curr}", curr, round(w_local, 4), fx, round(w_usd, 4), ledger_id, now_iso),
            )

        return {
            "portfolio_id": pid,
            "currency": curr,
            "withdrawn_local": round(w_local, 2),
            "withdrawn_usd": round(w_usd, 2),
            "fx_rate": round(fx, 4),
            "cash_after_usd": round(cash_after, 2),
        }

    async def update_rate(
        self,
        currency: Literal["USD", "TRY"],
        annual_rate_pct: float,
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        curr = currency.upper()
        now_iso = utc_now_iso()
        async with self.db.transaction() as conn:
            cur = await conn.execute(
                """
                UPDATE interest_accounts
                SET annual_rate_pct = ?, updated_at = ?
                WHERE portfolio_id = ? AND currency = ?
                """,
                (round(float(annual_rate_pct), 4), now_iso, pid, curr),
            )
            if cur.rowcount != 1:
                raise NotFoundError(f"Faiz kasası bulunamadı: {pid}/{curr}")
        return {
            "portfolio_id": pid,
            "currency": curr,
            "annual_rate_pct": round(float(annual_rate_pct), 2),
            "updated_at": now_iso,
        }

    async def accrue_days(
        self,
        days: int = 1,
        is_simulated: bool = True,
        accrual_date_override: str | None = None,
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        now_iso = utc_now_iso()
        today = accrual_date_override or utc_today_str()
        total_accrued_usd = 0.0
        entries_created = 0

        async with self.db.transaction() as conn:
            rows = await (
                await conn.execute(
                    "SELECT * FROM interest_accounts WHERE portfolio_id = ? ORDER BY currency DESC",
                    (pid,),
                )
            ).fetchall()
            for r in rows:
                curr = str(r["currency"])
                principal = float(r["principal_local"])
                accrued = float(r["accrued_interest_local"])
                rate = float(r["annual_rate_pct"])
                if (principal + accrued) <= 0 or rate <= 0:
                    continue

                fx = 1.0 if curr == "USD" else (self.store.usd_try_rate or 1.0)
                if curr == "TRY" and self.store.usd_try_rate <= 0:
                    continue

                running_accrued = accrued
                accrued_delta_local = 0.0
                for _ in range(days):
                    base = principal + running_accrued
                    daily_int = base * (rate / 100.0 / 365.0)
                    running_accrued += daily_int
                    accrued_delta_local += daily_int

                if accrued_delta_local <= 0:
                    continue

                accrued_delta_local = round(accrued_delta_local, 6)
                accrued_delta_usd = round(accrued_delta_local / fx, 6)

                if not is_simulated:
                    # Guard against duplicate automatic accrual on the same UTC date
                    dup = await (
                        await conn.execute(
                            """
                            SELECT id FROM interest_ledger
                            WHERE portfolio_id = ? AND currency = ? AND entry_type = 'ACCRUAL'
                              AND is_simulated = 0 AND accrual_date = ?
                            """,
                            (pid, curr, today),
                        )
                    ).fetchone()
                    if dup is not None:
                        continue

                await conn.execute(
                    """
                    UPDATE interest_accounts
                    SET accrued_interest_local = ROUND(accrued_interest_local + ?, 6),
                        last_accrual_date = ?, updated_at = ?
                    WHERE portfolio_id = ? AND currency = ?
                    """,
                    (accrued_delta_local, today, now_iso, pid, curr),
                )
                l_cur = await conn.execute(
                    """
                    INSERT INTO interest_ledger (
                        portfolio_id, currency, entry_type, amount_local, amount_usd, fx_rate,
                        rate_pct, accrual_date, is_simulated, note, created_at
                    ) VALUES (?, ?, 'ACCRUAL', ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        curr,
                        accrued_delta_local,
                        accrued_delta_usd,
                        fx,
                        rate,
                        today,
                        1 if is_simulated else 0,
                        f"+{days} gün tahakkuk" if is_simulated else "Günlük otomatik tahakkuk",
                        now_iso,
                    ),
                )
                ledger_id = int(l_cur.lastrowid)
                await conn.execute(
                    """
                    INSERT INTO trades (
                        portfolio_id, asset_type, symbol, action, side, currency, quantity,
                        price_local, fx_rate, gross_usd, fee_usd, realized_pnl_usd,
                        close_reason, ref_id, created_at
                    ) VALUES (?, 'INTEREST', ?, 'ACCRUAL', 'LONG', ?, ?, 1.0, ?, ?, 0.0, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        f"VAULT_{curr}",
                        curr,
                        accrued_delta_local,
                        fx,
                        accrued_delta_usd,
                        accrued_delta_usd,
                        "SIMULATED_ACCRUAL" if is_simulated else "DAILY_ACCRUAL",
                        ledger_id,
                        now_iso,
                    ),
                )
                total_accrued_usd += accrued_delta_usd
                entries_created += 1

        snapshot = await self.get_accounts(portfolio_id=pid)
        return {
            "portfolio_id": pid,
            "days_accrued": days,
            "entries_created": entries_created,
            "accrued_total_usd": round(total_accrued_usd, 4),
            "accounts": snapshot["accounts"],
        }

    async def accrue_missing_utc_days(self, portfolio_id: str | None = None) -> int:
        """Check last_accrual_date on each account and accrue any elapsed UTC days."""
        today = date.fromisoformat(utc_today_str())
        if portfolio_id:
            pids = [portfolio_id.upper()]
        else:
            pf_rows = await self.db.fetchall(
                """
                SELECT p.id
                FROM portfolios p
                JOIN users u ON u.id = p.user_id
                WHERE u.status = 'active'
                ORDER BY p.user_id ASC, p.slot DESC
                """
            )
            pids = [str(r["id"]) for r in pf_rows] or ["USER", "AI"]
        total_entries = 0
        for pid in pids:
            rows = await self.db.fetchall(
                """
                SELECT currency, last_accrual_date, principal_local, accrued_interest_local
                FROM interest_accounts
                WHERE portfolio_id = ?
                """,
                (pid,),
            )
            for r in rows:
                if (float(r["principal_local"]) + float(r["accrued_interest_local"])) <= 0:
                    continue
                last_str = r["last_accrual_date"]
                if not last_str:
                    continue
                try:
                    last_d = date.fromisoformat(str(last_str))
                except ValueError:
                    continue
                delta_days = (today - last_d).days
                if delta_days > 0:
                    for offset in range(1, min(delta_days, 30) + 1):
                        d_str = (last_d + timedelta(days=offset)).isoformat()
                        res = await self.accrue_days(
                            days=1,
                            is_simulated=False,
                            accrual_date_override=d_str,
                            portfolio_id=pid,
                        )
                        total_entries += int(res["entries_created"])
        return total_entries

    async def run_forever(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.accrue_missing_utc_days()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Interest accrual loop error: %s", exc)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=3600.0)
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._task = asyncio.create_task(self.run_forever(), name="interest_accrual_loop")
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
