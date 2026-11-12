# FUSION-AI — Master Product Architecture, System Audit & Implementation Blueprint

**Document Version:** 1.0.0-PROD-BLUEPRINT  
**Date:** 2026-11-08  
**Repository:** `D:\Freelancing\Fusion`  
**Verified Baseline Git Commit:** `32ae502` (`feat(intelligence): implement natural concise response system, dynamic OpenAI ToolRegistry integration, and financial credit protection`)  
**Operating System:** Windows 11 Enterprise x64  
**Python Runtime:** 3.11.6  
**Node.js / Next.js Runtime:** Node.js v20+ / Next.js 16.2.10 (Turbopack)  
**Execution Authorization Mode:** READ-ONLY AUDIT & ARCHITECTURAL BLUEPRINT (Zero mutating changes, zero package installation, zero commits, zero paid API calls)  

---

## 1. Executive Summary

FUSION-AI has reached a critical architectural inflection point. It has successfully evolved beyond an initial prototype into a functional local desktop operating environment:
- It possesses a working **FastAPI backend** (`backend/server.py`),
- A **Next.js 16.2.10 + React 19 + Three.js** holographic frontend cockpit (`frontend/`),
- A desktop window activation manager operating directly on `WinSta0\Default` (`app_launcher.py`),
- An authoritative typed **ToolRegistry** enforcing safety authorization categories (A: Read-Only, B: Reversible, C: Confirmation Required),
- A multi-turn pronoun and contextual reference resolver with a human-friendly natural response formatter (`response_formatter.py`), and
- A verified test suite with **154 passing tests** across 18 test modules.

However, forensic analysis reveals fundamental product gaps separating FUSION-AI from a true, portable, sovereign personal AI assistant:
1. **No Real Reasoning Foundation:** The primary intelligence runtime remains the rule-based `BuiltinHeuristicEngine`. The external OpenAI cloud provider is blocked by credential credit exhaustion (`BLOCKED_BY_CREDENTIALS` / 429), and Ollama requires manual installation. Free-tier cloud providers (Google Gemini API, Groq, Cerebras) are completely unintegrated.
2. **Keyword-Only Memory:** Memories are queried via basic SQL substring matching (`LIKE '%query%'`). There is no vector database, no embedding pipeline, no semantic retrieval, no memory consolidation, and no decay scoring.
3. **No Durable Automation Runtime:** Reminders and tasks are static rows in SQLite. There is no active cron scheduler, persistent event queue, or background worker daemon capable of waking up, triggering notifications, or surviving application restarts.
4. **Zero MCP Integration:** Model Context Protocol (MCP) client architecture is entirely absent. No external data sources, tools, or services can be discovered, registered, or executed via standardized open protocols.
5. **Simulated Web/Research Capabilities:** `ResearchComparisonSpecialist` outputs hardcoded template matrices with no real web automation, DOM extraction, or live search.
6. **Platform Entanglement:** While Windows desktop automation is deeply implemented, Android automation depends on system ADB binaries that may not be installed, and no cross-platform abstractions exist for future macOS/Linux portability.

This Master Architecture & Implementation Blueprint provides an exhaustive, evidence-backed roadmap to transform FUSION-AI into a production-grade, sovereign personal AI assistant that **understands, remembers, acts, verifies, and recovers** — built on a ₹0 external API budget.

---

## 2. Verified Repository Baseline

| Property | Verified Value | Evidence |
| :--- | :--- | :--- |
| **Absolute Repository Path** | `D:\Freelancing\Fusion` | `Get-Location` |
| **Git Working Branch** | `master` | `git status` |
| **Latest Commit Hash** | `32ae50249b8666591afa2563e105fb621bef4b73` | `git log -1` |
| **Working-Tree Status** | Clean (1 doc newline diff) | `git status` |
| **Backend Framework** | FastAPI 0.141.1 + Uvicorn 0.28.0 | `pip list` |
| **Frontend Framework** | Next.js 16.2.10, React 19.2.7, Three.js 0.185.1 | `frontend/package.json` |
| **Database Engine** | SQLite 3 with WAL Mode (`journal_mode=WAL`) | `backend/core/database/connection.py` |
| **AI Integration** | `openai 3.46.0`, `UnifiedModelGateway`, `BuiltinHeuristicEngine` | `backend/core/llm/` |
| **Voice Processing** | `gTTS 2.5.4`, `edge-tts 7.2.8`, `openai-whisper 20250625` | `backend/core/voice/` |
| **Host Automation** | `psutil 7.2.2`, `ctypes.windll.user32` | `backend/core/device/` |
| **Test Suite Baseline** | 156 items (154 passed, 2 skipped, 0 failed) | `pytest tests/` |
| **Configured Env Vars** | `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_ENABLED`, `OPENAI_TIMEOUT_SECONDS`, `OPENAI_MONTHLY_ALLOWANCE_INR`, `OPENAI_WARNING_THRESHOLD`, `OPENAI_USD_TO_INR_RATE` | Safe `.env` key extraction |

---

## 3. Existing Architecture

