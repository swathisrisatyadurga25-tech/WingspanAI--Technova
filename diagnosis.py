"""AI-assisted diagnosis routes (API key stays strictly server-side)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from ai_engine.provider import AIProviderClient
from backend.models.schemas import DiagnosisRequest
from backend.security.auth import get_current_user, require_technician_or_admin
from backend.services.diagnosis_service import list_diagnostic_reports, run_and_store_diagnosis

router = APIRouter(prefix="/api/diagnosis", tags=["AI Diagnosis"])


@router.get("/status")
def ai_status(
    request: Request,
    _user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    return AIProviderClient(request.app.state.settings).get_status()


@router.post("/analyze")
def analyze_device(
    body: DiagnosisRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_technician_or_admin),
) -> Dict[str, Any]:
    try:
        return run_and_store_diagnosis(
            db=request.app.state.db,
            settings=request.app.state.settings,
            thresholds=request.app.state.thresholds,
            device_id=body.device_id,
            requested_by=user["username"],
            history_limit=body.history_limit,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/reports")
def get_reports(
    request: Request,
    device_id: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    _user: Dict[str, Any] = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    return list_diagnostic_reports(request.app.state.db, device_id=device_id, limit=limit)
