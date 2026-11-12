# FUSION-AI Project Knowledge & Architecture Guide

## 1. System Identity and Architectural Philosophy

FUSION-AI is an intelligent, secure, local-first personal AI assistant providing desktop control, mobile companion integration, contextual memory, and voice interaction under a **₹0 Cloud AI budget constraint**.

### Core Tenets:
1. **Deterministic Core First**: All primary intent parsing, task planning, and specialist execution work deterministically offline without requiring any paid cloud APIs.
2. **Honest Completion Verification**: Unverified actions are never reported as verified. The system distinguishes between planned, running, unverified execution, and completed states.
3. **Single Authoritative Orchestrator**: User directives enter through `MasterAICommander` and are coordinated by `CentralOrchestrator`. No competing secondary orchestrators exist.
4. **Resilience & State Safety**: Every state transition in the task lifecycle is validated against an authoritative Directed Acyclic Graph (DAG). Server restarts gracefully reconcile in-flight tasks without blindly re-executing real-world side effects.

---

## 2. Milestone Implementation Progression

### Phase 1A — Authentication & Local Session Bootstrap
- **Baseline Commit**: `79dcddf`
- Secure single-use bootstrap challenge stored in protected local filesystem with strict file permissions (`0o600`).
- Prevents arbitrary loopback origins from acquiring owner access.
- HMAC-SHA256 authenticated sessions with origin and host validation.

### Phase 1B — Database Migration Foundation
- **Baseline Commit**: `36a3090`
- SQLite schema versioning via `PRAGMA user_version`.
- Transactional, sequential migration runner (`backend/core/database/migrations.py`) ensuring zero data loss and automated migrations upon connection.

### Phase 1C — API Contract Foundation
- **Baseline Commit**: `3689eef`
- Standardized Pydantic v2 `BaseContractModel` request and response schemas in `backend/api/contracts.py`.
- Strict typing and input sanitization across REST and WebSocket endpoints.

### Phase 1D — Configuration & Secret Management Foundation
- **Baseline Commit**: `e4e5b18`
- Centralized configuration system in `backend/core/config.py`.
- Environment variable hierarchy, secret redaction in logs and audits, and cross-platform path resolution.

### Phase 2 — Provider-Independent AI Gateway
- **Baseline Commit**: `cf20d11`
- `UnifiedModelGateway` unifying local Ollama and external OpenAI providers.
- Bounded token usage, latency logging, deterministic offline fallback, and ₹0 spend protection.

### Phase 3 — Context Engine, Memory & Retrieval Foundations
- **Baseline Commit**: `6a55188`
- `MemoryService` with SQLite FTS5 lexical search and local semantic embeddings.
- Explicit short-term conversation context vs. persistent user memory separation.
- "Do not remember" privacy directives and memory correction/deletion compliance.

### Phase 4 — Intent Resolution & Natural-Language Understanding
- **Baseline Commit**: `b986004`
- Multi-tier `IntentResolver`: high-speed deterministic grammar and token-boundary regex matching with semantic embedding and LLM fallbacks.
- Exact slot extraction, entity disambiguation, and missing parameter detection (`requires_clarification`).

### Phase 5 — Orchestrator and Task Lifecycle Engine
- **Current Milestone**: Authoritative request lifecycle and multi-step task execution coordination.
- Package: `backend/core/orchestrator/`.
- Database Migration: Schema version 6 (`task_executions` and `task_steps` lifecycle upgrade).

---

## 3. Phase 5 Task Lifecycle Architecture

### 3.1 Formal State Machine

```
[ RECEIVED ]
      │
      ▼
[ AUTHENTICATED ]
      │
      ▼
[ CONTEXT_RETRIEVED ]
      │
      ▼
[ UNDERSTOOD ]
      │
      ▼
 [ PLANNING ] ───► [ NEEDS_INPUT ] ───► (User provides input) ───► [ UNDERSTOOD ]
      │
      ├──────────► [ AWAITING_CONFIRMATION ] ───► (User approves) ───► [ READY ]
      │                                       └──► (User rejects)  ───► [ CANCELLED ]
      ▼
   [ READY ]
      │
      ▼
  [ RUNNING ] ───► [ EXECUTED_UNVERIFIED ] ───► [ COMPLETED ]
      │
      ├───► [ FAILED ]
      ├───► [ CANCELLED ]
      └───► [ INTERRUPTED ] (upon system restart)
```

### 3.2 State Definitions

| State | Category | Description |
|---|---|---|
| `RECEIVED` | Transient | Directive received and registered in SQLite. |
| `AUTHENTICATED` | Transient | Request origin, session, and user identity validated. |
| `CONTEXT_RETRIEVED` | Transient | Relevant conversation history and long-term memories retrieved. |
| `UNDERSTOOD` | Transient | User intent, entities, and slots resolved by Phase 4 NLU. |
| `PLANNING` | Transient | Dependency graph and risk-evaluated `TaskPlan` constructed. |
| `NEEDS_INPUT` | Paused | Required parameter missing; waiting for user clarification. |
| `AWAITING_CONFIRMATION` | Paused | High-risk (Category C) action pending explicit user authorization. |
| `READY` | Runnable | Plan validated and authorized; queued for execution. |
| `RUNNING` | Active | Specialist subtasks currently executing against tools. |
| `EXECUTED_UNVERIFIED` | Review | Subtasks finished; awaiting post-execution verification (Phase 6). |
| `COMPLETED` | Terminal | Task successfully executed and verified. |
| `FAILED` | Terminal | Task failed due to specialist error, timeout, or invalid state. |
| `CANCELLED` | Terminal | Task aborted by user or emergency stop. |
| `INTERRUPTED` | Terminal | Execution severed by server crash or restart. |

