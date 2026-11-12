# FUSION-AI — Architectural & Technical Decisions Log (ADR)

**Document Version:** 1.0.0  
**Date:** November 6, 2026  

---

## ADR 001: Separation of Legacy Artifacts from Clean Target Workspace
- **Context:** The legacy codebase in `Fusion Ai(personal)\Fusion-final1` contained valuable code mixed with corrupted shell files (`0`, `bool`, `bytes`, `cd`, `notepad`), obsolete test artifacts, competing entry points, and 280+ static unexecutable markdown files.
- **Decision:** Establish `D:\Freelancing\Fusion` as the clean, git-controlled target workspace. Migrate and refactor only verified components into clean directories (`backend/`, `frontend/`, `android/`, `docs/`).
- **Consequences:** Eliminates clutter, prevents accidental regression, preserves original legacy files intact as reference, and ensures reproducible builds.

---

## ADR 002: Holographic 3D HUD UI Fidelity
- **Context:** The visual references provided by the user (`WhatsApp Image 2026-11-05 at 7.55.24 PM.jpeg` and `WhatsApp Video 2026-11-05 at 7.55.24 PM.mp4`) show a cinematic sci-fi holographic sphere with fiery amber/orange glow, intense green central laser beam, concentric orbital planetary rings, and monospace HUD telemetry.
- **Decision:** Restore and align `frontend/lib/orbScene.ts` and `frontend/components/JarvisOrb.tsx` to match this exact color grading and volumetric bloom. Discard the temporary LiveKit placeholder in `page.tsx` and integrate the full-viewport 3D Orb with the tactical HUD modal cockpit.
- **Consequences:** Honors the user's highest visual priority while providing high-performance 60fps WebGL rendering.

---

## ADR 003: Unified FastAPI Entry Point and Modular Routers
- **Context:** The legacy backend had 3 competing entry points (`server.py`, `server_integration.py`, and `bridge_routes.py`) that registered duplicate and conflicting routes for `/api/auth/login`, `/api/chat`, and `/ws`.
- **Decision:** Consolidate into a single authoritative `server.py` that mounts modular FastAPI `APIRouter` instances:
  - `auth_router` (`/api/auth`)
  - `agent_router` (`/api/agents`)
  - `voice_router` (`/api/voice`)
  - `memory_router` (`/api/memory`)
  - `automation_router` (`/api/automation`)
  - `device_router` (`/api/android`, `/api/desktop`)
  - `productivity_router` (`/api/productivity`)
- **Consequences:** Clear route contracts, zero collision, unified dependency injection, and clean OpenAPI documentation.

---

## ADR 004: Native Marathi and English Dual-Language Support
- **Context:** The project specification explicitly mandates English and Marathi support, while forbidding Hindi. The legacy code only hardcoded English in STT and TTS.
- **Decision:** Implement dual-language configuration (`en-US` and `mr-IN`):
  - **STT:** Dual-model speech recognition accepting language tags (`en` or `mr`).
  - **TTS:** Fallback hierarchy with offline SAPI5/Piper for English and high-quality Marathi voice synthesis for Marathi output.
  - **LLM Prompting:** System prompts tuned to accept Marathi instructions and return fluent Marathi responses when requested.
- **Consequences:** Fully satisfies the bilingual requirement without unnecessary external dependencies.

---

## ADR 005: Executable Multi-Agent System (No Markdown Personas)
- **Context:** Legacy project had 280+ static Markdown files in `AGENT_LIBRARY` which were inert text profiles, not executable code.
- **Decision:** Define 6 concrete, strongly typed Python specialist classes inheriting from `BaseSpecialist`, each with strict input schemas, execution methods, verification hooks, and error handlers.
- **Consequences:** True multi-agent execution with measurable outputs and automated testing.


---

## ADR 006: Fresh Project Boundary & Read-Only Legacy Reference
- **Context:** User clarified that FUSION-AI in `D:\Freelancing\Fusion` is a brand-new project developed from scratch. The legacy directory `D:\Freelancing\Fusion Ai(personal)\Fusion-final1` is strictly read-only reference.
- **Decision:** All source code, configs, databases, tests, Android project files, and documentation belong exclusively to `D:\Freelancing\Fusion`. Valuable components (e.g. Three.js shaders, CSS tokens, auth hashing logic) are selectively ported, modernized, cleaned, and tested independently within this repository.
- **Consequences:** Pristine repository cleanliness, complete decoupling from historical bugs, and guaranteed zero side-effects on legacy data.