```
                               ┌──────────────────────────────────────────────────────────┐
                               │       Next.js 16.2.10 Holographic Frontend Cockpit        │
                               │  - Three.js Core Hologram (FusionCoreEngine.ts)          │
                               │  - CommandTransceiver (User directive entry & voice)     │
                               │  - Collapsible Sidebar HUD (18 Feature Panels)           │
                               │  - WebAudio Visualizer & Wake-Word Listener              │
                               └────────────────────────────┬─────────────────────────────┘
                                                            │ REST / HTTP (fetch) & WebSocket (/ws)
                                                            ▼
                               ┌──────────────────────────────────────────────────────────┐
                               │           FastAPI Gateway (`backend/server.py`)          │
                               │  - CORS & Private Network Access Middleware              │
                               │  - 18 Modular Subsystem Routers                          │
                               │  - HMAC Session Auth & Loopback Guest Mode               │
                               └──────────────┬─────────────────────────────┬─────────────┘
                                              │                             │
                      ┌───────────────────────┴──────────────┐              │
                      ▼                                      ▼              ▼
       ┌─────────────────────────────┐       ┌───────────────────┐  ┌───────────────────┐
       │   MasterAICommander         │       │  Security Engine  │  │   StorageManager  │
       │  - Task DAG Decomposition   │       │  - Guardrails     │  │  - User Data Root │
       │  - Context Pronoun Resolver │       │  - Sandbox Paths  │  │  - Audit Logs     │
       │  - Step Execution Loop      │       │  - E-Stop Lock    │  │  - Backups        │
       └──────────────┬──────────────┘       └───────────────────┘  └─────────┬─────────┘
                      │                                                       │
                      ▼                                                       ▼
       ┌─────────────────────────────┐                              ┌───────────────────┐
       │    UnifiedModelGateway      │                              │  SQLite Database  │
       │  - OpenAIProvider (429)     │                              │  - WAL Mode       │
       │  - OllamaProvider (Local)   │                              │  - 12 Core Tables │
       │  - BuiltinHeuristicEngine   │                              └───────────────────┘
       └──────────────┬──────────────┘
                      │
                      ▼
       ┌─────────────────────────────────────────────────────────────────────────────────┐
       │                 Specialist Execution Tier (`backend/core/specialists/`)         │
       │  ┌───────────────────────────┐  ┌──────────────────────────┐  ┌──────────────┐  │
       │  │ SystemAutomationSpecialist│  │ ProductivitySpecialist   │  │MemorySpecialist│
       │  │ - AppLauncher (WinSta0)   │  │ - Tasks & Reminders      │  │- SQL LIKE    │  │
       │  │ - AppDiscovery (Registry) │  │ - Daily Briefings        │  │  Search      │  │
       │  │ - WingetManager (CLI)     │  │ - Notes Vault            │  └──────────────┘  │
       │  └───────────────────────────┘  └──────────────────────────┘                    │
       │  ┌───────────────────────────┐  ┌──────────────────────────┐  ┌──────────────┐  │
       │  │ AndroidBridgeSpecialist   │  │ ResearchComparison       │  │QualityVerify │  │
       │  │ - ADBManager (CLI)        │  │ - Static Markdown        │  │- Step check  │  │
       │  │ - Battery / Screencap     │  │   Template generator     │  │  only        │  │
       │  └───────────────────────────┘  └──────────────────────────┘  └──────────────┘  │
       └─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Existing Subsystem Inventory

| Subsystem | Existing Implementation | Verified Status | Action | Reason | Dependencies |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **AI Gateway** | `backend/core/llm/provider.py` & `openai_provider.py` | **PARTIAL** | Refactor & Expand | OpenAI 429 quota exhaustion; Ollama optional; missing zero-cost providers (Gemini, Groq, Cerebras). | `httpx`, `pydantic` |
| **Heuristic Brain** | `BuiltinHeuristicEngine` | **PROVEN** | Preserve & Polish | 100% reliable sovereign offline fallback; regex/intent routing for core apps in EN/MR/HI. | Zero external |
| **Database Tier** | `backend/core/database/connection.py` | **PROVEN** | Preserve & Enhance | SQLite with WAL mode, foreign keys, 12 isolated tables; lacks vector extension (`sqlite-vec`). | `sqlite3`, `aiosqlite` |
| **Memory Subsystem** | `backend/core/specialists/memory.py` | **PARTIAL** | Overhaul | Only does keyword search (`LIKE %query%`); lacks semantic vector retrieval and context ranking. | `get_db()` |
| **Tool Registry** | `backend/core/commander/tools.py` | **PROVEN** | Expand | Typed `ToolDefinition`, Safety Categories A/B/C, confirmation gates, `to_openai_tools()`. | `pydantic` |
| **Desktop Automation** | `backend/core/device/app_launcher.py` | **PROVEN** | Preserve & Abstract | Discovers Start Menu shortcuts, App Paths, UWP trampolines; verifies `WinSta0\Default` windows. | `psutil`, `ctypes` |
| **App Discovery** | `backend/core/device/app_discovery.py` | **PROVEN** | Preserve | Indexes registry, Start Menu, UWP packages, multi-alias fuzzy matching. | `winreg`, Windows OS |
| **Software Management** | `backend/core/device/winget_manager.py` | **PROVEN** | Preserve | Interfaces safely with `winget.exe` for package searches and confirmation-gated installs. | Windows Winget |
| **Android Integration** | `backend/core/companion/adb_manager.py` | **PARTIAL** | Enhance | Wraps `adb.exe` CLI; fails when ADB is not installed on host path; lacks wireless auto-pair. | ADB binary |
| **Voice STT** | `backend/core/voice/stt.py` | **PARTIAL** | Enhance | Whisper (heavy) & SpeechRecognition Google API; lacks streaming local whisper.cpp or Vosk. | `openai-whisper` |
| **Voice TTS** | `backend/core/voice/tts.py` | **PROVEN** | Preserve | Trilingual synthesis: `gTTS` for Marathi/Hindi, `pyttsx3`/`edge-tts` for English. | `gTTS`, `edge-tts` |
| **Task / Macro Automation**| `backend/core/watch_me/` | **PROVEN** | Preserve | Macro recording/replay of structured DAG steps (`WorkflowRecorder`, `WorkflowReplayer`). | SQLite |
| **Durable Schedulers** | `backend/api/productivity.py` | **FAILED** | Build New | Reminders are static SQLite rows with zero background wakeups, timers, or cron triggers. | SQLite |
| **MCP Integration** | None | **NOT IMPLEMENTED** | Build New | Zero Model Context Protocol client implementation; no standard tool or resource discovery. | None |
| **Browser Automation** | None | **NOT IMPLEMENTED** | Build New | No Playwright or CDP browser adapter; research specialist uses hardcoded templates. | None |
| **Security & Guardrails** | `backend/core/security/guardrails.py` | **PROVEN** | Enhance | Strict path traversal protection (`USER_FILES_DIR`), binary allowlist, E-stop interlock. | `pathlib` |
| **Frontend Cockpit** | Next.js 16.2.10 + Three.js | **PROVEN** | Preserve | Unified HUD, CommandTransceiver, dynamic responsive wings, zero console errors. | React 19, Three.js |

---

## 5. Feature Truth Matrix

| Feature / Claim | Claimed Status | Verified Truth | Classification | Evidence & Impact |
| :--- | :--- | :--- | :---: | :--- |
| **"AI Understands Complex Tasks"** | Working | Rule-based regex heuristic handles ~25 specific patterns; OpenAI is quota-blocked (429). | **PARTIAL** | Free-form semantic reasoning falls back to generic text without a cloud LLM. |
| **"Desktop Apps Open Visually"** | Working | Verified on interactive Windows desktop station `WinSta0\Default`. | **PROVEN** | `tests/test_visible_window_launcher.py` verifies HWND discovery & restoration. |
| **"Natural Concise Responses"** | Working | Short, natural, jargon-free replies across apps, close actions, telemetry, and languages. | **PROVEN** | `tests/test_natural_responses.py` (14/14 passed) and live DevTools MCP verification. |
| **"Multi-turn Pronoun Resolution"** | Working | "Close it", "Open it", "Delete it" resolve to recent entities in conversation context. | **PROVEN** | `resolve_context_references()` resolves entities from conversation history. |
| **"Persistent Long-Term Memory"** | Working | Rows saved in `memories` table; only retrievable via exact keyword substring match. | **PARTIAL** | Lacks semantic embeddings, vector indexing, relevance scoring, or decay. |
| **"Scheduled Reminders Fire Automatically"** | Working | Items are written to SQLite; no daemon or timer exists to dispatch alerts when due. | **FAILED** | Reminders never alert the user when their due time arrives. |
| **"Android Phone Control"** | Working | Works if `adb.exe` is in system PATH and USB debugging is enabled; otherwise silent fail. | **PARTIAL** | Fails on machines without Android SDK platform-tools installed. |
| **"Web Research & Comparisons"** | Working | Generates synthesized template markdown; does not perform live internet fetches. | **PARTIAL** | Cannot compare real-time specs, live prices, or web documentation. |
| **"MCP Extensibility"** | Planned | Zero lines of MCP client code exist in repository. | **NOT IMPLEMENTED** | Cannot connect to filesystem, GitHub, Brave Search, or external MCP servers. |
| **"Emergency Stop Interlock"** | Working | Persistent file `.emergency_stop` halts all running and subsequent DAG steps immediately. | **PROVEN** | `tests/test_commander.py` verifies instant abort on active interlock. |

---

## 6. Existing Dependency Graph

```mermaid
graph TD
    subgraph Frontend ["Next.js 16.2.10 Client"]
        Cockpit["page.tsx (Cockpit HUD)"]
        Transceiver["CommandTransceiver.tsx"]
        Core3D["FusionHolographicCore.tsx"]
        ApiLib["fusionApi.ts"]
        Cockpit --> Transceiver
        Cockpit --> Core3D
        Transceiver --> ApiLib
    end

    subgraph BackendAPI ["FastAPI Endpoints"]
        Server["backend/server.py"]
        AuthRouter["backend/api/auth.py"]
        AgentsRouter["backend/api/agents.py"]
        ProdRouter["backend/api/productivity.py"]
        DeviceRouter["backend/api/device_apps.py"]
        Server --> AuthRouter
        Server --> AgentsRouter
        Server --> ProdRouter
        Server --> DeviceRouter
    end

    subgraph CoreEngine ["Core Orchestration & Security"]
        Commander["MasterAICommander"]
        Gateway["UnifiedModelGateway"]
        Tools["ToolRegistry"]
        Security["Guardrails & AuthStore"]
        Storage["StorageManager"]
        AgentsRouter --> Commander
        Commander --> Gateway
        Commander --> Tools
        Commander --> Security
        Security --> Storage
    end

    subgraph Intelligence ["Model Providers"]
        OpenAIProv["OpenAIProvider (Quota 429)"]
        OllamaProv["OllamaProvider (Optional Local)"]
        Heuristic["BuiltinHeuristicEngine (Active Fallback)"]
        Gateway --> OpenAIProv
        Gateway --> OllamaProv
        Gateway --> Heuristic
    end

    subgraph Execution ["Specialists & System Adapters"]
        SysSpec["SystemAutomationSpecialist"]
        ProdSpec["ProductivitySpecialist"]
        MemSpec["MemorySpecialist"]
        Launcher["AppLauncher & WindowsWindowManager"]
        Discovery["AppDiscoveryService"]
        Commander --> SysSpec
        Commander --> ProdSpec
        Commander --> MemSpec
        SysSpec --> Launcher
        Launcher --> Discovery
    end

    subgraph Persistence ["Storage & Relational Database"]
        DB["SQLite (WAL Mode)"]
        Files["User Sandbox Files"]
        ProdSpec --> DB
        MemSpec --> DB
        Commander --> DB
        Security --> DB
        Storage --> Files
    end

    ApiLib --> Server
