"""Pydantic validation schemas for Wingspan AI API endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str
    expires_in_minutes: int


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(default="technician", pattern="^(admin|technician|viewer)$")


class DeviceRegistrationRequest(BaseModel):
    """Strict schema rejecting unknown fields via extra='forbid'."""

    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(..., min_length=3, max_length=64)
    hostname: str = Field(..., min_length=1, max_length=128)
    os_name: str = Field(..., min_length=1, max_length=64)
    os_version: Optional[str] = Field(default="", max_length=128)
    os_release: Optional[str] = Field(default="", max_length=64)
    architecture: Optional[str] = Field(default="", max_length=64)
    processor: Optional[str] = Field(default="", max_length=180)
    cpu_cores_physical: int = Field(default=0, ge=0, le=512)
    cpu_cores_logical: int = Field(default=0, ge=0, le=1024)
    ram_total_gb: float = Field(default=0.0, ge=0.0, le=16384.0)
    storage_total_gb: float = Field(default=0.0, ge=0.0, le=1000000.0)
    agent_version: Optional[str] = Field(default="1.0.0-prototype", max_length=64)
    is_simulated: bool = False


class MetricIngestRequest(BaseModel):
    """Strict schema matching Privacy Guardian ALLOWED_TELEMETRY_FIELDS."""

    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(..., min_length=3, max_length=64)
    timestamp: str = Field(..., min_length=10, max_length=64)
    cpu_percent: float = Field(..., ge=0.0, le=100.0)
    cpu_freq_mhz: Optional[float] = Field(default=None, ge=0.0, le=20000.0)
    ram_percent: float = Field(..., ge=0.0, le=100.0)
    ram_used_gb: float = Field(default=0.0, ge=0.0, le=16384.0)
    ram_total_gb: float = Field(default=0.0, ge=0.0, le=16384.0)
    ram_available_gb: float = Field(default=0.0, ge=0.0, le=16384.0)
    disk_percent: float = Field(..., ge=0.0, le=100.0)
    disk_used_gb: float = Field(default=0.0, ge=0.0, le=1000000.0)
    disk_free_gb: float = Field(default=0.0, ge=0.0, le=1000000.0)
    disk_total_gb: float = Field(default=0.0, ge=0.0, le=1000000.0)
    uptime_seconds: int = Field(default=0, ge=0)
    network_connected: bool = True
    net_bytes_sent: int = Field(default=0, ge=0)
    net_bytes_recv: int = Field(default=0, ge=0)
    net_send_kbps: float = Field(default=0.0, ge=0.0)
    net_recv_kbps: float = Field(default=0.0, ge=0.0)
    battery_supported: bool = False
    battery_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    battery_plugged: Optional[bool] = None
    battery_secs_left: Optional[int] = Field(default=None, ge=0)
    temperature_supported: bool = False
    temperature_celsius: Optional[float] = Field(default=None, ge=-20.0, le=150.0)
    status: Optional[str] = Field(default=None, pattern="^(healthy|warning|critical)$")
    is_simulated: bool = False


class PrivacyValidateRequest(BaseModel):
    record_type: str = Field(default="telemetry", pattern="^(telemetry|device)$")
    payload: Dict[str, Any]


class DiagnosisRequest(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64)
    history_limit: int = Field(default=20, ge=1, le=200)


class AlertAcknowledgeResponse(BaseModel):
    alert_id: int
    acknowledged: bool
    acknowledged_by: str
    acknowledged_at: str


class ThresholdUpdateRequest(BaseModel):
    cpu_warning: float = Field(..., ge=10.0, le=99.0)
    cpu_critical: float = Field(..., ge=15.0, le=100.0)
    ram_warning: float = Field(..., ge=10.0, le=99.0)
    ram_critical: float = Field(..., ge=15.0, le=100.0)
    disk_warning: float = Field(..., ge=10.0, le=99.0)
    disk_critical: float = Field(..., ge=15.0, le=100.0)
    temp_warning: float = Field(..., ge=30.0, le=110.0)
    temp_critical: float = Field(..., ge=35.0, le=120.0)
    battery_warning: float = Field(..., ge=5.0, le=50.0)
    battery_critical: float = Field(..., ge=1.0, le=30.0)
