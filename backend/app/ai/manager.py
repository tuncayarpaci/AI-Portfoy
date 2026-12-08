from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

import orjson

from app.ai.assistant import AskRateLimiter, answer_question_builtin
from app.ai.crypto import CryptoError, decrypt_secret, encrypt_secret, mask_api_key
from app.ai.guardrails import validate_and_sanitize_decision
from app.ai.llm_client import (
    LLMClientError,
    SUPPORTED_LLM_PROVIDERS,
    fetch_live_models,
    get_default_model,
    request_llm_decision,
    request_llm_text,
    test_llm_connection,
)
from app.ai.prompts import (
    ASSISTANT_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    build_assistant_user_prompt,
    build_user_prompt,
    sanitize_user_question,
)
from app.ai.quant_engine import QUANT_MODEL_NAME, QuantPortfolioAI, map_asset_class
from app.ai.schemas import AITurnResult, EngineMode
from app.config import Settings
from app.db.database import Database, resolve_portfolio_id, utc_now_iso
from app.errors import AppError
from app.market.fundamentals_feed import FundamentalsService
from app.portfolio.interest import InterestService
from app.portfolio.spot import SpotService
from app.portfolio.summary import PortfolioSummaryService
from app.routers.duel import compute_duel_leader

logger = logging.getLogger(__name__)


