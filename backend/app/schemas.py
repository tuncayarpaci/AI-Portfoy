from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.market.yahoo_feed import is_valid_yahoo_symbol
from app.portfolio.spot import is_valid_spot_symbol


class PortfolioSettingsUpdate(BaseModel):
    spot_fee_pct: float | None = Field(default=None, ge=0.0, le=5.0)
    auto_trade_enabled: bool | None = None
    max_open_positions: int | None = Field(default=None, ge=1, le=20)
    max_window_risk_usd: float | None = Field(default=None, gt=0.0, le=100_000.0)
    kelly_fraction: float | None = Field(default=None, gt=0.0, le=1.0)
    tp_pct: float | None = Field(default=None, ge=5.0, le=500.0)
    sl_pct: float | None = Field(default=None, ge=5.0, le=95.0)
    min_edge_bps: float | None = Field(default=None, ge=0.0, le=3000.0)
    max_spread_pct: float | None = Field(default=None, ge=0.5, le=50.0)
    default_trade_usd: float | None = Field(default=None, gt=0.0, le=100_000.0)


class PortfolioResetRequest(BaseModel):
    initial_balance_usd: float = Field(default=1000.0, gt=0.0, le=10_000_000.0)
    confirm: bool = Field(default=True)
    scope: Literal["BOTH", "USER", "AI"] = "BOTH"


class OptionOrderRequest(BaseModel):
    symbol: str = Field(..., min_length=3, max_length=20)
    side: Literal["UP", "DOWN"]
    stake_usd: float | None = Field(default=None, gt=0.0, le=100_000.0)
    use_kelly: bool = False


class AutoTradeToggleRequest(BaseModel):
    enabled: bool


class SpotOrderRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    action: Literal["BUY", "SELL"]
    amount_usd: float | None = Field(default=None, gt=0.0, le=10_000_000.0)
    quantity: float | None = Field(default=None, gt=0.0, le=1_000_000_000.0)

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        if not is_valid_spot_symbol(v):
            raise ValueError("Geçersiz sembol formatı")
        return v.upper().strip()

    @model_validator(mode="after")
    def validate_amount_or_quantity(self) -> "SpotOrderRequest":
        if self.amount_usd is None and self.quantity is None:
            raise ValueError("amount_usd veya quantity alanlarından en az biri verilmelidir")
        return self


class WatchlistAddRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    display_name: str | None = Field(default=None, max_length=160)
    market_hint: Literal["AUTO", "BIST", "TEFAS", "US"] = "AUTO"

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        if not is_valid_yahoo_symbol(v):
            raise ValueError("Geçersiz sembol formatı")
        return v.upper().strip()


class InterestDepositRequest(BaseModel):
    currency: Literal["USD", "TRY"]
    amount_usd: float = Field(..., gt=0.0, le=10_000_000.0)


class InterestWithdrawRequest(BaseModel):
    currency: Literal["USD", "TRY"]
    amount_local: float | None = Field(default=None, gt=0.0, le=1_000_000_000.0)
    amount_usd: float | None = Field(default=None, gt=0.0, le=10_000_000.0)
    withdraw_all: bool = False

    @model_validator(mode="after")
    def validate_withdraw_fields(self) -> "InterestWithdrawRequest":
        if not self.withdraw_all and self.amount_local is None and self.amount_usd is None:
            raise ValueError("withdraw_all=true değilse amount_local veya amount_usd verilmelidir")
        return self


class InterestRateUpdateRequest(BaseModel):
    currency: Literal["USD", "TRY"] | None = None
    annual_rate_pct: float = Field(..., ge=0.0, le=200.0)


class InterestAccrueRequest(BaseModel):
    days: int = Field(default=1, ge=1, le=365)


class BacktestRunRequest(BaseModel):
    symbol: Literal["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"] = "BTCUSDT"
    interval: Literal["1m", "5m"] = "1m"
    days: int = Field(default=7, ge=1, le=30)
    initial_balance_usd: float = Field(default=1000.0, gt=0.0, le=1_000_000.0)
    min_edge_bps: float = Field(default=250.0, ge=0.0, le=3000.0)
    kelly_fraction: float = Field(default=0.25, gt=0.0, le=1.0)
    max_spread_pct: float = Field(default=8.0, ge=0.5, le=50.0)
    max_trade_pct: float = Field(default=5.0, ge=0.5, le=25.0)


class AIConfigUpdateRequest(BaseModel):
    ai_enabled: bool | None = None
    ai_risk_profile: Literal["CONSERVATIVE", "BALANCED", "AGGRESSIVE"] | None = None
    ai_schedule_minutes: int | None = Field(default=None, ge=5, le=1440)


class AIRunRequest(BaseModel):
    force_quant: bool = False


class AIAskRequest(BaseModel):
    question: str = Field(default="", max_length=1000)


class LLMSettingsUpdateRequest(BaseModel):
    provider: Literal["gemini", "openai", "anthropic", "deepseek", "grok", "openrouter"]
    model: str = Field(..., min_length=1, max_length=120)
    api_key: str | None = Field(default=None, max_length=512)
    clear_api_key: bool = False


class LLMTestRequest(BaseModel):
    provider: Literal["gemini", "openai", "anthropic", "deepseek", "grok", "openrouter"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=120)
    api_key: str | None = Field(default=None, max_length=512)


class LLMModelsRequest(BaseModel):
    provider: Literal["gemini", "openai", "anthropic", "deepseek", "grok", "openrouter"]
    api_key: str | None = Field(default=None, max_length=512)


class QuickAllocationItem(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=24)
    weight_pct: float = Field(..., gt=0.0, le=100.0)


class QuickAllocateRequest(BaseModel):
    portfolio_id: Literal["USER", "AI"] = "USER"
    preset: Literal["BALANCED_TR_GLOBAL", "AGGRESSIVE_CRYPTO_TECH", "DEFENSIVE_GOLD_FAIZ"] | None = None
    allocations: list[QuickAllocationItem] | None = None
    amount_usd: float | None = Field(default=None, gt=0.0, le=10_000_000.0)

    @model_validator(mode="after")
    def validate_preset_or_allocations(self) -> "QuickAllocateRequest":
        if self.preset is None and not self.allocations:
            raise ValueError("preset veya allocations alanlarından en az biri verilmelidir")
        if self.allocations:
            total_w = sum(item.weight_pct for item in self.allocations)
            if total_w <= 0 or total_w > 100.01:
                raise ValueError("Ağırlıkların toplamı 0 ile 100 arasında olmalıdır")
        return self


class DuelTopUpRequest(BaseModel):
    amount_usd: float = Field(..., ge=10.0, le=10_000_000.0)


class ErrorResponse(BaseModel):
    detail: str
    code: str
    extra: dict[str, Any] | None = None