### 3.3 Task Resumption Protocol (`NEEDS_INPUT`)
When a user issues an incomplete directive (e.g., "open application" without naming the application):
1. Intent resolution detects missing required slot `app_name`.
2. Lifecycle manager transitions task to `NEEDS_INPUT` with `missing_slots_json=['app_name']` and a helpful `clarification_prompt`.
3. When user provides the missing value via `provide_missing_input`, the existing task record is updated and resumes from `UNDERSTOOD -> PLANNING -> READY -> RUNNING`.
4. No duplicate or orphaned task records are generated.

### 3.4 Authorization Checkpoints (`AWAITING_CONFIRMATION`)
Actions classified as `RiskLevel.HIGH` or `RiskLevel.CRITICAL` (e.g., closing processes, installing packages, bulk deleting files):
1. Planner marks `requires_confirmation = True`.
2. Lifecycle manager transitions to `AWAITING_CONFIRMATION`.
3. If approved via `confirm_task_step`, task transitions `READY -> RUNNING` and executes.
4. If rejected, task transitions cleanly to `CANCELLED` and security audit log records the rejection.

### 3.5 Restart Recovery Safety
- The `RestartRecoveryManager` executes on application startup.
- Any tasks left in non-terminal active states (`RUNNING`, `PLANNING`, `RECEIVED`, `AUTHENTICATED`, `READY`) are transitioned to `INTERRUPTED`.
- Rationale: Blindly re-executing interrupted tasks could cause duplicate real-world side effects (e.g., duplicate file modifications or process terminations).

---

## 4. Specialist Registry & Execution Dispatch

The orchestrator dispatches concrete steps to 6 bounded specialists:
1. `SystemAutomationSpecialist`: App launching, process management, window monitoring, keystrokes.
2. `AndroidBridgeSpecialist`: Companion phone synchronization, SMS, contacts, device telemetry.
3. `ProductivitySpecialist`: Tasks, reminders, notes, daily briefings.
4. `MemorySpecialist`: Long-term fact storage, updates, queries, memory deletion.
5. `ResearchComparisonSpecialist`: Structured topic research, comparison matrices, offline knowledge synthesis.
6. `QualityVerificationSpecialist`: Output verification, code safety, schema validation.

---

## 5. Security & Invariant Rules
- **Emergency Stop Interlock**: If active, all new and executing tasks are immediately blocked with `EMERGENCY_STOP_ACTIVE`.
- **User Isolation**: All task queries, resumptions, confirmations, and cancellations strictly enforce `user_id` ownership. Cross-user access returns 404/denial.
- **Budget Guard**: All operations operate within ₹0 budget; deterministic fallback path is always active.

---

## 6. Phase 6: Tool Engine, Verification and Error Recovery Architecture

### 6.1 Database Schema (Migration Version 7)
Phase 6 adds Migration 7 to `task_steps` with:
- `tool_id`: Identifier of registered tool capability.
- `verification_status`: Classification (`VERIFIED`, `FAILED`, `UNVERIFIABLE`, `PARTIALLY_VERIFIED`, `PENDING`).
- `verification_evidence_json`: Structured observations, probe evidence, and confidence rating (0.0–1.0).
- `error_code`: Standardized 18-code error taxonomy.
- `retry_count`: Execution retry counter.
- `idempotency_key`: Token guarding against duplicate execution.

### 6.2 Tool Registry & Safety Categories
The central `ToolRegistry` defines typed contracts (`ToolDefinition` & `ToolParameter`) across 3 safety categories:
- **Category A (Read-Only, LOW Risk)**: Read-only operations (`read_file`, `list_files`, `list_tasks`, `get_daily_briefing`, `search_memory`, `system_telemetry`, `check_app_running`). Execute immediately without confirmation.
- **Category B (Reversible, MEDIUM Risk)**: Safe, easily reversible operations (`create_task`, `create_reminder`, `create_note`, `complete_task`, `open_app`, `write_file`). Execute immediately with independent postcondition verification.
- **Category C (Sensitive / Irreversible, HIGH / CRITICAL Risk)**: Potentially destructive or sensitive operations (`delete_file`, `close_app`, `install_app`, `delete_memory`). Strictly require explicit operator confirmation (`confirmed=True`).

### 6.3 Independent Postcondition Verification (`ExecutionVerifier`)
Separates tool execution return codes from truthful real-world reality:
- **App Launching**: Probes `psutil` process table for target binary execution.
- **App Termination**: Probes process table to confirm target process has fully exited.
- **Sandboxed File Write**: Verifies file exists on disk, size is non-zero, and content matches expected write payload.
- **Sandboxed File Delete**: Verifies file absence from the workspace sandbox.
- **Productivity Items**: Queries SQLite database (`productivity_items`) directly to verify row existence, user isolation, and completion flags.
- **Truthful Status**: Never fabricates success; assigns `VERIFIED`, `FAILED`, or `UNVERIFIABLE`. If verification fails, step fails with `VERIFICATION_FAILED`.