```

---

## 7. Security Audit & Threat Vector Analysis

```mermaid
graph LR
    subgraph UntrustedBoundary ["Untrusted External Inputs"]
        UserText["User Input / Audio STT"]
        WebData["External Web Data / MCP Tools"]
        DevicePayload["Android ADB Payloads"]
    end

    subgraph SecurityShield ["FUSION Security Engine"]
        OriginCheck["Origin & CORS Filter"]
        Sanitize["Input Sanitization & Shell Metachar Filter"]
        Sandbox["Path Traversal Guardrail (USER_FILES_DIR)"]
        AuthZ["Safety Category Gating (A / B / C)"]
        EStop["Emergency Stop Interlock"]
    end

    subgraph ExecutionTier ["Controlled Execution Adapters"]
        DesktopExec["AppLauncher (WinSta0)"]
        DBExec["Parameterized SQLite"]
        Audit["HMAC Tamper-Evident Audit Log"]
    end

    UserText --> OriginCheck --> Sanitize
    WebData --> Sanitize
    DevicePayload --> Sanitize
    Sanitize --> Sandbox --> AuthZ
    AuthZ --> EStop --> DesktopExec
    AuthZ --> DBExec
    DesktopExec --> Audit
    DBExec --> Audit
```

### Threat Vector Findings:
1. **Loopback Guest Mode Risk:** `backend/api/auth.py` grants automatic `admin` role to loopback requests when `LOCAL_GUEST_MODE=true`. While convenient for local development, any local process (or malicious browser script bypassing CORS via DNS rebinding) could access administrative APIs.  
   *Mitigation:* Require explicit loopback token initialization stored in `.fusion_secret` even on localhost.
2. **Command Injection Protection:** `app_launcher.py` and `adb_manager.py` strictly enforce `shell=False` and pass arguments as structured arrays (`subprocess.Popen([target, ...], shell=False)`). Metacharacter regex `SHELL_METACHAR_PATTERN` rejects `;&|><$` in launch targets. **Status: SECURE**.
3. **Sandbox Path Traversal:** `validate_sandbox_path()` rigorously verifies that all user file operations resolve within `STORAGE_MANAGER.user_files_dir`. Attempted traversal (`../../Windows/System32`) raises `SecurityViolation`. **Status: SECURE**.
4. **Prompt Injection Boundary:** Currently, if an LLM is asked to run a command, `BuiltinHeuristicEngine` only selects from registered tools. However, when an external LLM (Gemini/Groq/OpenAI) is active, untrusted prompt injections from external documents or web data could attempt tool calling.  
   *Mitigation:* Enforce system instruction isolation where retrieved context is wrapped in strict `<untrusted_content>` tags with developer override directives.

---

## 8. Database & Persistence Assessment

### Current State:
- SQLite relational database located at user-selected storage root (`storage_root/fusion.db`).
- Schema configured with `PRAGMA foreign_keys = ON` and `PRAGMA journal_mode = WAL` (Write-Ahead Logging), allowing concurrent readers and non-blocking writes.
- 12 well-defined tables: `users`, `sessions`, `conversations`, `messages`, `task_executions`, `task_steps`, `workflows`, `devices`, `productivity_items`, `audit_logs`, `memories`, `notifications`, `research_records`, `user_settings`, `openai_usage`.

### Deficiencies:
- **No Vector Search:** Zero vector embedding support.
- **No Schema Migrations:** Tables are created via raw `CREATE TABLE IF NOT EXISTS`. Schema version tracking (`PRAGMA user_version`) and automated forward/backward migration routines do not exist.

### Recommended Target:
- Keep SQLite as the single authoritative relational engine.
- Integrate **`sqlite-vec`** as a lightweight in-process vector search extension directly inside SQLite, completely avoiding external Docker or heavyweight database server dependencies (e.g. ChromaDB server or Milvus).

---

## 9. Memory & Context Retrieval Assessment

### Current State:
- User memories are categorized as `personal`, `preference`, `fact`, `context`, or `general`.
- When `MasterAICommander.process_request()` executes, it queries:
  ```sql
  SELECT title, content, category FROM memories WHERE user_id = ? ORDER BY updated_at DESC LIMIT 6;
  ```
- Retrieval is purely recency-based. It does not evaluate semantic relevance to the current prompt.

### Target 5-Layer Memory Architecture:
1. **Working Memory (Turn Level):** Active conversational turn, current prompt, and resolved entity references (e.g., *"Close it"* $\rightarrow$ *"Chrome"*).
2. **Episodic Memory (Session Level):** Sliding window of the last 8-10 turns within the active conversation ID.
3. **Semantic Memory (Long-Term Vector Vault):** Embedded user facts, operational knowledge, and preferences indexed via `sqlite-vec` using a local 384-dimensional embedding model (e.g. `all-MiniLM-L6-v2` via ONNX runtime).
4. **Procedural Memory (Workflows & Habits):** Structured DAG macros learned via Watch-Me (`workflows` table).
5. **System Context (Host Telemetry):** Dynamic device specs (CPU, RAM, disk, OS, display resolution).

---

## 10. AI Provider Ecosystem Assessment

| Provider | Integration Status | Free Tier / Cost Policy | Capabilities | Latency | Viability for FUSION-AI |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Google Gemini API** (`gemini-1.5-flash`) | **NOT IMPLEMENTED** | **15 RPM / 1M TPM Free** | Native Tool Calling, Multimodal, 1M Context Window | ~400ms | **HIGHEST PRIORITY** (Best free cloud model) |
| **Groq Cloud** (`llama-3.3-70b-versatile`) | **NOT IMPLEMENTED** | **Generous Free Tier** | LPU ultra-low latency, OpenAI-compatible function calling | ~150ms | **HIGH PRIORITY** (Instant conversational response) |
| **Cerebras Cloud** (`llama-3.1-8b`) | **NOT IMPLEMENTED** | **Free Developer Tier** | Wafer-scale engine, >1000 tokens/sec | ~100ms | **MEDIUM PRIORITY** (Ultra-fast reasoning) |
| **OpenAI Cloud** (`gpt-4o-mini`) | **PROVEN (429 Quota)** | **₹0 Paid Budget (Blocked)** | Responses API & Function Calling | ~800ms | **PROVEN / STANDBY** (Works when user provides funded key) |
| **Ollama Runtime** (`llama3.2:1b` / `3b`) | **PARTIAL** | **100% Free / Local** | Local offline privacy, zero API key requirement | Hardware dependent | **HIGH PRIORITY** (Portable offline intelligence) |
| **BuiltinHeuristicEngine** | **PROVEN** | **100% Free / Local** | Zero dependencies, deterministic regex DAGs | <1ms | **CORE SOVEREIGN FALLBACK** (Always active) |

---

## 11. Target Product Architecture (Systems 1–10)

```mermaid
graph TD
    subgraph UI ["System 6: Frontend & UX"]
        CockpitView["Holographic Cockpit"]
        ChatInterface["Command Transceiver"]
        AudioVisualizer["WebAudio Visualizer"]
        SidebarHUD["Collapsible System HUD"]
    end

    subgraph Comm ["System 5: NLP & Voice"]
        STT["STT Engine (Whisper / Local Vosk)"]
        TTS["TTS Engine (gTTS / EdgeTTS / SAPI5)"]
        WakeWord["Wake-Word Detector (Hey Fusion)"]
        NLP["Language & Reference Resolver"]
    end

    subgraph Orch ["System 8: Master Orchestrator"]
        CommanderCore["MasterAICommander"]
        Planner["DAG Task Decomposition Engine"]
        LifecycleMgr["Lifecycle State Tracker"]
    end

    subgraph Intel ["System 1: Core AI Intelligence"]
        Gateway["UnifiedModelGateway"]
        GeminiAdapter["Gemini 1.5 Flash Adapter (Free Tier)"]
        GroqAdapter["Groq LPU Adapter (Free Tier)"]
        OllamaAdapter["Local Ollama Adapter"]
        HeuristicFallback["Deterministic Heuristic Fallback"]
    end

    subgraph Trust ["System 3: Security & Trust Engine"]
        Guardrails["Path & Metacharacter Guardrails"]
        AuthZPolicy["Safety Categorization (A/B/C)"]
        EStopInterlock["Global Emergency Stop"]
        AuditSubsystem["Cryptographic Audit Logger"]
    end

    subgraph ToolsAgents ["System 4 & 10: Tools, MCP & Agents"]
        ToolReg["Centralized ToolRegistry"]
        MCPClient["MCP Client Engine (JSON-RPC)"]
        SpecialistFleet["Executable Specialist Fleet"]
    end

    subgraph MemData ["System 2: Memory & Data"]
        SQLiteDB["SQLite Relational Core (WAL)"]
        VecStore["sqlite-vec Semantic Store"]
        MemoryMgr["Unified 5-Layer Memory Manager"]
    end

    subgraph AutoRuntime ["System 7: Automation & Schedulers"]
        CronDaemon["Persistent Scheduler Daemon"]
        Queue["Durable Task Queue"]
        WatchMe["Watch-Me Macro Engine"]
    end

    subgraph Recovery ["System 9: Error Recovery"]
        Verification["Quality & Window Verification"]
        SelfHealing["Safe Idempotent Retry Loop"]
    end

    CockpitView --> ChatInterface
    ChatInterface --> Comm
    Comm --> NLP
    NLP --> CommanderCore
    CommanderCore --> Trust
    Trust --> LifecycleMgr
    LifecycleMgr --> Planner
    Planner --> Gateway
    Gateway --> GeminiAdapter
    Gateway --> GroqAdapter
    Gateway --> OllamaAdapter
    Gateway --> HeuristicFallback
    Planner --> ToolReg
    ToolReg --> SpecialistFleet
    ToolReg --> MCPClient
    CommanderCore --> AutoRuntime
    CommanderCore --> MemData
    SpecialistFleet --> Recovery
    Recovery --> Verification
    Verification --> CommanderCore
