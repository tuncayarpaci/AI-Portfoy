from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.auth.deps import AuthUser, require_active_user
from app.db.database import resolve_portfolio_id, utc_now_iso
from app.errors import AppError, InsufficientFundsError
from app.market.technical_feed import BENCHMARK_MAP
from app.portfolio.spot import is_valid_spot_symbol
from app.schemas import DuelTopUpRequest, QuickAllocateRequest

router = APIRouter(prefix="/api/duel", tags=["duel"])

QUICK_ALLOCATE_PRESETS: dict[str, list[tuple[str, float]]] = {
    "BALANCED_TR_GLOBAL": [
        ("XAUUSD", 20.0),
        ("AAPL", 15.0),
        ("THYAO.IS", 15.0),
        ("AFT", 10.0),
        ("BTCUSDT", 15.0),
        ("VAULT_TRY", 15.0),
        ("VAULT_USD", 10.0),
    ],
    "AGGRESSIVE_CRYPTO_TECH": [
        ("BTCUSDT", 30.0),
        ("ETHUSDT", 20.0),
        ("NVDA", 25.0),
        ("AAPL", 15.0),
        ("XAUUSD", 10.0),
    ],
    "DEFENSIVE_GOLD_FAIZ": [
        ("XAUUSD", 30.0),
        ("XAUTRY_GR", 15.0),
        ("VAULT_USD", 30.0),
        ("VAULT_TRY", 25.0),
    ],
}


PRESET_TO_AI_RISK_PROFILE: dict[str, str] = {
    "BALANCED_TR_GLOBAL": "BALANCED",
    "AGGRESSIVE_CRYPTO_TECH": "AGGRESSIVE",
    "DEFENSIVE_GOLD_FAIZ": "CONSERVATIVE",
}


def compute_duel_leader(user_equity: float, ai_equity: float) -> str:
    diff = user_equity - ai_equity
    if diff > 0.005:
        return "USER"
    if diff < -0.005:
        return "AI"
    return "TIE"


