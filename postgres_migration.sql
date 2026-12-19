-- =====================================================================
-- WINGSPAN AI - Future PostgreSQL Migration Schema
-- Reference DDL for scaling beyond the SQLite hackathon prototype.
-- =====================================================================

CREATE TABLE IF NOT EXISTS devices (
    device_id VARCHAR(64) PRIMARY KEY,
    hostname VARCHAR(255) NOT NULL,
    os_name VARCHAR(100) NOT NULL DEFAULT 'Unknown',
    os_version VARCHAR(255) NOT NULL DEFAULT 'Unknown',
    processor VARCHAR(255) NOT NULL DEFAULT 'Unknown',
    cpu_count_logical INTEGER,
    cpu_count_physical INTEGER,
    ram_total_gb DOUBLE PRECISION,
    disk_total_gb DOUBLE PRECISION,
    agent_version VARCHAR(64) NOT NULL DEFAULT '1.0.0',
    privacy_policy_version VARCHAR(32) NOT NULL DEFAULT '1.0',
    status VARCHAR(32) NOT NULL DEFAULT 'Registered',
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS system_metrics (
    id BIGSERIAL PRIMARY KEY,
    device_id VARCHAR(64) NOT NULL REFERENCES devices(device_id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL,
    cpu_percent DOUBLE PRECISION NOT NULL CHECK (cpu_percent >= 0 AND cpu_percent <= 100),
    ram_percent DOUBLE PRECISION NOT NULL CHECK (ram_percent >= 0 AND ram_percent <= 100),
    ram_used_gb DOUBLE PRECISION,
    ram_available_gb DOUBLE PRECISION,
    disk_percent DOUBLE PRECISION NOT NULL CHECK (disk_percent >= 0 AND disk_percent <= 100),
    disk_used_gb DOUBLE PRECISION,
    disk_free_gb DOUBLE PRECISION,
    uptime_seconds BIGINT NOT NULL CHECK (uptime_seconds >= 0),
    network_connected BOOLEAN NOT NULL,
    network_bytes_sent_mb DOUBLE PRECISION DEFAULT 0,
    network_bytes_recv_mb DOUBLE PRECISION DEFAULT 0,
    battery_percent DOUBLE PRECISION CHECK (battery_percent IS NULL OR (battery_percent >= 0 AND battery_percent <= 100)),
    battery_plugged BOOLEAN,
    battery_supported BOOLEAN NOT NULL DEFAULT FALSE,
    temperature_celsius DOUBLE PRECISION,
    temperature_supported BOOLEAN NOT NULL DEFAULT FALSE,
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_system_metrics_device_time
    ON system_metrics(device_id, timestamp DESC);

CREATE TABLE IF NOT EXISTS alerts (
    id BIGSERIAL PRIMARY KEY,
    device_id VARCHAR(64) NOT NULL REFERENCES devices(device_id) ON DELETE CASCADE,
    alert_type VARCHAR(16) NOT NULL CHECK (alert_type IN ('critical', 'warning', 'info')),
    severity VARCHAR(16) NOT NULL CHECK (severity IN ('High', 'Medium', 'Low')),
    metric VARCHAR(64) NOT NULL,
    metric_value TEXT,
    threshold_value TEXT,
    message TEXT NOT NULL,
    acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
    acknowledged_by VARCHAR(100),
    acknowledged_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alerts_device_created
    ON alerts(device_id, created_at DESC);

CREATE TABLE IF NOT EXISTS diagnostic_reports (
    id BIGSERIAL PRIMARY KEY,
    device_id VARCHAR(64) NOT NULL REFERENCES devices(device_id) ON DELETE CASCADE,
    ai_mode VARCHAR(32) NOT NULL CHECK (ai_mode IN ('ai_api', 'rule_based_fallback')),
    ai_provider VARCHAR(64) NOT NULL,
    severity VARCHAR(16) NOT NULL CHECK (severity IN ('Low', 'Medium', 'High')),
    summary TEXT NOT NULL,
    detected_anomalies_json JSONB NOT NULL,
    possible_reasons_json JSONB NOT NULL,
    recommended_actions_json JSONB NOT NULL,
    evidence_json JSONB NOT NULL,
    provider_error TEXT,
    advisory_disclaimer TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'admin' CHECK (role IN ('admin', 'technician', 'viewer')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    event_type VARCHAR(100) NOT NULL,
    actor VARCHAR(100) NOT NULL DEFAULT 'system',
    device_id VARCHAR(64),
    status VARCHAR(32) NOT NULL,
    details_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created
    ON audit_logs(created_at DESC);