```

---

## 12. Component Responsibilities & Boundaries

| Component | Strict Responsibility | Prohibited Actions | Boundary Interfaces |
| :--- | :--- | :--- | :--- |
| **UnifiedModelGateway** | Query active LLM provider; parse structured JSON plans; track tokens; manage fallback. | Never execute shell commands; never bypass security policies; never switch providers silently. | In: Prompt + Context. Out: `ModelResponse` (text + DAG steps). |
| **MasterAICommander** | Orchestrate lifecycle (RECEIVED $\rightarrow$ COMPLETED); coordinate tools; gate safety. | Never execute raw unvalidated code; never alter database without audit log. | In: User directive. Out: `TaskExecutionResult`. |
| **ToolRegistry** | Register tools; validate parameter types; enforce Category A/B/C safety levels. | Never run tools directly; never bypass user confirmation on Category C. | In: Tool name + params. Out: `ToolDefinition` & execution permission. |
| **MemoryManager** | Consolidate conversations; generate vector embeddings; rank semantic relevance. | Never store sensitive passwords; never pollute prompt with irrelevant memories. | In: User turn. Out: Top-k contextual memory cards. |
| **SchedulerDaemon** | Check persistent reminders; trigger scheduled events; survive application restarts. | Never run destructive tasks without user confirmation; never block main event loop. | In: SQLite `productivity_items`. Out: Dispatched notification events. |
| **MCPClient** | Connect to external MCP servers; discover tools/resources; map to internal ToolRegistry. | Never grant root OS access to third-party MCP servers without authorization. | In: Server config. Out: Registered MCP tools. |
| **QualityVerification** | Verify desktop window visibility, process health, file creation, and schema validity. | Never claim success based purely on HTTP 200 or process ID spawn. | In: Step output. Out: Boolean verification status. |

---

## 13. System Component Contracts

### 13.1 AI Provider Contract (`ModelResponse`)
```python
class ModelResponse:
    text: str                                    # User-facing natural conversational response
    structured_data: Dict[str, Any]              # Parsed DAG plan {"steps": [...]}
    provider: str                                # "gemini", "groq", "ollama", "builtin"
    tokens_used: int                             # Prompt + completion tokens
    estimated_cost_usd: float                    # Real cost (always 0.0 on free tier)
    error: Optional[str]                         # Error reason if fallback occurred
    fallback_used: bool                          # True if fallback engine was invoked
