# FUSION-AI — CONTEXT & MEMORY ARCHITECTURE SPECIFICATION

**Document ID:** `FUSION-SPEC-MEM-04`  
**Date:** 2026-11-08  
**Component:** Personal Context Engine, Reference Resolution & SQLite WAL Vault  
**Status:** SPECIFIED & IMPLEMENTED  

---

## 1. Executive Summary

FUSION-AI implements a permission-controlled, multi-layered memory system that enables natural, human-like conversations. The assistant remembers conversational context across turns, resolves implicit references ("that app", "the previous task", "continue where we stopped"), maintains user-saved preferences, and prevents unauthorized transmission of sensitive personal data to external cloud providers.

---

## 2. Multi-Tier Memory Hierarchy

```mermaid
flowchart TD
    subgraph Layer1 [Tier 1: Ephemeral Working Context]
        ActiveTurn[Current Speech / Text Query]
        TurnHistory[Last 8 Conversational Turns Buffer]
        ActiveEntities[Recently Referenced Apps & Files]
    end

    subgraph Layer2 [Tier 2: Transactional SQLite WAL Vault]
        Conversations[conversations & conversation_messages]
        Productivity[productivity_items: tasks, reminders, notes]
        Memories[memories: explicit user facts & preferences]
        Telemetry[windows_telemetry & system status cache]
    end

    subgraph Layer3 [Tier 3: Audit & Integrity Ledger]
        AuditChains[audit_logs with HMAC-SHA256 Chaining]
        SpendingHistory[openai_usage with Request IDs]
    end

    ActiveTurn --> TurnHistory
    TurnHistory --> Coreference[Reference Resolution Engine]
    Coreference --> Conversations
    Conversations --> Memories
    Memories --> AuditChains
```

---

## 3. Reference Resolution Engine (Coreference Disambiguation)

### 3.1 Resolving Deictic Pronouns & Follow-Ups
Users communicate naturally without repeating every entity name:
- **Case 1: Sequential Application Targeting**
  - *User:* "Open Chrome."
  - *FUSION:* "Chrome is open."
  - *User:* "Search for Python tutorials."
  - *Resolution:* FUSION inspects the immediate conversation history, identifies `Chrome` as the active target entity, and routes the search action directly to Chrome without asking "Which application?".
- **Case 2: Productivity Continuation**
  - *User:* "Remind me tomorrow at 8 AM to study."
  - *FUSION:* "Reminder set: 'study' on tomorrow at 8 AM."
  - *User:* "Move that to Friday."
  - *Resolution:* The pronoun "that" resolves to the most recent uncompleted reminder (`prod_...`) in `productivity_items`, updating its scheduled `due_at` date.
- **Case 3: Explanatory & Content Modification**
  - *User:* "Explain quantum computing."
  - *FUSION:* [Delivers comprehensive explanation]
  - *User:* "Make it shorter."
  - *Resolution:* FUSION injects the previous assistant response into the context window with the modifier instruction "Provide a concise 2-sentence summary of the preceding answer."

### 3.2 Context Buffer Size & Token Economics
- To balance cognitive coherence with OpenAI token allowances, the conversation context window is capped at the **most recent 8 conversational turns**.
- System instructions explicitly direct the model to prioritize the user's ongoing goal and resolve references before generating action proposals.

---

## 4. Privacy Boundaries & User Vault Sovereignty

1. **Local Source of Truth:**
   All personal memories, agendas, tasks, and notes are stored exclusively in the user-selected SQLite vault (`DATA_DIR / fusion.db`).
2. **Selective Context Injection:**
   When invoking OpenAI, FUSION queries the local database for only the **top 6 relevant memories** associated with the authorized user session. Raw user files, full database tables, and unreferenced personal logs are never transmitted.
3. **Auditability & User Deletion Rights:**
   - Users can inspect all saved memories in the `MemoryPanel` UI.
   - Deletions are instantaneous and cascade across foreign keys (`ON DELETE CASCADE`).
   - Every database modification appends an immutable HMAC-SHA256 digest to the audit log.

