"""Tests for AI diagnostic engine fallback and error handling."""

from __future__ import annotations

from ai_engine.diagnosis import DiagnosticEngine
from ai_engine.provider import AIProviderClient, ProviderResponse
from config.settings import AppSettings, ThresholdConfig


def test_unconfigured_ai_uses_honest_rule_based_fallback() -> None:
    settings = AppSettings(ai_provider="none", ai_api_key="")
    provider = AIProviderClient(settings)
    engine = DiagnosticEngine(provider, ThresholdConfig())

    report = engine.diagnose(
        device_info={"device_id": "ws-1", "hostname": "LAB-PC-01", "os_name": "Windows"},
        latest_metrics={
            "timestamp": "2026-12-19T12:00:00Z",
            "cpu_percent": 95.0,
            "ram_percent": 82.0,
            "disk_percent": 60.0,
            "network_connected": True,
        },
        recent_history=[{"cpu_percent": 91.0, "ram_percent": 80.0, "disk_percent": 60.0, "network_connected": True}],
    )
    assert report["ai_connected"] is False
    assert report["source"] == "rule_based_fallback"
    assert report["severity"] == "High"
    assert "human verification" in report["notice"].lower()
    assert len(report["recommendations"]) >= 1


def test_ai_provider_runtime_failure_falls_back_safely(monkeypatch) -> None:
    settings = AppSettings(ai_provider="openai", ai_api_key="dummy-key-for-test", ai_model="gpt-4o-mini")
    provider = AIProviderClient(settings)
    monkeypatch.setattr(
        provider,
        "generate_json",
        lambda _sys, _usr: ProviderResponse(ok=False, provider="openai", model="gpt-4o-mini", error="Network down"),
    )
    engine = DiagnosticEngine(provider, ThresholdConfig())
    report = engine.diagnose(
        device_info={"device_id": "ws-1", "hostname": "LAB-PC-02", "os_name": "Windows"},
        latest_metrics={
            "timestamp": "2026-12-19T12:00:00Z",
            "cpu_percent": 30.0,
            "ram_percent": 40.0,
            "disk_percent": 50.0,
            "network_connected": True,
        },
        recent_history=[],
    )
    assert report["ai_connected"] is False
    assert report["severity"] == "Low"
    assert "Network down" in report["ai_error"]
