from __future__ import annotations

import re
from typing import Any

from app.ai.schemas import (
    MAX_SINGLE_ORDER_PCT,
    RISK_PROFILE_TR,
    AIAction,
    AIDecisionResponse,
    SanitizedDecision,
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def sanitize_plain_text(text: str, max_len: int) -> str:
    cleaned = _HTML_TAG_RE.sub("", str(text or "")).replace("\r", " ").replace("\n", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1].rstrip() + "…"
    return cleaned or "Portföy dengesi değerlendirildi."


def validate_and_sanitize_decision(
    decision: AIDecisionResponse,
    *,
    risk_profile: str,
    total_equity_usd: float,
    cash_usd: float,
    allowed_symbols: dict[str, dict[str, Any]],
    positions_by_symbol: dict[str, float],
    vault_usd_by_currency: dict[str, float],
    max_actions: int = 4,
    min_trade_usd: float = 10.0,
) -> SanitizedDecision:
    """Deterministic 8-step hallucination & risk guardrail filter."""
    rejected: list[dict[str, Any]] = []
    max_single_pct = MAX_SINGLE_ORDER_PCT.get(risk_profile, 0.30)
    max_order_usd = max(min_trade_usd, round(total_equity_usd * max_single_pct, 2))

    # Step 2: Action count cap
    raw_actions = list(decision.actions)[: max(1, int(max_actions))]

    # Step 5a: Order cash-generating actions first, then cash-consuming actions
    priority = {
        "SPOT_SELL": 0,
        "INTEREST_WITHDRAW": 1,
        "SPOT_BUY": 2,
        "INTEREST_DEPOSIT": 3,
        "HOLD": 4,
    }
    ordered = sorted(raw_actions, key=lambda a: priority.get(a.action_type, 9))

    sim_cash = max(0.0, float(cash_usd))
    sim_positions = {k.upper(): max(0.0, float(v)) for k, v in positions_by_symbol.items()}
    sim_vaults = {k.upper(): max(0.0, float(v)) for k, v in vault_usd_by_currency.items()}

    seen_symbols: set[str] = set()
    accepted: list[AIAction] = []

    for act in ordered:
        atype = act.action_type
        sym = act.symbol.upper().strip()
        curr = act.currency.upper().strip() if act.currency else "USD"
        amt = round(float(act.amount_usd), 2)
        reason = sanitize_plain_text(act.reason_tr, 220)

        if atype == "HOLD":
            continue

        # Step 7: Duplicate symbol protection (same turn)
        dedup_key = sym
        if dedup_key in seen_symbols:
            rejected.append({"action": act.model_dump(), "reason": "Aynı turda mükerrer sembol engellendi"})
            continue

        # Step 3: Symbol whitelist (hallucination shield)
        if atype in ("SPOT_BUY", "SPOT_SELL"):
            asset_info = allowed_symbols.get(sym)
            if asset_info is None:
                rejected.append({"action": act.model_dump(), "reason": f"İzinli piyasa tablosunda yok: {sym}"})
                continue
            curr = str(asset_info.get("currency") or "USD").upper()
            if curr not in ("USD", "TRY"):
                curr = "USD"
        elif atype in ("INTEREST_DEPOSIT", "INTEREST_WITHDRAW"):
            if sym not in ("VAULT_USD", "VAULT_TRY"):
                rejected.append({"action": act.model_dump(), "reason": f"Geçersiz faiz kasası sembolü: {sym}"})
                continue
            expected_curr = "USD" if sym == "VAULT_USD" else "TRY"
            curr = expected_curr

        # Step 4: Single-order risk cap clamp
        capped = False
        if amt > max_order_usd:
            amt = max_order_usd
            capped = True

        # Step 5b: Balance / position consistency simulation
        if atype == "SPOT_SELL":
            held_val = sim_positions.get(sym, 0.0)
            if held_val < min_trade_usd:
                rejected.append({"action": act.model_dump(), "reason": f"AI portföyünde satılacak pozisyon yok: {sym}"})
                continue
            if amt > held_val:
                amt = round(held_val, 2)
            if amt < min_trade_usd:
                rejected.append({"action": act.model_dump(), "reason": f"Minimum işlem eşiği (${min_trade_usd:.0f}) altında"})
                continue
            sim_positions[sym] = max(0.0, held_val - amt)
            sim_cash += amt * 0.998

        elif atype == "INTEREST_WITHDRAW":
            v_bal = sim_vaults.get(curr, 0.0)
            if v_bal < min_trade_usd:
                rejected.append({"action": act.model_dump(), "reason": f"{curr} faiz kasasında çekilebilir bakiye yok"})
                continue
            if amt > v_bal:
                amt = round(v_bal, 2)
            if amt < min_trade_usd:
                rejected.append({"action": act.model_dump(), "reason": f"Minimum işlem eşiği (${min_trade_usd:.0f}) altında"})
                continue
            sim_vaults[curr] = max(0.0, v_bal - amt)
            sim_cash += amt

        elif atype == "SPOT_BUY":
            max_buy = round(sim_cash * 0.998, 2)
            if max_buy < min_trade_usd:
                rejected.append({"action": act.model_dump(), "reason": "Yetersiz serbest nakit"})
                continue
            if amt > max_buy:
                amt = max_buy
            if amt < min_trade_usd:
                rejected.append({"action": act.model_dump(), "reason": f"Minimum işlem eşiği (${min_trade_usd:.0f}) altında"})
                continue
            sim_cash = max(0.0, sim_cash - amt)

        elif atype == "INTEREST_DEPOSIT":
            max_dep = round(sim_cash, 2)
            if max_dep < min_trade_usd:
                rejected.append({"action": act.model_dump(), "reason": "Faiz kasası için yetersiz serbest nakit"})
                continue
            if amt > max_dep:
                amt = max_dep
            if amt < min_trade_usd:
                rejected.append({"action": act.model_dump(), "reason": f"Minimum işlem eşiği (${min_trade_usd:.0f}) altında"})
                continue
            sim_cash = max(0.0, sim_cash - amt)
            sim_vaults[curr] = sim_vaults.get(curr, 0.0) + amt

        if capped:
            suffix = " (Risk tavanına göre tutar sınırlandı)"
            if len(reason) + len(suffix) <= 220:
                reason = reason + suffix
            else:
                reason = sanitize_plain_text(reason[: 220 - len(suffix) - 1] + "…" + suffix, 220)

        seen_symbols.add(dedup_key)
        accepted.append(
            AIAction(
                action_type=atype,
                symbol=sym,
                currency=curr,  # type: ignore[arg-type]
                amount_usd=round(amt, 2),
                reason_tr=reason,
            )
        )

    # Step 6: If all actions were filtered out or only HOLD existed, return single HOLD
    if not accepted:
        profile_tr = RISK_PROFILE_TR.get(risk_profile, "DENGELI")
        accepted = [
            AIAction(
                action_type="HOLD",
                symbol="CASH",
                currency="USD",
                amount_usd=0.0,
                reason_tr=sanitize_plain_text(
                    f"Portföy dağılımı {profile_tr} profil hedef bantlarıyla uyumlu (rejim: {decision.market_regime}); mevcut pozisyonlar korundu.",
                    220,
                ),
            )
        ]

    # Step 8: Plain-text XSS sanitization for summary_tr
    clean_summary = sanitize_plain_text(decision.summary_tr, 400)
    return SanitizedDecision(
        decision=AIDecisionResponse(
            summary_tr=clean_summary,
            market_regime=decision.market_regime,
            actions=accepted,
        ),
        rejected_actions=rejected,
    )