```

### 13.2 Tool Definition Contract (`ToolDefinition`)
```python
class ToolDefinition:
    name: str                                    # Unique tool ID (e.g. "open_app")
    description: str                             # Clear description for LLM tool calling
    category: SafetyCategory                     # CATEGORY_A (Read), CATEGORY_B (Reversible), CATEGORY_C (Sensitive)
    specialist: str                              # Designated executor (e.g. "SystemAutomationSpecialist")
    action: str                                  # Concrete method name
    parameters: List[ToolParameter]              # Typed parameter definitions
    requires_confirmation: bool                  # Enforced confirmation gate
    timeout_seconds: float                       # Execution deadline
```

### 13.3 Task Execution Lifecycle Contract (`TaskExecutionResult`)
```python
class TaskExecutionResult:
    task_id: str                                 # e.g. "tsk_a8f9b2c3d4"
    status: str                                  # "pending", "running", "completed", "failed", "pending_confirmation"
    response_text: str                           # Short, natural, human-friendly summary
    plan: Dict[str, Any]                         # Structured plan with DAG steps
    step_results: List[Dict[str, Any]]           # Detailed execution result per step
    requires_confirmation: bool                  # True if halted awaiting user consent
    confirmation_prompt: Optional[str]           # Human confirmation text
    error: Optional[str]                         # Structured error code
