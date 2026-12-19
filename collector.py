"""
Privacy-first system-health metric collector using psutil.

STRICT DATA BOUNDARY:
This collector ONLY reads operating-system performance counters and hardware
capability metadata exposed via standard Python (`platform`, `socket`) and
`psutil` APIs. It never opens, scans, modifies, or uploads personal documents,
photos, emails, messages, passwords, keystrokes, screenshots, or browser data.
"""

from __future__ import annotations

import os
import platform
import socket
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import psutil


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_primary_disk_path() -> str:
    """Return the system root mount path without scanning user folders."""
    if platform.system() == "Windows":
        return os.environ.get("SystemDrive", "C:") + "\\"
    return "/"


def _detect_network_connectivity(timeout_seconds: float = 1.5) -> bool:
    """
    Lightweight connectivity check without inspecting traffic or browsing data.
    Checks whether at least one non-loopback interface is up and (best effort)
    attempts a TCP handshake to public DNS 1.1.1.1:53 or 8.8.8.8:53.
    """
    try:
        stats = psutil.net_if_stats()
        addrs = psutil.net_if_addrs()
        has_active_iface = False
        for iface, st in stats.items():
            if not st.isup:
                continue
            low = iface.lower()
            if "loopback" in low or low == "lo":
                continue
            for addr in addrs.get(iface, []):
                if addr.family == socket.AF_INET and not addr.address.startswith("127."):
                    has_active_iface = True
                    break
            if has_active_iface:
                break
        if not has_active_iface:
            return False
    except Exception:
        return False

    # Best-effort external reachability probe (no DNS query of user sites).
    for host, port in (("1.1.1.1", 53), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=timeout_seconds):
                return True
        except OSError:
            continue
    # An active non-loopback interface exists even on isolated LANs/labs.
    return has_active_iface


def collect_device_info(device_id: str) -> Dict[str, Any]:
    """Collect approved non-personal hardware and operating system metadata."""
    vm = psutil.virtual_memory()
    disk_path = _safe_primary_disk_path()
    try:
        du = psutil.disk_usage(disk_path)
        storage_total_gb = round(du.total / (1024 ** 3), 2)
    except OSError:
        storage_total_gb = 0.0

    processor = platform.processor() or platform.machine() or "Unknown"

    return {
        "device_id": device_id,
        "hostname": socket.gethostname() or platform.node() or "unknown-host",
        "os_name": platform.system(),
        "os_version": platform.version(),
        "os_release": platform.release(),
        "architecture": platform.machine(),
        "processor": processor[:180],
        "cpu_cores_physical": psutil.cpu_count(logical=False) or 0,
        "cpu_cores_logical": psutil.cpu_count(logical=True) or 0,
        "ram_total_gb": round(vm.total / (1024 ** 3), 2),
        "storage_total_gb": storage_total_gb,
        "agent_version": "1.0.0-prototype",
        "is_simulated": False,
    }


def collect_battery_info() -> Dict[str, Any]:
    """Collect battery status when supported by the hardware and OS."""
    if not hasattr(psutil, "sensors_battery"):
        return {
            "battery_supported": False,
            "battery_percent": None,
            "battery_plugged": None,
            "battery_secs_left": None,
        }
    try:
        bat = psutil.sensors_battery()
    except Exception:
        bat = None

    if bat is None:
        return {
            "battery_supported": False,
            "battery_percent": None,
            "battery_plugged": None,
            "battery_secs_left": None,
        }

    secs_left: Optional[int] = None
    if bat.secsleft not in (
        psutil.POWER_TIME_UNKNOWN,
        psutil.POWER_TIME_UNLIMITED,
        None,
    ) and bat.secsleft >= 0:
        secs_left = int(bat.secsleft)

    return {
        "battery_supported": True,
        "battery_percent": round(float(bat.percent), 1),
        "battery_plugged": bool(bat.power_plugged),
        "battery_secs_left": secs_left,
    }


def collect_temperature_info() -> Dict[str, Any]:
    """
    Collect hardware temperature only when supported by the OS and psutil.
    Note: Windows typically does not expose CPU thermal zones via psutil.
    """
    if not hasattr(psutil, "sensors_temperatures"):
        return {
            "temperature_supported": False,
            "temperature_celsius": None,
        }
    try:
        temps = psutil.sensors_temperatures(fahrenheit=False)
    except Exception:
        return {
            "temperature_supported": False,
            "temperature_celsius": None,
        }

    if not temps:
        return {
            "temperature_supported": False,
            "temperature_celsius": None,
        }

    readings: List[float] = []
    for entries in temps.values():
        for entry in entries:
            current = getattr(entry, "current", None)
            if current is not None and 0 < float(current) < 130:
                readings.append(float(current))

    if not readings:
        return {
            "temperature_supported": False,
            "temperature_celsius": None,
        }

    return {
        "temperature_supported": True,
        "temperature_celsius": round(max(readings), 1),
    }


