from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query, Request

from app.schemas import AIConfigUpdateRequest, AIRunRequest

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
