from __future__ import annotations

import asyncio
import math
import time
from typing import Any

import httpx
import orjson

from app.config import Settings
from app.db.database import Database, utc_now_iso
from app.errors import AppError, MarketUnavailableError
from app.market.store import WINDOW_MS
from app.quant.pricing import evaluate_option_pricing


async def fetch_binance_klines(
    rest_base: str,
    symbol: str,
    interval: str = "1m",
    days: int = 7,
) -> list[dict[str, float]]:
    """Fetch historical klines from Binance public data API (paginated 1000/req)."""
    interval_ms = 60_000 if interval == "1m" else 300_000
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - (days * 86_400_000)
    url = f"{rest_base.rstrip('/')}/api/v3/klines"
    candles: list[dict[str, float]] = []
    cursor = start_ms

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            while cursor < end_ms:
                resp = await client.get(
                    url,
                    params={
                        "symbol": symbol.upper(),
                        "interval": interval,
                        "startTime": cursor,
                        "endTime": end_ms,
                        "limit": 1000,
                    },
                )
                if resp.status_code != 200:
                    raise MarketUnavailableError(
                        f"Binance klines hatası ({resp.status_code})"
                    )
                batch = resp.json()
                if not batch:
                    break
                for row in batch:
                    candles.append(
                        {
                            "open_ms": float(row[0]),
                            "open": float(row[1]),
                            "high": float(row[2]),
                            "low": float(row[3]),
                            "close": float(row[4]),
                            "volume": float(row[5]),
                            "taker_buy_vol": float(row[9]) if len(row) > 9 else float(row[5]) * 0.5,
                        }
                    )
                last_open = int(batch[-1][0])
                next_cursor = last_open + interval_ms
                if next_cursor <= cursor:
                    break
                cursor = next_cursor
                if len(batch) < 1000:
                    break
    except MarketUnavailableError:
        raise
    except Exception as exc:
        raise MarketUnavailableError(f"Binance klines bağlantısı başarısız: {exc}") from exc

    return candles


def _compute_phase_metrics(
    pnls: list[float],
    start_equity: float,
    end_equity: float,
    equity_points: list[float],
) -> dict[str, Any]:
    total = len(pnls)
    wins = sum(1 for p in pnls if p > 0)
    losses = sum(1 for p in pnls if p <= 0)
    win_rate = round((wins / total) * 100.0, 2) if total > 0 else 0.0
    net_pnl = round(end_equity - start_equity, 2)
    net_ret = round((net_pnl / start_equity) * 100.0, 2) if start_equity > 0 else 0.0

    peak = start_equity
    max_dd = 0.0
    for eq in equity_points:
        if eq > peak:
            peak = eq
        if peak > 0:
            dd = (peak - eq) / peak
            if dd > max_dd:
                max_dd = dd

    sharpe = 0.0
    if total >= 2 and start_equity > 0:
        rets = [p / start_equity for p in pnls]
        mean_r = sum(rets) / total
        var_r = sum((r - mean_r) ** 2 for r in rets) / (total - 1)
        std_r = math.sqrt(max(0.0, var_r))
        if std_r > 1e-12:
            # Annualize assuming ~96 15m windows/day -> ~35040/yr scaled by trade frequency
            sharpe = round((mean_r / std_r) * math.sqrt(min(total, 365)), 2)

    return {
        "trades": total,
        "wins": wins,
        "losses": losses,
        "win_rate_pct": win_rate,
        "net_pnl_usd": net_pnl,
        "net_return_pct": net_ret,
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "sharpe": sharpe,
    }