def collect_disk_partitions() -> List[Dict[str, Any]]:
    """Collect capacity metadata for mounted fixed storage volumes only."""
    partitions: List[Dict[str, Any]] = []
    try:
        raw_parts = psutil.disk_partitions(all=False)
    except Exception:
        return partitions

    for part in raw_parts:
        # Skip optical / empty drives gracefully on Windows.
        if "cdrom" in part.opts.lower() or not part.fstype:
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        partitions.append(
            {
                "mountpoint": part.mountpoint,
                "fstype": part.fstype,
                "total_gb": round(usage.total / (1024 ** 3), 2),
                "used_gb": round(usage.used / (1024 ** 3), 2),
                "free_gb": round(usage.free / (1024 ** 3), 2),
                "percent": round(float(usage.percent), 1),
            }
        )
    return partitions


class MetricsCollector:
    """Stateful collector that computes delta network rates across intervals."""

    def __init__(self, device_id: str) -> None:
        self.device_id = device_id
        self._last_net_io = None
        self._last_net_ts: Optional[float] = None
        # Prime psutil CPU measurement so the next call returns a meaningful value.
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            pass

    def collect_metrics(self, cpu_sample_interval: float = 0.2) -> Dict[str, Any]:
        """Collect one complete approved system-health telemetry snapshot."""
        now_ts = time.time()
        cpu_percent = round(float(psutil.cpu_percent(interval=cpu_sample_interval)), 1)

        try:
            cpu_freq = psutil.cpu_freq()
            cpu_freq_mhz = round(float(cpu_freq.current), 1) if cpu_freq and cpu_freq.current else None
        except Exception:
            cpu_freq_mhz = None

        vm = psutil.virtual_memory()
        disk_path = _safe_primary_disk_path()
        try:
            disk = psutil.disk_usage(disk_path)
            disk_total_gb = round(disk.total / (1024 ** 3), 2)
            disk_used_gb = round(disk.used / (1024 ** 3), 2)
            disk_free_gb = round(disk.free / (1024 ** 3), 2)
            disk_percent = round(float(disk.percent), 1)
        except OSError:
            disk_total_gb = disk_used_gb = disk_free_gb = disk_percent = 0.0

        # System uptime
        try:
            boot_time = psutil.boot_time()
            uptime_seconds = max(0, int(now_ts - boot_time))
        except Exception:
            uptime_seconds = 0

        # Network counters (totals + delta KB/s)
        net_bytes_sent = 0
        net_bytes_recv = 0
        net_send_kbps = 0.0
        net_recv_kbps = 0.0
        try:
            net_io = psutil.net_io_counters()
            if net_io is not None:
                net_bytes_sent = int(net_io.bytes_sent)
                net_bytes_recv = int(net_io.bytes_recv)
                if self._last_net_io is not None and self._last_net_ts is not None:
                    dt = max(0.1, now_ts - self._last_net_ts)
                    delta_sent = max(0, net_bytes_sent - self._last_net_io.bytes_sent)
                    delta_recv = max(0, net_bytes_recv - self._last_net_io.bytes_recv)
                    net_send_kbps = round((delta_sent / 1024.0) / dt, 2)
                    net_recv_kbps = round((delta_recv / 1024.0) / dt, 2)
                self._last_net_io = net_io
                self._last_net_ts = now_ts
        except Exception:
            pass

        battery = collect_battery_info()
        temperature = collect_temperature_info()
        network_connected = _detect_network_connectivity()

        return {
            "device_id": self.device_id,
            "timestamp": utc_now_iso(),
            "cpu_percent": cpu_percent,
            "cpu_freq_mhz": cpu_freq_mhz,
            "ram_percent": round(float(vm.percent), 1),
            "ram_used_gb": round(vm.used / (1024 ** 3), 2),
            "ram_total_gb": round(vm.total / (1024 ** 3), 2),
            "ram_available_gb": round(vm.available / (1024 ** 3), 2),
            "disk_percent": disk_percent,
            "disk_used_gb": disk_used_gb,
            "disk_free_gb": disk_free_gb,
            "disk_total_gb": disk_total_gb,
            "uptime_seconds": uptime_seconds,
            "network_connected": network_connected,
            "net_bytes_sent": net_bytes_sent,
            "net_bytes_recv": net_bytes_recv,
            "net_send_kbps": net_send_kbps,
            "net_recv_kbps": net_recv_kbps,
            "battery_supported": battery["battery_supported"],
            "battery_percent": battery["battery_percent"],
            "battery_plugged": battery["battery_plugged"],
            "battery_secs_left": battery["battery_secs_left"],
            "temperature_supported": temperature["temperature_supported"],
            "temperature_celsius": temperature["temperature_celsius"],
            "is_simulated": False,
        }
