from __future__ import annotations

import math
from typing import Any

from app.ai.schemas import (
    MAX_SINGLE_ORDER_PCT,
    RISK_PROFILE_TR,
    AIAction,
    AIDecisionResponse,
    MarketRegime,
)

QUANT_MODEL_NAME = "quant-rules-v1"

CLASS_TR_LABELS: dict[str, str] = {
    "COMMODITY": "Altın/Emtia",
    "INTEREST": "Faiz Kasası",
    "US_GLOBAL": "ABD & Global ETF",
    "BIST": "BIST Hisseleri",
    "CRYPTO": "Kripto Spot",
}

# Target weight and (min_band, max_band) per risk profile
PROFILE_BANDS: dict[str, dict[str, tuple[float, float, float]]] = {
    "CONSERVATIVE": {
        "COMMODITY": (0.38, 0.30, 0.45),
        "INTEREST": (0.42, 0.35, 0.50),
        "US_GLOBAL": (0.12, 0.08, 0.18),
        "BIST": (0.06, 0.02, 0.10),
        "CRYPTO": (0.02, 0.00, 0.05),
    },
    "BALANCED": {
        "COMMODITY": (0.20, 0.15, 0.25),
        "INTEREST": (0.20, 0.15, 0.25),
        "US_GLOBAL": (0.28, 0.20, 0.35),
        "BIST": (0.17, 0.10, 0.22),
        "CRYPTO": (0.15, 0.10, 0.20),
    },
    "AGGRESSIVE": {
        "COMMODITY": (0.10, 0.05, 0.15),
        "INTEREST": (0.05, 0.00, 0.15),
        "US_GLOBAL": (0.35, 0.25, 0.45),
        "BIST": (0.15, 0.10, 0.20),
        "CRYPTO": (0.35, 0.25, 0.45),
    },
}

TAKE_PROFIT_PCT: dict[str, float] = {
    "CONSERVATIVE": 8.0,
    "BALANCED": 12.0,
    "AGGRESSIVE": 18.0,
}


def map_asset_class(asset_type: str) -> str:
    at = (asset_type or "").upper()
    if at in ("BIST_STOCK", "TEFAS_FUND"):
        return "BIST"
    if at in ("US_STOCK", "WORLD_STOCK"):
        return "US_GLOBAL"
    if at in ("GOLD", "COMMODITY"):
        return "COMMODITY"
    if at == "CRYPTO_SPOT":
        return "CRYPTO"
    if at == "INTEREST":
        return "INTEREST"
    return "US_GLOBAL"


def detect_market_regime(assets: list[dict[str, Any]]) -> MarketRegime:
    risk_changes: list[float] = []
    gold_chg = 0.0
    for a in assets:
        if float(a.get("price_usd") or 0.0) <= 0:
            continue
        sym = str(a.get("symbol") or "").upper()
        chg = float(a.get("change_pct") or 0.0)
        cls = map_asset_class(str(a.get("asset_type") or ""))
        if sym == "XAUUSD":
            gold_chg = chg
        if cls in ("CRYPTO", "US_GLOBAL", "BIST"):
            risk_changes.append(chg)

    r_risk = (sum(risk_changes) / len(risk_changes)) if risk_changes else 0.0
    if r_risk >= 0.8:
        return "RISK_ON"
    if r_risk <= -0.8 or (r_risk <= -0.3 and gold_chg >= 0.6):
        return "RISK_OFF"
    return "NEUTRAL"


def _finite_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _extract_tufe_yoy(macro_data: dict[str, Any] | None) -> float | None:
    if not macro_data:
        return None
    raw = (
        macro_data.get("tufe_yoy_pct")
        if macro_data.get("tufe_yoy_pct") is not None
        else macro_data.get("tufe_yoy")
    )
    return _finite_float(raw)


