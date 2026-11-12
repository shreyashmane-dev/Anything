# FUSION-AI — Master System Architecture Specification

**Version:** 2.0.0  
**Status:** Verified Production Architecture  

---

## 1. High-Level System Architecture

```mermaid
flowchart TD
    User([Operator Voice / Keyboard]) --> UI[Interface 2 Cockpit Shell]
    
    subgraph Frontend["Next.js 16 Production Frontend (Port 3000)"]
        UI --> Core[Three.js Holographic Fluid Core]
        UI --> Drawer[Collapsible Navigation Drawer]
        UI --> Transceiver[Command Transceiver Bar]
        Core <--> Audio[Web Audio API FFT Visualizer]
    end

    subgraph Backend["FastAPI Core Daemon (Port 8000)"]
        Transceiver --> Commander[MasterAICommander]
        Drawer --> Routers[18 Subsystem API Routers]
        Commander --> Specialists[Specialist Workforce]
        Specialists --> Verifier[VerificationSpecialist Guardrail Gate]
        Verifier --> Execution[Deterministic Action Execution]
    end

    subgraph Storage["Authoritative Sandboxed Storage Vault"]
        Execution --> SQLite[(SQLite WAL Vault)]
        Execution --> Audit[(HMAC-SHA256 Audit Chain)]
        Execution --> Backups[(Zip Snapshot Archives)]
    end
```

---

## 2. Architectural Principles & Storage Authority

FUSION-AI is an integrated, privacy-focused personal AI operating environment designed for local execution on Windows with an optional Android companion link.

### Centralized User-Selected Storage Authority
Windows serves as the **sole authoritative data store**. Android devices communicate with the Windows host as thin client companions rather than maintaining a competing database.

All user and application data is housed inside a **user-selected directory** chosen via Settings:
```
<User_Selected_Storage_Directory>/
├── database/
│   └── fusion.sqlite3          # SQLite 3.40+ (WAL mode, foreign keys, 5000ms busy timeout)
├── user_files/                 # Sandboxed user documents, uploads, and outputs
├── workflows/                  # Watch Me recorded workflows and action schemas
├── voice/                      # Audio recordings & wake models
├── logs/                       # Cryptographically chained tamper-evident audit logs
├── backups/                    # Automated and manual compressed snapshot archives (.zip)
└── storage_manifest.json       # Directory integrity checksums and metadata
```

A single minimal bootstrap pointer (`.fusion_bootstrap.json`) records the selected storage location across restarts.

---

## 3. Multi-Tiered System Structure

### A. Frontend Presentation Layer (`frontend/`)
- **Framework**: Next.js 16.2.10 App Router (React 19, Turbopack).
- **Core 3D Engine** (`lib/three/FusionCoreEngine.ts`):
  - Three.js WebGL scene with non-uniform 3D Simplex noise caustics ($r(\theta, \phi, t)$).
  - Iridescent emerald-to-cyan Fresnel glass rim.
  - Outer concentric circular energy ring with lateral crescent glow.
  - Multi-harmonic cyan soundwave with twin asymmetrical peak profile.
  - Assistant greeting typography (`"Hi, how can i Help you ..."`).
- **Audio Visualizer** (`lib/audio/FusionAudioVisualizer.ts`):
  - Web Audio API FFT spectrum analyzer decomposing audio input into discrete frequency bands (`level`, `bass`, `mid`, `treble`).
- **Command Transceiver** (`components/hud/CommandTransceiver.tsx`):
  - Left: Circular glass microphone button (`#65BFFF`).
  - Center: Rounded glass `"Ask me anything..."` input field.
  - Right: High-visibility golden-amber action button with arrow icon (`Send →`).
- **Design Tokens** (`app/globals.css`):
  - Dark glassmorphism, Linear/Raycast design language with high-contrast surfaces.

### B. Backend Application Layer (`backend/`)
- **Framework**: FastAPI (Python 3.11+, Uvicorn asynchronous I/O daemon).
- **Orchestration**: `MasterAICommander` managing prompt ingestion, intent classification, and specialist task routing.
- **Specialist Agents**:
  - `ResearchSpecialist`: Multi-stage crawl, evidentiary pillars, comparison matrix.
  - `ProductivitySpecialist`: Tasks, reminders, quick notes, and daily briefings.
  - `MemorySpecialist`: Vector search and SQLite vault storage.
  - `AutomationSpecialist`: Watch-Me macro recording and replay execution.
  - `AndroidSpecialist`: ADB device companion bridge and Wi-Fi QR pairing.
  - `VerificationSpecialist`: Pre-execution security and approval gatekeeper.

### C. Data & Security Layer (`backend/core/`)
- **Database**: SQLite with Write-Ahead Logging (WAL mode), normalized schema, and custom robust ISO timestamp converters.
- **Audit Logging**: HMAC-SHA256 tamper-evident hash chaining across all security and specialist operations.
- **Execution Guardrails**: Strictly enforced allowlist of authorized host binaries (Calculator, Notepad, Explorer, Task Manager, PowerShell).
- **Storage Migration**: Transactional data directory relocation with automatic rollback protection.

