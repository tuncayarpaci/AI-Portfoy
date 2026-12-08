from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.auth.deps import AuthUser, require_active_user
from app.errors import AppError

router = APIRouter(tags=["alerts"])


class CreateAlertRequest(BaseModel):
    symbol: str
    condition: str
    target_value: float | None = None
    note: str = ""


def _get_service(request: Request):
    svc = getattr(request.app.state, "alert_service", None)
    if svc is None:
        raise AppError("Alarm servisi hazır değil", status_code=503, code="SERVICE_UNAVAILABLE")
    return svc


@router.get("/api/alerts")
async def list_alerts(
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    svc = _get_service(request)
    await svc.evaluate_active_alerts()
    return await svc.list_alerts(user_id=user.id)


@router.post("/api/alerts", status_code=201)
async def create_alert(
    payload: CreateAlertRequest,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    svc = _get_service(request)
    return await svc.create_alert(
        symbol=payload.symbol,
        condition=payload.condition,
        target_value=payload.target_value,
        note=payload.note,
        user_id=user.id,
    )


@router.delete("/api/alerts/{alert_id}")
async def delete_alert(
    alert_id: int,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    svc = _get_service(request)
    return await svc.delete_alert(alert_id, user_id=user.id)


@router.post("/api/alerts/{alert_id}/ack")
async def acknowledge_alert(
    alert_id: int,
    request: Request,
    user: AuthUser = Depends(require_active_user),
) -> dict[str, Any]:
    svc = _get_service(request)
    return await svc.acknowledge_alert(alert_id, user_id=user.id)
