from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import math
import time
from datetime import datetime, timedelta, timezone
from decimal import ROUND_DOWN, Decimal
from typing import Any

from app.config import Settings
from app.db.database import Database, resolve_portfolio_id, utc_now_iso, utc_today_str
from app.errors import ConflictError, MarketUnavailableError
from app.market.store import TROY_OUNCE_GRAMS, MarketStore, current_window_bounds
from app.market.tefas_feed import TEFAS_CACHE_TTL_SEC, TefasFeedClient
from app.market.yahoo_feed import YahooFeedClient
from app.quant.pricing import evaluate_option_pricing

logger = logging.getLogger(__name__)

ISTANBUL = timezone(timedelta(hours=3))


def _istanbul_now() -> str:
    return datetime.now(ISTANBUL).isoformat(timespec="seconds")


def _required_price(value: float | None, symbol: str) -> float:
    if value is None or not math.isfinite(value) or value <= 0:
        raise MarketUnavailableError(f"Günlük sonuç için {symbol} fiyatının güncellenmesi bekleniyor.")
    return value


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_csv_cell(value: Any) -> Any:
    if isinstance(value, str) and value and value[0] in _CSV_FORMULA_PREFIXES:
        return f"'{value}"
    return value


class PortfolioSummaryService:
    """Unified multi-asset portfolio summary, positions, trade history, equity curve & CSV export."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        store: MarketStore,
        yahoo: YahooFeedClient,
        tefas: TefasFeedClient | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.store = store
        self.yahoo = yahoo
        self.tefas = tefas
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @staticmethod
    def _is_spot_dust(pos: dict[str, Any], mark_val_usd: float) -> bool:
        return float(pos["quantity"]) <= 1e-8 or mark_val_usd < 0.01

    async def _daily_catalog_price(self, symbol: str) -> float:
        # İzleme listesi dışındaki fonları yalnız katalog yeniler. Eski bir fiyat
        # yeni katalog taramasında korunabildiği için iki tarihi de denetle.
        now = datetime.fromisoformat(_istanbul_now())
        previous = now.date() - timedelta(days=1)
        while previous.weekday() >= 5:
            previous -= timedelta(days=1)
        row = await self.db.fetchone(
            """
            SELECT price_try FROM tefas_fund_catalog
            WHERE symbol = ? AND date(price_date) BETWEEN ? AND ?
            AND unixepoch(?) - unixepoch(updated_at) BETWEEN 0 AND ?
            AND typeof(price_try) IN ('real', 'integer')
            """,
            (symbol, previous.isoformat(), now.date().isoformat(), now.isoformat(),
             self.settings.tefas_catalog_ttl_sec),
        )
        return _required_price(row["price_try"] if row else None, symbol)

    async def _spot_mark_price_usd(
        self, pos: dict[str, Any], *, require_quote: bool = False,
    ) -> tuple[float, float]:
        """Return (mark_price_local, mark_value_usd) for a spot position."""
        sym = str(pos["symbol"])
        qty = float(pos["quantity"])
        fx = self.store.usd_try_rate
        if require_quote and pos["currency"] == "TRY":
            _required_price(fx, "USD/TRY")
        fx = fx or float(pos["entry_fx_rate"]) or 1.0

        if sym == "XAUUSD":
            if require_quote:
                _required_price(self.store.xau_usd, sym)
            p = self.store.xau_usd or float(pos["avg_cost_local"])
            return p, qty * p
        if sym == "XAUTRY_GR":
            if require_quote:
                _required_price(self.store.xau_try_gram, sym)
            p_try = self.store.xau_try_gram or float(pos["avg_cost_local"])
            return p_try, (qty * p_try) / fx
        if pos.get("asset_type") == "CRYPTO_SPOT":
            st = self.store.get(sym)
            if require_quote:
                _required_price(st.price if st else None, sym)
            p = st.price if (st and st.price > 0) else float(pos["avg_cost_local"])
            return p, qty * p
        if pos.get("asset_type") == "TEFAS_FUND":
            tq = await self.tefas.get_quote(sym, allow_network=False) if self.tefas else None
            if require_quote:
                if tq and not tq.is_stale and time.monotonic() - tq.fetched_at_mono < TEFAS_CACHE_TTL_SEC:
                    p_try = _required_price(tq.price_local, sym)
                else:
                    p_try = await self._daily_catalog_price(sym)
                return p_try, (qty * p_try) / fx
            if tq and tq.price_local > 0:
                p_try = tq.price_local
            else:
                p_try = float(pos["avg_cost_local"])
                try:
                    cat_row = await self.db.fetchone(
                        "SELECT price_try FROM tefas_fund_catalog WHERE symbol = ?",
                        (sym,),
                    )
                    if cat_row and cat_row.get("price_try") and float(cat_row["price_try"]) > 0:
                        p_try = float(cat_row["price_try"])
                except Exception:
                    pass
            return p_try, (qty * p_try) / fx

        quote = await self.yahoo.get_quote(sym, allow_network=False)
        if require_quote:
            _required_price(quote.price_local if quote and not quote.is_stale else None, sym)
        p_local = quote.price_local if (quote and quote.price_local > 0) else float(pos["avg_cost_local"])
        if pos["currency"] == "TRY":
            return p_local, (qty * p_local) / fx
        return p_local, qty * p_local

    def _cached_sparkline(self, symbol: str, asset_type: str, max_points: int = 24) -> list[float]:
        """Return recent in-memory sparkline points without triggering any network request."""
        sym = (symbol or "").upper().strip()
        at = (asset_type or "").upper().strip()
        if not sym:
            return []

        if sym == "XAUUSD":
            paxg = self.store.get("PAXGUSDT")
            return list(paxg.sparkline)[-max_points:] if (paxg and paxg.sparkline) else []
        if sym == "XAUTRY_GR":
            paxg = self.store.get("PAXGUSDT")
            fx = self.store.usd_try_rate
            if paxg and paxg.sparkline and fx > 0:
                return [
                    round((p * fx) / TROY_OUNCE_GRAMS, 2)
                    for p in list(paxg.sparkline)[-max_points:]
                ]
            return []
        if at in ("OPTION", "CRYPTO_SPOT"):
            st = self.store.get(sym)
            return list(st.sparkline)[-max_points:] if (st and st.sparkline) else []
        if at == "TEFAS_FUND":
            tq = self.tefas.get_cached(sym) if self.tefas else None
            return list(tq.sparkline)[-max_points:] if (tq and tq.sparkline) else []

        yq = self.yahoo.get_cached(sym)
        return list(yq.sparkline)[-max_points:] if (yq and yq.sparkline) else []

    def _option_mark_bid(self, pos: dict[str, Any], settings_row: dict[str, Any], now_ms: int) -> float:
        sym = str(pos["symbol"])
        state = self.store.get(sym)
        if state is None or state.price <= 0:
            return float(pos["entry_price"])
        tau_sec = max(0.0, (int(pos["window_end_ms"]) - now_ms) / 1000.0)
        q = evaluate_option_pricing(
            spot=state.price,
            strike=float(pos["strike_price"]),
            tau_sec=tau_sec,
            sigma_annual=state.sigma_annual(),
            obi=state.obi,
            cvd_1m_usd=state.cvd_1m_usd(now_ms),
            momentum_15s_bps=state.momentum_15s_bps(now_ms),
            spot_spread_pct=state.spot_spread_pct,
            min_edge_bps=float(settings_row["min_edge_bps"]),
            bankroll_usd=float(settings_row["cash_usd"]),
            kelly_fraction=float(settings_row["kelly_fraction"]),
            max_stake_usd=float(settings_row["cash_usd"]),
        )
        return q.clob.up_bid if pos["side"] == "UP" else q.clob.dn_bid

    async def get_summary(
        self,
        portfolio_id: str = "USER",
        *,
        user_id: int | None = None,
        unrealized_by_symbol: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        raw_pid = portfolio_id.upper()
        if user_id is not None and raw_pid in ("USER", "AI"):
            pid = resolve_portfolio_id(user_id, raw_pid)
        else:
            pid = raw_pid
        now_ms = int(time.time() * 1000)
        settings_row = await self.db.get_settings(user_id=1)
        portfolio_row = await self.db.get_portfolio(pid)
        cash_usd = float(portfolio_row["cash_usd"])
        initial_balance = float(portfolio_row["initial_balance_usd"])
        fx = self.store.usd_try_rate
        # Günlük ölçüm eksikse kaydetme. Normal portföy görünümünün maliyet yedeği değişmez.
        daily = unrealized_by_symbol is not None

        # 1. Open options (mark-to-bid)
        open_options = await self.db.fetchall(
            "SELECT * FROM option_positions WHERE portfolio_id = ? AND status = 'OPEN'",
            (pid,),
        )
        options_val_usd = 0.0
        options_unrealized = 0.0
        _, cur_win_end_ms, _ = current_window_bounds(now_ms)
        window_risk_used = 0.0
        for pos in open_options:
            if daily:
                state = self.store.get(pos["symbol"])
                _required_price(state.price if state else None, pos["symbol"])
            bid = self._option_mark_bid(pos, settings_row, now_ms)
            val = float(pos["quantity"]) * bid
            options_val_usd += val
            options_unrealized += val - float(pos["stake_usd"])
            if unrealized_by_symbol is not None:
                sym = pos["symbol"]
                unrealized_by_symbol[sym] = unrealized_by_symbol.get(sym, 0.0) + val - float(pos["stake_usd"])
            if int(pos["window_end_ms"]) == cur_win_end_ms:
                window_risk_used += float(pos["stake_usd"])

        # 2. Spot positions
        spot_rows = await self.db.fetchall(
            "SELECT * FROM spot_positions WHERE portfolio_id = ?",
            (pid,),
        )
        gold_val_usd = 0.0
        crypto_spot_val_usd = 0.0
        commodities_val_usd = 0.0
        funds_val_usd = 0.0
        stocks_us_val_usd = 0.0
        stocks_bist_val_usd = 0.0
        stocks_world_val_usd = 0.0
        spot_unrealized = 0.0
        active_spot_count = 0
        for pos in spot_rows:
            _, val_usd = await self._spot_mark_price_usd(pos, require_quote=daily)
            if not self._is_spot_dust(pos, val_usd):
                active_spot_count += 1
            spot_unrealized += val_usd - float(pos["cost_basis_usd"])
            if unrealized_by_symbol is not None:
                sym = pos["symbol"]
                unrealized_by_symbol[sym] = unrealized_by_symbol.get(sym, 0.0) + val_usd - float(pos["cost_basis_usd"])
            at = pos["asset_type"]
            if at == "GOLD":
                gold_val_usd += val_usd
            elif at == "CRYPTO_SPOT":
                crypto_spot_val_usd += val_usd
            elif at == "COMMODITY":
                commodities_val_usd += val_usd
            elif at == "TEFAS_FUND":
                funds_val_usd += val_usd
            elif at == "US_STOCK":
                stocks_us_val_usd += val_usd
            elif at == "WORLD_STOCK":
                stocks_world_val_usd += val_usd
            else:
                stocks_bist_val_usd += val_usd

        # 3. Interest accounts
        interest_rows = await self.db.fetchall(
            "SELECT * FROM interest_accounts WHERE portfolio_id = ?",
            (pid,),
        )
        interest_val_usd = 0.0
        for acc in interest_rows:
            total_local = float(acc["principal_local"]) + float(acc["accrued_interest_local"])
            if acc["currency"] == "TRY":
                if daily and total_local:
                    _required_price(fx, "USD/TRY")
                interest_val_usd += (total_local / fx) if fx > 0 else 0.0
            else:
                interest_val_usd += total_local

        stocks_total_usd = stocks_us_val_usd + stocks_bist_val_usd + stocks_world_val_usd
        equity_usd = (
            cash_usd
            + options_val_usd
            + crypto_spot_val_usd
            + gold_val_usd
            + commodities_val_usd
            + funds_val_usd
            + stocks_total_usd
            + interest_val_usd
        )
        equity_try = equity_usd * fx if fx > 0 else 0.0
        total_return_usd = equity_usd - initial_balance
        total_return_pct = (total_return_usd / initial_balance) * 100.0 if initial_balance > 0 else 0.0

        # 4. Realized PnL & Win Rate
        pnl_row = await self.db.fetchone(
            "SELECT COALESCE(SUM(realized_pnl_usd), 0.0) AS total FROM trades WHERE portfolio_id = ?",
            (pid,),
        )
        realized_pnl_usd = float(pnl_row["total"]) if pnl_row else 0.0
        unrealized_pnl_usd = options_unrealized + spot_unrealized

        closed_opt = await self.db.fetchall(
            "SELECT realized_pnl_usd FROM option_positions WHERE portfolio_id = ? AND status IN ('CLOSED', 'SETTLED')",
            (pid,),
        )
        closed_spot = await self.db.fetchall(
            """
            SELECT realized_pnl_usd FROM trades
            WHERE portfolio_id = ?
              AND asset_type IN ('GOLD', 'US_STOCK', 'BIST_STOCK', 'CRYPTO_SPOT', 'WORLD_STOCK', 'COMMODITY', 'TEFAS_FUND')
              AND action = 'SELL'
            """,
            (pid,),
        )
        all_closed_pnls = [float(r["realized_pnl_usd"] or 0.0) for r in closed_opt] + [
            float(r["realized_pnl_usd"] or 0.0) for r in closed_spot
        ]
        wins = sum(1 for p in all_closed_pnls if p > 0)
        losses = sum(1 for p in all_closed_pnls if p <= 0)
        total_closed = len(all_closed_pnls)
        win_rate_pct = round((wins / total_closed) * 100.0, 2) if total_closed > 0 else 0.0

        def _pct(v: float) -> float:
            return round((v / equity_usd) * 100.0, 2) if equity_usd > 0 else 0.0

        allocation = [
            {"key": "cash", "label": "Nakit (USD)", "value_usd": round(cash_usd, 2), "pct": _pct(cash_usd)},
            {"key": "options", "label": "Kripto 15dk", "value_usd": round(options_val_usd, 2), "pct": _pct(options_val_usd)},
            {"key": "crypto_spot", "label": "Kripto Spot", "value_usd": round(crypto_spot_val_usd, 2), "pct": _pct(crypto_spot_val_usd)},
            {"key": "gold", "label": "Altın", "value_usd": round(gold_val_usd, 2), "pct": _pct(gold_val_usd)},
            {"key": "commodities", "label": "Emtia", "value_usd": round(commodities_val_usd, 2), "pct": _pct(commodities_val_usd)},
            {"key": "funds", "label": "TEFAS Fonları", "value_usd": round(funds_val_usd, 2), "pct": _pct(funds_val_usd)},
            {"key": "stocks_us", "label": "ABD Hisse", "value_usd": round(stocks_us_val_usd, 2), "pct": _pct(stocks_us_val_usd)},
            {"key": "stocks_bist", "label": "BIST Hisse", "value_usd": round(stocks_bist_val_usd, 2), "pct": _pct(stocks_bist_val_usd)},
            {"key": "stocks_world", "label": "Dünya ETF", "value_usd": round(stocks_world_val_usd, 2), "pct": _pct(stocks_world_val_usd)},
            {"key": "interest", "label": "Faiz Kasası", "value_usd": round(interest_val_usd, 2), "pct": _pct(interest_val_usd)},
        ]

        return {
            "portfolio_id": pid,
            "display_name": portfolio_row["display_name"],
            "equity_usd": round(equity_usd, 2),
            "equity_try": round(equity_try, 2),
            "cash_usd": round(cash_usd, 2),
            # Spot tutarları 4 haneyle işlenir. Görüntülenen sent yukarı yuvarlanabilir.
            "spot_cash_usd": float(Decimal(str(cash_usd)).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)),
            "initial_balance_usd": round(initial_balance, 2),
            "options_usd": round(options_val_usd, 2),
            "crypto_spot_usd": round(crypto_spot_val_usd, 2),
            "gold_usd": round(gold_val_usd, 2),
            "commodities_usd": round(commodities_val_usd, 2),
            "funds_usd": round(funds_val_usd, 2),
            "stocks_usd": round(stocks_total_usd, 2),
            "stocks_world_usd": round(stocks_world_val_usd, 2),
            "interest_usd": round(interest_val_usd, 2),
            "total_return_usd": round(total_return_usd, 2),
            "total_return_pct": round(total_return_pct, 2),
            "realized_pnl_usd": round(realized_pnl_usd, 2),
            "unrealized_pnl_usd": round(unrealized_pnl_usd, 2),
            "usd_try_rate": round(fx, 4),
            "spot_fee_pct": float(settings_row["spot_fee_pct"]),
            "win_rate": {
                "pct": win_rate_pct,
                "wins": wins,
                "losses": losses,
                "total_closed": total_closed,
                "open_count": len(open_options) + active_spot_count,
            },
            "allocation": allocation,
            "risk_shield": {
                "auto_trade_enabled": bool(settings_row["auto_trade_enabled"]),
                "open_positions": len(open_options),
                "max_open_positions": int(settings_row["max_open_positions"]),
                "window_risk_used_usd": round(window_risk_used, 2),
                "max_window_risk_usd": float(settings_row["max_window_risk_usd"]),
                "kelly_fraction": float(settings_row["kelly_fraction"]),
                "max_spread_pct": float(settings_row["max_spread_pct"]),
            },
        }

    async def get_daily(self, pid: str) -> dict[str, Any]:
        """İstanbul gününün ilk ölçümünden beri, eklenen sermaye hariç net değişim."""
        for _ in range(3):
            now = _istanbul_now()
            version = self.db.conn.total_changes
            marks: dict[str, float] = {}
            summary = await self.get_summary(pid, unrealized_by_symbol=marks)
            total = summary["total_return_usd"]
            async with self.db.transaction() as conn:
                # Ölçüm esnasında alım, satım veya sıfırlama olduysa karışık veri saklama.
                if conn.total_changes != version or _istanbul_now()[:10] != now[:10]:
                    continue
                opening = await (await conn.execute(
                    "SELECT * FROM daily_openings WHERE portfolio_id = ?", (pid,)
                )).fetchone()
                if not opening or opening["since"][:10] != now[:10]:
                    # Aynı saniye içinde gerçekleşen işlemleri de ayırmak için son işlem kimliği.
                    await conn.execute(
                        """
                        INSERT OR REPLACE INTO daily_openings
                            (portfolio_id, since, total_return_usd, unrealized_json, last_trade_id)
                        VALUES (?, ?, ?, ?, (SELECT COALESCE(MAX(id), 0) FROM trades))
                        """,
                        (pid, now, total, json.dumps(marks)),
                    )
                    return {"since": now, "pnl_usd": 0.0, "other_usd": 0.0, "contributions": []}
                trades = await (await conn.execute(
                    """
                    SELECT symbol, SUM(realized_pnl_usd) AS realized
                    FROM trades WHERE portfolio_id = ? AND id > ? AND asset_type != 'INTEREST'
                    GROUP BY symbol
                    """,
                    (pid, opening["last_trade_id"]),
                )).fetchall()
            break
        else:
            raise ConflictError("Portföy güncelleniyor. Lütfen tekrar deneyin.")

        # Kapanan pozisyonun açılıştaki kârını bugün yeniden sayma.
        for symbol, value in json.loads(opening["unrealized_json"]).items():
            marks[symbol] = marks.get(symbol, 0.0) - value
        for trade in trades:
            symbol = trade["symbol"]
            marks[symbol] = marks.get(symbol, 0.0) + trade["realized"]
        contributions = [
            {"symbol": symbol, "pnl_usd": round(value, 2)}
            for symbol, value in marks.items() if round(value, 2)
        ]
        contributions.sort(key=lambda item: (-abs(item["pnl_usd"]), item["symbol"]))
        net = round(total - opening["total_return_usd"], 2)
        return {
            "since": opening["since"],
            "pnl_usd": net,
            "other_usd": round(net - sum(item["pnl_usd"] for item in contributions), 2),
            "contributions": contributions,
        }

    async def record_equity_snapshot(self, portfolio_id: str | None = None) -> dict[str, Any]:
        ts_ms = int(time.time() * 1000)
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
        results: dict[str, float] = {}
        summaries: dict[str, dict[str, Any]] = {}
        for pid in pids:
            summaries[pid] = await self.get_summary(portfolio_id=pid)

        async with self.db.transaction() as conn:
            for pid, summary in summaries.items():
                await conn.execute(
                    """
                    INSERT OR REPLACE INTO equity_snapshots (
                        portfolio_id, ts_ms, equity_usd, cash_usd, options_usd, gold_usd,
                        stocks_usd, interest_usd, crypto_usd, commodities_usd, funds_usd,
                        unrealized_pnl_usd, realized_pnl_usd
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        ts_ms,
                        summary["equity_usd"],
                        summary["cash_usd"],
                        summary["options_usd"],
                        summary["gold_usd"],
                        summary["stocks_usd"],
                        summary["interest_usd"],
                        summary["crypto_spot_usd"],
                        summary["commodities_usd"],
                        summary["funds_usd"],
                        summary["unrealized_pnl_usd"],
                        summary["realized_pnl_usd"],
                    ),
                )
                results[pid] = summary["equity_usd"]

        return {
            "ts_ms": ts_ms,
            "equity_usd": results.get("USER", next(iter(results.values()))),
            "portfolios": results,
        }

    async def get_equity_curve(
        self,
        range_str: str = "7d",
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        now_ms = int(time.time() * 1000)
        range_map = {
            "1d": 86_400_000,
            "7d": 7 * 86_400_000,
            "30d": 30 * 86_400_000,
        }
        delta = range_map.get(range_str.lower())
        if delta is not None:
            rows = await self.db.fetchall(
                "SELECT ts_ms, equity_usd FROM equity_snapshots WHERE portfolio_id = ? AND ts_ms >= ? ORDER BY ts_ms ASC",
                (pid, now_ms - delta),
            )
        else:
            rows = await self.db.fetchall(
                "SELECT ts_ms, equity_usd FROM equity_snapshots WHERE portfolio_id = ? ORDER BY ts_ms ASC",
                (pid,),
            )

        points = [{"time": int(r["ts_ms"] // 1000), "value": round(float(r["equity_usd"]), 2)} for r in rows]
        if not points:
            summary = await self.get_summary(portfolio_id=pid)
            points = [{"time": int(now_ms // 1000), "value": summary["equity_usd"]}]

        return {"portfolio_id": pid, "range": range_str, "points": points}

    async def get_duel_equity_curve(
        self,
        range_str: str = "7d",
        *,
        user_id: int = 1,
    ) -> dict[str, Any]:
        now_ms = int(time.time() * 1000)
        range_map = {
            "1d": 86_400_000,
            "7d": 7 * 86_400_000,
            "30d": 30 * 86_400_000,
        }
        delta = range_map.get(range_str.lower())
        out: dict[str, list[dict[str, Any]]] = {"user": [], "ai": []}
        user_pid = resolve_portfolio_id(user_id, "USER")
        ai_pid = resolve_portfolio_id(user_id, "AI")
        for pid, key in ((user_pid, "user"), (ai_pid, "ai")):
            if delta is not None:
                rows = await self.db.fetchall(
                    "SELECT ts_ms, equity_usd FROM equity_snapshots WHERE portfolio_id = ? AND ts_ms >= ? ORDER BY ts_ms ASC",
                    (pid, now_ms - delta),
                )
            else:
                rows = await self.db.fetchall(
                    "SELECT ts_ms, equity_usd FROM equity_snapshots WHERE portfolio_id = ? ORDER BY ts_ms ASC",
                    (pid,),
                )
            pts = [{"ts_ms": int(r["ts_ms"]), "equity_usd": round(float(r["equity_usd"]), 2)} for r in rows]
            if not pts:
                summary = await self.get_summary(portfolio_id=pid)
                pts = [{"ts_ms": now_ms, "equity_usd": summary["equity_usd"]}]
            out[key] = pts
        return {"range": range_str, "user": out["user"], "ai": out["ai"]}

    async def get_positions(
        self,
        status: str = "open",
        asset_type: str = "all",
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        now_ms = int(time.time() * 1000)
        settings_row = await self.db.get_settings()
        st = status.lower()
        at = asset_type.upper()

        items: list[dict[str, Any]] = []

        if at in ("ALL", "OPTION"):
            if st == "open":
                opt_rows = await self.db.fetchall(
                    "SELECT * FROM option_positions WHERE portfolio_id = ? AND status = 'OPEN' ORDER BY id DESC",
                    (pid,),
                )
            elif st == "closed":
                opt_rows = await self.db.fetchall(
                    "SELECT * FROM option_positions WHERE portfolio_id = ? AND status IN ('CLOSED', 'SETTLED') ORDER BY id DESC LIMIT 200",
                    (pid,),
                )
            else:
                opt_rows = await self.db.fetchall(
                    "SELECT * FROM option_positions WHERE portfolio_id = ? ORDER BY id DESC LIMIT 200",
                    (pid,),
                )

            for r in opt_rows:
                is_open = r["status"] == "OPEN"
                mark_price = (
                    self._option_mark_bid(r, settings_row, now_ms)
                    if is_open
                    else float(r["close_price"] or 0.0)
                )
                market_val = round(float(r["quantity"]) * mark_price, 2)
                stake = float(r["stake_usd"])
                pnl_usd = round(market_val - stake, 2) if is_open else round(float(r["realized_pnl_usd"] or 0.0), 2)
                pnl_pct = round((pnl_usd / stake) * 100.0, 2) if stake > 0 else 0.0
                items.append(
                    {
                        "id": r["id"],
                        "portfolio_id": pid,
                        "asset_type": "OPTION",
                        "symbol": r["symbol"],
                        "side": r["side"],
                        "status": r["status"],
                        "is_auto": bool(r["is_auto"]),
                        "currency": "USD",
                        "quantity": round(float(r["quantity"]), 6),
                        "entry_price": round(float(r["entry_price"]), 4),
                        "mark_price": round(mark_price, 4),
                        "cost_basis_usd": round(stake, 2),
                        "market_value_usd": market_val,
                        "pnl_usd": pnl_usd,
                        "pnl_pct": pnl_pct,
                        "strike_price": round(float(r["strike_price"]), 4),
                        "window_end_ms": r["window_end_ms"],
                        "close_reason": r["close_reason"],
                        "opened_at": r["opened_at"],
                        "closed_at": r["closed_at"],
                        "sparkline": self._cached_sparkline(str(r["symbol"]), "OPTION"),
                    }
                )

        spot_types = ("GOLD", "US_STOCK", "BIST_STOCK", "CRYPTO_SPOT", "WORLD_STOCK", "COMMODITY", "TEFAS_FUND")
        if (at == "ALL" or at in spot_types) and st in ("open", "all"):
            if at == "ALL":
                spot_rows = await self.db.fetchall(
                    "SELECT * FROM spot_positions WHERE portfolio_id = ? ORDER BY id DESC",
                    (pid,),
                )
            else:
                spot_rows = await self.db.fetchall(
                    "SELECT * FROM spot_positions WHERE portfolio_id = ? AND asset_type = ? ORDER BY id DESC",
                    (pid, at),
                )
            for r in spot_rows:
                mark_local, mark_val_usd = await self._spot_mark_price_usd(r)
                if self._is_spot_dust(r, mark_val_usd):
                    continue
                cost_usd = float(r["cost_basis_usd"])
                pnl_usd = round(mark_val_usd - cost_usd, 2)
                pnl_pct = round((pnl_usd / cost_usd) * 100.0, 2) if cost_usd > 0 else 0.0
                items.append(
                    {
                        "id": r["id"],
                        "portfolio_id": pid,
                        "asset_type": r["asset_type"],
                        "symbol": r["symbol"],
                        "side": "LONG",
                        "status": "OPEN",
                        "is_auto": False,
                        "currency": r["currency"],
                        "quantity": round(float(r["quantity"]), 8),
                        "entry_price": round(float(r["avg_cost_local"]), 4),
                        "mark_price": round(mark_local, 4),
                        "cost_basis_usd": round(cost_usd, 2),
                        "market_value_usd": round(mark_val_usd, 2),
                        "pnl_usd": pnl_usd,
                        "pnl_pct": pnl_pct,
                        "strike_price": None,
                        "window_end_ms": None,
                        "close_reason": None,
                        "opened_at": r["opened_at"],
                        "closed_at": None,
                        "sparkline": self._cached_sparkline(str(r["symbol"]), str(r["asset_type"])),
                    }
                )

        return {"portfolio_id": pid, "status": status, "asset_type": asset_type, "positions": items}

    async def get_trades(
        self,
        asset_type: str = "all",
        limit: int = 200,
        offset: int = 0,
        portfolio_id: str = "USER",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        at = asset_type.upper()
        if at == "ALL":
            rows = await self.db.fetchall(
                "SELECT * FROM trades WHERE portfolio_id = ? ORDER BY id DESC LIMIT ? OFFSET ?",
                (pid, limit, offset),
            )
            cnt_row = await self.db.fetchone(
                "SELECT COUNT(*) AS total FROM trades WHERE portfolio_id = ?",
                (pid,),
            )
        else:
            rows = await self.db.fetchall(
                "SELECT * FROM trades WHERE portfolio_id = ? AND asset_type = ? ORDER BY id DESC LIMIT ? OFFSET ?",
                (pid, at, limit, offset),
            )
            cnt_row = await self.db.fetchone(
                "SELECT COUNT(*) AS total FROM trades WHERE portfolio_id = ? AND asset_type = ?",
                (pid, at),
            )

        return {
            "portfolio_id": pid,
            "total": int(cnt_row["total"]) if cnt_row else 0,
            "limit": limit,
            "offset": offset,
            "trades": rows,
        }

    async def build_trades_csv(
        self,
        asset_type: str = "all",
        portfolio_id: str = "USER",
    ) -> str:
        pid = portfolio_id.upper()
        at = asset_type.upper()
        if at == "ALL":
            rows = await self.db.fetchall(
                "SELECT * FROM trades WHERE portfolio_id = ? ORDER BY id DESC",
                (pid,),
            )
        else:
            rows = await self.db.fetchall(
                "SELECT * FROM trades WHERE portfolio_id = ? AND asset_type = ? ORDER BY id DESC",
                (pid, at),
            )
        buf = io.StringIO()
        buf.write("\ufeff")  # UTF-8 BOM for Excel compatibility
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id",
                "portfolio_id",
                "created_at",
                "asset_type",
                "symbol",
                "action",
                "side",
                "currency",
                "quantity",
                "price_local",
                "fx_rate",
                "gross_usd",
                "fee_usd",
                "realized_pnl_usd",
                "close_reason",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    _sanitize_csv_cell(r["id"]),
                    _sanitize_csv_cell(r["portfolio_id"]),
                    _sanitize_csv_cell(r["created_at"]),
                    _sanitize_csv_cell(r["asset_type"]),
                    _sanitize_csv_cell(r["symbol"]),
                    _sanitize_csv_cell(r["action"]),
                    _sanitize_csv_cell(r["side"]),
                    _sanitize_csv_cell(r["currency"]),
                    _sanitize_csv_cell(r["quantity"]),
                    _sanitize_csv_cell(r["price_local"]),
                    _sanitize_csv_cell(r["fx_rate"]),
                    _sanitize_csv_cell(r["gross_usd"]),
                    _sanitize_csv_cell(r["fee_usd"]),
                    _sanitize_csv_cell(r["realized_pnl_usd"]),
                    _sanitize_csv_cell(r["close_reason"] or ""),
                ]
            )
        return buf.getvalue()

    async def reset_portfolio(
        self,
        initial_balance_usd: float = 1000.0,
        scope: str = "BOTH",
        *,
        user_id: int = 1,
    ) -> dict[str, Any]:
        bal = round(float(initial_balance_usd), 2)
        sc = scope.upper()
        user_pid = resolve_portfolio_id(user_id, "USER")
        ai_pid = resolve_portfolio_id(user_id, "AI")
        if sc == "BOTH":
            pids = [user_pid, ai_pid]
        elif sc == "USER":
            pids = [user_pid]
        elif sc == "AI":
            pids = [ai_pid]
        else:
            pids = [sc]
        now_iso = utc_now_iso()
        today = utc_today_str()
        ts_ms = int(time.time() * 1000)

        async with self.db.transaction() as conn:
            for pid in pids:
                await conn.execute("DELETE FROM option_positions WHERE portfolio_id = ?", (pid,))
                await conn.execute("DELETE FROM spot_positions WHERE portfolio_id = ?", (pid,))
                await conn.execute("DELETE FROM interest_ledger WHERE portfolio_id = ?", (pid,))
                await conn.execute("DELETE FROM trades WHERE portfolio_id = ?", (pid,))
                await conn.execute("DELETE FROM equity_snapshots WHERE portfolio_id = ?", (pid,))
                await conn.execute("DELETE FROM daily_openings WHERE portfolio_id = ?", (pid,))
                if pid == ai_pid:
                    await conn.execute("DELETE FROM ai_decision_logs WHERE portfolio_id = ?", (pid,))
                await conn.execute(
                    """
                    UPDATE interest_accounts
                    SET principal_local = 0.0, accrued_interest_local = 0.0,
                        last_accrual_date = ?, updated_at = ?
                    WHERE portfolio_id = ?
                    """,
                    (today, now_iso, pid),
                )
                await conn.execute(
                    """
                    UPDATE portfolios
                    SET initial_balance_usd = ?, cash_usd = ?, ai_last_run_at = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (bal, bal, now_iso, pid),
                )
                if pid == user_pid:
                    await conn.execute(
                        """
                        UPDATE portfolio_settings
                        SET initial_balance_usd = ?, cash_usd = ?, auto_trade_enabled = 0, updated_at = ?
                        WHERE user_id = ?
                        """,
                        (bal, bal, now_iso, user_id),
                    )
                await conn.execute(
                    """
                    INSERT OR REPLACE INTO equity_snapshots (
                        portfolio_id, ts_ms, equity_usd, cash_usd, options_usd, gold_usd,
                        stocks_usd, interest_usd, crypto_usd, commodities_usd, funds_usd,
                        unrealized_pnl_usd, realized_pnl_usd
                    ) VALUES (?, ?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                    """,
                    (pid, ts_ms, bal, bal),
                )

        return {
            "status": "reset_ok",
            "scope": sc,
            "initial_balance_usd": bal,
            "cash_usd": bal,
            "auto_trade_enabled": False,
        }

    async def run_snapshot_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.record_equity_snapshot()
                missing = await self.db.fetchall(
                    """
                    SELECT p.id FROM portfolios p
                    JOIN users u ON u.id = p.user_id
                    LEFT JOIN daily_openings d ON d.portfolio_id = p.id
                    WHERE p.slot = 'USER' AND u.status = 'active'
                    AND (d.since IS NULL OR d.since < ?)
                    """,
                    (_istanbul_now()[:10],),
                )
                for row in missing:
                    try:
                        await self.get_daily(row["id"])
                    except (MarketUnavailableError, ConflictError):
                        # Bu hesaba ait fiyatlar yüklenince sonraki döngüde yeniden dene.
                        continue
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Equity snapshot loop error: %s", exc)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=float(self.settings.equity_snapshot_interval_sec),
                )
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._task = asyncio.create_task(self.run_snapshot_loop(), name="equity_snapshot_loop")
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
