"""Security audit log inspection routes."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Query, Request

from backend.security.auth import get_current_user
from backend.services.audit_service import list_audit_events

router = APIRouter(prefix="/api/audit", tags=["Audit Logs"])


@router.get("/logs")
def get_audit_logs(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    return list_audit_events(request.app.state.db, limit=limit)