### 6.4 Recovery, Safe Retries & Error Taxonomy
- **Safe Retries**: Idempotent read operations safely retry boundedly on transient hiccups (`TIMEOUT`, `RESOURCE_UNAVAILABLE`, `ADAPTER_FAILURE`).
- **Side-Effect Protection**: Non-idempotent operations (SMS, deletions, non-idempotent writes) are NEVER blindly retried.
- **Ambiguous Failure Probing**: When a timeout or network drop occurs during side-effecting dispatch, `ExecutionRecoveryManager` probes postconditions before failing or retrying to avoid duplicate side effects.
- **18 Error Codes**: `TOOL_NOT_FOUND`, `TOOL_UNAVAILABLE`, `UNSUPPORTED_PLATFORM`, `INVALID_ARGUMENTS`, `PERMISSION_DENIED`, `AUTHENTICATION_FAILURE`, `CONFIRMATION_REQUIRED`, `CONFIRMATION_REJECTED`, `TIMEOUT`, `CANCELLATION`, `ADAPTER_FAILURE`, `EXTERNAL_APP_FAILURE`, `SANDBOX_VIOLATION`, `RESOURCE_UNAVAILABLE`, `VERIFICATION_FAILED`, `DATABASE_PERSISTENCE_FAILURE`, `DUPLICATE_EXECUTION`, `UNKNOWN_INTERNAL_ERROR`.

### 6.5 Idempotency Protection
Replaying an action with an identical `idempotency_key` retrieves the previously recorded and verified result from `task_steps` without dispatching duplicate side effects.

### 6.6 REST Endpoints
- `GET /api/tools`: Lists all registered tools and capability summary.
- `GET /api/tools/capabilities`: Detailed capability matrix and OpenAI function definitions (`to_openai_tools`).
- `GET /api/tools/{name}`: Full parameter schema and safety rule inspection for an individual tool.
- `POST /api/tools/{name}/execute`: Controlled execution with permission checks and postcondition verification.
- `GET /api/tasks/{task_id}/verification`: Detailed step-by-step verification evidence and confidence breakdown.

---

## 7. Application Lifecycle & Official Startup System

### 7.1 Single-Click Launch & Shutdown
To eliminate multiple manual terminal sessions, environment guessing, and orphan processes, FUSION-AI provides official one-click Windows root entry points:
- **`Start-FUSION-AI.bat`**: Official launcher. Validates repository integrity, system dependencies (Python 3.11+, Node 20+), applies idempotent database migrations, launches backend (FastAPI :8000) and frontend (Next.js :3000), awaits verified readiness via HTTP probes, and opens the default browser to `http://localhost:3000`.
- **`Stop-FUSION-AI.bat`**: Official shutdown. Safely terminates tracked FUSION-AI process trees, verifies port release for 8000 and 3000, and cleans up runtime PID locks without affecting unrelated user processes.

### 7.2 Core PowerShell Scripts
- **`scripts/start_fusion.ps1`**: The unified startup engine.
  - Automatically resolves project root via `$PSScriptRoot`.
  - Verifies presence of `backend/server.py`, `backend/data/database/fusion.sqlite3`, and `frontend/package.json`.
  - Checks for Python 3.11+ and Node.js 20+.
  - Verifies backend dependencies (`fastapi`, `uvicorn`, `pydantic`, `sqlite3`, `psutil`) and frontend `node_modules`.
  - Executes database migrations idempotently (`run_migrations()`), preserving existing data.
  - Checks if backend or frontend is already active to prevent duplicate process spawning.
  - Starts background daemons:
    - FastAPI Backend: `uvicorn backend.server:app --host 127.0.0.1 --port 8000` (stdout/stderr logged to `data/logs/backend.log` and `data/logs/backend.err.log`).
    - Next.js Cockpit: `npm run dev` (stdout/stderr logged to `data/logs/frontend.log` and `data/logs/frontend.err.log`).
  - Active Health Polling:
    - Backend: Polls `http://127.0.0.1:8000/health` up to 25s for `{"status": "online", "application": "FUSION-AI"}`.
    - Frontend: Polls `http://localhost:3000` up to 35s for HTTP 200 readiness.
  - Launches default web browser pointing to `http://localhost:3000` (can be suppressed with `-NoBrowser`).
- **`scripts/stop_fusion.ps1`**: The graceful shutdown engine.
  - Reads tracked PIDs from `data/runtime/backend.pid` and `data/runtime/frontend.pid`.
  - Uses `taskkill.exe /PID <pid> /T /F` to terminate the full process tree (cmd, python, node, next).
  - Port fallback verification: inspects TCP listeners on ports 8000 and 3000, terminating only verified FUSION-AI processes (`python`, `node`, `cmd`) while leaving foreign processes untouched.
  - Verifies both ports are completely freed and deletes PID tracking files.

### 7.3 Logs & Runtime Directory Architecture
- `data/logs/backend.log`: FastAPI Uvicorn stdout.
- `data/logs/backend.err.log`: FastAPI Uvicorn stderr.
- `data/logs/frontend.log`: Next.js Turbopack dev server stdout.
- `data/logs/frontend.err.log`: Next.js Turbopack dev server stderr.
- `data/runtime/backend.pid`: Active backend root process PID.
- `data/runtime/frontend.pid`: Active frontend root process PID.

### 7.4 Manual Fallback Commands
If running in environments without PowerShell or batch execution permissions:
```powershell
# Terminal 1 — Backend
python -m uvicorn backend.server:app --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend
cd frontend
npm run dev

# Browser
# Navigate to http://localhost:3000
```

---

## 8. Phase 7 — Model Context Protocol (MCP) & Controlled Agent Architecture

