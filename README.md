# WINGSPAN AI — Privacy-First Intelligent Endpoint Health & Predictive Maintenance Agent

**Team:** TECHNOVA  
**Institution:** Aditya University — Department of Artificial Intelligence and Machine Learning  
**Event:** VAYUTHON 2026 (Hosted at Chalapathi University)  
**Core Principle:** *Monitor the health of the device, not the activity of the person using it.*

---

## Architecture & Data Flow

```text
Endpoint Computer (Windows / Cross-platform psutil counters)
  → Python Monitoring Agent (`agent/monitor.py`)
  → Privacy Guardian Allowlist Gate (`agent/privacy_guardian.py`)
  → Anomaly Detector (`agent/anomaly_detector.py`)
  → FastAPI Backend (`backend/main.py`) + Server-side Privacy Validation
  → SQLite Database (`data/wingspan_ai.db`) [PostgreSQL-ready schema]
  → AI Diagnostic Engine (`ai_engine/diagnosis.py`, backend-only API keys)
  → PySide6 Desktop Application (`run_desktop.py`) & Web Dashboard (`/dashboard/`)
```

If the backend is temporarily unreachable, the agent safely queues approved telemetry inside a bounded local SQLite offline buffer (`data/agent_buffer.db`) and replays records automatically after reconnection.

---

## Project Structure

```text
wingspan_ai/
├── agent/                  # Monitoring agent, psutil collector, Privacy Guardian, offline buffer
├── ai_engine/              # Backend-only AI provider adapter (Gemini / OpenAI-compatible) + fallback
├── backend/                # FastAPI app, routes, services, Pydantic models, SQLite schema, auth
├── config/                 # Shared env-driven configuration loader
├── desktop/                # PySide6 desktop app (all 8 screens)
├── web_dashboard/          # Responsive HTML/CSS/JS + Chart.js dashboard (offline Canvas fallback)
├── tests/                  # Automated pytest suite (monitor, privacy, AI engine, API)
├── packaging/              # PyInstaller specs & Windows build script
├── scripts/                # Optional CLI helper for clearly labeled simulated demo fleet
├── requirements.txt
├── .env.example
├── run_backend.py
├── run_agent.py
├── run_desktop.py
└── README.md
```

---

## Quick Start (Local Development)

### 1. Create virtual environment & install dependencies
```powershell
cd wingspan_ai
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure environment variables
```powershell
Copy-Item .env.example .env
```
Edit `.env` to set:
- `WINGSPAN_ADMIN_USERNAME` and `WINGSPAN_ADMIN_PASSWORD` (default prototype account created once on an empty SQLite database)
- `WINGSPAN_SECRET_KEY` (generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- Optional AI diagnosis integration (kept strictly server-side):
  - For Google Gemini: `WINGSPAN_AI_PROVIDER=gemini`, `WINGSPAN_AI_API_KEY=...`, `WINGSPAN_AI_MODEL=gemini-2.0-flash`
  - For OpenAI-compatible APIs (OpenAI, Groq, Ollama, etc.): `WINGSPAN_AI_PROVIDER=openai`, `WINGSPAN_AI_API_KEY=...`, `WINGSPAN_AI_MODEL=gpt-4o-mini`, `WINGSPAN_AI_BASE_URL=https://api.openai.com/v1`
  - Leave `WINGSPAN_AI_PROVIDER=none` to run with rule-based fallback diagnosis (honestly marked `AI: Not Configured`).

### 3. Run the FastAPI backend + web dashboard
```powershell
python run_backend.py
```
- API Docs: `http://127.0.0.1:8000/docs`
- Web Dashboard: `http://127.0.0.1:8000/dashboard/`
- Health Check: `http://127.0.0.1:8000/api/health`

### 4. Launch the PySide6 desktop application
Open a second terminal (with `.venv` activated):
```powershell
python run_desktop.py
```
Sign in with your backend admin credentials (or click **Continue in Local Monitoring Mode** if running offline). The desktop app includes all 8 screens:
1. Welcome / Login
2. Main Dashboard
3. Live Monitoring
4. AI Diagnosis
5. Alerts
6. Device Information
7. Privacy Settings (with live allowlist validation tester)
8. Settings (backend URL test, interval, thresholds, AI API status, optional simulated fleet seeder)

### 5. Optional: Run the monitoring agent standalone
```powershell
python run_agent.py
```

---

## Running Automated Tests

```powershell
pytest -v
```

Tests cover:
- `tests/test_monitor.py`: psutil device metadata, metrics ranges, unsupported sensor handling, anomaly detection, offline SQLite buffer bounds.
- `tests/test_privacy.py`: Privacy Guardian allowlist acceptance, sensitive field rejection, nested object blocking, audit callback, secret redaction.
- `tests/test_ai_engine.py`: Honest fallback when AI provider is unconfigured or fails at runtime.
- `tests/test_api.py`: End-to-end FastAPI workflow (health, auth rejection, login, device registration, agent token verification, 422 rejection of disallowed fields, alert creation/acknowledgement, diagnosis persistence, privacy validator, audit logs).

---

## Packaging Windows Executables (PyInstaller)

```powershell
.\packaging\build_windows.ps1
```
Produces:
- `dist\WingspanAI-Desktop.exe` (PySide6 desktop application with embedded monitoring agent)
- `dist\WingspanAI-Agent.exe` (standalone console monitoring agent)

> Note: Keep `.env` (especially `WINGSPAN_AI_API_KEY` and `WINGSPAN_SECRET_KEY`) strictly on the backend server—never bundle server API keys inside client `.exe` distributions.

---

## Prototype Scope & Honest Limitations

- **Real vs. Simulated Data:** Default monitoring collects live telemetry exclusively from your device via `psutil`. An optional **Load Simulated Demo Fleet** button (`POST /api/demo/simulate`) exists solely to demonstrate multi-device views during VAYUTHON 2026; all seeded entries are explicitly tagged `is_simulated = true` / `SIMULATED`.
- **AI Diagnosis:** Suggestions require human verification and are not guaranteed conclusions. Exact hardware failure prediction requires validated historical failure datasets (planned future phase).
- **Hardware Sensors:** Battery status and CPU temperature are reported only when exposed by the hardware and OS via `psutil` (Windows often does not expose thermal zones through `psutil`).
- **Privacy Guarantee Scope:** Privacy Guardian strictly validates what *Wingspan AI* collects and transmits; it cannot sandbox unrelated applications on the operating system.
- **Database Migration Path:** Prototype uses SQLite (`backend/database/schema.sql`). For multi-tenant lab/enterprise scale, migrate to PostgreSQL by replacing `INTEGER PRIMARY KEY AUTOINCREMENT` with `BIGSERIAL` and swapping the connection adapter.
- **Deployment Security:** Use HTTPS/TLS in front of FastAPI, restrict `WINGSPAN_CORS_ORIGINS`, set a strong `WINGSPAN_SECRET_KEY`, and set `WINGSPAN_AGENT_ENROLLMENT_KEY` before deploying on shared networks.