def compute_regime_targets(
    risk_profile: str,
    regime: MarketRegime,
    macro_data: dict[str, Any] | None = None,
    rate_try: float = 40.0,
) -> dict[str, tuple[float, float, float]]:
    base = PROFILE_BANDS.get(risk_profile, PROFILE_BANDS["BALANCED"])
    adjusted: dict[str, list[float]] = {k: [t, lo, hi] for k, (t, lo, hi) in base.items()}

    if regime == "RISK_OFF":
        for k in ("CRYPTO", "US_GLOBAL"):
            adjusted[k][0] = max(adjusted[k][1], adjusted[k][0] - 0.05)
        for k in ("COMMODITY", "INTEREST"):
            adjusted[k][0] = min(adjusted[k][2], adjusted[k][0] + 0.05)
    elif regime == "RISK_ON":
        for k in ("COMMODITY", "INTEREST"):
            adjusted[k][0] = max(adjusted[k][1], adjusted[k][0] - 0.04)
        for k in ("CRYPTO", "US_GLOBAL"):
            adjusted[k][0] = min(adjusted[k][2], adjusted[k][0] + 0.04)

    # High inflation + deeply negative real TRY yield -> shift +3pt from INTEREST to COMMODITY (Gold buffer)
    tufe_yoy = _extract_tufe_yoy(macro_data)
    if tufe_yoy is not None and tufe_yoy >= 40.0 and (rate_try - tufe_yoy) < -5.0:
        adjusted["COMMODITY"][0] = min(adjusted["COMMODITY"][2], adjusted["COMMODITY"][0] + 0.03)
        adjusted["INTEREST"][0] = max(adjusted["INTEREST"][1], adjusted["INTEREST"][0] - 0.03)

    total_t = sum(v[0] for v in adjusted.values())
    if total_t > 0:
        for v in adjusted.values():
            v[0] = v[0] / total_t
    return {k: (v[0], v[1], v[2]) for k, v in adjusted.items()}


def score_momentum(chg: float, asset_class: str) -> float:
    if chg > 10.0:
        return -2.0
    if 0.3 <= chg <= 6.5:
        return chg * 1.5
    if chg > 6.5:
        return max(0.0, 9.75 - (chg - 6.5) * 2.0)
    floor = -3.5 if asset_class == "COMMODITY" else -2.0
    if chg >= floor:
        return 0.5 + (chg - floor) * 0.2
    return -1.0


def score_fundamental_bonus(
    item: dict[str, Any],
    fundamental_data: dict[str, Any] | None = None,
) -> float:
    """Pure-Python tie-breaker & quality filter in [-1.5, +2.0]; returns 0.0 when data is absent."""
    fd = fundamental_data or {}

    def _pick(key: str) -> float | None:
        v = fd.get(key) if fd.get(key) is not None else item.get(key)
        return _finite_float(v)

    asset_type = str(item.get("asset_type") or fd.get("asset_class") or "").upper()
    asset_class = map_asset_class(asset_type)
    bonus = 0.0

    # 1. TEFAS Fund: 1M / 3M return bonus in [-1.0, +1.0]
    if asset_type == "TEFAS_FUND":
        r1 = _pick("return_1m_pct")
        r3 = _pick("return_3m_pct")
        if r1 is not None:
            if r1 >= 3.0:
                bonus += 0.6
            elif r1 <= -3.0:
                bonus -= 0.5
        if r3 is not None:
            if r3 >= 10.0:
                bonus += 0.4
            elif r3 <= -5.0:
                bonus -= 0.4
        return max(-1.0, min(1.0, bonus))

    # 2. BIST / US Stock: P/E, P/B, ROE% bonus in [-1.5, +2.0]
    if asset_class in ("BIST", "US_GLOBAL"):
        fk = _pick("pe_ratio")
        pddd = _pick("pb_ratio")
        roe = _pick("roe_pct")

        if fk is not None:
            if 0.0 < fk <= 8.0:
                bonus += 0.8
            elif 8.0 < fk <= 15.0:
                bonus += 0.4
            elif fk > 35.0 or fk < 0.0:
                bonus -= 0.6

        if pddd is not None:
            if 0.0 < pddd <= 1.2:
                bonus += 0.6
            elif 1.2 < pddd <= 2.5:
                bonus += 0.2
            elif pddd > 5.0:
                bonus -= 0.4

        if roe is not None:
            if roe >= 25.0:
                bonus += 0.6
            elif 15.0 <= roe < 25.0:
                bonus += 0.2
            elif roe < 0.0:
                bonus -= 0.5

    return max(-1.5, min(2.0, bonus))