def simulate_walk_forward_backtest(
    candles: list[dict[str, float]],
    initial_balance_usd: float = 1000.0,
    min_edge_bps: float = 250.0,
    kelly_fraction: float = 0.25,
    max_spread_pct: float = 8.0,
    max_trade_pct: float = 5.0,
    interval: str = "1m",
) -> dict[str, Any]:
    """Deterministic, look-ahead-bias-free 15m digital option walk-forward (70% IS / 30% OOS) backtest."""
    if len(candles) < 30:
        raise AppError("Backtest için en az 30 mum verisi gereklidir", status_code=400, code="INSUFFICIENT_DATA")

    # Group candles chronologically into 15-minute windows
    windows: list[list[dict[str, float]]] = []
    cur_win_start: int | None = None
    cur_group: list[dict[str, float]] = []

    for c in candles:
        w_start = (int(c["open_ms"]) // WINDOW_MS) * WINDOW_MS
        if cur_win_start is None:
            cur_win_start = w_start
        if w_start != cur_win_start:
            if len(cur_group) >= 2:
                windows.append(cur_group)
            cur_group = [c]
            cur_win_start = w_start
        else:
            cur_group.append(c)
    if len(cur_group) >= 2:
        windows.append(cur_group)

    if len(windows) < 4:
        raise AppError("Yeterli 15dk pencere oluşturulamadı", status_code=400, code="INSUFFICIENT_WINDOWS")

    split_idx = max(1, int(len(windows) * 0.70))
    candles_per_year = 525_600.0 if interval == "1m" else 105_120.0

    equity = float(initial_balance_usd)
    is_start_eq = equity
    oos_start_eq: float | None = None

    is_pnls: list[float] = []
    oos_pnls: list[float] = []
    is_eq_pts: list[float] = [equity]
    oos_eq_pts: list[float] = []
    equity_curve: list[dict[str, Any]] = [
        {"time": int(windows[0][0]["open_ms"] // 1000), "value": round(equity, 2), "phase": "IS"}
    ]

    recent_log_returns: list[float] = []
    prev_close: float | None = None

    for w_idx, w_candles in enumerate(windows):
        phase = "IS" if w_idx < split_idx else "OOS"
        if phase == "OOS" and oos_start_eq is None:
            oos_start_eq = equity
            oos_eq_pts.append(equity)

        strike = float(w_candles[0]["open"])
        w_start_ms = (int(w_candles[0]["open_ms"]) // WINDOW_MS) * WINDOW_MS
        w_end_ms = w_start_ms + WINDOW_MS

        # Evaluate at midpoint candle inside the window (strictly past data only — no look-ahead)
        eval_idx = max(0, len(w_candles) // 2 - 1)
        for c_i in range(eval_idx + 1):
            cl = float(w_candles[c_i]["close"])
            if prev_close is not None and prev_close > 0 and cl > 0:
                recent_log_returns.append(math.log(cl / prev_close))
                if len(recent_log_returns) > 60:
                    recent_log_returns.pop(0)
            prev_close = cl

        eval_c = w_candles[eval_idx]
        spot = float(eval_c["close"])
        tau_sec = max(60.0, (w_end_ms - float(eval_c["open_ms"])) / 1000.0)

        # Annualized realized vol from strictly past returns
        if len(recent_log_returns) >= 5:
            mean_r = sum(recent_log_returns) / len(recent_log_returns)
            var_r = sum((r - mean_r) ** 2 for r in recent_log_returns) / (len(recent_log_returns) - 1)
            sigma_annual = max(0.20, min(3.0, math.sqrt(max(0.0, var_r)) * math.sqrt(candles_per_year)))
        else:
            sigma_annual = 0.45

        # Microstructure proxies from strictly past/current bar
        vol_total = float(eval_c["volume"])
        taker_buy = float(eval_c.get("taker_buy_vol", vol_total * 0.5))
        obi_proxy = ((2.0 * taker_buy - vol_total) / vol_total) if vol_total > 0 else 0.0
        cvd_proxy = (2.0 * taker_buy - vol_total) * spot
        open_eval = float(eval_c["open"])
        mom_bps = ((spot - open_eval) / open_eval) * 10_000.0 if open_eval > 0 else 0.0

        max_stake = equity * (max_trade_pct / 100.0)
        q = evaluate_option_pricing(
            spot=spot,
            strike=strike,
            tau_sec=tau_sec,
            sigma_annual=sigma_annual,
            obi=obi_proxy,
            cvd_1m_usd=cvd_proxy,
            momentum_15s_bps=mom_bps,
            min_edge_bps=min_edge_bps,
            bankroll_usd=equity,
            kelly_fraction=kelly_fraction,
            max_stake_usd=max_stake,
        )

        # Advance remaining candles in window to update prev_close for next window
        for c_i in range(eval_idx + 1, len(w_candles)):
            cl = float(w_candles[c_i]["close"])
            if prev_close is not None and prev_close > 0 and cl > 0:
                recent_log_returns.append(math.log(cl / prev_close))
                if len(recent_log_returns) > 60:
                    recent_log_returns.pop(0)
            prev_close = cl

        if q.signal != "NONE" and q.clob.spread_pct <= max_spread_pct and q.kelly_stake_usd >= 1.0:
            stake = min(q.kelly_stake_usd, equity)
            ask = q.clob.up_ask if q.signal == "UP" else q.clob.dn_ask
            qty = stake / ask
            spot_end = float(w_candles[-1]["close"])
            won = (spot_end >= strike) if q.signal == "UP" else (spot_end < strike)
            payout = qty if won else 0.0
            pnl = payout - stake
            equity = max(0.0, equity + pnl)

            if phase == "IS":
                is_pnls.append(pnl)
                is_eq_pts.append(equity)
            else:
                oos_pnls.append(pnl)
                oos_eq_pts.append(equity)

            equity_curve.append(
                {
                    "time": int(w_end_ms // 1000),
                    "value": round(equity, 2),
                    "phase": phase,
                }
            )

    if oos_start_eq is None:
        oos_start_eq = equity
        oos_eq_pts.append(equity)

    # Downsample equity curve to max 300 points to keep JSON payload lightweight
    if len(equity_curve) > 300:
        step = max(1, len(equity_curve) // 300)
        equity_curve = equity_curve[::step] + [equity_curve[-1]]

    is_metrics = _compute_phase_metrics(is_pnls, is_start_eq, oos_start_eq, is_eq_pts)
    oos_metrics = _compute_phase_metrics(oos_pnls, oos_start_eq, equity, oos_eq_pts)
    combined_metrics = _compute_phase_metrics(
        is_pnls + oos_pnls,
        is_start_eq,
        equity,
        is_eq_pts + oos_eq_pts,
    )

    return {
        "candles_used": len(candles),
        "windows_evaluated": len(windows),
        "in_sample": is_metrics,
        "out_of_sample": oos_metrics,
        "combined": combined_metrics,
        "equity_curve": equity_curve,
    }


class BacktestService:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self._run_semaphore = asyncio.Semaphore(1)

    async def run_and_save(
        self,
        symbol: str,
        interval: str = "1m",
        days: int = 7,
        initial_balance_usd: float = 1000.0,
        min_edge_bps: float = 250.0,
        kelly_fraction: float = 0.25,
        max_spread_pct: float = 8.0,
        max_trade_pct: float = 5.0,
        candles_override: list[dict[str, float]] | None = None,
        user_id: int = 1,
    ) -> dict[str, Any]:
        async with self._run_semaphore:
            return await self._run_and_save_locked(
                symbol=symbol,
                interval=interval,
                days=days,
                initial_balance_usd=initial_balance_usd,
                min_edge_bps=min_edge_bps,
                kelly_fraction=kelly_fraction,
                max_spread_pct=max_spread_pct,
                max_trade_pct=max_trade_pct,
                candles_override=candles_override,
                user_id=user_id,
            )

    async def _run_and_save_locked(
        self,
        symbol: str,
        interval: str = "1m",
        days: int = 7,
        initial_balance_usd: float = 1000.0,
        min_edge_bps: float = 250.0,
        kelly_fraction: float = 0.25,
        max_spread_pct: float = 8.0,
        max_trade_pct: float = 5.0,
        candles_override: list[dict[str, float]] | None = None,
        user_id: int = 1,
    ) -> dict[str, Any]:
        sym = symbol.upper().strip()
        if candles_override is not None:
            candles = candles_override
        else:
            candles = await fetch_binance_klines(
                self.settings.binance_rest_url,
                symbol=sym,
                interval=interval,
                days=days,
            )

        result = await asyncio.to_thread(
            simulate_walk_forward_backtest,
            candles,
            initial_balance_usd,
            min_edge_bps,
            kelly_fraction,
            max_spread_pct,
            max_trade_pct,
            interval,
        )

        metrics_payload = {
            "windows_evaluated": result["windows_evaluated"],
            "in_sample": result["in_sample"],
            "out_of_sample": result["out_of_sample"],
            "combined": result["combined"],
        }
        now_iso = utc_now_iso()

        async with self.db.transaction() as conn:
            cur = await conn.execute(
                """
                INSERT INTO backtest_runs (
                    user_id, symbol, interval, days, initial_balance_usd, min_edge_bps,
                    kelly_fraction, candles_used, metrics_json, equity_curve_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    sym,
                    interval,
                    days,
                    initial_balance_usd,
                    min_edge_bps,
                    kelly_fraction,
                    result["candles_used"],
                    orjson.dumps(metrics_payload).decode("utf-8"),
                    orjson.dumps(result["equity_curve"]).decode("utf-8"),
                    now_iso,
                ),
            )
            run_id = int(cur.lastrowid)

        return {
            "run_id": run_id,
            "symbol": sym,
            "interval": interval,
            "days": days,
            "candles_used": result["candles_used"],
            "windows_evaluated": result["windows_evaluated"],
            "in_sample": result["in_sample"],
            "out_of_sample": result["out_of_sample"],
            "combined": result["combined"],
            "equity_curve": result["equity_curve"],
            "created_at": now_iso,
        }

    async def list_runs(self, limit: int = 20, user_id: int = 1) -> list[dict[str, Any]]:
        rows = await self.db.fetchall(
            """
            SELECT id, symbol, interval, days, initial_balance_usd, min_edge_bps,
                   kelly_fraction, candles_used, metrics_json, created_at
            FROM backtest_runs
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, limit),
        )
        out: list[dict[str, Any]] = []
        for r in rows:
            metrics = orjson.loads(r["metrics_json"])
            out.append(
                {
                    "run_id": r["id"],
                    "symbol": r["symbol"],
                    "interval": r["interval"],
                    "days": r["days"],
                    "initial_balance_usd": r["initial_balance_usd"],
                    "min_edge_bps": r["min_edge_bps"],
                    "kelly_fraction": r["kelly_fraction"],
                    "candles_used": r["candles_used"],
                    "in_sample": metrics.get("in_sample"),
                    "out_of_sample": metrics.get("out_of_sample"),
                    "combined": metrics.get("combined"),
                    "created_at": r["created_at"],
                }
            )
        return out

    async def get_run(self, run_id: int, user_id: int = 1) -> dict[str, Any] | None:
        row = await self.db.fetchone(
            "SELECT * FROM backtest_runs WHERE id = ? AND user_id = ?",
            (run_id, user_id),
        )
        if row is None:
            return None
        metrics = orjson.loads(row["metrics_json"])
        curve = orjson.loads(row["equity_curve_json"])
        return {
            "run_id": row["id"],
            "symbol": row["symbol"],
            "interval": row["interval"],
            "days": row["days"],
            "initial_balance_usd": row["initial_balance_usd"],
            "min_edge_bps": row["min_edge_bps"],
            "kelly_fraction": row["kelly_fraction"],
            "candles_used": row["candles_used"],
            "windows_evaluated": metrics.get("windows_evaluated"),
            "in_sample": metrics.get("in_sample"),
            "out_of_sample": metrics.get("out_of_sample"),
            "combined": metrics.get("combined"),
            "equity_curve": curve,
            "created_at": row["created_at"],
        }
