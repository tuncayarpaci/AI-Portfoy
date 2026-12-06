from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Query, Request

from app.errors import AppError
from app.schemas import (
    InterestAccrueRequest,
    InterestDepositRequest,
    InterestRateUpdateRequest,
    InterestWithdrawRequest,
)

router = APIRouter(prefix="/api/interest", tags=["interest"])


@router.get("/accounts")
async def get_interest_accounts(
    request: Request,
    portfolio_id: Literal["USER", "AI"] = Query(default="USER"),
) -> dict[str, Any]:
    return await request.app.state.interest_service.get_accounts(portfolio_id=portfolio_id)


@router.post("/deposit")
async def deposit_interest(
    body: InterestDepositRequest,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.interest_service.deposit(
        currency=body.currency,
        amount_usd=body.amount_usd,
    )


@router.post("/withdraw")
async def withdraw_interest(
    body: InterestWithdrawRequest,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.interest_service.withdraw(
        currency=body.currency,
        amount_local=body.amount_local,
        amount_usd=body.amount_usd,
        withdraw_all=body.withdraw_all,
    )


@router.put("/rate")
async def update_interest_rate(
    body: InterestRateUpdateRequest,
    request: Request,
) -> dict[str, Any]:
    if body.currency is None:
        raise AppError("currency alanı zorunludur (USD veya TRY)", status_code=422, code="MISSING_CURRENCY")
    return await request.app.state.interest_service.update_rate(
        currency=body.currency,
        annual_rate_pct=body.annual_rate_pct,
    )


@router.put("/accounts/{currency}")
async def update_interest_rate_by_path(
    currency: Literal["USD", "TRY"],
    body: InterestRateUpdateRequest,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.interest_service.update_rate(
        currency=currency,
        annual_rate_pct=body.annual_rate_pct,
    )


@router.post("/accrue")
async def accrue_interest(
    body: InterestAccrueRequest,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.interest_service.accrue_days(
        days=body.days,
        is_simulated=True,
    )