### 8.1 Architectural Mission & Integration
Phase 7 extends FUSION-AI with standardized Model Context Protocol (MCP) client connectivity and bounded, controlled subagent execution:
1. **Open Standard JSON-RPC 2.0 Client**: Full compliance with the Anthropic/Model Context Protocol (`protocolVersion: "2024-11-05"`) over standard input/output (`stdio`) subprocesses and Server-Sent Events (`sse`/`http`).
2. **Strict Multi-Tier Trust State Machine**: External servers and capabilities are untrusted by default. Explicit operator approval (`McpTrustStatus.APPROVED`) is mandatory before any external tool can be executed or exposed to the assistant.
3. **Automated Risk Tiers & Category C Confirmation**: Tools are analyzed for dangerous patterns (e.g. `delete`, `drop`, `kill`, `revoke`, `purge`). Destructive tools are automatically classified as `CRITICAL` risk and mapped to Phase 6 `SafetyCategory.C`, requiring explicit operator confirmation.
4. **Controlled Subagent Execution**: Subagents run within strict sandboxed limits: step ceilings (`max_steps`), tool call budgets (`max_tool_calls`), duration timeouts (`max_duration_seconds`), and explicit tool/server allowlists.
5. **Unified Tool Engine Route**: Discovered MCP capabilities are adapted through `McpToolAdapter` and registered into the Phase 6 `ToolRegistry`. All executions enforce parameter validation, idempotency caching, postcondition verification, and error recovery.
6. **Immutable Audit Trail**: All server registrations, trust transitions, capabilities discovery, and tool executions are persistently recorded in SQLite table `mcp_audit_logs`.

### 8.2 Database Schema Migration (Migration 8)
- `CURRENT_SCHEMA_VERSION = 8`
- Tables created:
  - `mcp_servers`: Configured external servers, transports, executable commands/URLs, environment variables, and trust states.
  - `mcp_capabilities`: Discovered tools, resources, and prompt templates with sanitization metadata and risk tiers.
  - `mcp_audit_logs`: Tamper-evident operational audit logs recording server events, trust changes, tool executions, and security violations.
  - `controlled_agent_executions`: Bounded subagent run records, step counts, tool call counts, duration, and output/evidence payloads.

### 8.3 Trust State Machine
```
DISCOVERED ──────────► UNTRUSTED ──────────► REVIEW_REQUIRED ──────────► APPROVED
   │                      ▲                                                │
   │                      │                                                ▼
   ▼                      └────────────────── REVOKED ◄─────────────── DISABLED / ERROR
```
- Only `APPROVED` servers can have their tools executed or listed as active capabilities.
- Revocation immediately disables all associated tools in `ToolRegistry`.

### 8.4 REST API Endpoints
- `GET /api/mcp/servers`: List all registered MCP servers with live connection and trust status.
- `POST /api/mcp/servers`: Register a new external MCP server (starts in `UNTRUSTED` state).
- `GET /api/mcp/servers/{server_id}`: Inspect server details, configuration, and capability summary.
- `DELETE /api/mcp/servers/{server_id}`: Unregister a server, disconnect clients, and revoke capabilities.
- `POST/PUT /api/mcp/servers/{server_id}/trust`: Update server trust level (`APPROVED`, `REVOKED`, etc.).
- `POST /api/mcp/servers/{server_id}/connect`: Open active connection and negotiate MCP handshake.
- `POST /api/mcp/servers/{server_id}/disconnect`: Gracefully disconnect active transport.
- `POST /api/mcp/servers/{server_id}/discover`: Trigger capability discovery (`tools`, `resources`, `prompts`).
- `GET /api/mcp/servers/{server_id}/tools`: List discovered tools with schema, risk tier, and confirmation requirements.
- `GET /api/mcp/servers/{server_id}/resources`: List readable resources.
- `POST /api/mcp/servers/{server_id}/resources/read`: Fetch and bound resource payload.
- `GET /api/mcp/servers/{server_id}/prompts`: List available prompt templates.
- `POST /api/mcp/servers/{server_id}/prompts/get`: Render prompt template with substituted arguments.
- `GET /api/mcp/audit`: Query tamper-evident audit history.
- `POST /api/mcp/agent/execute`: Execute a bounded controlled agent task within sandboxed constraints.

### 8.5 Frontend Operator Cockpit (`McpPanel`)
- Interactive control panel accessible from Tactical Dock and Collapsible Sidebar under `SYSTEM & SECURITY -> MCP Integrations`.
- Server registration wizard with stdio / SSE configuration.
- Real-time connection toggle and live status pills.
- One-click trust approval and emergency revocation.
- Capability explorer inspecting tools, JSON schemas, resources, and prompt templates.
- Live tamper-evident audit log stream.

---

## 9. Phase 8 — Frontend Integration & Cross-Device Architecture

### 9.1 Architectural Mission & Subsystem Design
Phase 8 connects the completed backend capabilities (Phase 1–7) with the Next.js frontend cockpit into a unified, server-authoritative, cross-device system:
1. **Centralized Frontend API Client (`frontend/lib/fusionApi.ts`)**:
   - Universal `API_BASE` resolution using `NEXT_PUBLIC_API_URL` or dynamic window origin (`http://${window.location.hostname}:8000`).
   - Standardized `request<T>` wrapper providing unified JSON deserialization, error handling, credentials forwarding (`credentials: "include"`), and timeout safeguards.
   - Global 401 Unauthorized interceptor: dispatches custom event `"fusion:auth_expired"` to trigger smooth session re-authentication across all views.
   - Dedicated typed modules: `authApi`, `chatApi`, `settingsApi`, `tasksApi`, `toolsApi`, `mcpApi`, `devicePlatformApi`, `conversationsApi`.
