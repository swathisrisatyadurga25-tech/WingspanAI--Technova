"""Alerts query and technician acknowledgement routes."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from backend.models.schemas import AlertAcknowledgeResponse
from backend.security.auth import get_current_user, require_technician_or_admin
from backend.services.telemetry_service import acknowledge_alert, list_alerts

router = APIRouter(prefix="/api/alerts", tags=["Alerts"])


@router.get("")
def get_alerts(
    request: Request,
    severity: Optional[str] = Query(default=None, pattern="^(info|warning|critical)$"),
    device_id: Optional[str] = Query(default=None),
    acknowledged: Optional[bool] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    return list_alerts(
        request.app.state.db,
        severity=severity,
        device_id=device_id,
        acknowledged=acknowledged,
        limit=limit,
    )


@router.post("/{alert_id}/acknowledge", response_model=AlertAcknowledgeResponse)
def ack_alert(
    alert_id: int,
    request: Request,
    user: Dict[str, Any] = Depends(require_technician_or_admin),
) -> AlertAcknowledgeResponse:
    result = acknowledge_alert(request.app.state.db, alert_id=alert_id, actor=user["username"])
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    return AlertAcknowledgeResponse(**result)
