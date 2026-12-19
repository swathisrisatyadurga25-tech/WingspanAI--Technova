"""
Background Endpoint Monitoring Agent for Wingspan AI.

Data flow:
  psutil MetricsCollector -> PrivacyGuardian (strict allowlist)
  -> AnomalyDetector -> FastAPI Backend (or local OfflineTelemetryBuffer)

Can run standalone (`python run_agent.py`) or embedded inside the PySide6
desktop application with start/stop control and live callback updates.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from agent.anomaly_detector import AnomalyDetector, DetectedAnomaly
from agent.buffer import OfflineTelemetryBuffer
from agent.collector import MetricsCollector, collect_device_info
from agent.config import (
    AgentConfig,
    get_or_create_device_id,
    load_device_state,
    save_device_state,
)
from agent.privacy_guardian import PrivacyGuardian, sanitize_error_message
from config.settings import ThresholdConfig

logger = logging.getLogger("wingspan.agent")


class EndpointMonitorAgent:
    """Thread-safe periodic system health monitoring agent."""

    def __init__(
        self,
        config: Optional[AgentConfig] = None,
        on_sample: Optional[Callable[[Dict[str, Any], List[DetectedAnomaly]], None]] = None,
        on_status_change: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.config = config or AgentConfig.from_env()
        self.device_id = get_or_create_device_id(self.config.device_state_path)
        self._state = load_device_state(self.config.device_state_path)
        self._agent_token: str = str(self._state.get("agent_token", ""))

        self.collector = MetricsCollector(self.device_id)
        self.privacy = PrivacyGuardian()
        self.detector = AnomalyDetector(self.config.thresholds)
        self.buffer = OfflineTelemetryBuffer(
            self.config.buffer_db_path,
            max_items=self.config.offline_buffer_limit,
        )

        self._on_sample = on_sample
        self._on_status_change = on_status_change

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        self.last_metrics: Optional[Dict[str, Any]] = None
        self.last_anomalies: List[DetectedAnomaly] = []
        self.last_error: str = ""
        self.last_sync_status: str = "idle"
        self.last_sync_time: str = ""
        self.registered: bool = False

    # ------------------------------------------------------------------
    # Lifecycle controls
    # ------------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        with self._lock:
            if self.is_running:
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="WingspanMonitorAgent",
                daemon=True,
            )
            self._thread.start()
        self._emit_status()

    def stop(self, timeout: float = 4.0) -> None:
        with self._lock:
            if not self.is_running:
                return
            self._stop_event.set()
            thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        self._emit_status()

    def update_settings(
        self,
        backend_url: Optional[str] = None,
        interval_seconds: Optional[int] = None,
        transmission_enabled: Optional[bool] = None,
        thresholds: Optional[ThresholdConfig] = None,
    ) -> None:
        if backend_url is not None:
            cleaned = backend_url.strip().rstrip("/")
            if cleaned and cleaned != self.config.backend_url:
                self.config.backend_url = cleaned
                self.registered = False
        if interval_seconds is not None:
            self.config.interval_seconds = max(2, int(interval_seconds))
        if transmission_enabled is not None:
            self.config.transmission_enabled = bool(transmission_enabled)
        if thresholds is not None:
            self.config.thresholds = thresholds
            self.detector.update_thresholds(thresholds)
        self._emit_status()

    def get_status(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "running": self.is_running,
            "registered": self.registered,
            "backend_url": self.config.backend_url,
            "interval_seconds": self.config.interval_seconds,
            "transmission_enabled": self.config.transmission_enabled,
            "last_sync_status": self.last_sync_status,
            "last_sync_time": self.last_sync_time,
            "last_error": self.last_error,
            "buffered_records": self.buffer.count(),
            "privacy_accepted": self.privacy.accepted_count,
            "privacy_rejected": self.privacy.rejected_count,
        }

    # ------------------------------------------------------------------
    # Single monitoring cycle (also callable directly in tests/UI)
    # ------------------------------------------------------------------
    def run_once(self) -> Dict[str, Any]:
        """Collect, validate through Privacy Guardian, detect anomalies, and send/buffer."""
        raw_metrics = self.collector.collect_metrics(cpu_sample_interval=0.2)
        status, anomalies = self.detector.evaluate(raw_metrics)
        raw_metrics["status"] = status

        validation = self.privacy.validate_telemetry(raw_metrics)
        if not validation.valid:
            msg = sanitize_error_message(validation.reason)
            self.last_error = msg
            self.last_sync_status = "privacy_blocked"
            logger.warning("Privacy Guardian blocked telemetry: %s", msg)
            self._emit_status()
            return {"sent": False, "buffered": False, "reason": msg}

        approved = validation.approved_payload
        self.last_metrics = approved
        self.last_anomalies = anomalies

        if self._on_sample is not None:
            try:
                self._on_sample(approved, anomalies)
            except Exception as exc:
                logger.debug("on_sample callback error: %s", sanitize_error_message(str(exc)))

        if not self.config.transmission_enabled:
            self.last_sync_status = "local_only"
            self.last_error = ""
            self._emit_status()
            return {"sent": False, "buffered": False, "metrics": approved, "anomalies": anomalies}

        # Ensure device is registered before uploading metrics.
        if not self.registered:
            self._try_register_device()

        if self.registered:
            # Flush any buffered records first.
            self._flush_buffer()
            sent = self._try_send_metrics(approved)
            if sent:
                self.last_sync_status = "connected"
                self.last_sync_time = str(approved.get("timestamp", ""))
                self.last_error = ""
                self._emit_status()
                return {"sent": True, "buffered": False, "metrics": approved, "anomalies": anomalies}

        # Backend unreachable or registration failed -> buffer locally safely.
        self.buffer.enqueue(approved)
        self.last_sync_status = "offline_buffered"
        self._emit_status()
        return {"sent": False, "buffered": True, "metrics": approved, "anomalies": anomalies}

    # ------------------------------------------------------------------
    # Internal loop & HTTP helpers (stdlib urllib, no extra deps)
    # ------------------------------------------------------------------
    def _run_loop(self) -> None:
        logger.info("Wingspan monitoring agent started for device %s", self.device_id)
        while not self._stop_event.is_set():
            cycle_start = time.monotonic()
            try:
                self.run_once()
            except Exception as exc:
                safe_msg = sanitize_error_message(str(exc))
                self.last_error = safe_msg
                self.last_sync_status = "error"
                logger.error("Monitoring cycle error: %s", safe_msg)
                self._emit_status()

            elapsed = time.monotonic() - cycle_start
            sleep_for = max(0.5, self.config.interval_seconds - elapsed)
            self._stop_event.wait(sleep_for)
        logger.info("Wingspan monitoring agent stopped.")

    def _emit_status(self) -> None:
        if self._on_status_change is not None:
            try:
                self._on_status_change(self.get_status())
            except Exception:
                pass

    def _http_post(self, path: str, body: Dict[str, Any], headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        url = f"{self.config.backend_url}{path}"
        data = json.dumps(body).encode("utf-8")
        req_headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.config.request_timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}

    def _try_register_device(self) -> bool:
        device_info = collect_device_info(self.device_id)
        validation = self.privacy.validate_device(device_info)
        if not validation.valid:
            self.last_error = sanitize_error_message(validation.reason)
            return False

        headers: Dict[str, str] = {}
        if self.config.enrollment_key:
            headers["X-Enrollment-Key"] = self.config.enrollment_key
        if self._agent_token:
            headers["X-Agent-Token"] = self._agent_token

        try:
            resp = self._http_post("/api/devices/register", validation.approved_payload, headers=headers)
            issued_token = resp.get("agent_token")
            if issued_token:
                self._agent_token = str(issued_token)
                self._state["device_id"] = self.device_id
                self._state["agent_token"] = self._agent_token
                save_device_state(self.config.device_state_path, self._state)
            self.registered = True
            self.last_error = ""
            return True
        except urllib.error.HTTPError as exc:
            self.last_error = f"Device registration rejected (HTTP {exc.code})."
            logger.warning("%s", self.last_error)
            return False
        except Exception as exc:
            self.last_error = sanitize_error_message(f"Backend unreachable: {exc}")
            return False

    def _try_send_metrics(self, approved_metrics: Dict[str, Any]) -> bool:
        headers: Dict[str, str] = {}
        if self._agent_token:
            headers["X-Agent-Token"] = self._agent_token
        try:
            self._http_post("/api/metrics", approved_metrics, headers=headers)
            return True
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403, 404):
                # Re-register on next cycle if DB was reset or token invalid.
                self.registered = False
            self.last_error = f"Metric upload rejected (HTTP {exc.code})."
            return False
        except Exception as exc:
            self.last_error = sanitize_error_message(f"Backend connection lost: {exc}")
            return False

    def _flush_buffer(self) -> None:
        batch = self.buffer.peek_batch(limit=15)
        if not batch:
            return
        sent_ids: List[int] = []
        for row_id, payload in batch:
            # Re-validate buffered payload via Privacy Guardian before replay.
            validation = self.privacy.validate_telemetry(payload)
            if not validation.valid:
                sent_ids.append(row_id)
                continue
            if self._try_send_metrics(validation.approved_payload):
                sent_ids.append(row_id)
            else:
                break
        if sent_ids:
            self.buffer.delete_ids(sent_ids)
