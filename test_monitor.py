"""Tests for endpoint monitoring collector, anomaly detector, and offline buffer."""

from __future__ import annotations

from pathlib import Path

from agent.anomaly_detector import AnomalyDetector
from agent.buffer import OfflineTelemetryBuffer
from agent.collector import MetricsCollector, collect_device_info
from config.settings import ThresholdConfig


def test_collect_device_info_returns_approved_fields() -> None:
    info = collect_device_info("ws-test-device")
    assert info["device_id"] == "ws-test-device"
    assert isinstance(info["hostname"], str) and len(info["hostname"]) > 0
    assert info["is_simulated"] is False
    assert info["ram_total_gb"] >= 0


def test_collect_metrics_has_core_ranges_and_graceful_sensors() -> None:
    collector = MetricsCollector("ws-test-device")
    sample = collector.collect_metrics(cpu_sample_interval=0.05)

    assert sample["device_id"] == "ws-test-device"
    assert 0.0 <= sample["cpu_percent"] <= 100.0
    assert 0.0 <= sample["ram_percent"] <= 100.0
    assert 0.0 <= sample["disk_percent"] <= 100.0
    assert sample["uptime_seconds"] >= 0
    assert isinstance(sample["network_connected"], bool)
    assert isinstance(sample["battery_supported"], bool)
    assert isinstance(sample["temperature_supported"], bool)
    if not sample["battery_supported"]:
        assert sample["battery_percent"] is None
    if not sample["temperature_supported"]:
        assert sample["temperature_celsius"] is None


def test_anomaly_detector_flags_warning_and_critical() -> None:
    detector = AnomalyDetector(
        ThresholdConfig(
            cpu_warning=75.0,
            cpu_critical=90.0,
            ram_warning=75.0,
            ram_critical=90.0,
            disk_warning=80.0,
            disk_critical=92.0,
            temp_warning=75.0,
            temp_critical=85.0,
            battery_warning=20.0,
            battery_critical=10.0,
        )
    )

    status, anomalies = detector.evaluate(
        {
            "cpu_percent": 32.0,
            "ram_percent": 45.0,
            "disk_percent": 50.0,
            "network_connected": True,
            "battery_supported": False,
            "temperature_supported": False,
        }
    )
    assert status == "healthy"
    assert anomalies == []

    status, anomalies = detector.evaluate(
        {
            "cpu_percent": 94.0,
            "ram_percent": 82.0,
            "disk_percent": 55.0,
            "network_connected": False,
            "battery_supported": True,
            "battery_percent": 8.0,
            "battery_plugged": False,
            "temperature_supported": True,
            "temperature_celsius": 88.0,
        }
    )
    assert status == "critical"
    names = {a.metric_name for a in anomalies}
    assert {"cpu_percent", "ram_percent", "network_connected", "battery_percent", "temperature_celsius"} == names


def test_offline_telemetry_buffer_fifo_and_bound(tmp_path: Path) -> None:
    buf_path = tmp_path / "buffer.db"
    buf = OfflineTelemetryBuffer(buf_path, max_items=10)
    for i in range(15):
        buf.enqueue({"device_id": "ws-1", "timestamp": f"2026-12-19T12:00:{i:02d}Z", "cpu_percent": float(i)})

    assert buf.count() == 10
    batch = buf.peek_batch(limit=4)
    assert len(batch) == 4
    buf.delete_ids([row_id for row_id, _ in batch])
    assert buf.count() == 6
