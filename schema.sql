-- =====================================================================
-- Wingspan AI - SQLite Prototype Database Schema
-- Tables required: devices, system_metrics, alerts,
--                  diagnostic_reports, users, audit_logs
-- Designed with clean SQL types for straightforward future PostgreSQL
-- migration (replace INTEGER PRIMARY KEY AUTOINCREMENT -> BIGSERIAL).
-- =====================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin' CHECK (role IN ('admin', 'technician', 'viewer')),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    hostname TEXT NOT NULL,
    os_name TEXT NOT NULL,
    os_version TEXT,
    os_release TEXT,
    architecture TEXT,
    processor TEXT,
    cpu_cores_physical INTEGER DEFAULT 0,
    cpu_cores_logical INTEGER DEFAULT 0,
    ram_total_gb REAL DEFAULT 0.0,
    storage_total_gb REAL DEFAULT 0.0,
    agent_version TEXT,
    agent_token_hash TEXT,
    status TEXT NOT NULL DEFAULT 'unknown' CHECK (status IN ('healthy', 'warning', 'critical', 'offline', 'unknown')),
    is_simulated INTEGER NOT NULL DEFAULT 0 CHECK (is_simulated IN (0, 1)),
    registered_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS system_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    cpu_percent REAL NOT NULL CHECK (cpu_percent >= 0 AND cpu_percent <= 100),
    cpu_freq_mhz REAL,
    ram_percent REAL NOT NULL CHECK (ram_percent >= 0 AND ram_percent <= 100),
    ram_used_gb REAL NOT NULL DEFAULT 0.0,
    ram_total_gb REAL NOT NULL DEFAULT 0.0,
    ram_available_gb REAL NOT NULL DEFAULT 0.0,
    disk_percent REAL NOT NULL CHECK (disk_percent >= 0 AND disk_percent <= 100),
    disk_used_gb REAL NOT NULL DEFAULT 0.0,
    disk_free_gb REAL NOT NULL DEFAULT 0.0,
    disk_total_gb REAL NOT NULL DEFAULT 0.0,
    uptime_seconds INTEGER NOT NULL DEFAULT 0 CHECK (uptime_seconds >= 0),
    network_connected INTEGER NOT NULL DEFAULT 1 CHECK (network_connected IN (0, 1)),
    net_bytes_sent INTEGER NOT NULL DEFAULT 0,
    net_bytes_recv INTEGER NOT NULL DEFAULT 0,
    net_send_kbps REAL NOT NULL DEFAULT 0.0,
    net_recv_kbps REAL NOT NULL DEFAULT 0.0,
    battery_supported INTEGER NOT NULL DEFAULT 0 CHECK (battery_supported IN (0, 1)),
    battery_percent REAL,
    battery_plugged INTEGER,
    battery_secs_left INTEGER,
    temperature_supported INTEGER NOT NULL DEFAULT 0 CHECK (temperature_supported IN (0, 1)),
    temperature_celsius REAL,
    status TEXT NOT NULL DEFAULT 'healthy' CHECK (status IN ('healthy', 'warning', 'critical')),
    is_simulated INTEGER NOT NULL DEFAULT 0 CHECK (is_simulated IN (0, 1)),
    FOREIGN KEY (device_id) REFERENCES devices(device_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_metrics_device_time
    ON system_metrics(device_id, timestamp DESC);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_value REAL,
    threshold_value REAL,
    severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    message TEXT NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0 CHECK (acknowledged IN (0, 1)),
    acknowledged_by TEXT,
    acknowledged_at TEXT,
    is_simulated INTEGER NOT NULL DEFAULT 0 CHECK (is_simulated IN (0, 1)),
    created_at TEXT NOT NULL,
    FOREIGN KEY (device_id) REFERENCES devices(device_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_alerts_device_created
    ON alerts(device_id, created_at DESC);

CREATE TABLE IF NOT EXISTS diagnostic_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('Low', 'Medium', 'High')),
    summary TEXT NOT NULL,
    abnormal_readings_json TEXT NOT NULL,
    possible_reasons_json TEXT NOT NULL,
    recommendations_json TEXT NOT NULL,
    explanation TEXT NOT NULL,
    source TEXT NOT NULL,
    ai_provider TEXT,
    ai_model TEXT,
    ai_connected INTEGER NOT NULL DEFAULT 0 CHECK (ai_connected IN (0, 1)),
    ai_error TEXT,
    notice TEXT NOT NULL,
    requested_by TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (device_id) REFERENCES devices(device_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_reports_device_created
    ON diagnostic_reports(device_id, created_at DESC);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    device_id TEXT,
    severity TEXT NOT NULL DEFAULT 'info' CHECK (severity IN ('info', 'low', 'medium', 'high', 'critical')),
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_created
    ON audit_logs(created_at DESC);
