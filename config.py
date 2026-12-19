"""Agent-specific configuration helper built on shared project settings."""

from __future__ import annotations

import hashlib
import json
import platform
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from config.settings import PROJECT_ROOT, ThresholdConfig, load_settings


@dataclass
class AgentConfig:
    """Mutable runtime config for the local monitoring agent."""

    backend_url: str
    interval_seconds: int
    buffer_db_path: Path
    offline_buffer_limit: int
    enrollment_key: str
    thresholds: ThresholdConfig
    device_state_path: Path = field(default_factory=lambda: PROJECT_ROOT / "data" / "agent_device.json")
    request_timeout_seconds: int = 8
    transmission_enabled: bool = True

    @classmethod
    def from_env(cls) -> "AgentConfig":
        s = load_settings()
        return cls(
            backend_url=s.backend_url,
            interval_seconds=s.monitor_interval_seconds,
            buffer_db_path=s.buffer_db_path,
            offline_buffer_limit=s.offline_buffer_limit,
            enrollment_key=s.agent_enrollment_key,
            thresholds=s.thresholds,
        )


def get_or_create_device_id(state_path: Path) -> str:
    """Return a stable non-sensitive device UUID stored in the agent state file."""
    try:
        if state_path.exists():
            data = json.loads(state_path.read_text(encoding="utf-8"))
            dev_id = str(data.get("device_id", "")).strip()
            if dev_id:
                return dev_id
    except (OSError, ValueError):
        pass

    # Derive a deterministic-ish anonymous ID from hostname + OS (no MAC/user PII).
    raw = f"{platform.node()}|{platform.system()}|{platform.machine()}|{uuid.uuid4().hex[:8]}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    device_id = f"ws-{digest}"
    save_device_state(state_path, {"device_id": device_id})
    return device_id


def load_device_state(state_path: Path) -> dict:
    try:
        if state_path.exists():
            data = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        pass
    return {}


def save_device_state(state_path: Path, state: dict) -> None:
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        # Non-fatal in read-only environments; agent continues monitoring locally.
        pass