def _format_fundamental_suffix(
    item: dict[str, Any],
    fundamental_data: dict[str, Any] | None = None,
) -> str:
    fd = fundamental_data or {}

    def _pick(key: str) -> float | None:
        v = fd.get(key) if fd.get(key) is not None else item.get(key)
        return _finite_float(v)

    asset_type = str(item.get("asset_type") or fd.get("asset_class") or "").upper()
    parts: list[str] = []
    if asset_type == "TEFAS_FUND":
        r1 = _pick("return_1m_pct")
        r3 = _pick("return_3m_pct")
        if r1 is not None:
            parts.append(f"1A {r1:+.1f}%")
        if r3 is not None:
            parts.append(f"3A {r3:+.1f}%")
    else:
        fk = _pick("pe_ratio")
        roe = _pick("roe_pct")
        if fk is not None and fk > 0:
            parts.append(f"F/K {fk:.1f}")
        if roe is not None:
            parts.append(f"ROE %{roe:.1f}")
    return f" ({', '.join(parts)})" if parts else ""


class QuantPortfolioAI:
    """Zero-cost deterministic quantitative portfolio manager (quant-rules-v1)."""

    def decide(
        self,
        *,
        risk_profile: str,
        total_equity_usd: float,
        cash_usd: float,
        positions: list[dict[str, Any]],
        assets: list[dict[str, Any]],
        interest_accounts: list[dict[str, Any]],
        max_actions: int = 4,
        min_trade_usd: float = 10.0,
        fundamentals_map: dict[str, dict[str, Any]] | None = None,
        macro_data: dict[str, Any] | None = None,
    ) -> AIDecisionResponse:
        profile_tr = RISK_PROFILE_TR.get(risk_profile, "DENGELI")

        # Interest vault state (read early so real TRY spread can inform regime targets)
        vault_usd_val = 0.0
        vault_try_val = 0.0
        rate_usd = 4.5
        rate_try = 40.0
        for acc in interest_accounts:
            curr = str(acc.get("currency") or "").upper()
            if curr == "USD":
                vault_usd_val = float(acc.get("total_usd") or 0.0)
                rate_usd = float(acc.get("annual_rate_pct") or 4.5)
            elif curr == "TRY":
                vault_try_val = float(acc.get("total_usd") or 0.0)
                rate_try = float(acc.get("annual_rate_pct") or 40.0)
        interest_total_usd = vault_usd_val + vault_try_val

        tufe_yoy = _extract_tufe_yoy(macro_data)
        real_try_spread: float | None = (rate_try - tufe_yoy) if tufe_yoy is not None else None
        fmap = {k.upper(): v for k, v in (fundamentals_map or {}).items()}

        regime = detect_market_regime(assets)
        targets = compute_regime_targets(
            risk_profile,
            regime,
            macro_data=macro_data,
            rate_try=rate_try,
        )
        max_single_pct = MAX_SINGLE_ORDER_PCT.get(risk_profile, 0.30)
        max_order_usd = max(min_trade_usd, round(total_equity_usd * max_single_pct, 2))
        tp_threshold = TAKE_PROFIT_PCT.get(risk_profile, 12.0)

        # Build asset lookup (only valid price_usd > 0)
        asset_by_sym: dict[str, dict[str, Any]] = {}
        assets_by_class: dict[str, list[dict[str, Any]]] = {
            "COMMODITY": [],
            "US_GLOBAL": [],
            "BIST": [],
            "CRYPTO": [],
        }
        for a in assets:
            p_usd = float(a.get("price_usd") or 0.0)
            if p_usd <= 0:
                continue
            sym = str(a["symbol"]).upper()
            asset_by_sym[sym] = a
            cls = map_asset_class(str(a.get("asset_type") or ""))
            if cls in assets_by_class:
                assets_by_class[cls].append(a)

        # Current class values and weights
        class_values: dict[str, float] = {
            "COMMODITY": 0.0,
            "INTEREST": interest_total_usd,
            "US_GLOBAL": 0.0,
            "BIST": 0.0,
            "CRYPTO": 0.0,
        }
        positions_by_class: dict[str, list[dict[str, Any]]] = {
            "COMMODITY": [],
            "US_GLOBAL": [],
            "BIST": [],
            "CRYPTO": [],
        }
        for p in positions:
            cls = map_asset_class(str(p.get("asset_type") or ""))
            mv = float(p.get("market_value_usd") or 0.0)
            if cls in class_values:
                class_values[cls] += mv
            if cls in positions_by_class:
                positions_by_class[cls].append(p)

        eq = max(1.0, float(total_equity_usd))
        class_weights = {k: v / eq for k, v in class_values.items()}

        actions: list[AIAction] = []
        used_symbols: set[str] = set()
        sim_cash = max(0.0, float(cash_usd))

        # 1. Take-profit & Overweight rebalancing (SPOT_SELL)
        for p in positions:
            if len(actions) >= max_actions:
                break
            sym = str(p["symbol"]).upper()
            if sym not in asset_by_sym or sym in used_symbols:
                continue
            mv = float(p.get("market_value_usd") or 0.0)
            pnl_pct = float(p.get("pnl_pct") or 0.0)
            chg = float(asset_by_sym[sym].get("change_pct") or 0.0)
            curr = str(asset_by_sym[sym].get("currency") or "USD")
            if pnl_pct >= tp_threshold or chg > 9.0:
                sell_amt = round(min(mv * 0.35, max_order_usd), 2)
                if sell_amt >= min_trade_usd:
                    actions.append(
                        AIAction(
                            action_type="SPOT_SELL",
                            symbol=sym,
                            currency=curr,  # type: ignore[arg-type]
                            amount_usd=sell_amt,
                            reason_tr=(
                                f"{sym} pozisyonunda {pnl_pct:+.1f}% kâr (günlük {chg:+.2f}%) oluştu; "
                                f"{profile_tr} profil kâr realizasyonu kuralıyla ${sell_amt:.0f} kısmi satış yapıldı."
                            ),
                        )
                    )
                    used_symbols.add(sym)
                    sim_cash += sell_amt * 0.998
                    cls = map_asset_class(str(p.get("asset_type") or ""))
                    class_values[cls] = max(0.0, class_values[cls] - sell_amt)
                    class_weights[cls] = class_values[cls] / eq

        for cls, (_, _, max_b) in targets.items():
            if len(actions) >= max_actions or cls == "INTEREST":
                continue
            cur_w = class_weights.get(cls, 0.0)
            if cur_w > max_b + 0.03 and positions_by_class.get(cls):
                excess_usd = (cur_w - max_b) * eq
                # Pick lowest momentum / highest profit position in class
                cands = [
                    p for p in positions_by_class[cls]
                    if str(p["symbol"]).upper() in asset_by_sym
                    and str(p["symbol"]).upper() not in used_symbols
                ]
                if not cands:
                    continue
                cands.sort(
                    key=lambda p: (
                        float(asset_by_sym[str(p["symbol"]).upper()].get("change_pct") or 0.0),
                        -float(p.get("pnl_pct") or 0.0),
                    )
                )
                pick = cands[0]
                sym = str(pick["symbol"]).upper()
                mv = float(pick.get("market_value_usd") or 0.0)
                sell_amt = round(min(excess_usd, mv, max_order_usd), 2)
                if sell_amt >= min_trade_usd:
                    curr = str(asset_by_sym[sym].get("currency") or "USD")
                    actions.append(
                        AIAction(
                            action_type="SPOT_SELL",
                            symbol=sym,
                            currency=curr,  # type: ignore[arg-type]
                            amount_usd=sell_amt,
                            reason_tr=(
                                f"{CLASS_TR_LABELS[cls]} ağırlığı %{cur_w * 100:.1f} ile %{max_b * 100:.0f} "
                                f"üst bandını aştı; portföy dengesini korumak için {sym} pozisyonundan ${sell_amt:.0f} azaltım yapıldı."
                            ),
                        )
                    )
                    used_symbols.add(sym)
                    sim_cash += sell_amt * 0.998
                    class_values[cls] = max(0.0, class_values[cls] - sell_amt)
                    class_weights[cls] = class_values[cls] / eq

        # 2. Underweight class replenishment (SPOT_BUY / INTEREST_DEPOSIT)
        gaps: list[tuple[float, str, float]] = []
        for cls, (target_w, _, _) in targets.items():
            cur_w = class_weights.get(cls, 0.0)
            gap = target_w - cur_w
            if gap > 0.04:
                gaps.append((gap, cls, target_w))
        gaps.sort(reverse=True)

        # 3. Check if we need cash from interest vault for a big spot opportunity (>8% gap)
        if sim_cash < min_trade_usd and len(actions) < max_actions:
            big_spot_gaps = [g for g in gaps if g[1] != "INTEREST" and g[0] > 0.08]
            int_target = targets["INTEREST"][0]
            if big_spot_gaps and class_weights["INTEREST"] > int_target + 0.02:
                withdraw_need = min(
                    (class_weights["INTEREST"] - int_target) * eq,
                    big_spot_gaps[0][0] * eq,
                    max_order_usd,
                )
                # Withdraw from lower-yield vault first
                pref_curr = "USD" if vault_usd_val >= min_trade_usd else "TRY"
                avail_v = vault_usd_val if pref_curr == "USD" else vault_try_val
                w_amt = round(min(withdraw_need, avail_v), 2)
                v_sym = f"VAULT_{pref_curr}"
                if w_amt >= min_trade_usd and v_sym not in used_symbols:
                    actions.append(
                        AIAction(
                            action_type="INTEREST_WITHDRAW",
                            symbol=v_sym,
                            currency=pref_curr,  # type: ignore[arg-type]
                            amount_usd=w_amt,
                            reason_tr=(
                                f"{CLASS_TR_LABELS[big_spot_gaps[0][1]]} hedef açığını kapatmak için "
                                f"{pref_curr} faiz kasasından ${w_amt:.0f} likidite çekildi."
                            ),
                        )
                    )
                    used_symbols.add(v_sym)
                    sim_cash += w_amt

        for gap, cls, target_w in gaps:
            if len(actions) >= max_actions or sim_cash < min_trade_usd:
                break
            gap_usd = gap * eq

            if cls == "INTEREST":
                # Choose TRY vs USD vault based on real yield (when macro TUFE exists) or nominal yield
                neg_real_try = real_try_spread is not None and real_try_spread < -5.0
                if real_try_spread is not None:
                    if real_try_spread >= -2.0 and vault_try_val <= vault_usd_val * 1.5:
                        pref_curr, pref_rate = "TRY", rate_try
                    else:
                        pref_curr, pref_rate = "USD", rate_usd
                elif rate_try >= 30.0 and vault_try_val <= vault_usd_val * 1.5:
                    pref_curr, pref_rate = "TRY", rate_try
                else:
                    pref_curr, pref_rate = "USD", rate_usd
                v_sym = f"VAULT_{pref_curr}"
                if v_sym in used_symbols:
                    pref_curr = "USD" if pref_curr == "TRY" else "TRY"
                    pref_rate = rate_usd if pref_curr == "USD" else rate_try
                    v_sym = f"VAULT_{pref_curr}"
                if v_sym in used_symbols:
                    continue
                dep_amt = round(min(gap_usd, max_order_usd, sim_cash), 2)
                if dep_amt >= min_trade_usd:
                    if neg_real_try and pref_curr == "USD" and tufe_yoy is not None:
                        dep_reason = (
                            f"Yıllık %{tufe_yoy:.1f} TÜFE karşısında TRY reel getirisi negatif "
                            f"({real_try_spread:+.1f} puan) olduğundan %{pref_rate:.1f} USD faiz kasasına "
                            f"%{target_w * 100:.1f} hedefi için ${dep_amt:.0f} yatırıldı."
                        )
                    else:
                        dep_reason = (
                            f"Yıllık %{pref_rate:.1f} {pref_curr} faiz getirisiyle boşta duran nakdi "
                            f"değerlendirip sabit getiri ağırlığını %{target_w * 100:.1f} hedefine taşımak için ${dep_amt:.0f} yatırıldı."
                        )
                    actions.append(
                        AIAction(
                            action_type="INTEREST_DEPOSIT",
                            symbol=v_sym,
                            currency=pref_curr,  # type: ignore[arg-type]
                            amount_usd=dep_amt,
                            reason_tr=dep_reason[:320],
                        )
                    )
                    used_symbols.add(v_sym)
                    sim_cash = max(0.0, sim_cash - dep_amt)
                continue

            # Spot class candidate selection via momentum + optional fundamental bonus
            if regime == "RISK_OFF" and cls == "CRYPTO":
                continue

            candidates = [
                a for a in assets_by_class.get(cls, [])
                if str(a["symbol"]).upper() not in used_symbols
            ]
            scored: list[tuple[float, dict[str, Any], dict[str, Any] | None]] = []
            for a in candidates:
                chg = float(a.get("change_pct") or 0.0)
                base_sc = score_momentum(chg, cls)
                if base_sc > 0.0:
                    cand_sym = str(a["symbol"]).upper()
                    f_data = fmap.get(cand_sym)
                    total_sc = base_sc + score_fundamental_bonus(a, f_data)
                    scored.append((total_sc, a, f_data))
            if not scored:
                continue
            scored.sort(key=lambda x: x[0], reverse=True)
            best, best_fd = scored[0][1], scored[0][2]
            sym = str(best["symbol"]).upper()
            chg = float(best.get("change_pct") or 0.0)
            curr = str(best.get("currency") or "USD")
            cur_w = class_weights.get(cls, 0.0)
            buy_amt = round(min(gap_usd, max_order_usd, sim_cash * 0.998), 2)
            if buy_amt >= min_trade_usd:
                fund_suffix = _format_fundamental_suffix(best, best_fd)
                buy_reason = (
                    f"{sym} günlük {chg:+.2f}% değişimle {CLASS_TR_LABELS[cls]} sınıfında en güçlü "
                    f"sağlıklı momentumu sergiliyor{fund_suffix}; sınıf ağırlığını %{cur_w * 100:.1f} seviyesinden "
                    f"%{target_w * 100:.1f} hedefine yaklaştırmak için ${buy_amt:.0f} alım yapıldı."
                )
                actions.append(
                    AIAction(
                        action_type="SPOT_BUY",
                        symbol=sym,
                        currency=curr,  # type: ignore[arg-type]
                        amount_usd=buy_amt,
                        reason_tr=buy_reason[:320],
                    )
                )
                used_symbols.add(sym)
                sim_cash = max(0.0, sim_cash - buy_amt)

        # 4. Idle cash parking (>15% of portfolio remains uninvested)
        if len(actions) < max_actions and sim_cash > eq * 0.15:
            excess_cash = sim_cash - (eq * 0.10)
            neg_real_try = real_try_spread is not None and real_try_spread < -5.0
            if real_try_spread is not None:
                pref_curr, pref_rate = ("TRY", rate_try) if real_try_spread >= -2.0 else ("USD", rate_usd)
            else:
                pref_curr, pref_rate = ("TRY", rate_try) if rate_try >= 30.0 else ("USD", rate_usd)
            v_sym = f"VAULT_{pref_curr}"
            if v_sym in used_symbols:
                pref_curr = "USD" if pref_curr == "TRY" else "TRY"
                pref_rate = rate_usd if pref_curr == "USD" else rate_try
                v_sym = f"VAULT_{pref_curr}"
            park_amt = round(min(excess_cash, max_order_usd, sim_cash), 2)
            if park_amt >= min_trade_usd and v_sym not in used_symbols:
                if neg_real_try and pref_curr == "USD" and tufe_yoy is not None:
                    park_reason = (
                        f"Serbest nakit oranı %{(sim_cash / eq) * 100:.1f}; yıllık %{tufe_yoy:.1f} TÜFE "
                        f"karşısında TRY reel getirisi negatif ({real_try_spread:+.1f}) olduğundan "
                        f"%{pref_rate:.1f} USD kasaya ${park_amt:.0f} park edildi."
                    )
                else:
                    park_reason = (
                        f"Serbest nakit oranı %{(sim_cash / eq) * 100:.1f} seviyesinde; yıllık %{pref_rate:.1f} "
                        f"{pref_curr} faiz getirisi için ${park_amt:.0f} boş nakit kasaya park edildi."
                    )
                actions.append(
                    AIAction(
                        action_type="INTEREST_DEPOSIT",
                        symbol=v_sym,
                        currency=pref_curr,  # type: ignore[arg-type]
                        amount_usd=park_amt,
                        reason_tr=park_reason[:320],
                    )
                )
                used_symbols.add(v_sym)
                sim_cash = max(0.0, sim_cash - park_amt)

        # 5. HOLD fallback if no rule triggered
        if not actions:
            actions.append(
                AIAction(
                    action_type="HOLD",
                    symbol="CASH",
                    currency="USD",
                    amount_usd=0.0,
                    reason_tr=(
                        f"Portföy dağılımı {profile_tr} profil hedef bantlarıyla uyumlu (rejim: {regime}); "
                        f"komisyon maliyeti oluşturmamak için mevcut pozisyonlar korundu."
                    ),
                )
            )
            summary = (
                f"Piyasa rejimi {regime}. {profile_tr} profil hedef bantları korunduğu için "
                f"bu turda yeni işlem açılmadı ve mevcut dağılım muhafaza edildi."
            )
        else:
            acted_syms = ", ".join(a.symbol for a in actions)
            summary = (
                f"Piyasa rejimi {regime} olarak değerlendirildi. {profile_tr} profil hedef ağırlıkları ve "
                f"momentum puanlarına göre {len(actions)} aksiyon ({acted_syms}) üretildi."
            )
            if tufe_yoy is not None and real_try_spread is not None and real_try_spread < -5.0:
                summary += (
                    f" Yıllık %{tufe_yoy:.1f} TÜFE ve negatif reel TRY faizi ({real_try_spread:+.1f} puan) "
                    f"nedeniyle Altın ve USD kasa önceliklendirildi."
                )

        return AIDecisionResponse(
            summary_tr=summary[:500],
            market_regime=regime,
            actions=actions[:max_actions],
        )


def decide_builtin_quant(
    *,
    risk_profile: str,
    total_equity_usd: float,
    cash_usd: float,
    positions: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    interest_accounts: list[dict[str, Any]],
    max_actions: int = 4,
    min_trade_usd: float = 10.0,
    fundamentals_map: dict[str, dict[str, Any]] | None = None,
    macro_data: dict[str, Any] | None = None,
) -> AIDecisionResponse:
    """Module-level convenience wrapper around QuantPortfolioAI.decide()."""
    return QuantPortfolioAI().decide(
        risk_profile=risk_profile,
        total_equity_usd=total_equity_usd,
        cash_usd=cash_usd,
        positions=positions,
        assets=assets,
        interest_accounts=interest_accounts,
        max_actions=max_actions,
        min_trade_usd=min_trade_usd,
        fundamentals_map=fundamentals_map,
        macro_data=macro_data,
    )
