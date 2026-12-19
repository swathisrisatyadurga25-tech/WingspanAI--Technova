"""Privacy policy inspection and payload validation routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from backend.models.schemas import PrivacyValidateRequest
from backend.security.auth import get_current_user
from backend.services.audit_service import log_audit_event

router = APIRouter(prefix="/api/privacy", tags=["Privacy Guardian"])


@router.get("/policy")
def get_privacy_policy(request: Request) -> Dict[str, Any]:
    """Return transparent allowlist and privacy policy rules."""
    return request.app.state.privacy_guardian.get_policy_summary()


@router.post("/validate")
def validate_payload(
    body: PrivacyValidateRequest,
    request: Request,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    guardian = request.app.state.privacy_guardian
    if body.record_type == "device":
        result = guardian.validate_device(body.payload)
    else:
        result = guardian.validate_telemetry(body.payload)

    if not result.valid:
        log_audit_event(
            request.app.state.db,
            event_type="privacy.manual_validation_blocked",
            actor=user["username"],
            severity="high" if result.sensitive_hits else "medium",
            details=result.to_dict(),
        )
    return result.to_dict()