class AiPortfolioManager:
    """Hybrid AI portfolio manager: LLM (Gemini/OpenAI) with deterministic quant fallback & guardrails."""

    MAX_CONCURRENT_ASKS = 2

    def __init__(
        self,
        settings: Settings,
        db: Database,
        spot_service: SpotService,
        interest_service: InterestService,
        summary_service: PortfolioSummaryService,
        fundamentals_service: FundamentalsService | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.spot_service = spot_service
        self.interest_service = interest_service
        self.summary_service = summary_service
        self.fundamentals_service = fundamentals_service
        self.quant_ai = QuantPortfolioAI()
        self._ask_rate_limiter = AskRateLimiter()
        self._ask_active_count = 0
        self._lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    @property
    def is_busy(self) -> bool:
        return self._lock.locked()

    async def _resolve_llm_credentials(self) -> dict[str, Any]:
        row = await self.db.fetchone(
            "SELECT provider, model, api_key_enc, api_key_hint, updated_at FROM ai_llm_settings WHERE id = 1"
        )
        db_provider = str(row["provider"]).strip().lower() if row and row.get("provider") else "gemini"
        db_model = str(row["model"]).strip() if row and row.get("model") else get_default_model(db_provider)
        api_key_enc = row.get("api_key_enc") if row else None
        api_key_hint = row.get("api_key_hint") if row else None

        if api_key_enc:
            try:
                decrypted = decrypt_secret(
                    str(api_key_enc),
                    database_path=self.settings.database_path,
                    env_key=self.settings.llm_encryption_key or None,
                )
                return {
                    "provider": db_provider,
                    "model": db_model,
                    "api_key": decrypted,
                    "has_api_key": True,
                    "api_key_hint": str(api_key_hint) if api_key_hint else mask_api_key(decrypted),
                    "source": "db",
                }
            except CryptoError:
                logger.warning("Kayıtlı LLM API anahtarı çözülemedi; env/builtin fallback kullanılacak")

        env_api_key = (self.settings.llm_api_key or "").strip()
        if env_api_key:
            env_provider = (self.settings.llm_provider or db_provider or "gemini").strip().lower()
            env_model = (self.settings.llm_model or "").strip() or get_default_model(env_provider)
            return {
                "provider": env_provider,
                "model": env_model,
                "api_key": env_api_key,
                "has_api_key": True,
                "api_key_hint": mask_api_key(env_api_key),
                "source": "env",
            }

        return {
            "provider": db_provider,
            "model": db_model,
            "api_key": "",
            "has_api_key": False,
            "api_key_hint": None,
            "source": "none",
        }

    async def get_llm_settings(self) -> dict[str, Any]:
        creds = await self._resolve_llm_credentials()
        return {
            "provider": creds["provider"],
            "model": creds["model"],
            "has_api_key": creds["has_api_key"],
            "api_key_hint": creds["api_key_hint"],
            "source": creds["source"],
            "providers": SUPPORTED_LLM_PROVIDERS,
        }

    async def update_llm_settings(
        self,
        *,
        provider: str,
        model: str,
        api_key: str | None = None,
        clear_api_key: bool = False,
    ) -> dict[str, Any]:
        clean_provider = provider.strip().lower()
        clean_model = model.strip() or get_default_model(clean_provider)
        now = utc_now_iso()

        async with self.db.transaction() as conn:
            await conn.execute(
                """
                INSERT OR IGNORE INTO ai_llm_settings (id, provider, model, updated_at)
                VALUES (1, ?, ?, ?)
                """,
                (clean_provider, clean_model, now),
            )
            if clear_api_key:
                await conn.execute(
                    """
                    UPDATE ai_llm_settings
                    SET provider = ?, model = ?, api_key_enc = NULL, api_key_hint = NULL, updated_at = ?
                    WHERE id = 1
                    """,
                    (clean_provider, clean_model, now),
                )
            elif api_key is not None and api_key.strip():
                raw_key = api_key.strip()
                enc = encrypt_secret(
                    raw_key,
                    database_path=self.settings.database_path,
                    env_key=self.settings.llm_encryption_key or None,
                )
                hint = mask_api_key(raw_key)
                await conn.execute(
                    """
                    UPDATE ai_llm_settings
                    SET provider = ?, model = ?, api_key_enc = ?, api_key_hint = ?, updated_at = ?
                    WHERE id = 1
                    """,
                    (clean_provider, clean_model, enc, hint, now),
                )
            else:
                await conn.execute(
                    """
                    UPDATE ai_llm_settings
                    SET provider = ?, model = ?, updated_at = ?
                    WHERE id = 1
                    """,
                    (clean_provider, clean_model, now),
                )

        return await self.get_llm_settings()

    async def test_llm_settings(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
    ) -> dict[str, Any]:
        creds = await self._resolve_llm_credentials()
        eff_provider = (provider or creds["provider"]).strip().lower()
        if model and model.strip():
            eff_model = model.strip()
        elif eff_provider == creds["provider"]:
            eff_model = creds["model"]
        else:
            eff_model = get_default_model(eff_provider)
        eff_key = (api_key or "").strip() or creds["api_key"]

        return await test_llm_connection(
            provider=eff_provider,
            model=eff_model,
            api_key=eff_key,
            timeout_sec=min(12.0, max(2.0, float(self.settings.llm_timeout_sec))),
        )

    async def fetch_llm_models(
        self,
        *,
        provider: str,
        api_key: str | None = None,
    ) -> dict[str, Any]:
        eff_provider = (provider or "").strip().lower()
        eff_key = (api_key or "").strip()
        if not eff_key:
            creds = await self._resolve_llm_credentials()
            eff_key = str(creds.get("api_key") or "").strip()
        if not eff_key:
            raise AppError(
                "Canlı model listesini çekmek için API anahtarı gereklidir",
                status_code=400,
                code="LLM_API_KEY_REQUIRED",
            )
        try:
            models = await fetch_live_models(
                provider=eff_provider,
                api_key=eff_key,
                timeout_sec=min(12.0, max(2.0, float(self.settings.llm_timeout_sec))),
            )
        except LLMClientError as exc:
            raise AppError(
                str(exc),
                status_code=502,
                code="LLM_MODELS_FETCH_FAILED",
            ) from exc
        return {
            "ok": True,
            "provider": eff_provider,
            "count": len(models),
            "models": models,
        }

    async def get_config(
        self,
        portfolio_id: str = "AI",
        *,
        include_secrets: bool = True,
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        row = await self.db.get_portfolio(pid)
        creds = await self._resolve_llm_credentials()
        has_key = bool(creds["has_api_key"])
        provider = str(creds["provider"])
        return {
            "ai_enabled": bool(row["ai_enabled"]),
            "ai_risk_profile": str(row["ai_risk_profile"]),
            "ai_schedule_minutes": int(row["ai_schedule_minutes"]),
            "ai_last_run_at": row["ai_last_run_at"],
            "engine_mode_configured": f"LLM_{provider.upper()}" if has_key else "QUANT_BUILTIN",
            "llm_provider": provider if has_key else "builtin",
            "llm_model": str(creds["model"]),
            "has_api_key": has_key,
            "api_key_hint": creds["api_key_hint"] if include_secrets else None,
            "is_busy": self.is_busy,
        }

    async def update_config(
        self,
        *,
        ai_enabled: bool | None = None,
        ai_risk_profile: str | None = None,
        ai_schedule_minutes: int | None = None,
        portfolio_id: str = "AI",
    ) -> dict[str, Any]:
        pid = portfolio_id.upper()
        updates: dict[str, Any] = {}
        if ai_enabled is not None:
            updates["ai_enabled"] = 1 if ai_enabled else 0
        if ai_risk_profile is not None:
            updates["ai_risk_profile"] = ai_risk_profile.upper()
        if ai_schedule_minutes is not None:
            updates["ai_schedule_minutes"] = int(ai_schedule_minutes)
        if updates:
            updates["updated_at"] = utc_now_iso()
            cols = list(updates.keys())
            set_clause = ", ".join(f"{c} = ?" for c in cols)
            vals = [updates[c] for c in cols]
            vals.append(pid)
            async with self.db.transaction() as conn:
                await conn.execute(
                    f"UPDATE portfolios SET {set_clause} WHERE id = ?",
                    tuple(vals),
                )
        return await self.get_config(portfolio_id=pid)

    async def get_decisions(
        self,
        limit: int = 25,
        *,
        user_id: int | None = None,
        portfolio_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if portfolio_id is not None:
            pid = portfolio_id.upper()
        else:
            pid = resolve_portfolio_id(user_id if user_id is not None else 1, "AI")
        rows = await self.db.fetchall(
            """
            SELECT * FROM ai_decision_logs
            WHERE portfolio_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (pid, max(1, min(limit, 100))),
        )
        out: list[dict[str, Any]] = []
        for r in rows:
            out.append(
                {
                    "id": int(r["id"]),
                    "engine_mode": r["engine_mode"],
                    "provider": r["provider"],
                    "model_name": r["model_name"],
                    "risk_profile": r["risk_profile"],
                    "market_regime": r["market_regime"],
                    "summary_tr": r["summary_tr"],
                    "actions": orjson.loads(r["actions_json"]) if r["actions_json"] else [],
                    "executed": orjson.loads(r["executed_json"]) if r["executed_json"] else [],
                    "rejected": orjson.loads(r["rejected_json"]) if r["rejected_json"] else [],
                    "equity_before_usd": float(r["equity_before_usd"]),
                    "equity_after_usd": float(r["equity_after_usd"]),
                    "latency_ms": int(r["latency_ms"]),
                    "prompt_tokens": r["prompt_tokens"],
                    "completion_tokens": r["completion_tokens"],
                    "fallback_reason": r["fallback_reason"],
                    "created_at": r["created_at"],
                }
            )
        return out

    async def run_turn(
        self,
        *,
        trigger: str = "MANUAL",
        force_quant: bool = False,
        user_id: int = 1,
        is_admin: bool = True,
    ) -> dict[str, Any]:
        ai_pid = resolve_portfolio_id(user_id, "AI")
        if trigger == "MANUAL" and not is_admin:
            daily_limit = max(1, int(self.settings.ai_daily_manual_limit))
            today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            cnt_row = await self.db.fetchone(
                """
                SELECT count FROM ai_manual_usage
                WHERE user_id = ? AND usage_date = ?
                """,
                (user_id, today_utc),
            )
            used_today = int(cnt_row["count"]) if cnt_row is not None else 0
            if used_today >= daily_limit:
                raise AppError(
                    f"Günlük manuel yapay zekâ tur limitine ulaşıldı ({daily_limit}/gün).",
                    status_code=429,
                    code="AI_DAILY_LIMIT",
                )

        if self._lock.locked():
            raise AppError(
                "Yapay zekâ portföy turu şu anda çalışıyor, lütfen bekleyin",
                status_code=429,
                code="AI_BUSY",
            )

        async with self._lock:
            return await self._execute_turn_locked(
                trigger=trigger,
                force_quant=force_quant,
                ai_pid=ai_pid,
                user_id=user_id,
                is_admin=is_admin,
            )

    async def _execute_turn_locked(
        self,
        *,
        trigger: str,
        force_quant: bool,
        ai_pid: str = "AI",
        user_id: int = 1,
        is_admin: bool = True,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        ai_portfolio = await self.db.get_portfolio(ai_pid)
        risk_profile = str(ai_portfolio["ai_risk_profile"])
        summary_before = await self.summary_service.get_summary(portfolio_id=ai_pid)
        positions_resp = await self.summary_service.get_positions(status="open", asset_type="all", portfolio_id=ai_pid)
        positions = [p for p in positions_resp["positions"] if p["asset_type"] != "OPTION"]
        interest_resp = await self.interest_service.get_accounts(portfolio_id=ai_pid)
        quotes_resp = await self.spot_service.get_quotes()

        assets: list[dict[str, Any]] = quotes_resp.get("assets") or []
        usd_try_rate = float(quotes_resp.get("usd_try_rate") or 0.0)
        equity_before = float(summary_before["equity_usd"])
        cash_usd = float(summary_before["cash_usd"])

        # Allowed symbols for spot orders (valid positive price_usd)
        allowed_symbols: dict[str, dict[str, Any]] = {
            str(a["symbol"]).upper(): a
            for a in assets
            if float(a.get("price_usd") or 0.0) > 0
        }
        positions_by_symbol: dict[str, float] = {
            str(p["symbol"]).upper(): float(p.get("market_value_usd") or 0.0)
            for p in positions
        }
        vault_usd_by_currency: dict[str, float] = {"USD": 0.0, "TRY": 0.0}
        rate_usd, rate_try = 4.5, 40.0
        for acc in interest_resp["accounts"]:
            curr = str(acc["currency"]).upper()
            vault_usd_by_currency[curr] = float(acc.get("total_usd") or 0.0)
            if curr == "USD":
                rate_usd = float(acc.get("annual_rate_pct") or 4.5)
            elif curr == "TRY":
                rate_try = float(acc.get("annual_rate_pct") or 40.0)

        # Compute class weights for prompt
        eq_denom = max(1.0, equity_before)
        cw_vals = {"COMMODITY": 0.0, "INTEREST": vault_usd_by_currency["USD"] + vault_usd_by_currency["TRY"], "US_GLOBAL": 0.0, "BIST": 0.0, "CRYPTO": 0.0}
        for p in positions:
            cls = map_asset_class(str(p.get("asset_type") or ""))
            if cls in cw_vals:
                cw_vals[cls] += float(p.get("market_value_usd") or 0.0)
        class_weights = {k: v / eq_denom for k, v in cw_vals.items()}

        engine_mode: EngineMode = "QUANT_BUILTIN"
        provider = "builtin"
        model_name = QUANT_MODEL_NAME
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        fallback_reason: str | None = None
        raw_decision = None

        # Best-effort fundamentals, KAP disclosures and macro context (never breaks AI turn)
        fundamentals_map: dict[str, dict[str, Any]] = {}
        kap_items: list[dict[str, Any]] = []
        macro_data: dict[str, Any] | None = None
        if self.fundamentals_service is not None:
            valid_symbols = list(allowed_symbols.keys())
            bist_symbols = [
                sym
                for sym, a in allowed_symbols.items()
                if str(a.get("asset_type") or "").upper() == "BIST_STOCK"
            ]
            try:
                res_fund = await asyncio.wait_for(
                    self.fundamentals_service.get_fundamentals_bulk(valid_symbols, timeout_sec=3.0),
                    timeout=3.5,
                )
                if isinstance(res_fund, dict):
                    fundamentals_map = res_fund
            except Exception as exc:
                logger.warning("AI fundamentals bulk fetch skipped: %s", exc)

            if bist_symbols:
                try:
                    res_kap = await asyncio.wait_for(
                        self.fundamentals_service.get_recent_kap(bist_symbols, limit_total=8),
                        timeout=2.0,
                    )
                    if isinstance(res_kap, list):
                        kap_items = res_kap
                except Exception as exc:
                    logger.warning("AI KAP disclosures fetch skipped: %s", exc)

            try:
                res_macro = await asyncio.wait_for(
                    self.fundamentals_service.get_macro_summary(),
                    timeout=2.0,
                )
                if isinstance(res_macro, dict):
                    macro_data = res_macro
            except Exception as exc:
                logger.warning("AI macro summary fetch skipped: %s", exc)

        creds = await self._resolve_llm_credentials()
        has_llm_key = bool(creds["api_key"]) and not force_quant
        if has_llm_key:
            user_prompt, _ = build_user_prompt(
                utc_now=utc_now_iso(),
                risk_profile=risk_profile,
                usd_try_rate=usd_try_rate,
                total_equity_usd=equity_before,
                cash_usd=cash_usd,
                vault_usd=vault_usd_by_currency["USD"],
                rate_usd=rate_usd,
                vault_try_usd=vault_usd_by_currency["TRY"],
                rate_try=rate_try,
                class_weights=class_weights,
                positions=positions,
                assets=assets,
                min_trade_usd=self.settings.ai_min_trade_usd,
                fundamentals_map=fundamentals_map,
                kap_items=kap_items,
                macro_data=macro_data,
            )
            effective_settings = self.settings.model_copy(
                update={
                    "llm_provider": creds["provider"],
                    "llm_model": creds["model"],
                    "llm_api_key": creds["api_key"],
                }
            )
            try:
                raw_decision, call_res = await request_llm_decision(
                    settings=effective_settings,
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                )
                engine_mode = "LLM"
                provider = call_res.provider
                model_name = call_res.model_name
                prompt_tokens = call_res.prompt_tokens
                completion_tokens = call_res.completion_tokens
            except LLMClientError as exc:
                fallback_reason = str(exc)
                engine_mode = "QUANT_FALLBACK"
                provider = "builtin"
                model_name = QUANT_MODEL_NAME
                logger.warning("AI LLM fallback triggered (%s): %s", trigger, fallback_reason)

        if raw_decision is None:
            raw_decision = self.quant_ai.decide(
                risk_profile=risk_profile,
                total_equity_usd=equity_before,
                cash_usd=cash_usd,
                positions=positions,
                assets=assets,
                interest_accounts=interest_resp["accounts"],
                max_actions=self.settings.ai_max_actions_per_turn,
                min_trade_usd=self.settings.ai_min_trade_usd,
                fundamentals_map=fundamentals_map,
                macro_data=macro_data,
            )

        sanitized = validate_and_sanitize_decision(
            raw_decision,
            risk_profile=risk_profile,
            total_equity_usd=equity_before,
            cash_usd=cash_usd,
            allowed_symbols=allowed_symbols,
            positions_by_symbol=positions_by_symbol,
            vault_usd_by_currency=vault_usd_by_currency,
            max_actions=self.settings.ai_max_actions_per_turn,
            min_trade_usd=self.settings.ai_min_trade_usd,
        )

        final_decision = sanitized.decision
        rejected = list(sanitized.rejected_actions)
        executed: list[dict[str, Any]] = []

        for act in final_decision.actions:
            if act.action_type == "HOLD":
                executed.append(
                    {
                        "action_type": "HOLD",
                        "symbol": "CASH",
                        "amount_usd": 0.0,
                        "status": "OK",
                        "reason_tr": act.reason_tr,
                    }
                )
                continue

            try:
                if act.action_type == "SPOT_BUY":
                    res = await self.spot_service.execute_order(
                        symbol=act.symbol,
                        action="BUY",
                        amount_usd=act.amount_usd,
                        portfolio_id=ai_pid,
                    )
                    executed.append({"action_type": "SPOT_BUY", "status": "OK", "reason_tr": act.reason_tr, **res})
                elif act.action_type == "SPOT_SELL":
                    res = await self.spot_service.execute_order(
                        symbol=act.symbol,
                        action="SELL",
                        amount_usd=act.amount_usd,
                        portfolio_id=ai_pid,
                    )
                    executed.append({"action_type": "SPOT_SELL", "status": "OK", "reason_tr": act.reason_tr, **res})
                elif act.action_type == "INTEREST_DEPOSIT":
                    res = await self.interest_service.deposit(
                        currency=act.currency,
                        amount_usd=act.amount_usd,
                        portfolio_id=ai_pid,
                    )
                    executed.append({"action_type": "INTEREST_DEPOSIT", "status": "OK", "reason_tr": act.reason_tr, **res})
                elif act.action_type == "INTEREST_WITHDRAW":
                    res = await self.interest_service.withdraw(
                        currency=act.currency,
                        amount_usd=act.amount_usd,
                        portfolio_id=ai_pid,
                    )
                    executed.append({"action_type": "INTEREST_WITHDRAW", "status": "OK", "reason_tr": act.reason_tr, **res})
            except Exception as exc:
                rejected.append({"action": act.model_dump(), "reason": f"Yürütme hatası: {exc}"})

        summary_after = await self.summary_service.get_summary(portfolio_id=ai_pid)
        equity_after = float(summary_after["equity_usd"])
        latency_ms = int((time.monotonic() - t0) * 1000)
        now_iso = utc_now_iso()
        actions_dump = [a.model_dump() for a in final_decision.actions]

        async with self.db.transaction() as conn:
            cur = await conn.execute(
                """
                INSERT INTO ai_decision_logs (
                    portfolio_id, engine_mode, provider, model_name, risk_profile,
                    market_regime, summary_tr, actions_json, executed_json, rejected_json,
                    equity_before_usd, equity_after_usd, latency_ms,
                    prompt_tokens, completion_tokens, fallback_reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ai_pid,
                    engine_mode,
                    provider,
                    model_name,
                    risk_profile,
                    final_decision.market_regime,
                    final_decision.summary_tr,
                    orjson.dumps(actions_dump).decode("utf-8"),
                    orjson.dumps(executed).decode("utf-8"),
                    orjson.dumps(rejected).decode("utf-8"),
                    equity_before,
                    equity_after,
                    latency_ms,
                    prompt_tokens,
                    completion_tokens,
                    fallback_reason,
                    now_iso,
                ),
            )
            decision_id = int(cur.lastrowid)
            await conn.execute(
                "UPDATE portfolios SET ai_last_run_at = ?, updated_at = ? WHERE id = ?",
                (now_iso, now_iso, ai_pid),
            )
            if trigger == "MANUAL" and not is_admin:
                today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                await conn.execute(
                    """
                    INSERT INTO ai_manual_usage (user_id, usage_date, count)
                    VALUES (?, ?, 1)
                    ON CONFLICT(user_id, usage_date)
                    DO UPDATE SET count = count + 1
                    """,
                    (user_id, today_utc),
                )

        await self.summary_service.record_equity_snapshot(portfolio_id=ai_pid)

        return AITurnResult(
            decision_id=decision_id,
            engine_mode=engine_mode,
            provider=provider,
            model_name=model_name,
            risk_profile=risk_profile,  # type: ignore[arg-type]
            market_regime=final_decision.market_regime,
            summary_tr=final_decision.summary_tr,
            actions=actions_dump,
            executed=executed,
            rejected=rejected,
            equity_before_usd=equity_before,
            equity_after_usd=equity_after,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            fallback_reason=fallback_reason,
            created_at=now_iso,
        ).model_dump()

    async def ask_question(
        self,
        *,
        question: str,
        client_key: str = "global",
        user_id: int = 1,
    ) -> dict[str, Any]:
        """Read-only natural-language portfolio & market Q&A assistant (never trades)."""
        if not self._ask_rate_limiter.allow(client_key):
            raise AppError(
                "Çok fazla soru gönderildi (dakikada en fazla 12 soru). Lütfen kısa süre bekleyin.",
                status_code=429,
                code="RATE_LIMITED",
            )

        safe_q = sanitize_user_question(question, max_len=1000)
        if len(safe_q) < 3 or len(safe_q) > 500:
            raise AppError(
                "Soru temizleme sonrası 3 ile 500 karakter arasında olmalıdır",
                status_code=400,
                code="INVALID_QUESTION",
            )

        if self._ask_active_count >= self.MAX_CONCURRENT_ASKS:
            raise AppError(
                "Asistan şu an yoğun, lütfen birkaç saniye sonra tekrar deneyin.",
                status_code=429,
                code="AI_ASK_BUSY",
            )

        user_pid = resolve_portfolio_id(user_id, "USER")
        ai_pid = resolve_portfolio_id(user_id, "AI")
        self._ask_active_count += 1
        try:
            t0 = time.monotonic()

            user_summary = await self.summary_service.get_summary(portfolio_id=user_pid)
            ai_summary = await self.summary_service.get_summary(portfolio_id=ai_pid)
            duel_leader = compute_duel_leader(
                float(user_summary["equity_usd"]),
                float(ai_summary["equity_usd"]),
            )
            positions_resp = await self.summary_service.get_positions(
                status="open",
                asset_type="all",
                portfolio_id=user_pid,
            )
            user_positions = [p for p in positions_resp["positions"] if p["asset_type"] != "OPTION"]
            interest_resp = await self.interest_service.get_accounts(portfolio_id=user_pid)
            quotes_resp = await self.spot_service.get_quotes()
            assets: list[dict[str, Any]] = quotes_resp.get("assets") or []
            usd_try_rate = float(quotes_resp.get("usd_try_rate") or 0.0)

            fundamentals_map: dict[str, dict[str, Any]] = {}
            kap_items: list[dict[str, Any]] = []
            macro_data: dict[str, Any] = {}

            if self.fundamentals_service is not None:
                all_symbols = [str(a["symbol"]).upper() for a in assets if a.get("symbol")]
                bist_symbols = [
                    str(a["symbol"]).upper()
                    for a in assets
                    if str(a.get("asset_type") or "").upper() == "BIST_STOCK"
                    or str(a.get("symbol") or "").upper().endswith(".IS")
                ]
                # Include any held BIST symbols even if not in assets list
                for p in user_positions:
                    psym = str(p.get("symbol") or "").upper()
                    if psym and psym not in all_symbols:
                        all_symbols.append(psym)
                    if (
                        str(p.get("asset_type") or "").upper() == "BIST_STOCK"
                        or psym.endswith(".IS")
                    ) and psym not in bist_symbols:
                        bist_symbols.append(psym)

                try:
                    res_fund = await self.fundamentals_service.get_fundamentals_bulk(
                        all_symbols,
                        timeout_sec=0.0,
                    )
                    if isinstance(res_fund, dict):
                        fundamentals_map = res_fund
                except Exception as exc:
                    logger.debug("Assistant fundamentals cache read skipped: %s", exc)

                if bist_symbols:
                    try:
                        res_kap = await self.fundamentals_service.get_recent_kap(
                            bist_symbols,
                            limit_total=8,
                            allow_fetch=False,
                        )
                        if isinstance(res_kap, list):
                            kap_items = res_kap
                    except Exception as exc:
                        logger.debug("Assistant KAP cache read skipped: %s", exc)

                try:
                    res_macro = await self.fundamentals_service.get_macro_summary(allow_fetch=False)
                    if isinstance(res_macro, dict):
                        macro_data = res_macro
                except Exception as exc:
                    logger.debug("Assistant macro cache read skipped: %s", exc)

            creds = await self._resolve_llm_credentials()
            has_llm_key = bool(creds["api_key"])

            answer_tr: str | None = None
            engine_mode = "BUILTIN"
            model_name: str | None = None

            if has_llm_key:
                user_prompt = build_assistant_user_prompt(
                    utc_now=utc_now_iso(),
                    question=safe_q,
                    usd_try_rate=usd_try_rate,
                    user_summary=user_summary,
                    ai_summary=ai_summary,
                    duel_leader=duel_leader,
                    user_positions=user_positions,
                    user_interest_accounts=interest_resp["accounts"],
                    assets=assets,
                    fundamentals_map=fundamentals_map,
                    kap_items=kap_items,
                    macro_data=macro_data,
                )
                effective_settings = self.settings.model_copy(
                    update={
                        "llm_provider": creds["provider"],
                        "llm_model": creds["model"],
                        "llm_api_key": creds["api_key"],
                    }
                )
                try:
                    call_res = await request_llm_text(
                        settings=effective_settings,
                        system_prompt=ASSISTANT_SYSTEM_PROMPT,
                        user_prompt=user_prompt,
                        max_tokens=750,
                        temperature=0.25,
                        timeout_sec=min(20.0, float(self.settings.llm_timeout_sec)),
                    )
                    cleaned_ans = call_res.raw_text.strip()
                    if cleaned_ans:
                        answer_tr = cleaned_ans
                        engine_mode = "LLM"
                        model_name = call_res.model_name
                    else:
                        engine_mode = "BUILTIN_FALLBACK"
                        model_name = None
                except (LLMClientError, Exception) as exc:
                    logger.warning("AI assistant LLM fallback triggered: %s", exc)
                    engine_mode = "BUILTIN_FALLBACK"
                    model_name = None

            if not answer_tr:
                answer_tr = answer_question_builtin(
                    question=safe_q,
                    user_summary=user_summary,
                    ai_summary=ai_summary,
                    duel_leader=duel_leader,
                    user_positions=user_positions,
                    user_interest_accounts=interest_resp["accounts"],
                    assets=assets,
                    fundamentals_map=fundamentals_map,
                    kap_items=kap_items,
                    macro_data=macro_data,
                    usd_try_rate=usd_try_rate,
                )

            tufe_val = macro_data.get("tufe_yoy_pct")
            tufe_yoy_pct = float(tufe_val) if tufe_val is not None else None
            latency_ms = int((time.monotonic() - t0) * 1000)

            return {
                "answer_tr": answer_tr,
                "engine_mode": engine_mode,
                "model_name": model_name,
                "latency_ms": latency_ms,
                "context_summary": {
                    "positions_count": len(user_positions),
                    "kap_count": len(kap_items),
                    "tufe_yoy_pct": tufe_yoy_pct,
                },
            }
        finally:
            self._ask_active_count = max(0, self._ask_active_count - 1)

    async def ai_scheduler_loop(self) -> None:
        """Periodic scheduler: waits 60s on startup to avoid boot spam, then checks every 60s."""
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=60.0)
            return
        except asyncio.TimeoutError:
            pass

        while not self._stop_event.is_set():
            try:
                ai_rows = await self.db.fetchall(
                    """
                    SELECT p.id, p.user_id, p.ai_enabled, p.ai_schedule_minutes, p.ai_last_run_at
                    FROM portfolios p
                    JOIN users u ON u.id = p.user_id
                    WHERE p.slot = 'AI' AND p.ai_enabled = 1 AND u.status = 'active'
                    ORDER BY p.user_id ASC
                    """
                )
                for row in ai_rows:
                    sched_min = max(5, int(row["ai_schedule_minutes"]))
                    last_run = row.get("ai_last_run_at")
                    due = False
                    if not last_run:
                        due = True
                    else:
                        try:
                            last_dt = datetime.fromisoformat(str(last_run).replace("Z", "+00:00"))
                            elapsed = (datetime.now(timezone.utc) - last_dt).total_seconds()
                            due = elapsed >= (sched_min * 60)
                        except ValueError:
                            due = True
                    if due and not self.is_busy:
                        await self.run_turn(
                            trigger="SCHEDULER",
                            user_id=int(row["user_id"]),
                            is_admin=True,
                        )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("AI scheduler loop error: %s", exc)

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=60.0)
            except asyncio.TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        self._stop_event.clear()
        self._task = asyncio.create_task(self.ai_scheduler_loop(), name="ai_scheduler_loop")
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
