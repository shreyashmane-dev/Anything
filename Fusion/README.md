# FUSION-AI — Personal AI Operating Environment

[![Next.js 16](https://img.shields.io/badge/Next.js-16.2.10-black?logo=next.js)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110.0-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Three.js](https://img.shields.io/badge/Three.js-WebGL-000000?logo=three.js)](https://threejs.org/)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python)](https://python.org/)
[![Tests](https://img.shields.io/badge/Tests-304%20Passed-brightgreen)](https://github.com/)

**FUSION-AI** is an autonomous, privacy-focused personal artificial intelligence operating environment. It combines an audio-reactive 3D holographic energy core, bilingual natural language intelligence (English & Marathi), an autonomous specialist workforce, local device control, and a cryptographic security model into a unified cockpit.

---

## Key Capabilities

1. **Siri-Inspired 3D Fluid Holographic Core**:
   - WebGL fluid sphere powered by 3D Simplex noise domain-warped caustics.
   - Iridescent emerald-to-cyan Fresnel rim reflection with white-cyan specular highlight.
   - Outer concentric circular energy ring with lateral crescent glow and soft radial falloff.
   - 14-harmonic glowing cyan soundwave with an asymmetrical twin-peak envelope.
   - Real-time Web Audio API FFT frequency decomposition (`bass`, `mid`, `treble`).
2. **Interface 2 Cockpit HUD**:
   - High-contrast, minimal dark glassmorphism (Linear / Raycast design aesthetic).
   - Top-left hamburger trigger opening a sliding multi-category drawer (`FUSION COMMAND`).
   - Bottom Command Transceiver:
     - Left: Circular glass microphone button (`#65BFFF`).
     - Center: Rounded glass `"Ask me anything..."` input field.
     - Right: High-contrast golden-amber action button with arrow icon (`Send →`).
   - Bottom shortcut hints (`[G] Gesture`, `[V] Voice`) and minimal controls pill (`Gestures | + - Reset | ⚙`).
3. **Autonomous Specialist Workforce**:
   - `MasterAICommander`: Ingests multi-turn directives, generates structured execution plans, and dispatches tasks to specialist agents.
   - `ResearchSpecialist`: Deep research agent performing multi-tier web/file synthesis and source citation.
   - `ProductivitySpecialist`: Tasks, daily briefings, agenda reminders, and notes.
   - `MemorySpecialist`: Semantic and associative long-term memory retrieval.
   - `AutomationSpecialist`: Watch-Me macro recording and replay execution.
   - `AndroidSpecialist`: ADB device companion bridge and Wi-Fi QR pairing.
   - `VerificationSpecialist`: Pre-execution security and approval gatekeeper.
4. **Local-First Authoritative Storage & Security**:
   - Central SQLite vault with Write-Ahead Logging (WAL mode, foreign keys, 5000ms busy timeout).
   - Tamper-evident HMAC-SHA256 audit chaining across all security and specialist operations.
   - Host execution guardrails restricting process execution to an approved binary allowlist.
   - Transactional data directory relocation with automatic rollback protection.
5. **Bilingual Speech & Processing**:
   - Full native support for English (`en`) and Marathi (`mr`).
   - Browser Web Speech STT and offline/cloud TTS voice synthesis.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js 16.2.10 (Turbopack, React 19, TypeScript), Three.js WebGL, Chart.js, Tailwind CSS |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, aiosqlite, websockets |
| **Audio & Media** | Web Audio API (AnalyserNode FFT), MediaDevices API, MediaPipe Vision |
| **Database** | SQLite 3.40+ (WAL Mode, PRAGMA foreign_keys = ON) |
| **Security** | PBKDF2-SHA256, HMAC-SHA256 audit chaining, CSRF & Origin validation |

---

## Directory Organization

```
Fusion/
├── backend/                  # FastAPI async daemon & core AI subsystem
│   ├── api/                  # 18 subsystem API routers (auth, chat, memory, etc.)
│   ├── core/                 # Commander, specialists, storage, voice, security
│   ├── requirements.txt      # Python backend dependencies
│   └── server.py             # Uvicorn entry point
├── frontend/                 # Next.js 16 production cockpit
│   ├── app/                  # App router (page.tsx, layout.tsx, globals.css)
│   ├── components/           # UI panels, HUD cockpit, 3D core, auth screen
│   ├── lib/                  # Three.js engine, audio visualizer, API client
│   └── package.json          # Frontend dependencies
├── data/                     # Authoritative user database & sandboxed files
│   ├── fusion.sqlite3        # Relational database vault
│   └── user_files/           # Sandboxed user documents & uploads
├── docs/                     # Centralized technical documentation
│   ├── architecture/         # System architecture, DB design, security, UI specs
│   ├── development/          # Development logs, decision records, roadmaps
│   ├── reports/              # Feature audits, acceptance reports, cleanup scan
│   └── verification/         # Verification evidence
│       ├── final-acceptance/ # Acceptance snapshots
│       ├── historical/       # Legacy/audit verification screenshots
│       └── transceiver/      # Verified transceiver screenshots
├── scripts/                  # Automated maintenance & testing scripts
│   ├── maintenance/          # Cleanup & manifest generation scripts
│   └── testing/              # Browser CDP audit & test scripts
├── tests/                    # Pytest backend test suite (48 tests)
├── interface_snapshots/      # Comparative reference snapshots (Interfaces 1, 2, 3)
├── .gitignore                # Production ignore patterns
└── README.md                 # Project documentation
```

---

## Quick Start & Official Application Launch

### 1. Prerequisites
- **Python**: 3.11 or higher (`python.exe` in PATH)
- **Node.js**: 20 or higher with npm (`node.exe` in PATH)
- **OS**: Windows 10/11 Desktop (also supports Linux/macOS)

---

### 2. Official Single-Click Launch (Windows)

To start the complete FUSION-AI stack (FastAPI Backend + Next.js Cockpit + Database Migrations + Browser Launch):

```cmd
# Double-click or run from repository root:
Start-FUSION-AI.bat
```

Or via PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_fusion.ps1
```

**What the launcher performs automatically:**
1. Validates repository integrity (`backend/server.py`, database, `frontend/package.json`).
2. Confirms Python 3.11+ and Node.js 20+ runtime availability.
3. Automatically installs missing dependencies from `backend/requirements.txt` and `frontend/package.json` if needed.
4. Synchronizes database schema migrations idempotently without resetting user data.
5. Prevents duplicate instances if FUSION-AI is already running.
6. Starts FastAPI backend on `http://127.0.0.1:8000` with logging to `data/logs/backend.log`.
7. Starts Next.js frontend on `http://localhost:3000` with logging to `data/logs/frontend.log`.
8. Polls health endpoints until verified ready.
9. Automatically opens the FUSION-AI Cockpit in your default web browser.

---

### 3. Clean Application Shutdown

To cleanly terminate all running FUSION-AI frontend and backend services:

```cmd
# Double-click or run from repository root:
Stop-FUSION-AI.bat
```

Or via PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop_fusion.ps1
```

*Safely shuts down only tracked FUSION-AI process trees and verifies ports 8000 and 3000 are freed, leaving unrelated user processes untouched.*

---

### 4. Manual / Development Startup (Fallback)

If you prefer running components in dedicated terminals:

**Terminal 1 — FastAPI Backend:**
```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.server:app --host 127.0.0.1 --port 8000
```
- API Base URL: `http://127.0.0.1:8000`
- Health Probe: `http://127.0.0.1:8000/health`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`

**Terminal 2 — Next.js Cockpit:**
```powershell
cd frontend
npm install
npm run dev
```
- Cockpit UI: `http://localhost:3000`

---

### 5. Access Credentials
- **Commander Access**: Default loopback session allows immediate access.
- **Admin Email**: `commander@fusion.local`
- **Password**: `FusionCommander2026!`

---

## Testing & Verification

### Running Backend Test Suite
```powershell
python -m pytest
```
*Executes all 48 unit and integration tests across security, storage, specialists, and API routers.*

### Running Frontend Production Build
```powershell
cd frontend
npm run build
```
*Compiles TypeScript and bundles Next.js using Turbopack with 0 errors.*

### Automated Browser Verification Scripts
Located in `scripts/testing/`:
```powershell
# Verify Command Transceiver interaction and capture snapshots
node scripts/testing/full_transceiver_verification.js

# Audit browser console and network requests for 0 errors
node scripts/testing/audit_browser_console.js
```

---

## Troubleshooting

- **Microphone Permissions**: Ensure microphone permissions are granted in the browser address bar for `http://localhost:3000`. Keyboard shortcut `[V]` triggers speech recognition.
- **Backend Port Collision**: If port `8000` is occupied, identify the process using `netstat -ano | findstr :8000` and stop the stale instance before restarting uvicorn.
- **WebGL Hardware Acceleration**: Enable hardware acceleration in your browser settings (`chrome://settings/system`) for optimal 60 FPS Three.js rendering.
