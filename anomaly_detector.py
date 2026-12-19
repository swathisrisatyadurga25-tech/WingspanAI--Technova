"""Threshold-based anomaly detection for endpoint health metrics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from config.settings import ThresholdConfig


@dataclass
class DetectedAnomaly:
    """Represents a single abnormal metric observation."""

    metric_name: str
    value: float
    threshold: float
    severity: str  # "info" | "warning" | "critical"
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric_name": self.metric_name,
            "value": self.value,
            "threshold": self.threshold,
            "severity": self.severity,
            "message": self.message,
        }


class AnomalyDetector:
    """Compares validated system-health metrics against configurable thresholds."""

    def __init__(self, thresholds: ThresholdConfig | None = None) -> None:
        self.thresholds = thresholds or ThresholdConfig()

    def update_thresholds(self, thresholds: ThresholdConfig) -> None:
        self.thresholds = thresholds

    def evaluate(self, metrics: Dict[str, Any]) -> Tuple[str, List[DetectedAnomaly]]:
        """
        Evaluate a telemetry record.

        Returns:
            (overall_status, anomalies) where overall_status is one of:
            "healthy", "warning", or "critical".
        """
        t = self.thresholds
        anomalies: List[DetectedAnomaly] = []

        # CPU
        cpu = metrics.get("cpu_percent")
        if isinstance(cpu, (int, float)):
            if cpu >= t.cpu_critical:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="cpu_percent",
                        value=float(cpu),
                        threshold=t.cpu_critical,
                        severity="critical",
                        message=f"Critical CPU usage detected: {cpu:.1f}% (threshold {t.cpu_critical:.1f}%).",
                    )
                )
            elif cpu >= t.cpu_warning:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="cpu_percent",
                        value=float(cpu),
                        threshold=t.cpu_warning,
                        severity="warning",
                        message=f"Elevated CPU usage detected: {cpu:.1f}% (threshold {t.cpu_warning:.1f}%).",
                    )
                )

        # RAM
        ram = metrics.get("ram_percent")
        if isinstance(ram, (int, float)):
            if ram >= t.ram_critical:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="ram_percent",
                        value=float(ram),
                        threshold=t.ram_critical,
                        severity="critical",
                        message=f"Critical memory usage detected: {ram:.1f}% (threshold {t.ram_critical:.1f}%).",
                    )
                )
            elif ram >= t.ram_warning:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="ram_percent",
                        value=float(ram),
                        threshold=t.ram_warning,
                        severity="warning",
                        message=f"Elevated memory usage detected: {ram:.1f}% (threshold {t.ram_warning:.1f}%).",
                    )
                )

        # Disk
        disk = metrics.get("disk_percent")
        if isinstance(disk, (int, float)):
            if disk >= t.disk_critical:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="disk_percent",
                        value=float(disk),
                        threshold=t.disk_critical,
                        severity="critical",
                        message=f"Critical disk space usage: {disk:.1f}% (threshold {t.disk_critical:.1f}%).",
                    )
                )
            elif disk >= t.disk_warning:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="disk_percent",
                        value=float(disk),
                        threshold=t.disk_warning,
                        severity="warning",
                        message=f"High disk space usage: {disk:.1f}% (threshold {t.disk_warning:.1f}%).",
                    )
                )

        # Temperature (only if supported)
        temp = metrics.get("temperature_celsius")
        if metrics.get("temperature_supported") and isinstance(temp, (int, float)):
            if temp >= t.temp_critical:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="temperature_celsius",
                        value=float(temp),
                        threshold=t.temp_critical,
                        severity="critical",
                        message=f"Critical hardware temperature: {temp:.1f}°C (threshold {t.temp_critical:.1f}°C).",
                    )
                )
            elif temp >= t.temp_warning:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="temperature_celsius",
                        value=float(temp),
                        threshold=t.temp_warning,
                        severity="warning",
                        message=f"Elevated hardware temperature: {temp:.1f}°C (threshold {t.temp_warning:.1f}°C).",
                    )
                )

        # Battery (only if supported and unplugged)
        battery = metrics.get("battery_percent")
        plugged = metrics.get("battery_plugged")
        if metrics.get("battery_supported") and isinstance(battery, (int, float)) and plugged is False:
            if battery <= t.battery_critical:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="battery_percent",
                        value=float(battery),
                        threshold=t.battery_critical,
                        severity="critical",
                        message=f"Critically low battery while unplugged: {battery:.1f}% (threshold {t.battery_critical:.1f}%).",
                    )
                )
            elif battery <= t.battery_warning:
                anomalies.append(
                    DetectedAnomaly(
                        metric_name="battery_percent",
                        value=float(battery),
                        threshold=t.battery_warning,
                        severity="warning",
                        message=f"Low battery while unplugged: {battery:.1f}% (threshold {t.battery_warning:.1f}%).",
                    )
                )

        # Network connectivity drop (informational / warning)
        if metrics.get("network_connected") is False:
            anomalies.append(
                DetectedAnomaly(
                    metric_name="network_connected",
                    value=0.0,
                    threshold=1.0,
                    severity="warning",
                    message="Network interface appears disconnected or unreachable.",
                )
            )

        severities = {a.severity for a in anomalies}
        if "critical" in severities:
            status = "critical"
        elif "warning" in severities:
            status = "warning"
        else:
            status = "healthy"

        return status, anomalies