```

---

## 14. Request-to-Execution End-to-End Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor User as Operator
    participant UI as Holographic Cockpit
    participant Comm as MasterAICommander
    participant Ref as Reference Resolver
    participant Mem as Memory Manager
    participant GW as UnifiedModelGateway
    participant Reg as ToolRegistry
    participant Spec as Specialist Executor
    participant Win as WindowsWindowManager
    participant DB as SQLite Storage

    User->>UI: "Open Notepad and take a note about tomorrow's demo"
    UI->>Comm: POST /api/chat { prompt, language }
    Comm->>Ref: resolve_context_references(prompt)
    Ref-->>Comm: Resolved prompt
    Comm->>Mem: Query relevant context & preferences
    Mem-->>Comm: Relevant memory cards
    Comm->>GW: plan_task(prompt, context)
    GW-->>Comm: ModelResponse { steps: [open_app, create_note] }
    Comm->>DB: Record task (status: 'running')
    
    rect rgb(20, 30, 50)
        Note over Comm,Spec: Step 1: Open Notepad (Category B)
        Comm->>Reg: Validate step 1 (open_app)
        Reg-->>Comm: Allowed (Category B)
        Comm->>Spec: execute("open_app", {"app_name": "notepad"})
        Spec->>Win: Launch & verify window on WinSta0\Default
        Win-->>Spec: Window Verified (HWND, Title, Active)
        Spec-->>Comm: Success
    end

    rect rgb(20, 30, 50)
        Note over Comm,Spec: Step 2: Create Note (Category B)
        Comm->>Reg: Validate step 2 (create_note)
        Reg-->>Comm: Allowed (Category B)
        Comm->>Spec: execute("create_note", { title, content })
        Spec->>DB: INSERT INTO productivity_items (type='note')
        Spec-->>Comm: Success
    end

    Comm->>DB: UPDATE task_executions (status: 'completed')
    Comm-->>UI: TaskExecutionResult ("Notepad launched. Saved note 'tomorrow's demo'.")
    UI-->>User: Display natural response & update cockpit HUD
```

---

## 15. MCP (Model Context Protocol) Client Integration Design

```mermaid
graph TD
    subgraph FUSIONCore ["FUSION-AI Core"]
        Commander["MasterAICommander"]
        MCPClientMgr["MCPClientManager"]
        UnifiedToolReg["ToolRegistry"]
    end

    subgraph Protocol ["JSON-RPC 2.0 Transport (Stdio / SSE)"]
        StdioTransport["StdioProcessTransport"]
        SSETransport["SSEHttpTransport"]
    end

    subgraph MCPServers ["External MCP Servers (Sandboxed)"]
        GitHubMCP["GitHub MCP Server"]
        FilesystemMCP["Filesystem MCP Server"]
        BraveSearchMCP["Brave Search MCP Server"]
        CustomMCP["User Custom MCP Server"]
    end

    Commander --> MCPClientMgr
    MCPClientMgr --> StdioTransport
    MCPClientMgr --> SSETransport
    StdioTransport --> GitHubMCP
    StdioTransport --> FilesystemMCP
    SSETransport --> BraveSearchMCP
    SSETransport --> CustomMCP
    MCPClientMgr --> UnifiedToolReg
```

### Architecture Principles for MCP:
1. **MCP is an Integration Protocol:** MCP provides tool and resource discovery via JSON-RPC 2.0. It is **not** an intelligence brain or security arbiter.
2. **Untrusted Admission:** All tools exposed by MCP servers are treated as untrusted until validated against FUSION's Safety Categories (A, B, C). Destructive actions (e.g. deleting a repo or writing to disk) require mandatory user confirmation.
3. **Configuration:** Registered in `storage_root/mcp_servers.json`.

---

## 16. Durable Automation & Reminder Runtime Architecture

```mermaid
stateDiagram-v2
    [*] --> Scheduled: Created in SQLite (due_at set)
    Scheduled --> Polled: Cron Daemon checks every 10s
    Polled --> Scheduled: due_at > current_time
    Polled --> Triggered: current_time >= due_at
    Triggered --> Dispatched: Send WebSocket Notification + Audio Alert
    Dispatched --> Executing: If associated with automated DAG workflow
    Executing --> Completed: Successful execution
    Executing --> Failed: Execution error
    Dispatched --> Completed: Simple Reminder acknowledged
    Completed --> [*]
    Failed --> Retrying: Idempotent Retry Loop
    Retrying --> Executing
```

