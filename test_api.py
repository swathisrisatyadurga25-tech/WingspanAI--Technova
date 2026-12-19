"""End-to-end FastAPI backend tests (auth, RBAC, privacy, SQLite, alerts, diagnosis)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import create_app
from config.settings import AppSettings


def _make_client(tmp_path: Path) -> TestClient:
    settings = AppSettings(
        environment="development",
        secret_key="test-secret-key-" + "x" * 40,
        admin_username="admin",
        admin_password="TestPassword@2026!",
        db_path=tmp_path / "test_wingspan.db",
        ai_provider="none",
        ai_api_key="",
        cors_origins=["http://127.0.0.1:8000"],
    )
    app = create_app(settings_override=settings)
    return TestClient(app)


def test_full_backend_workflow(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # 1. Public health check
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["ai_configured"] is False

        # 2. Protected route rejects unauthenticated access
        unauth = client.get("/api/devices")
        assert unauth.status_code == 401

        # 3. Bad login fails cleanly
        bad_login = client.post("/api/auth/login", json={"username": "admin", "password": "wrong-password"})
        assert bad_login.status_code == 401

        # 4. Valid admin login returns signed bearer token
        login = client.post("/api/auth/login", json={"username": "admin", "password": "TestPassword@2026!"})
        assert login.status_code == 200
        token = login.json()["access_token"]
        auth_headers = {"Authorization": f"Bearer {token}"}

        # 5. Register endpoint device
        reg = client.post(
            "/api/devices/register",
            json={
                "device_id": "ws-unit-01",
                "hostname": "TEST-ENDPOINT-01",
                "os_name": "Windows",
                "os_release": "11",
                "ram_total_gb": 16.0,
                "storage_total_gb": 512.0,
            },
        )
        assert reg.status_code == 200
        agent_token = reg.json()["agent_token"]
        assert agent_token.startswith("wsa_")

        # 6. Reject unexpected sensitive field in telemetry payload (422)
        bad_metric = client.post(
            "/api/metrics",
            headers={"X-Agent-Token": agent_token},
            json={
                "device_id": "ws-unit-01",
                "timestamp": "2026-12-19T12:00:00Z",
                "cpu_percent": 40.0,
                "ram_percent": 50.0,
                "disk_percent": 60.0,
                "password": "should-never-be-accepted",
            },
        )
        assert bad_metric.status_code == 422

        # 7. Reject wrong agent token (401)
        wrong_tok = client.post(
            "/api/metrics",
            headers={"X-Agent-Token": "wsa_invalid"},
            json={
                "device_id": "ws-unit-01",
                "timestamp": "2026-12-19T12:00:00Z",
                "cpu_percent": 40.0,
                "ram_percent": 50.0,
                "disk_percent": 60.0,
            },
        )
        assert wrong_tok.status_code == 401

        # 8. Submit critical approved metric -> creates alert
        good_metric = client.post(
            "/api/metrics",
            headers={"X-Agent-Token": agent_token},
            json={
                "device_id": "ws-unit-01",
                "timestamp": "2026-12-19T12:01:00Z",
                "cpu_percent": 96.5,
                "ram_percent": 82.0,
                "disk_percent": 55.0,
                "uptime_seconds": 7200,
                "network_connected": True,
                "battery_supported": False,
                "temperature_supported": False,
            },
        )
        assert good_metric.status_code == 201
        assert good_metric.json()["status"] == "critical"
        assert good_metric.json()["alerts_created"] >= 1

        # 9. Query devices, metrics history, alerts, and acknowledge alert
        devices = client.get("/api/devices", headers=auth_headers)
        assert devices.status_code == 200
        assert len(devices.json()) == 1

        history = client.get("/api/metrics/ws-unit-01", headers=auth_headers)
        assert history.status_code == 200
        assert len(history.json()) == 1

        alerts = client.get("/api/alerts", headers=auth_headers)
        assert alerts.status_code == 200
        first_alert_id = alerts.json()[0]["id"]

        ack = client.post(f"/api/alerts/{first_alert_id}/acknowledge", headers=auth_headers)
        assert ack.status_code == 200
        assert ack.json()["acknowledged"] is True

        # 10. Run AI diagnosis (unconfigured AI -> honest rule-based fallback)
        diag = client.post(
            "/api/diagnosis/analyze",
            headers=auth_headers,
            json={"device_id": "ws-unit-01", "history_limit": 10},
        )
        assert diag.status_code == 200
        body = diag.json()
        assert body["severity"] == "High"
        assert body["ai_connected"] is False
        assert body["source"] == "rule_based_fallback"

        # 11. Privacy validate endpoint blocks disallowed fields
        pv = client.post(
            "/api/privacy/validate",
            headers=auth_headers,
            json={"record_type": "telemetry", "payload": {"cpu_percent": 20.0, "screenshots": "x"}},
        )
        assert pv.status_code == 200
        assert pv.json()["valid"] is False
        assert "screenshots" in pv.json()["rejected_fields"]

        # 12. Audit logs recorded login, device register, alert ack, diagnosis, privacy block
        logs = client.get("/api/audit/logs", headers=auth_headers)
        assert logs.status_code == 200
        event_types = {e["event_type"] for e in logs.json()}
        assert "auth.login_success" in event_types
        assert "device.registered" in event_types
        assert "alert.acknowledged" in event_types
        assert "diagnosis.completed" in event_types
        assert "privacy.manual_validation_blocked" in event_types