2. **Server-Authoritative Task & Verification UI (`TasksPanel.tsx`)**:
   - Renders truthful orchestrator task lifecycle states: `PENDING`, `PLANNING`, `EXECUTING`, `AWAITING_CONFIRMATION`, `NEEDS_INPUT`, `COMPLETED`, `FAILED`, `CANCELLED`.
   - Interactive Phase 5 execution cards: operator Authorization/Rejection card for Category C confirmation steps, and interactive input submission for `NEEDS_INPUT`.
   - Independent Phase 6 verification badges: visually distinguishing `VERIFIED` (green), `UNVERIFIABLE` (amber), and `FAILED` (red).
   - Task retry and cancellation actions bound directly to server endpoints.
3. **Core Platform Adapter Subsystem (`backend/core/platform/`)**:
   - `BasePlatformAdapter`: Abstract contract defining host hardware metadata, telemetry query, process/app lifecycle (`list_applications`, `launch_application`, `terminate_application`), and system notifications.
   - `WindowsPlatformAdapter`: Win32/psutil integration, application registry discovery, process lifecycle control, and native toast notifications.
   - `AndroidPlatformAdapter`: ADB-based companion integration, dumpsys battery and memory querying, package manager app launching, and intent notifications.
   - `WebPlatformAdapter`: Headless browser and HTML5 client adapter supporting audio/mic capture, screen sharing, and local notifications.
   - `POSIXPlatformAdapter`: Linux and macOS platform adapter utilizing standard POSIX process signals, `procfs`, and `notify-send`.
   - `MockPlatformAdapter`: Deterministic, in-memory testing adapter enabling headless continuous integration on any platform.
4. **Cross-Device Platform Manager (`PlatformManager`)**:
   - Auto-detects host environment and initializes corresponding native platform adapter.
   - Maintains registered device registry in SQLite with multi-tenant user isolation.
   - Aggregates and negotiates cross-device capability matrix across platforms.
   - Manages device presence heartbeats, time-series telemetry caching, and cross-device notification routing.

### 9.2 Database Schema Migration (Migration 9)
- `CURRENT_SCHEMA_VERSION = 9`
- Schema changes applied:
  - Enhanced `devices` table: added `platform_name`, `capabilities_json`, `client_version`, `ip_address`, `user_agent`, and `last_seen_at` indexes.
  - Created `cross_device_messages` table: durable store for inter-device commands, notifications, and telemetry sync events.
  - Created `device_telemetry_cache` table: indexed time-series snapshots of CPU, RAM, battery, disk, and connectivity.

### 9.3 REST API Endpoints (`/api/device`)
- `GET /api/device/info`: Host platform metadata, OS version, architecture, and capabilities.
- `GET /api/device/telemetry`: Real-time host hardware telemetry (CPU %, RAM %, disk %, battery, uptime).
- `GET /api/device/capabilities`: Unified comparative cross-device capability matrix.
- `GET /api/device/devices`: List all registered devices for the authenticated user.
- `POST /api/device/register`: Register or update companion device or browser client.
- `POST /api/device/heartbeat`: Update device presence timestamp and telemetry cache.
- `DELETE /api/device/devices/{device_id}`: Cleanly unregister and remove device.
- `POST /api/device/notify`: Dispatch notification to host or cross-device target.

### 9.4 Frontend Responsive Design & Form Factors
- Full responsive support verified across Desktop (1920x1080), Laptop (1366x768), Tablet (768x1024), and Mobile (390x844).
- Touch target minimum dimensions >= 44px on mobile and tablet form factors.
- Safe-area scrolling, mobile drawer stacking, and collapsible docking rails.

---

## 10. Phase 9 — Voice: STT, TTS, NLP Integration & Wake-Word Detection
- **Baseline Commit**: `386a7de92d9a9779fda371b46e0a39960c750b29`

### 10.1 Architectural Mission & Provider-Independent Design
Phase 9 delivers a functional, secure, offline-first voice interaction subsystem adhering strictly to the **₹0 Cloud AI budget constraint**:
1. **Provider-Independent Subsystem Architecture (`backend/core/voice/`)**:
   - `BaseSTTProvider`, `BaseTTSProvider`, `BaseWakeWordProvider` abstract interfaces in `base.py`.
   - Unified Pydantic v2 data models in `contracts.py`: `STTResult`, `TTSResult`, `WakeWordStatus`, `VoiceCommandResult`, `AudioFormat`, `STTProviderType`, `TTSProviderType`, `WakeWordProviderType`.
   - Central authority `VoiceManager` (`backend/core/voice/manager.py`) coordinating provider discovery, registration, selection, audio payload validation, fallback routing, and task orchestrator execution.
2. **Speech-to-Text (STT) Subsystem**:
   - `WhisperSTTProvider`: Local offline OpenAI Whisper engine using cached local model weights (`base.pt`), lazy loading, and guaranteed temporary file unlinking.
   - `SpeechRecognitionSTTProvider`: Local fallback utilizing the Python `speech_recognition` library.
   - `MockSTTProvider`: Fast, deterministic transcription engine for automated testing and continuous integration without hardware dependencies.
3. **Text-to-Speech (TTS) Subsystem**:
   - `Pyttsx3TTSProvider`: Completely offline Windows SAPI5 voice synthesizer with dynamic speech rate, pitch, and voice token configuration.
   - `GTTSProvider`: Bilingual Marathi and Hindi neural phonetic synthesis for Indic language support.
   - `EdgeTTSProvider`: High-fidelity neural voice synthesis.
   - `MockTTSProvider`: Fast, deterministic WAV synthesizer generating valid binary PCM RIFF headers for headless CI and offline unit testing.
