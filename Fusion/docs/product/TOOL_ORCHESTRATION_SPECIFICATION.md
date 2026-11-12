# FUSION-AI — SPECIALIST AGENTS & TOOL ORCHESTRATION SPECIFICATION

**Document ID:** `FUSION-SPEC-TLS-05`  
**Date:** 2026-11-08  
**Component:** AI Commander, Specialist Workforce & Validated Tool Registry  
**Status:** SPECIFIED & IMPLEMENTED  

---

## 1. Executive Summary

FUSION-AI decouples cognitive reasoning from physical operating system execution. External models (including OpenAI `gpt-4o-mini`) are strictly prohibited from executing arbitrary shell strings or system calls. Instead, the assistant employs a typed, validated **FUSION Tool Registry** governed by the **Master AI Commander**, enforcing security allowlists, path-traversal sandboxes, and confirmation interlocks.

---

## 2. Master AI Commander Decision Loop

```mermaid
flowchart TD
    UserQuery([User Voice / Text Request]) --> Step1[1. Intent Decomposition & Classification]
    Step1 --> Step2{Conversational or Action?}
    
    Step2 -- Conversational --> DirectReply[Direct Spoken / Text Response]
    Step2 -- Action --> Step3[2. Specialist Selection & DAG Planning]
    
    Step3 --> Step4[3. Tool Schema & Parameter Validation]
    Step4 --> Step5{Action Consequential / High Risk?}
    
    Step5 -- Yes --> ConfirmGate[4. Operator Confirmation Gate]
    ConfirmGate -- Denied / Cancelled --> AbortTask[Operation Aborted Safely]
    ConfirmGate -- Approved --> Step6[5. Execution via Sandboxed Specialist]
    
    Step5 -- No --> Step6
    
    Step6 --> Step7[6. Quality Verification Specialist Check]
    Step7 --> Step8[7. Cryptographic HMAC-SHA256 Audit Log]
    Step8 --> FinalFeedback[Audio / UI Execution Result]
```

---

## 3. Validated Tool Registry Specification

Every registered FUSION tool complies with a strict structural contract:

```typescript
interface FusionToolDefinition {
  name: string;
  description: string;
  specialist: string;
  category: "system" | "productivity" | "android" | "research" | "memory";
  parameters: Record<string, any>; // JSON Schema v7
  requires_confirmation: boolean;
  permission_scope: string;
}
```

### Approved FUSION Tools Inventory

| Tool Identifier | Specialist Handler | Operational Goal | Confirmation Required? | Allowlist / Security Guard |
| :--- | :--- | :--- | :---: | :--- |
| **`open_app`** | `SystemAutomationSpecialist` | Launches approved desktop application by name or executable. | **No** | Verified against `ALLOWED_SYSTEM_APPS` registry. |
| **`check_app`** | `SystemAutomationSpecialist` | Audits whether a software package is present on the PC. | **No** | Read-only discovery across Start Menu & Registry. |
| **`close_app`** | `SystemAutomationSpecialist` | Safely terminates a running process. | **Yes** | Confirmation interlock; never kills system processes. |
| **`get_windows_status`** | `SystemAutomationSpecialist` | Retrieves live CPU, RAM, disk, and uptime telemetry. | **No** | Read-only host metrics via `psutil`. |
| **`create_reminder`** | `ProductivitySpecialist` | Schedules a personal agenda reminder or alarm. | **No** | SQLite parameterized insert into `productivity_items`. |
| **`create_note`** | `ProductivitySpecialist` | Saves a quick note in the user's personal vault. | **No** | SQLite parameterized insert into personal vault. |
| **`get_daily_briefing`** | `ProductivitySpecialist` | Synthesizes current date, weather, and pending tasks. | **No** | Read-only aggregate database query. |
| **`search_memory`** | `MemorySpecialist` | Queries past conversation history and user preferences. | **No** | Scoped strictly to authenticated `user_id`. |
| **`send_mobile_sms`** | `AndroidBridgeSpecialist` | Dispatches an outbound SMS message via paired phone. | **Yes** | Operator must confirm recipient and text body. |
| **`compare_products`** | `ResearchComparisonSpecialist`| Analyzes features, pricing, and pros/cons. | **No** | Sandboxed data synthesis. |

---

## 4. Execution Sandbox & Security Interlock

1. **Denial by Default:** Any tool invocation requesting an unlisted executable, an absolute path outside the user-designated storage root, or arbitrary cmd/powershell execution is immediately rejected with a `SecurityViolation` exception.
2. **Emergency Stop Override:** If the hardware interlock is engaged (`is_emergency_stop_active() == True`), all tool execution loops halt immediately across all specialists.
3. **Immutable Auditing:** Every tool dispatch generates an append-only audit event in the `audit_logs` table containing the user identifier, action name, execution parameters, status, and HMAC-SHA256 signature chained to the previous ledger entry.

