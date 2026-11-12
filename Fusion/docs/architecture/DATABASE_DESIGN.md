# FUSION-AI — Database Design & Storage Architecture

**Document Version:** 1.1.0  
**Storage Engine:** SQLite 3.40+ (WAL Mode enabled)  
**Location:** `<User_Selected_Storage_Directory>/database/fusion.sqlite3`  
**Central Authority:** Windows Host (Android communicates over local WebSocket/REST)  

---

## 1. Storage Principles
- **User-Selected Storage Root:** Users configure the storage directory via Settings or bootstrap pointer. The database, user documents, workflows, and backups are co-located in this directory.
- **Persistent & Isolated:** Multi-user data isolation keyed by `user_id`.
- **High Concurrency:** Configured with `PRAGMA journal_mode = WAL;`, `PRAGMA synchronous = NORMAL;`, `PRAGMA foreign_keys = ON;`, and `PRAGMA busy_timeout = 5000;`.
- **Tamper-Evident Ledger:** Audit logs use cryptographic HMAC-SHA256 hash-chaining to detect any out-of-band record tampering or deletion.
- **Migration & Backup:** Supports transactional migration with destination validation, integrity verification (`PRAGMA integrity_check`), automatic rollback, and timestamped ZIP backups.

---

## 2. Relational Schema Definition

### 2.1 Table: `users`
Stores user identity, credentials, and global system roles.
```sql
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT CHECK(role IN ('admin', 'user', 'guest')) NOT NULL DEFAULT 'user',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 2.2 Table: `sessions`
Active HMAC authenticated sessions.
```sql
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL,
    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
```

### 2.3 Table: `conversations` & `messages`
Persistent personal memory of dialogue with timestamps, language, and token stats.
```sql
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender TEXT CHECK(sender IN ('user', 'assistant', 'system')) NOT NULL,
    language TEXT CHECK(language IN ('en', 'mr')) DEFAULT 'en',
    content TEXT NOT NULL,
    context_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);
```

### 2.4 Table: `task_executions` & `task_steps`
Records AI Commander task DAGs, specialist actions, verification outcomes, and latency.
```sql
CREATE TABLE IF NOT EXISTS task_executions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    language TEXT CHECK(language IN ('en', 'mr')) DEFAULT 'en',
    status TEXT CHECK(status IN ('pending', 'running', 'completed', 'failed', 'cancelled')) NOT NULL,
    requires_confirmation BOOLEAN DEFAULT FALSE,
    result_summary TEXT,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_tasks_user ON task_executions(user_id);

CREATE TABLE IF NOT EXISTS task_steps (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES task_executions(id) ON DELETE CASCADE,
    step_number INTEGER NOT NULL,
    specialist_name TEXT NOT NULL,
    action TEXT NOT NULL,
    parameters_json TEXT,
    status TEXT CHECK(status IN ('pending', 'running', 'success', 'failed')) NOT NULL,
    output_json TEXT,
    verified BOOLEAN DEFAULT FALSE,
    verification_notes TEXT,
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_steps_task ON task_steps(task_id);
```

### 2.5 Table: `workflows` (Watch Me: Task Learning)
Stores serialized recorded user workflows for automated replay.
```sql
CREATE TABLE IF NOT EXISTS workflows (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    trigger_keyword TEXT,
    steps_json TEXT NOT NULL,
    requires_elevation BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_workflows_user ON workflows(user_id);
```

### 2.6 Table: `devices`
Paired Android and Windows companion devices.
```sql
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_name TEXT NOT NULL,
    device_type TEXT CHECK(device_type IN ('android', 'windows', 'browser')) NOT NULL,
    public_key TEXT,
    paired_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE
);
CREATE INDEX IF NOT EXISTS idx_devices_user ON devices(user_id);
```

### 2.7 Table: `productivity_items`
Reminders, scheduled tasks, notes, and briefings.
```sql
CREATE TABLE IF NOT EXISTS productivity_items (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type TEXT CHECK(type IN ('reminder', 'task', 'note', 'briefing')) NOT NULL,
    title TEXT NOT NULL,
    content TEXT,
    due_at TIMESTAMP,
    is_completed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_productivity_user ON productivity_items(user_id);
```

### 2.8 Table: `audit_logs` (Cryptographically Chained)
Tamper-evident audit ledger with HMAC-SHA256 signature chaining.
```sql
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    status TEXT CHECK(status IN ('allowed', 'denied', 'confirmed', 'failed')) NOT NULL,
    ip_address TEXT,
    details_json TEXT,
    prev_hash TEXT,
    entry_hash TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(timestamp);
```