4. **Multilingual Wake-Word Detection Subsystem**:
   - `KeywordSpotterWakeWordProvider`: Real-time keyword spotting engine evaluating regex word boundaries across English (`"Hey Fusion"`, `"Hello Fusion"`), Marathi (`"हॅलो फ्युजन"`, `"हे फ्युजन"`), and Hindi (`"हेलो फ्यूजन"`, `"हे फ्यूजन"`).
   - Extracts wake phrase and cleanly strips it, passing trailing directives (e.g., `"open notepad"`) to the orchestrator.
   - Configurable sensitivity, toggleable runtime state, and truthful status reporting.
   - `MockWakeWordProvider`: Deterministic wake-word testing fixture.
5. **Audio Security & Validation**:
   - `validate_audio_bytes`: Rejects empty payloads, enforces a strict maximum file size of 15 MB, and validates magic byte signatures (`WAV` RIFF headers, `MP3` ID3/sync frames, `WebM` EBML headers, `OGG` OggS headers).
   - Zero temporary file leaks: All temporary audio files created during Whisper transcription or SAPI5 synthesis are cleaned up in guaranteed `finally:` blocks.
6. **End-to-End Voice Directive Pipeline & Confirmation Invariant**:
   - Voice input (`audio_bytes` or pre-transcribed text) is passed to `VoiceManager.execute_voice_command`.
   - Strips wake words and dispatches clean directives into `MasterAICommander.process_request`.
   - **Crucial Security Invariant**: Spoken commands follow the exact same security, authorization, risk, and confirmation rules as typed commands. Category C tools (`delete_file`, `close_app`, `install_app`, `delete_memory`) halt execution in `AWAITING_CONFIRMATION` and return confirmation tokens. Destructive operations are NEVER automatically executed from voice input without explicit operator authorization.
   - Synthesizes optional spoken audio reply and records an audit log entry in SQLite.
7. **User-Isolated Voice History**:
   - All voice interactions persist in `voice_interaction_logs` with `user_id`, transcript, detected language, intent, duration, and status.
   - Querying history enforces strict multi-tenant tenant isolation (`user_id = ?`).

### 10.2 Database Schema Migration (Migration 10)
- `CURRENT_SCHEMA_VERSION = 10`
- Schema changes applied:
  - Created `voice_interaction_logs` table: `id`, `user_id`, `transcript`, `detected_language`, `intent_name`, `confidence`, `stt_provider`, `tts_provider`, `duration_ms`, `status`, `created_at`.
  - Added composite performance index on `(user_id, created_at)`.

### 10.3 REST API Endpoints (`/api/voice`)
- `GET /api/voice/config`: Observable provider availability, active engines, supported languages, limits, and wake phrases.
- `POST /api/voice/stt`: Multi-format audio file upload transcription with magic bytes and size validation.
- `POST /api/voice/tts`: Direct binary audio stream playback.
- `POST /api/voice/synthesize`: JSON response containing base64 audio and metadata.
- `POST /api/voice/command`: Authenticated voice directive execution pipeline with full orchestrator integration.
- `GET /api/voice/wakeword/status`: Wake-word capability and enabled state.
- `POST /api/voice/wakeword/toggle`: Enable or disable wake-word detection.
- `GET /api/voice/history`: User-isolated voice interaction audit history.

### 10.4 Frontend Cockpit Integration
- `frontend/lib/fusionApi.ts`: Expanded `voiceApi` with typed methods for configuration, status, transcription, synthesis, command execution, wake-word toggling, and history.
- `frontend/components/VoiceAssistantPanel.tsx`: Updated with live Phase 9 Local Voice Subsystem telemetry card displaying active STT/TTS engines, wake-word activation status, wake phrases, and real-time audio controls.
- `frontend/components/hud/CommandTransceiver.tsx`: Integrated with `voiceApi` for neural speech synthesis and truthful wake-word status.

---

## 11. Phase 10 — Durable Automation and Reminders
- **Baseline Commit**: `386a7de92d9a9779fda371b46e0a39960c750b29`

### 11.1 Architectural Mission & Deterministic Local Scheduling
Phase 10 implements a resilient, SQLite-backed task scheduling and automation engine adhering strictly to the **₹0 Cloud AI budget constraint** and deterministic execution guarantees:
1. **Durable Scheduling Subsystem (`backend/core/scheduling/`)**:
   - `contracts.py`: Strongly-typed Pydantic v2 schemas: `ReminderRecord`, `AutomationRecord`, `ExecutionLogRecord`, `RecurrenceRule`, `SchedulerTelemetry`, enums (`RecurrenceType`, `ScheduleStatus`, `ExecutionStatus`, `ConcurrencyPolicy`).
   - `recurrence.py`: Timezone-aware date/time calculations, calendar recurrence (Daily, Weekly, Weekdays, Monthly, Custom), and leap year / short month clamping (e.g. Feb 28/29, April 30). Works 100% crash-free across Windows, Linux, and macOS without requiring external tzdata packages.
   - `engine.py` (`DurableScheduler`):
     - **Database Persistence**: Persistent SQLite backing in `reminders`, `automations`, and `automation_execution_logs`.
     - **Atomic Concurrency-Safe Claiming**: Immediate transactional lock acquisition (`locked_at = now, lock_token = uuid`) preventing duplicate firing across concurrent threads or workers.
     - **Crash Recovery & Startup Reconciliation**: `recover_missed_and_stale()` clears abandoned locks from crashes and handles downtime overdue tasks without infinite loops or duplicate re-executions.
     - **Safe Bounded Retries & Idempotency**: Only idempotent tools (`idempotent=True`) can be retried with exponential backoff; side-effecting operations are never blindly retried. Idempotency keys (`idempotency_key UNIQUE`) prevent duplicate logs and notification side effects.
     - **Category C Confirmation Invariant**: Destructive tool executions (e.g., `delete_file`, `close_app`, `install_app`) automatically halt in `AWAITING_CONFIRMATION`, emit a confirmation token, and dispatch an operator alert. Destructive actions are NEVER executed automatically.