---

## ADR 007: Local-First Runtime & Provider-Independent AI Architecture
- **Context:** The application is built for local PC and local mobile usage on a home/office Wi-Fi network. Cloud hosting, Kubernetes, and mandatory cloud infrastructure are prohibited. Furthermore, runtime AI must not silently assume Ollama or external paid APIs are present.
- **Decision:**
  - Database: Local SQLite3 in WAL mode.
  - Runtime AI Engine: Pluggable `ModelProvider` interface supporting Local/Ollama, OpenAI-compatible APIs, and a built-in deterministic heuristic rule engine that ensures full system functionality even if no external LLM is installed.
  - Android-Windows link: Local subnet IP/WebSocket communication with QR pairing.
- **Consequences:** 100% functional locally, offline-capable, and completely self-contained.

---

## ADR 008: Real Platform Companions & Test-Driven Security
- **Context:** ADB wrappers from Windows do not constitute an Android application, and a terminal console process does not constitute a Windows companion. Additionally, security must be verified with real executable tests.
- **Decision:**
  - Create a native Android companion project in `android/` equipped with WebSocket client, notification listener service, and remote voice interface.
  - Create a Windows desktop companion runner with system tray integration and notifications.
  - Implement an automated security test suite verifying: path traversal prevention, command injection prevention, CSRF/Origin validation, session tampering rejection, and confirmation gate enforcement.
- **Consequences:** True multi-device product with rigorous test verification.

---

## ADR 009: User-Selected Storage Directory as Central Authority
- **Context:** Hardcoding data directories (`data/`) prevents user control and violates privacy expectations. User must be able to specify the main storage location on their PC via Settings.
- **Decision:** Implemented `StorageManager` which resolves the storage root dynamically from bootstrap configuration (`~/.fusion/bootstrap.json` or `.fusion_bootstrap.json`). All databases (`fusion.sqlite3`), sandboxed user files, workflows, voice recordings, logs, and backups are co-located in this root. Implemented transactional migration with pre- and post-migration SQLite integrity checks, destination safety validation (blocking system roots), and automatic rollback on error. Windows acts as the central storage authority; Android devices operate as thin client companions.
- **Consequences:** True user storage sovereignty, zero developer-specific path lock-in, safe migration, and native backup/restore capability.

---

## ADR 010: Cryptographic HMAC Hash-Chaining for Tamper-Evident Audit Logs
- **Context:** Simply writing security logs to an SQLite table allows attackers or rogue scripts with local file access to tamper with or delete audit evidence undetected.
- **Decision:** Every audit log record computes `entry_hash = HMAC-SHA256(AUTH_SECRET, prev_hash + record_fields)` where `prev_hash` is the hash of the immediately preceding record. The verification function `verify_audit_log_chain()` traverses the table and detects any record deletion, modification, or out-of-order injection, flagging the exact record ID.
- **Consequences:** Cryptographically verified audit log integrity without requiring external blockchain or cloud logging services.

---

## ADR 011: Transparent Classification of Local-First Voice & Companion Realities
- **Context:** To ensure 100% architectural honesty, the system must not misrepresent rule-based engines as full neural AI or claim full offline voice without verifying language models.
- **Decision:**
  - AI Commander: Uses Ollama (`qwen2.5`, `llama3`) when available locally; cleanly falls back to `BuiltinHeuristicEngine` (deterministic regex intent matcher) when offline.
  - Speech-to-Text: Fully offline via local Whisper neural model. Google Speech API available as online fallback.
  - Text-to-Speech: English is 100% offline via Windows SAPI5 (`pyttsx3`). Marathi currently relies on online neural synthesis (`gTTS`/`edge-tts`) because standard Windows SAPI5 lacks native Marathi phonemes.
  - Companions: Server-side QR pairing, device bridge, and allowlisted desktop automation are active. The native Android Kotlin client and Windows system tray daemon are scheduled for Phase 3.
- **Consequences:** Transparent, auditable compliance with local-first principles.