### Core Components:
1. **`BackgroundSchedulerDaemon`:** Lightweight thread running within FastAPI lifespan, querying SQLite every 10 seconds:
   ```sql
   SELECT * FROM productivity_items WHERE type = 'reminder' AND is_completed = FALSE AND due_at <= CURRENT_TIMESTAMP;
   ```
2. **WebSocket Notification Bus:** Emits instant alerts to the active frontend HUD.
3. **Cross-Session Durability:** Because state lives in SQLite, closing and reopening FUSION-AI preserves all future and overdue alerts.

---

## 17. Cross-Device Portability Architecture

```mermaid
graph TD
    subgraph SharedCore ["Sovereign Portable Core (Platform-Agnostic)"]
        Orchestrator["MasterAICommander"]
        MemoryCore["Memory & Context Vault"]
        SecurityCore["Guardrails & Authorization"]
        ToolCatalog["ToolRegistry Specifications"]
    end

    subgraph PlatformAdapters ["Platform-Specific Execution Adapters"]
        WinAdapter["Windows Adapter (WinSta0 / Win32 / Winget)"]
        AndroidAdapter["Android Adapter (ADB / Companion App)"]
        WebAdapter["Web / Browser Adapter (REST & WebSocket)"]
        MacAdapter["Future macOS Adapter (AppleScript / Shortcuts)"]
        LinuxAdapter["Future Linux Adapter (D-Bus / X11 / Wayland)"]
    end

    Orchestrator --> WinAdapter
    Orchestrator --> AndroidAdapter
    Orchestrator --> WebAdapter
    Orchestrator -.-> MacAdapter
    Orchestrator -.-> LinuxAdapter
```

---

## 18. Error Detection, Self-Healing & Recovery Flow

```mermaid
flowchart TD
    A[Step Execution Fails] --> B{Is Tool Category C?}
    B -- Yes (Destructive) --> C[Halt Immediately: Do NOT Retry]
    C --> D[Log Failure to Audit & Return Error to User]
    
    B -- No (Reversible/Read) --> E{Is Failure Transient?}
    E -- No (e.g. App Not Installed) --> F[Inspect Discovery / Propose Alternative]
    F --> G[Suggest Winget Install or Disambiguate]
    
    E -- Yes (e.g. Window Activation Race / Net Timeout) --> H{Retry Count < 2?}
    H -- Yes --> I[Wait Jitter Interval & Re-verify State]
    I --> J[Re-attempt Execution Adapter]
    J --> K{Did Retry Succeed?}
    K -- Yes --> L[Resume DAG Execution]
    K -- No --> D
    H -- No --> D
```

---

## 19. Technology Comparison & Stack Selection

| Domain | Option A | Option B | Option C | Recommended | Reason |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Free Cloud LLM** | Google Gemini 1.5 Flash | Groq Llama-3.3-70B | Cerebras Llama-3.1-8B | **Gemini Flash + Groq** | Gemini has 15 RPM free, 1M context, native tools. Groq provides 150ms sub-second response. |
| **Vector DB** | `sqlite-vec` (In-process) | ChromaDB (Separate service) | FAISS (In-memory) | **`sqlite-vec`** | Zero additional processes, zero network latency, resides inside existing SQLite file. |
| **Local LLM** | Ollama CLI / Server | Llama.cpp Python | Transformers | **Ollama** | Easiest user setup, standard REST API, broad model library. |
| **Scheduler** | In-Process Asyncio Daemon | Celery + Redis | APScheduler | **In-Process Asyncio Daemon** | Zero Redis dependency, completely self-contained, backed directly by SQLite. |
| **Browser Control** | Playwright Python | Selenium | Raw CDP WebSockets | **Playwright Python** | Headless and visible, fast, async-native, cross-browser support. |
| **MCP Client** | Official `mcp` Python SDK | Custom JSON-RPC Client | LangChain MCP Adapter | **Official `mcp` SDK** | Reference implementation adhering strictly to standard specification. |

---

## 20. Comprehensive Risk Register

| Risk | Severity | Evidence | Impact | Mitigation | Priority |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **External API Rate Limits** | **HIGH** | OpenAI returned HTTP 429 quota exhaustion. | Free-form reasoning halts if relying solely on one provider. | Implement multi-provider gateway (Gemini + Groq + Cerebras + Local Heuristic fallback). | **P0** |
| **Local Guest Mode Privilege Escalation** | **MEDIUM** | `backend/api/auth.py` grants admin role to loopback requests without password. | Malicious local apps could invoke admin APIs. | Require local session token authentication via persistent `.fusion_secret`. | **P1** |
| **Destructive Command Injection via LLM** | **CRITICAL** | Cloud LLMs can hallucinate malicious arguments (`rmdir /s`, `del`). | Potential file loss or operating system corruption. | ToolRegistry strictly validates against allowlists; Category C actions require manual UI confirmation. | **P0** |
| **Missing Windows UWP Calculator** | **LOW** | `calc.exe` exits with code 1 on hosts without UWP package. | Tests or launch requests fail. | Graceful fallback to legacy calc or alternative desktop tools. | **P2** |
| **Memory Pollution & Prompt Degradation** | **MEDIUM** | Indiscriminate storage of every conversation turn in vector store. | Assistant gets confused by outdated or irrelevant facts. | Implement 5-layer memory scoring, category tagging, and explicit user memory deletion. | **P1** |

---

## 21. Phased Implementation Roadmap