2. **Natural Language & Voice Integration**:
   - Integrated into `IntentResolver` (`backend/core/nlp/resolver.py`) and `extractors.py`:
     - "Remind me to study at 8 PM"
     - "Remind me every Monday at 7 AM to revise DSA"
     - "Remind me tomorrow at 9 AM to submit my assignment"
     - "Show my upcoming reminders"
     - "Cancel my evening reminder"
     - "Pause my daily automation" / "Resume my daily automation"
   - Natural language temporal parsing: parses relative/absolute expressions ("tomorrow at 9 AM", "every Monday", "at 8 PM") into normalized UTC ISO-8601 timestamps.
   - Dispatches seamlessly through `MasterAICommander.process_request` and Phase 9 `VoiceManager`.
3. **Multi-Tenant User Isolation**:
   - All reminder queries, updates, snoozes, cancellations, automation definitions, and execution logs strictly enforce `user_id = ?` filters. Users cannot view or mutate another user's schedules.

### 11.2 Database Schema Migration (Migration 11)
- `CURRENT_SCHEMA_VERSION = 11`
- Schema changes applied:
  - Created `reminders` table: `id`, `user_id`, `title`, `description`, `scheduled_at`, `timezone`, `recurrence_type`, `recurrence_rule`, `status`, `acknowledged_at`, `snoozed_until`, `last_triggered_at`, `next_run_at`, `locked_at`, `lock_token`, `created_at`, `updated_at`.
  - Created `automations` table: `id`, `user_id`, `name`, `description`, `tool_name`, `tool_params_json`, `schedule_type`, `recurrence_rule`, `scheduled_at`, `timezone`, `next_run_at`, `status`, `requires_confirmation`, `max_retries`, `retry_count`, `retry_backoff_seconds`, `concurrency_policy`, `locked_at`, `lock_token`, `last_run_at`, `last_status`, `created_at`, `updated_at`.
  - Created `automation_execution_logs` table: `id`, `item_id`, `execution_type`, `user_id`, `scheduled_time`, `start_time`, `end_time`, `status`, `result_json`, `error_message`, `retry_attempt`, `idempotency_key`, `created_at`.
  - Indexes: `idx_reminders_user_status`, `idx_reminders_next_run`, `idx_automations_user_status`, `idx_automations_next_run`, `idx_exec_logs_item`, `idx_exec_logs_user`, `idx_exec_logs_idempotency`.

### 11.3 REST API Endpoints (`/api/reminders` & `/api/automation`)
- `GET /api/reminders`: List reminders (filterable by `UPCOMING`, `COMPLETED`, `MISSED`, `SNOOZED`, `CANCELLED`).
- `POST /api/reminders`: Create one-time or recurring reminder with natural or structured date/time.
- `GET /api/reminders/{id}`: Detailed reminder record.
- `POST /api/reminders/{id}/snooze`: Postpone reminder by specified minutes (default 10m).
- `POST /api/reminders/{id}/acknowledge`: Mark reminder as acknowledged.
- `DELETE /api/reminders/{id}`: Cancel/delete reminder.
- `GET /api/automation/scheduled`: List scheduled tool automations.
- `POST /api/automation/scheduled`: Register scheduled automation with tool allowlist and recurrence.
- `GET /api/automation/scheduled/{id}`: Detailed automation record.
- `POST /api/automation/scheduled/{id}/pause`: Pause scheduled execution.
- `POST /api/automation/scheduled/{id}/resume`: Resume scheduled execution.
- `POST /api/automation/scheduled/{id}/trigger`: Manually trigger authorized execution immediately.
- `DELETE /api/automation/scheduled/{id}`: Cancel/delete scheduled automation.
- `GET /api/automation/history`: Execution audit history logs.
- `GET /api/automation/scheduler/status`: Observable telemetry on scheduler state, queue counts, and uptime.

### 11.4 Frontend Cockpit Integration
- `frontend/lib/fusionApi.ts`: Added typed `remindersApi` and extended `automationApi` with scheduled task management, snooze, acknowledge, trigger, history, and status methods.
- `frontend/components/AutomationPanel.tsx`: Full-duplex automation cockpit featuring:
  - Reminders Management tab with recurrence picker, status filters, snooze, and acknowledge controls.
  - Scheduled Tasks tab with registered tool selector, recurrence configuration, trigger now, and pause/resume buttons.
  - Execution Audit tab inspecting execution history with status badges, retry counts, timestamps, and result JSON.
  - Watch-Me Workflow interactive recording and replaying tab.
  - Top-level Telemetry Bar monitoring engine status (`ONLINE`), active reminders, active automations, and total executions.

---

## 12. Phase 11 — Supervisor and Advanced Multi-Agent Workflows Architecture

