"""Tests for Privacy Guardian allowlist enforcement and error redaction."""

from __future__ import annotations

from agent.privacy_guardian import PrivacyGuardian, sanitize_error_message


def _valid_sample() -> dict:
    return {
        "device_id": "ws-privacy-01",
        "timestamp": "2026-12-19T15:00:00+00:00",
        "cpu_percent": 28.5,
        "ram_percent": 52.1,
        "disk_percent": 61.0,
        "uptime_seconds": 3600,
        "network_connected": True,
        "battery_supported": False,
        "battery_percent": None,
        "temperature_supported": False,
        "temperature_celsius": None,
        "is_simulated": False,
    }


def test_privacy_guardian_accepts_approved_telemetry() -> None:
    guardian = PrivacyGuardian()
    result = guardian.validate_telemetry(_valid_sample())
    assert result.valid is True
    assert result.rejected_fields == []
    assert guardian.accepted_count == 1
    assert guardian.rejected_count == 0


def test_privacy_guardian_rejects_sensitive_fields() -> None:
    events = []
    guardian = PrivacyGuardian(audit_callback=lambda et, sev, det: events.append((et, sev, det)))

    sample = _valid_sample()
    sample["browser_history"] = "https://private.example"
    sample["password"] = "supersecret"
    sample["keystrokes"] = "hello"

    result = guardian.validate_telemetry(sample)
    assert result.valid is False
    assert set(result.rejected_fields) == {"browser_history", "password", "keystrokes"}
    assert set(result.sensitive_hits) == {"browser_history", "password", "keystrokes"}
    assert guardian.rejected_count == 1
    assert events and events[0][1] == "high"


def test_privacy_guardian_rejects_nested_smuggled_objects() -> None:
    guardian = PrivacyGuardian()
    sample = _valid_sample()
    sample["cpu_percent"] = {"hidden_file": "secret.pdf"}
    result = guardian.validate_telemetry(sample)
    assert result.valid is False
    assert any("nested-type" in item for item in result.rejected_fields)


def test_sanitize_error_redacts_secrets() -> None:
    msg = "Failed request with api_key=sk-123456789 and Bearer abc.def.ghi and password=mysecret"
    cleaned = sanitize_error_message(msg)
    assert "sk-123456789" not in cleaned
    assert "abc.def.ghi" not in cleaned
    assert "mysecret" not in cleaned
    assert "[REDACTED]" in cleaned
