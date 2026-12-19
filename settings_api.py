"""Safe settings and threshold configuration routes (never exposes secrets)."""

from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, status

from backend.models.schemas import ThresholdUpdateRequest
from backend.security.audit import log_audit_event
from backend.security.auth import get_current_user, require_admin
from config.settings import settings

router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("")
def read_settings(user: Dict = Depends(get_current_user)) -> dict:
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "team_name": settings.team_name,
        "institution": settings.institution,
        "department": settings.department,
        "event": settings.event,
        "backend_url": settings.backend_url,
        "agent_interval_seconds": settings.agent_interval_seconds,
        "thresholds": settings.public_thresholds(),
        "ai_status": settings.public_ai_status(),
        "database_engine": "sqlite",
        "postgres_migration_ready": True,
        "privacy_policy_version": settings.privacy_policy_version,
    }


@router.put("/thresholds")
def update_thresholds(
    body: ThresholdUpdateRequest,
    admin: Dict = Depends(require_admin),
) -> dict:
    if body.cpu_warning >= body.cpu_critical:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="CPU warning threshold must be lower than critical threshold.",
        )
    if body.ram_warning >= body.ram_critical:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="RAM warning threshold must be lower than critical threshold.",
        )
    if body.disk_warning >= body.disk_critical:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Disk warning threshold must be lower than critical threshold.",
        )
    if body.temp_warning >= body.temp_critical:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Temperature warning threshold must be lower than critical threshold.",
        )

    settings.cpu_warning_threshold = body.cpu_warning
    settings.cpu_critical_threshold = body.cpu_critical
    settings.ram_warning_threshold = body.ram_warning
    settings.ram_critical_threshold = body.ram_critical
    settings.disk_warning_threshold = body.disk_warning
    settings.disk_critical_threshold = body.disk_critical
    settings.temp_warning_threshold = body.temp_warning
    settings.temp_critical_threshold = body.temp_critical
    settings.battery_low_threshold = body.battery_low

    log_audit_event(
        event_type="thresholds_updated",
        status="success",
        actor=admin["username"],
        details=settings.public_thresholds(),
    )
    return {
        "message": "Thresholds updated in active backend runtime.",
        "thresholds": settings.public_thresholds(),
    }
