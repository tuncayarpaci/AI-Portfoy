from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query, Request

from app.schemas import (
    AIAskRequest,
    AIConfigUpdateRequest,
    AIRunRequest,
    LLMModelsRequest,
    LLMSettingsUpdateRequest,
    LLMTestRequest,
)

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/run")
async def run_ai_turn(
    request: Request,
    body: AIRunRequest | None = Body(default=None),
) -> dict[str, Any]:
    force_quant = body.force_quant if body is not None else False
    return await request.app.state.ai_manager.run_turn(
        trigger="MANUAL",
        force_quant=force_quant,
    )


@router.get("/decisions")
async def list_ai_decisions(
    request: Request,
    limit: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    decisions = await request.app.state.ai_manager.get_decisions(limit=limit)
    return {"count": len(decisions), "decisions": decisions}


@router.get("/config")
async def get_ai_config(request: Request) -> dict[str, Any]:
    return await request.app.state.ai_manager.get_config()


@router.put("/config")
async def update_ai_config(
    body: AIConfigUpdateRequest,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.ai_manager.update_config(
        ai_enabled=body.ai_enabled,
        ai_risk_profile=body.ai_risk_profile,
        ai_schedule_minutes=body.ai_schedule_minutes,
    )


@router.get("/llm-settings")
async def get_llm_settings(request: Request) -> dict[str, Any]:
    return await request.app.state.ai_manager.get_llm_settings()


@router.put("/llm-settings")
async def update_llm_settings(
    body: LLMSettingsUpdateRequest,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.ai_manager.update_llm_settings(
        provider=body.provider,
        model=body.model,
        api_key=body.api_key,
        clear_api_key=body.clear_api_key,
    )


@router.post("/llm-test")
async def test_llm_settings(
    request: Request,
    body: LLMTestRequest | None = Body(default=None),
) -> dict[str, Any]:
    return await request.app.state.ai_manager.test_llm_settings(
        provider=body.provider if body is not None else None,
        model=body.model if body is not None else None,
        api_key=body.api_key if body is not None else None,
    )


@router.post("/llm-models")
async def list_llm_models(
    body: LLMModelsRequest,
    request: Request,
) -> dict[str, Any]:
    return await request.app.state.ai_manager.fetch_llm_models(
        provider=body.provider,
        api_key=body.api_key,
    )


@router.post("/ask")
async def ask_portfolio_assistant(
    body: AIAskRequest,
    request: Request,
) -> dict[str, Any]:
    real_ip = (request.headers.get("x-real-ip") or "").strip()
    forwarded = request.headers.get("x-forwarded-for") or ""
    xff_parts = [part.strip() for part in forwarded.split(",") if part.strip()]
    if real_ip:
        client_key = real_ip
    elif xff_parts:
        client_key = xff_parts[-1]
    elif request.client and request.client.host:
        client_key = request.client.host
    else:
        client_key = "global"
    return await request.app.state.ai_manager.ask_question(
        question=body.question,
        client_key=client_key,
    )