@router.get("/overview")
async def duel_overview(
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    summary_svc = request.app.state.summary_service
    ai_manager = request.app.state.ai_manager
    user_pid = resolve_portfolio_id(user.id, "USER")
    ai_pid = resolve_portfolio_id(user.id, "AI")

    user_summary = await summary_svc.get_summary(portfolio_id=user_pid)
    ai_summary = await summary_svc.get_summary(portfolio_id=ai_pid)
    ai_config = await ai_manager.get_config(portfolio_id=ai_pid, include_secrets=user.is_admin)

    user_eq = float(user_summary["equity_usd"])
    ai_eq = float(ai_summary["equity_usd"])
    leader = compute_duel_leader(user_eq, ai_eq)
    spread_usd = round(user_eq - ai_eq, 2)
    spread_pct = round(
        float(user_summary["total_return_pct"]) - float(ai_summary["total_return_pct"]),
        2,
    )

    return {
        "user": user_summary,
        "ai": ai_summary,
        "leader": leader,
        "spread_usd": spread_usd,
        "spread_pct": spread_pct,
        "ai_config": ai_config,
    }


@router.get("/equity-curve")
async def duel_equity_curve(
    request: Request,
    range: str = Query(default="7d", pattern="^(1d|7d|30d|all)$"),
    benchmark: str = Query(default="NONE"),
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    bm = (benchmark or "NONE").strip().upper()
    if bm != "NONE" and bm not in BENCHMARK_MAP:
        raise AppError(
            "Geçersiz benchmark. Geçerli değerler: NONE, GOLD, BIST100, SP500",
            status_code=400,
            code="INVALID_BENCHMARK",
        )

    result = await request.app.state.summary_service.get_duel_equity_curve(range, user_id=user.id)
    if bm == "NONE":
        return result

    user_pts = result.get("user") or []
    base_equity = (
        float(user_pts[0]["equity_usd"])
        if user_pts and float(user_pts[0].get("equity_usd") or 0.0) > 0.0
        else 1000.0
    )
    _, label = BENCHMARK_MAP[bm]
    series: list[dict[str, Any]] = []
    tech_svc = getattr(request.app.state, "technical_service", None)
    if tech_svc is not None:
        try:
            series = await tech_svc.get_benchmark_series(bm, range, base_equity)
        except Exception:
            series = []

    result["benchmark"] = bm
    result["benchmark_label"] = label
    result["benchmark_series"] = series
    return result


@router.post("/top-up")
async def duel_top_up(
    body: DuelTopUpRequest,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    db = request.app.state.db
    summary_svc = request.app.state.summary_service
    user_pid = resolve_portfolio_id(user.id, "USER")
    ai_pid = resolve_portfolio_id(user.id, "AI")
    added = round(float(body.amount_usd), 2)
    now_iso = utc_now_iso()

    async with db.transaction() as conn:
        await conn.execute(
            """
            UPDATE portfolios
            SET cash_usd = ROUND(cash_usd + ?, 2),
                initial_balance_usd = ROUND(initial_balance_usd + ?, 2),
                updated_at = ?
            WHERE id IN (?, ?)
            """,
            (added, added, now_iso, user_pid, ai_pid),
        )
        await conn.execute(
            """
            UPDATE portfolio_settings
            SET cash_usd = ROUND(cash_usd + ?, 2),
                initial_balance_usd = ROUND(initial_balance_usd + ?, 2),
                updated_at = ?
            WHERE user_id = ?
            """,
            (added, added, now_iso, user.id),
        )

    await summary_svc.record_equity_snapshot(portfolio_id=user_pid)
    await summary_svc.record_equity_snapshot(portfolio_id=ai_pid)

    user_summary = await summary_svc.get_summary(portfolio_id=user_pid)
    ai_summary = await summary_svc.get_summary(portfolio_id=ai_pid)
    user_eq = float(user_summary["equity_usd"])
    ai_eq = float(ai_summary["equity_usd"])
    leader = compute_duel_leader(user_eq, ai_eq)
    spread_usd = round(user_eq - ai_eq, 2)
    spread_pct = round(
        float(user_summary["total_return_pct"]) - float(ai_summary["total_return_pct"]),
        2,
    )

    return {
        "added_usd": added,
        "user": user_summary,
        "ai": ai_summary,
        "leader": leader,
        "spread_usd": spread_usd,
        "spread_pct": spread_pct,
    }


@router.post("/quick-allocate")
async def quick_allocate(
    body: QuickAllocateRequest,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    db = request.app.state.db
    spot_svc = request.app.state.spot_service
    interest_svc = request.app.state.interest_service
    summary_svc = request.app.state.summary_service
    slot = (body.portfolio_id or "USER").upper()
    target_pid = resolve_portfolio_id(user.id, slot)

    if body.allocations:
        plan: list[tuple[str, float]] = [
            (item.symbol.upper().strip(), float(item.weight_pct))
            for item in body.allocations
        ]
    else:
        plan = list(QUICK_ALLOCATE_PRESETS[body.preset or "BALANCED_TR_GLOBAL"])

    for sym, _ in plan:
        if sym not in ("VAULT_USD", "VAULT_TRY") and not is_valid_spot_symbol(sym):
            raise AppError(f"Geçersiz sembol: {sym}", status_code=400, code="INVALID_SYMBOL")

    target_pf = await db.get_portfolio(target_pid)
    mapped_profile: str | None = None
    if slot == "AI":
        if body.preset and body.preset in PRESET_TO_AI_RISK_PROFILE:
            mapped_profile = PRESET_TO_AI_RISK_PROFILE[body.preset]
            now_iso = utc_now_iso()
            async with db.transaction() as conn:
                await conn.execute(
                    "UPDATE portfolios SET ai_risk_profile = ?, updated_at = ? WHERE id = ?",
                    (mapped_profile, now_iso, target_pid),
                )
        else:
            mapped_profile = str(target_pf.get("ai_risk_profile") or "BALANCED")

    available_cash = float(target_pf["cash_usd"])
    if available_cash < 10.0:
        if slot == "AI":
            summary_after = await summary_svc.get_summary(portfolio_id=target_pid)
            return {
                "preset": body.preset,
                "portfolio_id": "AI",
                "risk_profile": mapped_profile,
                "budget_usd": 0.0,
                "executed_count": 0,
                "executed": [],
                "skipped": [],
                "cash_after_usd": summary_after["cash_usd"],
                "summary": summary_after,
            }
        raise InsufficientFundsError(
            f"Hızlı dağıtım için en az $10.00 serbest nakit gereklidir (mevcut: ${available_cash:.2f})"
        )

    budget = available_cash if body.amount_usd is None else min(available_cash, float(body.amount_usd))
    if budget < 10.0:
        raise AppError("Dağıtım tutarı en az $10.00 olmalıdır", status_code=400, code="INVALID_AMOUNT")

    executed: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    remaining_budget = budget

    for idx, (sym, weight_pct) in enumerate(plan):
        if remaining_budget < 5.0:
            skipped.append({"symbol": sym, "weight_pct": weight_pct, "reason": "Yetersiz kalan bütçe"})
            continue

        # On the last item of a 100% plan, cap strictly to remaining cash to avoid rounding overshoot
        target_amt = round(budget * (weight_pct / 100.0), 2)
        if idx == len(plan) - 1:
            target_amt = round(min(target_amt, remaining_budget), 2)
        else:
            target_amt = round(min(target_amt, remaining_budget), 2)

        if target_amt < 1.0:
            skipped.append({"symbol": sym, "weight_pct": weight_pct, "reason": "Tutar çok düşük"})
            continue

        try:
            if sym == "VAULT_USD":
                res = await interest_svc.deposit(currency="USD", amount_usd=target_amt, portfolio_id=target_pid)
                executed.append({"type": "INTEREST_DEPOSIT", "symbol": sym, "amount_usd": target_amt, **res})
                remaining_budget = max(0.0, remaining_budget - target_amt)
            elif sym == "VAULT_TRY":
                res = await interest_svc.deposit(currency="TRY", amount_usd=target_amt, portfolio_id=target_pid)
                executed.append({"type": "INTEREST_DEPOSIT", "symbol": sym, "amount_usd": target_amt, **res})
                remaining_budget = max(0.0, remaining_budget - target_amt)
            else:
                res = await spot_svc.execute_order(
                    symbol=sym,
                    action="BUY",
                    amount_usd=target_amt,
                    portfolio_id=target_pid,
                )
                executed.append({"type": "SPOT_BUY", "symbol": sym, "amount_usd": target_amt, **res})
                remaining_budget = max(0.0, remaining_budget - target_amt)
        except Exception as exc:
            skipped.append({"symbol": sym, "weight_pct": weight_pct, "reason": str(exc)})

    await summary_svc.record_equity_snapshot(portfolio_id=target_pid)
    summary_after = await summary_svc.get_summary(portfolio_id=target_pid)
    resp: dict[str, Any] = {
        "preset": body.preset,
        "portfolio_id": slot,
        "budget_usd": round(budget, 2),
        "executed_count": len(executed),
        "executed": executed,
        "skipped": skipped,
        "cash_after_usd": summary_after["cash_usd"],
        "summary": summary_after,
    }
    if slot == "AI" and mapped_profile is not None:
        resp["risk_profile"] = mapped_profile
    return resp
