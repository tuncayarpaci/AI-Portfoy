from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RiskProfile = Literal["CONSERVATIVE", "BALANCED", "AGGRESSIVE"]
MarketRegime = Literal["RISK_ON", "NEUTRAL", "RISK_OFF"]
AIActionType = Literal[
    "SPOT_BUY",
    "SPOT_SELL",
    "INTEREST_DEPOSIT",
    "INTEREST_WITHDRAW",
    "HOLD",
]
EngineMode = Literal[
    "LLM",
    "LLM_GEMINI",
    "LLM_OPENAI",
    "LLM_ANTHROPIC",
    "LLM_DEEPSEEK",
    "LLM_GROK",
    "LLM_OPENROUTER",
    "QUANT_FALLBACK",
    "QUANT_BUILTIN",
]
LLMProviderId = Literal[
    "gemini",
    "openai",
    "anthropic",
    "deepseek",
    "grok",
    "openrouter",
]

RISK_PROFILE_TR: dict[str, str] = {
    "CONSERVATIVE": "DEFANSIF",
    "BALANCED": "DENGELI",
    "AGGRESSIVE": "AGRESIF",
}

MAX_SINGLE_ORDER_PCT: dict[str, float] = {
    "CONSERVATIVE": 0.25,
    "BALANCED": 0.30,
    "AGGRESSIVE": 0.35,
}


class AIAction(BaseModel):
    action_type: AIActionType
    symbol: str = Field(..., min_length=1, max_length=24)
    currency: Literal["USD", "TRY"] = "USD"
    amount_usd: float = Field(default=0.0, ge=0.0)
    reason_tr: str = Field(..., min_length=1, max_length=320)


class AIDecisionResponse(BaseModel):
    summary_tr: str = Field(..., min_length=1, max_length=500)
    market_regime: MarketRegime
    actions: list[AIAction] = Field(default_factory=list)


class SanitizedDecision(BaseModel):
    decision: AIDecisionResponse
    rejected_actions: list[dict[str, Any]] = Field(default_factory=list)


class LLMCallResult(BaseModel):
    raw_text: str
    provider: str
    model_name: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class AITurnResult(BaseModel):
    decision_id: int
    engine_mode: EngineMode
    provider: str
    model_name: str
    risk_profile: RiskProfile
    market_regime: MarketRegime
    summary_tr: str
    actions: list[dict[str, Any]]
    executed: list[dict[str, Any]]
    rejected: list[dict[str, Any]]
    equity_before_usd: float
    equity_after_usd: float
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    fallback_reason: str | None = None
    created_at: str