```mermaid
gantt
    title FUSION-AI Master Implementation Roadmap
    dateFormat  YYYY-MM-DD
    section Foundations
    Phase 0 Audit & Blueprint          :done,    p0, 2026-11-08, 1d
    Phase 1 Security & Persistence     :active,  p1, after p0, 2d
    section Intelligence
    Phase 2 Provider-Independent LLM   :         p2, after p1, 3d
    Phase 3 Vector Memory & Context    :         p3, after p2, 3d
    section Automation & Tools
    Phase 4 Intent & Natural Language  :         p4, after p3, 2d
    Phase 5 Durable Reminders & Tasks  :         p5, after p4, 2d
    Phase 6 MCP Client & Tools Engine  :         p6, after p5, 3d
    section Cross-Platform & Voice
    Phase 7 Voice & Multilingual Audio :         p7, after p6, 2d
    Phase 8 Cross-Device Adapters      :         p8, after p7, 3d
```

### Phase 0 — Existing System Audit & Complete Architecture Blueprint *(COMPLETED)*
- **Objective:** Establish verified baseline, inventory all subsystems, uncover latent gaps, and design complete target architecture.
- **Deliverable:** This comprehensive blueprint document and artifact.

### Phase 1 — Security, Persistence & Contract Foundations
- **Objective:** Harden loopback authentication, implement schema migration versioning in SQLite, and formalize typed Pydantic contracts across all subsystems.
- **Affected Files:** `backend/api/auth.py`, `backend/core/database/schema.py`, `backend/core/config.py`.
- **Definition of Done:** Zero unauthenticated admin bypasses; database versioning tracked via `PRAGMA user_version`.

### Phase 2 — Provider-Independent AI Gateway (Zero-Cost Focus)
- **Objective:** Integrate Google Gemini 1.5 Flash (15 RPM free) and Groq Cloud (LPU ultra-fast free tier) into `UnifiedModelGateway` with zero paid spend guarantee.
- **Affected Files:** `backend/core/llm/provider.py`, `backend/core/llm/gemini_provider.py`, `backend/core/llm/groq_provider.py`.
- **Definition of Done:** Assistant reasons and plans tasks via free-tier cloud models with automatic fallback to `BuiltinHeuristicEngine`.

### Phase 3 — Semantic Vector Memory & Context Engine
- **Objective:** Integrate `sqlite-vec` in-process vector store with local 384-d embedding pipeline for semantic memory retrieval.
- **Affected Files:** `backend/core/specialists/memory.py`, `backend/core/database/schema.py`.
- **Definition of Done:** Semantic recall finds relevant user preferences without requiring exact keyword matching.

### Phase 4 — Natural Language Understanding & Reference Resolution
- **Objective:** Deepen multi-turn dialogue context retention, ambiguous entity clarification, and multilingual intent classification.
- **Affected Files:** `backend/core/commander/response_formatter.py`, `backend/core/commander/commander.py`.
- **Definition of Done:** Natural dialogue and pronoun resolution across complex multi-step workflows.

### Phase 5 — Durable Automation & Background Scheduler Runtime
- **Objective:** Build background asyncio scheduler daemon that reliably triggers reminders, tasks, and Watch-Me macros on time, surviving restarts.
- **Affected Files:** `backend/core/automation/scheduler.py`, `backend/server.py`, `backend/api/productivity.py`.
- **Definition of Done:** Reminders trigger live desktop notifications at their exact due timestamp after server restart.

### Phase 6 — Model Context Protocol (MCP) Client Engine
- **Objective:** Implement MCP client architecture (JSON-RPC 2.0 stdio/SSE) allowing dynamic registration of third-party tools into `ToolRegistry`.
- **Affected Files:** `backend/core/mcp/client.py`, `backend/core/commander/tools.py`.
- **Definition of Done:** FUSION-AI discovers and executes tools from a running MCP server with safety category gating.

### Phase 7 — Voice, Audio & Multilingual System
- **Objective:** Integrate local streaming speech-to-text, low-latency wake-word detection ("Hey Fusion"), and fluent trilingual TTS.
- **Affected Files:** `backend/core/voice/`, `frontend/lib/audio/`.
- **Definition of Done:** Hands-free voice activation and spoken interaction in English, Marathi, and Hindi.

### Phase 8 — Cross-Device Adapters (Android & Future Portability)
- **Objective:** Formalize platform adapter abstractions, decoupling Windows Win32 code from shared business logic; harden Android wireless pairing.
- **Affected Files:** `backend/core/device/`, `backend/core/companion/`.
- **Definition of Done:** Shared core operates cleanly on non-Windows test environments via mock adapters.

---

## 22. Testing & Quality Assurance Framework

FUSION-AI mandates a strict evidence-based quality gate. No phase can be marked complete without executing automated tests:

```
[Quality Gate Pipeline]
  ├── 1. Static Typing & Linting (MyPy / ESLint)
  ├── 2. Security & Guardrail Verification (Path traversal, Metacharacters, E-Stop)
  ├── 3. Unit & Specialist Contract Tests
  ├── 4. Integration Tests (ToolRegistry + Gateway + Database)
  ├── 5. E2E Desktop & Cockpit Tests (FastAPI + Next.js via Chrome DevTools MCP)
  └── 6. Regression Protection (All 156 existing tests must remain 100% passing)
```

**Non-Negotiable Quality Rules:**
- Zero critical security vulnerabilities.
- Zero unauthorized Category C executions.
- Zero false success reports (visible window verification required for desktop launches).
- Zero paid API calls without explicit user consent.

---

## 23. Recommended Next Implementation Phase

**RECOMMENDED IMMEDIATE ACTION: Phase 1 — Security, Persistence & Contract Foundations.**

### Scope of Phase 1:
1. **Loopback Auth Hardening:** Eliminate automatic unauthenticated admin access in `backend/api/auth.py` by requiring session tokens generated from `.fusion_secret`.
2. **Database Migration Infrastructure:** Add SQLite schema version tracking and an automated forward migration framework to `backend/core/database/`.
3. **Pydantic Contract Formalization:** Unify request/response types across all API routers and Commander specialists.

*(Awaiting user review and explicit approval before initiating Phase 1 implementation.)*
