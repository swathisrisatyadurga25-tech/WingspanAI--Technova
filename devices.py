"""Device registration and inventory routes."""

from __future__ import annotations

import hmac
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, status

from backend.models.schemas import DeviceRegistrationRequest
from backend.security.auth import get_current_user
from backend.services.audit_service import log_audit_event
from backend.services.telemetry_service import get_device, list_devices, register_or_update_device

router = APIRouter(prefix="/api/devices", tags=["Devices"])


@router.post("/register")
def register_device(body: DeviceRegistrationRequest, request: Request) -> Dict[str, Any]:
    """
    Register or update an endpoint device.
    Validates optional shared enrollment key when WINGSPAN_AGENT_ENROLLMENT_KEY
    is configured on the backend, plus Privacy Guardian allowlist check.
    """
    settings = request.app.state.settings
    enrollment_key = request.headers.get("X-Enrollment-Key", "").strip()
    if settings.agent_enrollment_key:
        if not hmac.compare_digest(enrollment_key, settings.agent_enrollment_key):
            log_audit_event(
                request.app.state.db,
                event_type="device.registration_rejected",
                actor=body.device_id,
                severity="high",
                details={"reason": "Invalid enrollment key"},
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid agent enrollment key.",
            )

    payload = body.model_dump()
    validation = request.app.state.privacy_guardian.validate_device(payload)
    if not validation.valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=validation.reason,
        )

    provided_token = request.headers.get("X-Agent-Token", "").strip()
    device, issued_token = register_or_update_device(
        request.app.state.db,
        validation.approved_payload,
        provided_agent_token=provided_token,
    )
    response: Dict[str, Any] = {"device": device, "registered": True}
    if issued_token:
        response["agent_token"] = issued_token
    return response


@router.get("")
def get_all_devices(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    return list_devices(request.app.state.db)


@router.get("/{device_id}")
def get_single_device(
    device_id: str,
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    device = get_device(request.app.state.db, device_id)
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    return device
