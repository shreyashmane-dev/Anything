"""
FUSION-AI — Database Schema & DDL
Defines multi-user isolated relational schema with WAL mode support.
"""

SCHEMA_SQL = """
-- Concurrency and integrity settings
PRAGMA foreign_keys = ON;

-- Users table
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT CHECK(role IN ('admin', 'user', 'guest')) NOT NULL DEFAULT 'user',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Active HMAC authenticated sessions
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL,
    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- Conversations and semantic dialogue memory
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
    language TEXT CHECK(language IN ('en', 'mr', 'hi')) DEFAULT 'en',
    content TEXT NOT NULL,
    context_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);

-- Task Executions (AI Commander DAG records)
CREATE TABLE IF NOT EXISTS task_executions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    language TEXT CHECK(language IN ('en', 'mr', 'hi')) DEFAULT 'en',
    status TEXT CHECK(status IN ('pending', 'running', 'completed', 'failed', 'cancelled')) NOT NULL,
    requires_confirmation BOOLEAN DEFAULT FALSE,
    result_summary TEXT,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_tasks_user ON task_executions(user_id);

-- Task Steps (Specialist Actions & Verification)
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

-- Workflows (Watch Me: Task Learning)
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

-- Devices (Android & Windows Companion pairings)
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

-- Productivity items (reminders, tasks, notes, daily briefings)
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

-- Immutable Security & Tamper-Evident Audit Logs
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

-- Persistent Personal Memories
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT CHECK(category IN ('personal', 'preference', 'fact', 'context', 'general')) DEFAULT 'general',
    privacy TEXT CHECK(privacy IN ('private', 'shared', 'sensitive')) DEFAULT 'private',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_memories_user ON memories(user_id);

-- System & Agent Notifications
CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type TEXT CHECK(type IN ('task_completed', 'task_failed', 'approval_required', 'reminder', 'device', 'security', 'system')) NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    metadata_json TEXT,
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id);

-- Structured Research Records
CREATE TABLE IF NOT EXISTS research_records (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    topic TEXT NOT NULL,
    findings_json TEXT NOT NULL,
    comparison_json TEXT,
    is_saved BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_research_user ON research_records(user_id);

-- Centralized User Settings & Preferences
CREATE TABLE IF NOT EXISTS user_settings (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    theme TEXT DEFAULT 'dark',
    language TEXT DEFAULT 'en',
    voice_rate REAL DEFAULT 1.0,
    voice_pitch REAL DEFAULT 1.0,
    ai_provider TEXT DEFAULT 'offline_fallback',
    ai_model TEXT DEFAULT 'default',
    storage_root TEXT,
    notifications_enabled BOOLEAN DEFAULT TRUE,
    sound_enabled BOOLEAN DEFAULT TRUE,
    auto_start BOOLEAN DEFAULT FALSE,
    voice_activation_mode TEXT DEFAULT 'ptt',
    wake_phrase TEXT DEFAULT 'Hey Fusion',
    auto_interrupt BOOLEAN DEFAULT TRUE,
    voice_recognition_locale TEXT DEFAULT 'en-IN',
    language_detection_mode TEXT DEFAULT 'auto',
    output_language TEXT DEFAULT 'en',
    tts_voice TEXT DEFAULT 'default',
    tts_speed REAL DEFAULT 1.0,
    tts_pitch REAL DEFAULT 1.0,
    openai_enabled BOOLEAN DEFAULT FALSE,
    openai_model TEXT DEFAULT 'gpt-4o-mini',
    openai_monthly_allowance_inr REAL DEFAULT 0.0,
    openai_warning_threshold REAL DEFAULT 0.8,
    openai_usd_to_inr_rate REAL DEFAULT 87.0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Granular Token & Spending Tracking for OpenAI Cloud Intelligence
CREATE TABLE IF NOT EXISTS openai_usage (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    request_id TEXT,
    model TEXT NOT NULL,
    prompt_tokens INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    total_tokens INTEGER DEFAULT 0,
    estimated_cost_usd REAL DEFAULT 0.0,
    estimated_cost_inr REAL DEFAULT 0.0,
    purpose TEXT DEFAULT 'chat',
    status TEXT DEFAULT 'success',
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_openai_usage_created ON openai_usage(created_at);
CREATE INDEX IF NOT EXISTS idx_openai_usage_user ON openai_usage(user_id);
"""

