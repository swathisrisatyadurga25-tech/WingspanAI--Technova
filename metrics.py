"""Telemetry ingestion and historical metrics routes."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from backend.models.schemas import MetricIngestRequest
from backend.security.auth import get_current_user, verify_agent_or_user
from backend.services.audit_service import log_audit_event
from backend.services.telemetry_service import get_metrics_history, ingest_metric

router = APIRouter(prefix="/api/metrics", tags=["Metrics"])


@router.post("", status_code=status.HTTP_201_CREATED)
def submit_metrics(body: MetricIngestRequest, request: Request) -> Dict[str, Any]:
    """
    Ingest approved endpoint health metrics.
    Double-guarded by Pydantic (`extra="forbid"`) AND server-side Privacy Guardian.
    """
    payload = body.model_dump()
    actor = verify_agent_or_user(request, payload["device_id"])

    validation = request.app.state.privacy_guardian.validate_telemetry(payload)
    if not validation.valid:
        log_audit_event(
            request.app.state.db,
            event_type="privacy.server_telemetry_rejected",
            actor=actor,
            device_id=payload["device_id"],
            severity="high" if validation.sensitive_hits else "medium",
            details=validation.to_dict(),
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=validation.reason,
        )

    try:
        return ingest_metric(
            request.app.state.db,
            validation.approved_payload,
            thresholds=request.app.state.thresholds,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/{device_id}")
def get_device_metrics_history(
    device_id: str,
    request: Request,
    limit: int = Query(default=60, ge=1, le=500),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    return get_metrics_history(request.app.state.db, device_id, limit=limit)
