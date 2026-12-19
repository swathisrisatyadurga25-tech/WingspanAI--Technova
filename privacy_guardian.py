"""
Privacy Guardian - technical allowlist enforcement for Wingspan AI.

This module acts as a mandatory gate between the monitoring collector and
network transmission (and is reused server-side for defense in depth).

Design principle (honest claims):
- Every outgoing telemetry payload is checked against an explicit allowlist.
- Any unexpected or sensitive field causes strict rejection and audit logging.
- Note: Allowlisting verifies what *Wingspan AI* transmits. It does not by
  itself prevent an unrelated program on the OS from accessing user files.
  Users and administrators must also run the agent with least-privilege rights.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Set, Tuple

# Explicit allowlist of approved device registration fields.
ALLOWED_DEVICE_FIELDS: FrozenSet[str] = frozenset(
    {
        "device_id",
        "hostname",
        "os_name",
        "os_version",
        "os_release",
        "architecture",
        "processor",
        "cpu_cores_physical",
        "cpu_cores_logical",
        "ram_total_gb",
        "storage_total_gb",
        "agent_version",
        "is_simulated",
    }
)

# Explicit allowlist of approved periodic health telemetry fields.
ALLOWED_TELEMETRY_FIELDS: FrozenSet[str] = frozenset(
    {
        "device_id",
        "timestamp",
        "cpu_percent",
        "cpu_freq_mhz",
        "ram_percent",
        "ram_used_gb",
        "ram_total_gb",
        "ram_available_gb",
        "disk_percent",
        "disk_used_gb",
        "disk_free_gb",
        "disk_total_gb",
        "uptime_seconds",
        "network_connected",
        "net_bytes_sent",
        "net_bytes_recv",
        "net_send_kbps",
        "net_recv_kbps",
        "battery_supported",
        "battery_percent",
        "battery_plugged",
        "battery_secs_left",
        "temperature_supported",
        "temperature_celsius",
        "status",
        "is_simulated",
    }
)

# Human-readable approved categories shown in Privacy Settings screens.
APPROVED_CATEGORIES: List[Dict[str, str]] = [
    {
        "category": "CPU Health",
        "fields": "cpu_percent, cpu_freq_mhz",
        "purpose": "Detect sustained high processor load or thermal throttling risk.",
    },
    {
        "category": "Memory Health",
        "fields": "ram_percent, ram_used_gb, ram_available_gb, ram_total_gb",
        "purpose": "Identify memory pressure and abnormal consumption trends.",
    },
    {
        "category": "Storage Capacity",
        "fields": "disk_percent, disk_used_gb, disk_free_gb, disk_total_gb",
        "purpose": "Warn when storage runs critically low (no file names or contents).",
    },
    {
        "category": "Network Status",
        "fields": "network_connected, net_bytes_sent, net_bytes_recv, net_send_kbps, net_recv_kbps",
        "purpose": "Track basic link availability and aggregate throughput counters.",
    },
    {
        "category": "System Uptime",
        "fields": "uptime_seconds, timestamp",
        "purpose": "Track availability and correlate abnormal readings over time.",
    },
    {
        "category": "Battery & Thermal (Optional)",
        "fields": "battery_percent, battery_plugged, battery_secs_left, temperature_celsius",
        "purpose": "Collected only when exposed by hardware and OS APIs.",
    },
    {
        "category": "Device Metadata",
        "fields": "device_id, hostname, os_name, os_version, processor, core counts",
        "purpose": "Identify endpoints in the technician console.",
    },
]

# Explicitly excluded categories (never collected by Wingspan AI collector).
PROHIBITED_CATEGORIES: List[str] = [
    "Personal documents (PDF, Word, Excel, text files) and their contents",
    "Personal images, photos, audio, and video files",
    "Passwords, tokens, cookies, and authentication secrets",
    "Private messages, emails, and chat logs",
    "Keystrokes and clipboard contents",
    "Screenshots or screen recordings",
    "Browser history, bookmarks, or visited URLs",
    "Personal folder file listings (disabled by default)",
]

# Keywords that trigger elevated audit severity when unexpectedly present.
SENSITIVE_KEY_HINTS: Tuple[str, ...] = (
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "keystroke",
    "screenshot",
    "browser",
    "history",
    "email",
    "message",
    "document",
    "photo",
    "image",
    "clipboard",
    "file_content",
    "filepath",
    "file_path",
    "filename",
    "api_key",
    "credit_card",
    "ssn",
)


@dataclass
class ValidationResult:
    """Structured result returned by Privacy Guardian checks."""

    valid: bool
    approved_payload: Dict[str, Any]
    rejected_fields: List[str]
    sensitive_hits: List[str]
    reason: str
    checked_at: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "rejected_fields": self.rejected_fields,
            "sensitive_hits": self.sensitive_hits,
            "reason": self.reason,
            "checked_at": self.checked_at,
            "approved_field_count": len(self.approved_payload),
        }


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_scalar_or_none(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def _check_sensitive_name(field_name: str) -> bool:
    lowered = field_name.lower()
    return any(hint in lowered for hint in SENSITIVE_KEY_HINTS)


def sanitize_error_message(message: str) -> str:
    """Strip potential credential patterns before recording an error message."""
    import re

    redacted = str(message)
    redacted = re.sub(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*\S+", r"\1=[REDACTED]", redacted)
    redacted = re.sub(r"(?i)bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED]", redacted)
    return redacted[:400]


class PrivacyGuardian:
    """Validates outgoing telemetry and device payloads against strict allowlists."""

    def __init__(
        self,
        telemetry_allowlist: Optional[FrozenSet[str]] = None,
        device_allowlist: Optional[FrozenSet[str]] = None,
        audit_callback: Optional[Callable[[str, str, Dict[str, Any]], None]] = None,
    ) -> None:
        self.telemetry_allowlist = telemetry_allowlist or ALLOWED_TELEMETRY_FIELDS
        self.device_allowlist = device_allowlist or ALLOWED_DEVICE_FIELDS
        self._audit_callback = audit_callback
        self.local_audit_events: List[Dict[str, Any]] = []
        self.accepted_count = 0
        self.rejected_count = 0

    def _record_audit(self, event_type: str, severity: str, details: Dict[str, Any]) -> None:
        event = {
            "timestamp": _utc_iso(),
            "event_type": event_type,
            "severity": severity,
            "details": details,
        }
        self.local_audit_events.append(event)
        if len(self.local_audit_events) > 200:
            self.local_audit_events = self.local_audit_events[-200:]
        if self._audit_callback is not None:
            try:
                self._audit_callback(event_type, severity, details)
            except Exception:
                # Audit callback failures must not break privacy rejection.
                pass

    def validate_telemetry(self, payload: Dict[str, Any]) -> ValidationResult:
        """Strictly validate a telemetry record before transmission or storage."""
        return self._validate(payload, self.telemetry_allowlist, "telemetry")

    def validate_device(self, payload: Dict[str, Any]) -> ValidationResult:
        """Strictly validate device registration metadata."""
        return self._validate(payload, self.device_allowlist, "device")

    def _validate(
        self,
        payload: Dict[str, Any],
        allowlist: FrozenSet[str],
        record_kind: str,
    ) -> ValidationResult:
        checked_at = _utc_iso()
        if not isinstance(payload, dict):
            self.rejected_count += 1
            self._record_audit(
                f"privacy.{record_kind}_rejected",
                "high",
                {"reason": "Payload is not a JSON object."},
            )
            return ValidationResult(
                valid=False,
                approved_payload={},
                rejected_fields=["<non-dict-payload>"],
                sensitive_hits=[],
                reason="Payload must be a dictionary of approved key-value pairs.",
                checked_at=checked_at,
            )

        rejected_fields: List[str] = []
        sensitive_hits: List[str] = []
        approved_payload: Dict[str, Any] = {}

        for key, value in payload.items():
            key_str = str(key)
            if key_str not in allowlist:
                rejected_fields.append(key_str)
                if _check_sensitive_name(key_str):
                    sensitive_hits.append(key_str)
                continue

            # Reject nested dicts/lists so unapproved data cannot be smuggled inside allowed keys.
            if not _is_scalar_or_none(value):
                rejected_fields.append(f"{key_str}:<nested-type>")
                continue

            # Guard string length to prevent large blobs from leaking through text fields.
            if isinstance(value, str) and len(value) > 256:
                rejected_fields.append(f"{key_str}:<oversized-string>")
                continue

            approved_payload[key_str] = value

        if rejected_fields:
            self.rejected_count += 1
            severity = "high" if sensitive_hits else "medium"
            reason = (
                f"Blocked {len(rejected_fields)} unapproved field(s) in {record_kind} payload: "
                + ", ".join(rejected_fields[:10])
            )
            self._record_audit(
                f"privacy.{record_kind}_rejected",
                severity,
                {
                    "rejected_fields": rejected_fields[:20],
                    "sensitive_hits": sensitive_hits[:20],
                },
            )
            return ValidationResult(
                valid=False,
                approved_payload=approved_payload,
                rejected_fields=rejected_fields,
                sensitive_hits=sensitive_hits,
                reason=reason,
                checked_at=checked_at,
            )

        self.accepted_count += 1
        return ValidationResult(
            valid=True,
            approved_payload=approved_payload,
            rejected_fields=[],
            sensitive_hits=[],
            reason=f"All {len(approved_payload)} {record_kind} field(s) match the Privacy Guardian allowlist.",
            checked_at=checked_at,
        )

    def get_policy_summary(self) -> Dict[str, Any]:
        """Return transparent privacy policy details for UI and API consumers."""
        return {
            "telemetry_allowlist": sorted(self.telemetry_allowlist),
            "device_allowlist": sorted(self.device_allowlist),
            "approved_categories": APPROVED_CATEGORIES,
            "prohibited_categories": PROHIBITED_CATEGORIES,
            "filename_inspection_enabled": False,
            "personal_file_modification_allowed": False,
            "least_privilege_note": (
                "The collector uses standard OS performance counters via psutil and does not "
                "require administrator rights for core CPU, RAM, disk, uptime, or network metrics. "
                "Privacy enforcement validates what Wingspan AI collects and transmits; it cannot "
                "sandbox unrelated processes on the host operating system."
            ),
            "enforcement_stats": {
                "accepted_records": self.accepted_count,
                "rejected_records": self.rejected_count,
            },
        }