### 12.1 Core Architectural Principles
1. **Central Orchestrator Supremacy**:
   - The Supervisor does NOT replace `CentralOrchestrator`. `CentralOrchestrator` remains the single authoritative coordinator of the top-level request lifecycle.
   - `ToolEngine` remains the single authoritative tool execution and verification engine.
   - Confirmation gating, risk category enforcement, memory, and audit logging remain authoritative invariants.
2. **Deterministic Task Decomposition**:
   - Works 100% locally and deterministically without cloud LLM dependencies, maintaining ₹0 cloud AI spend (`OPENAI_ENABLED=False`).
   - Decomposes compound multi-specialist directives (research + note + reminder, diagnostic + verification + note, etc.) into typed, bounded Directed Acyclic Graphs (DAGs).
3. **DAG Topological Wave Partitioning & Cycle Safety**:
   - Implemented via Kahn's algorithm in `WorkflowValidator`.
   - Independent subtasks are partitioned into parallel execution waves (bounded concurrent execution via `ThreadPoolExecutor`).
   - Dependent subtasks strictly wait for predecessor completion and receive prerequisite outputs.
   - Detects and rejects circular dependency loops (`CircularDependencyError`), self-dependencies, unknown prerequisites, subtask count exceeding limits (max 10), and delegation depth exceeding limits (max 2).
4. **Failure Containment & Prerequisite Cascading**:
   - Failure of any prerequisite subtask gracefully cascades to cancel dependent downstream subtasks while preserving completed peer outputs.
5. **Category C Confirmation Invariant**:
   - Supervisor cannot auto-authorize sensitive or destructive operations (`close_app`, `delete_file`, etc.).
   - The workflow halts safely in `AWAITING_CONFIRMATION` and yields to explicit operator authorization.
6. **Output Conflict Resolution**:
   - When specialists produce contradictory or conflicting data for a target entity, the conflict resolver uses ground-truth tool verification evidence as the authoritative tie-breaker.
7. **Inter-Agent Message Bus & Tenant Isolation**:
   - Structured communication bus (`SupervisorMessageBus`) enforcing parent task boundaries and strict multi-tenant user isolation.
   - Prevents cross-user message injection and context leakage.
   - Persists all inter-agent messages into `supervisor_coordination_logs`.

### 12.2 Specialist Registry
Bootstraps 8 authoritative domain specialists:
1. `system_automation`: Host diagnostics, process management, filesystem side-effects.
2. `productivity`: Note creation, reminders, task items.
3. `automation`: Cross-device dispatch, notifications, scheduled automations.
4. `memory`: Factual retrieval, user preferences, semantic context search.
5. `research`: Multi-source comparison, knowledge search, document synthesis.
6. `verification`: Outcome assertions, side-effect checks, independent evidence validation.
7. `controlled_agent`: Sandboxed autonomous agent with bounded step execution.
8. `android_bridge`: Android bridge capabilities, pairing, mobile telemetry.

### 12.3 Database Schema Migration (Migration 12)
- `CURRENT_SCHEMA_VERSION = 12`
- Schema changes applied:
  - Created `supervisor_workflows` table: `id`, `parent_task_id`, `user_id`, `goal`, `subtasks_json`, `dependency_graph_json`, `status`, `result_summary`, `created_at`, `updated_at`.
  - Created `supervisor_subtask_executions` table: `id`, `workflow_id`, `subtask_id`, `parent_task_id`, `user_id`, `specialist_id`, `action`, `parameters_json`, `status`, `result_json`, `evidence_json`, `error_message`, `verified`, `started_at`, `completed_at`, `created_at`.
  - Created `supervisor_coordination_logs` table: `id`, `workflow_id`, `user_id`, `event_type`, `message_payload_json`, `created_at`.
  - Indexes: `idx_sup_wf_user`, `idx_sup_wf_parent`, `idx_sup_sub_wf`, `idx_sup_sub_status`, `idx_sup_logs_wf`.

### 12.4 REST API Endpoints (`/api/supervisor`)
- `GET /api/supervisor/specialists`: List registered specialists and capability profiles.
- `GET /api/supervisor/workflows`: List user workflow executions with status filtering.
- `GET /api/supervisor/workflows/{id}`: Detailed workflow record with subtasks and DAG states.
- `POST /api/supervisor/workflows/{id}/cancel`: Cancel active or pending workflow.
- `GET /api/supervisor/workflows/{id}/logs`: Retrieve chronological inter-agent coordination messages.
- `POST /api/supervisor/decompose`: Decompose complex directive into validated DAG without executing.
- `POST /api/supervisor/execute`: Execute multi-agent workflow DAG with bounded concurrency and resume on confirmation.

### 12.5 Frontend Cockpit Integration
- `frontend/lib/fusionApi.ts`: Added typed `supervisorApi` (`getSpecialists`, `listWorkflows`, `getWorkflow`, `cancelWorkflow`, `getWorkflowLogs`, `decomposeTask`, `executeWorkflow`).
- `frontend/components/SupervisorPanel.tsx`: Interactive multi-agent Cockpit panel featuring:
  - Active Workflows tab: real-time workflow cards, execution status badges, subtask DAG cards, verification evidence, and cancel controls.
  - Registered Specialists tab: 8 domain specialist capability cards with risk tiers and supported actions.
  - Workflow Composer & DAG Inspector tab: prompt decomposition preview, topological dependency cards, live execution, Category C confirmation banners, and inter-agent message logs.
- `frontend/components/hud/CollapsibleSidebar.tsx`: Integrated Workflow Supervisor navigation modal.
