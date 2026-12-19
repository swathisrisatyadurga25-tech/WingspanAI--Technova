"""Application health, system overview, thresholds, and optional simulated demo routes."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from ai_engine.provider import AIProviderClient
from backend.models.schemas import ThresholdUpdateRequest
from backend.security.auth import get_current_user, require_admin
from backend.services.audit_service import log_audit_event
from backend.services.telemetry_service import (
    get_system_overview,
    ingest_metric,
    register_or_update_device,
)
from config.settings import (
    APP_NAME,
    APP_TITLE,
    APP_VERSION,
    DEPARTMENT,
    EVENT_NAME,
    INSTITUTION,
    TEAM_NAME,
    ThresholdConfig,
)

router = APIRouter(prefix="/api", tags=["Health & System"])


@router.get("/health")
def health_check(request: Request) -> Dict[str, Any]:
    """Public liveness check exposing only non-sensitive service metadata."""
    settings = request.app.state.settings
    ai_status = AIProviderClient(settings).get_status()
    return {
        "status": "ok",
        "app_name": APP_NAME,
        "app_title": APP_TITLE,
        "version": APP_VERSION,
        "team": TEAM_NAME,
        "institution": INSTITUTION,
        "department": DEPARTMENT,
        "event": EVENT_NAME,
        "database": "sqlite",
        "ai_status": ai_status["status"],
        "ai_configured": ai_status["configured"],
        "ai_provider": ai_status["provider"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/overview")
def system_overview(request: Request, _user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    overview = get_system_overview(request.app.state.db)
    settings = request.app.state.settings
    ai_status = AIProviderClient(settings).get_status()
    overview["ai_status"] = ai_status
    overview["thresholds"] = request.app.state.thresholds.to_dict()
    return overview


@router.get("/settings/thresholds")
def get_thresholds(request: Request, _user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "thresholds": request.app.state.thresholds.to_dict(),
        "monitor_interval_seconds": request.app.state.settings.monitor_interval_seconds,
    }


@router.put("/settings/thresholds")
def update_thresholds(
    body: ThresholdUpdateRequest,
    request: Request,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    updated = ThresholdConfig(
        cpu_warning=body.cpu_warning,
        cpu_critical=max(body.cpu_critical, body.cpu_warning + 1),
        ram_warning=body.ram_warning,
        ram_critical=max(body.ram_critical, body.ram_warning + 1),
        disk_warning=body.disk_warning,
        disk_critical=max(body.disk_critical, body.disk_warning + 1),
        temp_warning=body.temp_warning,
        temp_critical=max(body.temp_critical, body.temp_warning + 1),
        battery_warning=body.battery_warning,
        battery_critical=min(body.battery_critical, body.battery_warning - 1),
    )
    request.app.state.thresholds = updated
    log_audit_event(
        request.app.state.db,
        event_type="settings.thresholds_updated",
        actor=admin["username"],
        severity="info",
        details=updated.to_dict(),
    )
    return {"thresholds": updated.to_dict(), "updated": True}


@router.post("/demo/simulate")
def seed_simulated_devices(
    request: Request,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    """
    Explicitly opt-in endpoint that creates clearly labeled SIMULATED lab
    devices (`is_simulated=True`) for multi-device VAYUTHON 2026 demonstrations.
    Never called automatically.
    """
    db = request.app.state.db
    thresholds = request.app.state.thresholds
    now = datetime.now(timezone.utc)

    demo_specs = [
        {
            "device_id": "sim-lab-a-01",
            "hostname": "SIM-LAB-A-PC01",
            "os_name": "Windows",
            "os_version": "10.0.22631 (Simulated)",
            "os_release": "11",
            "architecture": "AMD64",
            "processor": "Simulated Intel Core i5-12400",
            "cpu_cores_physical": 6,
            "cpu_cores_logical": 12,
            "ram_total_gb": 16.0,
            "storage_total_gb": 512.0,
            "profile": "healthy",
        },
        {
            "device_id": "sim-lab-b-14",
            "hostname": "SIM-EXAM-B-PC14",
            "os_name": "Windows",
            "os_version": "10.0.22631 (Simulated)",
            "os_release": "11",
            "architecture": "AMD64",
            "processor": "Simulated Intel Core i7-11700",
            "cpu_cores_physical": 8,
            "cpu_cores_logical": 16,
            "ram_total_gb": 16.0,
            "storage_total_gb": 256.0,
            "profile": "warning",
        },
        {
            "device_id": "sim-lab-c-09",
            "hostname": "SIM-LAB-C-PC09",
            "os_name": "Windows",
            "os_version": "10.0.19045 (Simulated)",
            "os_release": "10",
            "architecture": "AMD64",
            "processor": "Simulated AMD Ryzen 5 5600",
            "cpu_cores_physical": 6,
            "cpu_cores_logical": 12,
            "ram_total_gb": 8.0,
            "storage_total_gb": 256.0,
            "profile": "critical",
        },
    ]

    rng = random.Random(2026)
    created_samples = 0

    for spec in demo_specs:
        profile = spec.pop("profile")
        dev_payload = {**spec, "agent_version": "1.0.0-simulated", "is_simulated": True}
        register_or_update_device(db, dev_payload)

        for idx in range(12):
            ts = (now - timedelta(seconds=(12 - idx) * 10)).isoformat()
            if profile == "healthy":
                cpu = round(rng.uniform(18, 42), 1)
                ram = round(rng.uniform(38, 56), 1)
                disk = 48.2
                net_ok = True
            elif profile == "warning":
                cpu = round(rng.uniform(76, 86), 1)
                ram = round(rng.uniform(78, 88), 1)
                disk = 83.5
                net_ok = True
            else:
                cpu = round(rng.uniform(91, 98), 1)
                ram = round(rng.uniform(91, 97), 1)
                disk = 94.1
                net_ok = idx % 3 != 0

            ram_total = float(spec["ram_total_gb"])
            ram_used = round(ram_total * (ram / 100.0), 2)
            disk_total = float(spec["storage_total_gb"])
            disk_used = round(disk_total * (disk / 100.0), 2)

            ingest_metric(
                db,
                {
                    "device_id": spec["device_id"],
                    "timestamp": ts,
                    "cpu_percent": cpu,
                    "cpu_freq_mhz": 3200.0,
                    "ram_percent": ram,
                    "ram_used_gb": ram_used,
                    "ram_total_gb": ram_total,
                    "ram_available_gb": round(ram_total - ram_used, 2),
                    "disk_percent": disk,
                    "disk_used_gb": disk_used,
                    "disk_free_gb": round(disk_total - disk_used, 2),
                    "disk_total_gb": disk_total,
                    "uptime_seconds": 86400 + idx * 10,
                    "network_connected": net_ok,
                    "net_bytes_sent": 500000 + idx * 12000,
                    "net_bytes_recv": 1400000 + idx * 35000,
                    "net_send_kbps": round(rng.uniform(12, 65), 2),
                    "net_recv_kbps": round(rng.uniform(40, 220), 2),
                    "battery_supported": False,
                    "battery_percent": None,
                    "battery_plugged": None,
                    "battery_secs_left": None,
                    "temperature_supported": False,
                    "temperature_celsius": None,
                    "is_simulated": True,
                },
                thresholds=thresholds,
            )
            created_samples += 1

    log_audit_event(
        db,
        event_type="demo.simulated_fleet_seeded",
        actor=admin["username"],
        severity="info",
        details={"devices_seeded": len(demo_specs), "samples_created": created_samples},
    )

    return {
        "simulated": True,
        "devices_seeded": len(demo_specs),
        "samples_created": created_samples,
        "note": "All seeded devices are explicitly marked is_simulated=true for demonstration only.",
    }
