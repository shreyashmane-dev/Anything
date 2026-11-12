"""
FUSION-AI — Version-Controlled SQLite Database Migration System
Implements reliable forward-only schema migrations using PRAGMA user_version,
pre-migration automated backups, integrity checks, and zero-data-loss upgrades.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional, Tuple
import logging
import sqlite3
import time

from backend.core.database.schema import SCHEMA_SQL
from backend.core.storage.manager import get_storage_manager

logger = logging.getLogger("fusion.database.migrations")

CURRENT_SCHEMA_VERSION = 12


class MigrationError(Exception):
    """Raised when a database migration fails."""
    pass


class DatabaseCorruptionError(Exception):
    """Raised when SQLite PRAGMA integrity_check fails."""
    pass


@dataclass(frozen=True)
class Migration:
    version: int
    description: str
    apply: Callable[[sqlite3.Connection], None]


@dataclass
class MigrationResult:
    initial_version: int
    final_version: int
    migrations_applied: List[int]
    backup_path: Optional[Path] = None
    success: bool = True
    error: Optional[str] = None


def get_user_version(conn: sqlite3.Connection) -> int:
    """Reads the current schema version from SQLite PRAGMA user_version."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA user_version;")
    row = cursor.fetchone()
    return int(row[0]) if row else 0


def set_user_version(conn: sqlite3.Connection, version: int) -> None:
    """Atomically updates the schema version in SQLite PRAGMA user_version."""
    conn.execute(f"PRAGMA user_version = {int(version)};")


def verify_integrity(conn: sqlite3.Connection) -> None:
    """Runs PRAGMA integrity_check and raises DatabaseCorruptionError if corrupt."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA integrity_check;")
    rows = cursor.fetchall()
    if not rows or rows[0][0] != "ok":
        error_msg = "; ".join([r[0] for r in rows]) if rows else "Unknown integrity failure"
        raise DatabaseCorruptionError(f"Database integrity check failed: {error_msg}")


def create_pre_migration_backup(conn: sqlite3.Connection, current_version: int) -> Path:
    """
    Creates an atomic pre-migration backup using SQLite's Online Backup API.
    Saves to the authoritative storage manager's backups directory.
    """
    storage = get_storage_manager()
    backups_dir = storage.backups_dir
    backups_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
    backup_file = backups_dir / f"fusion_db_pre_mig_v{current_version}_{timestamp}.sqlite3"

    # Ensure pending WAL writes are checkpointed
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    except Exception:
        pass

    dest_conn = sqlite3.connect(str(backup_file))
    try:
        conn.backup(dest_conn)
    finally:
        dest_conn.close()

    # Verify backup integrity
    verify_conn = sqlite3.connect(str(backup_file))
    try:
        verify_integrity(verify_conn)
    finally:
        verify_conn.close()

    logger.info(f"Created pre-migration backup at {backup_file}")
    return backup_file


# ── MIGRATION STEP DEFINITIONS ───────────────────────────────────────

def _migration_1_base_schema(conn: sqlite3.Connection) -> None:
    """Migration 1: Ensure complete baseline schema and standard users exist."""
    conn.executescript(SCHEMA_SQL)
    # Ensure default users exist
    from backend.core.security.auth import hash_password
    conn.execute(
        """
        INSERT OR IGNORE INTO users (id, email, password_hash, role)
        VALUES 
            ('local_guest', 'commander@fusion.local', 'disabled_local_guest_auth', 'admin'),
            ('commander', 'commander@fusion.ai', 'disabled_local_guest_auth', 'admin'),
            ('usr_commander_seed', 'commander@fusion.local', ?, 'admin')
        """,
        (hash_password("FusionCommander2026!"),),
    )


def _migration_2_multilingual_and_voice_settings(conn: sqlite3.Connection) -> None:
    """Migration 2: Ensure all multilingual voice settings columns and constraints exist."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(user_settings);")
    existing_cols = {row["name"] if isinstance(row, sqlite3.Row) else row[1] for row in cursor.fetchall()}

    new_cols = {
        "voice_activation_mode": "TEXT DEFAULT 'ptt'",
        "wake_phrase": "TEXT DEFAULT 'Hey Fusion'",
        "auto_interrupt": "BOOLEAN DEFAULT TRUE",
        "voice_recognition_locale": "TEXT DEFAULT 'en-IN'",
        "language_detection_mode": "TEXT DEFAULT 'auto'",
        "output_language": "TEXT DEFAULT 'en'",
        "tts_voice": "TEXT DEFAULT 'default'",
        "tts_speed": "REAL DEFAULT 1.0",
        "tts_pitch": "REAL DEFAULT 1.0",
        "openai_enabled": "BOOLEAN DEFAULT FALSE",
        "openai_model": "TEXT DEFAULT 'gpt-4o-mini'",
        "openai_monthly_allowance_inr": "REAL DEFAULT 0.0",
        "openai_warning_threshold": "REAL DEFAULT 0.8",
        "openai_usd_to_inr_rate": "REAL DEFAULT 87.0",
    }
    for col_name, col_def in new_cols.items():
        if col_name not in existing_cols:
            cursor.execute(f"ALTER TABLE user_settings ADD COLUMN {col_name} {col_def};")

    # Migrate task_executions and messages constraints for 'hi' language if legacy constraint exists
    row = cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='task_executions'").fetchone()
    table_sql = (row["sql"] if isinstance(row, sqlite3.Row) else row[0]) if row else ""
    if table_sql and "'hi'" not in table_sql:
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS task_executions_migrated (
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
        """)
        conn.execute("INSERT INTO task_executions_migrated SELECT * FROM task_executions;")
        conn.execute("DROP TABLE task_executions;")
        conn.execute("ALTER TABLE task_executions_migrated RENAME TO task_executions;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user ON task_executions(user_id);")
        conn.execute("PRAGMA foreign_keys = ON;")

    row_m = cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='messages'").fetchone()
    table_m_sql = (row_m["sql"] if isinstance(row_m, sqlite3.Row) else row_m[0]) if row_m else ""
    if table_m_sql and "'hi'" not in table_m_sql:
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages_migrated (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                sender TEXT CHECK(sender IN ('user', 'assistant', 'system')) NOT NULL,
                language TEXT CHECK(language IN ('en', 'mr', 'hi')) DEFAULT 'en',
                content TEXT NOT NULL,
                context_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.execute("INSERT INTO messages_migrated SELECT * FROM messages;")
        conn.execute("DROP TABLE messages;")
        conn.execute("ALTER TABLE messages_migrated RENAME TO messages;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);")
        conn.execute("PRAGMA foreign_keys = ON;")


def _migration_3_discovered_apps_schema(conn: sqlite3.Connection) -> None:
    """Migration 3: Ensure discovered_apps application inventory table and indexes exist."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS discovered_apps (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            executable TEXT NOT NULL,
            launch_method TEXT NOT NULL,
            publisher TEXT,
            version TEXT,
            source TEXT,
            category TEXT,
            aliases TEXT,
            arguments TEXT DEFAULT '',
            working_dir TEXT DEFAULT '',
            is_available INTEGER DEFAULT 1,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_discovered_apps_name ON discovered_apps(name);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_discovered_apps_cat ON discovered_apps(category);")


def _migration_4_auth_indexes_and_seed(conn: sqlite3.Connection) -> None:
    """Migration 4: Add session expiration indexing and seed authoritative owner user."""
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);")
    # Verify authoritative owner exists
    cursor = conn.cursor()
    row = cursor.execute("SELECT id FROM users WHERE id = 'usr_commander_seed'").fetchone()
    if not row:
        from backend.core.security.auth import hash_password
        conn.execute(
            """
            INSERT OR REPLACE INTO users (id, email, password_hash, role)
            VALUES ('usr_commander_seed', 'commander@fusion.local', ?, 'admin')
            """,
            (hash_password("FusionCommander2026!"),),
        )


def _migration_5_context_and_memory_engine(conn: sqlite3.Connection) -> None:
    """Migration 5: Context Engine, Memory & Retrieval Foundations schema."""
    cursor = conn.cursor()

    # 1. Inspect existing memories table structure
    cursor.execute("PRAGMA table_info(memories);")
    existing_cols = {row["name"] if isinstance(row, sqlite3.Row) else row[1] for row in cursor.fetchall()}

    # Create memories_migrated with all columns, new category check constraint, foreign keys
    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memories_migrated (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT CHECK(category IN ('personal', 'preference', 'fact', 'context', 'task', 'project', 'general')) DEFAULT 'general',
            privacy TEXT CHECK(privacy IN ('private', 'shared', 'sensitive', 'public')) DEFAULT 'private',
            source TEXT DEFAULT 'explicit_user',
            confidence REAL DEFAULT 1.0,
            last_accessed_at TIMESTAMP,
            expires_at TIMESTAMP,
            project_id TEXT,
            conversation_id TEXT,
            task_id TEXT,
            is_deleted BOOLEAN DEFAULT FALSE,
            metadata_json TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    tables = [r[0] for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    if "memories" in tables:
        common_cols = [c for c in [
            "id", "user_id", "title", "content", "category", "privacy",
            "source", "confidence", "last_accessed_at", "expires_at",
            "project_id", "conversation_id", "task_id", "is_deleted", "metadata_json",
            "created_at", "updated_at"
        ] if c in existing_cols]
        cols_str = ", ".join(common_cols)
        conn.execute(f"INSERT INTO memories_migrated ({cols_str}) SELECT {cols_str} FROM memories;")
        conn.execute("DROP TABLE memories;")

    conn.execute("ALTER TABLE memories_migrated RENAME TO memories;")
    conn.execute("PRAGMA foreign_keys = ON;")

    # 2. Create indexes
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_user ON memories(user_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_project ON memories(user_id, project_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_conv ON memories(user_id, conversation_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_cat ON memories(user_id, category);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_deleted ON memories(is_deleted);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_expires ON memories(expires_at);")

    # 3. Create FTS5 virtual table for keyword & BM25 ranking
    conn.execute("DROP TABLE IF EXISTS memories_fts;")
    conn.execute("""
        CREATE VIRTUAL TABLE memories_fts USING fts5(
            id UNINDEXED,
            user_id UNINDEXED,
            title,
            content,
            category UNINDEXED,
            project_id UNINDEXED,
            tokenize='unicode61 remove_diacritics 2'
        );
    """)

    # Populate FTS5 table with existing active records
    conn.execute("""
        INSERT INTO memories_fts (id, user_id, title, content, category, project_id)
        SELECT id, user_id, title, content, category, project_id FROM memories WHERE is_deleted = 0;
    """)

    # 4. Triggers to maintain memories_fts in sync
    conn.execute("DROP TRIGGER IF EXISTS memories_ai;")
    conn.execute("""
        CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
            INSERT INTO memories_fts (id, user_id, title, content, category, project_id)
            SELECT new.id, new.user_id, new.title, new.content, new.category, new.project_id
            WHERE new.is_deleted = 0;
        END;
    """)

    conn.execute("DROP TRIGGER IF EXISTS memories_ad;")
    conn.execute("""
        CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
            DELETE FROM memories_fts WHERE id = old.id;
        END;
    """)

    conn.execute("DROP TRIGGER IF EXISTS memories_au;")
    conn.execute("""
        CREATE TRIGGER memories_au AFTER UPDATE ON memories BEGIN
            DELETE FROM memories_fts WHERE id = old.id;
            INSERT INTO memories_fts (id, user_id, title, content, category, project_id)
            SELECT new.id, new.user_id, new.title, new.content, new.category, new.project_id
            WHERE new.is_deleted = 0;
        END;
    """)


def _migration_6_orchestrator_and_task_lifecycle(conn: sqlite3.Connection) -> None:
    """Migration 6: Task Lifecycle, State Machine & Orchestration schema upgrade."""
    cursor = conn.cursor()

    # 1. Upgrade task_executions with expanded status constraint and metadata columns
    cursor.execute("PRAGMA table_info(task_executions);")
    existing_task_cols = {row["name"] if isinstance(row, sqlite3.Row) else row[1] for row in cursor.fetchall()}

    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_executions_migrated (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            prompt TEXT NOT NULL,
            language TEXT CHECK(language IN ('en', 'mr', 'hi')) DEFAULT 'en',
            status TEXT CHECK(status IN (
                'received', 'authenticated', 'context_retrieved', 'understood',
                'planning', 'needs_input', 'awaiting_confirmation', 'ready',
                'running', 'executed_unverified', 'completed', 'failed',
                'cancelled', 'interrupted', 'pending'
            )) NOT NULL DEFAULT 'received',
            requires_confirmation BOOLEAN DEFAULT FALSE,
            risk_level TEXT DEFAULT 'LOW',
            intent_json TEXT DEFAULT '{}',
            plan_json TEXT DEFAULT '{}',
            conversation_id TEXT,
            project_id TEXT,
            missing_slots_json TEXT DEFAULT '[]',
            clarification_prompt TEXT,
            result_summary TEXT,
            error_message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP
        );
    """)

    tables = [r[0] for r in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    if "task_executions" in tables:
        common_cols = [c for c in [
            "id", "user_id", "prompt", "language", "status", "requires_confirmation",
            "risk_level", "intent_json", "plan_json", "conversation_id", "project_id",
            "missing_slots_json", "clarification_prompt", "result_summary", "error_message",
            "created_at", "updated_at", "completed_at"
        ] if c in existing_task_cols]
        cols_str = ", ".join(common_cols)
        conn.execute(f"INSERT INTO task_executions_migrated ({cols_str}) SELECT {cols_str} FROM task_executions;")
        conn.execute("DROP TABLE task_executions;")

    conn.execute("ALTER TABLE task_executions_migrated RENAME TO task_executions;")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_user ON task_executions(user_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON task_executions(status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_conv ON task_executions(conversation_id);")

    # 2. Upgrade task_steps with dependencies, risk level, step_id
    cursor.execute("PRAGMA table_info(task_steps);")
    existing_step_cols = {row["name"] if isinstance(row, sqlite3.Row) else row[1] for row in cursor.fetchall()}

    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_steps_migrated (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL REFERENCES task_executions(id) ON DELETE CASCADE,
            step_number INTEGER NOT NULL,
            step_id TEXT,
            specialist_name TEXT NOT NULL,
            action TEXT NOT NULL,
            parameters_json TEXT DEFAULT '{}',
            status TEXT CHECK(status IN ('pending', 'running', 'success', 'failed', 'cancelled', 'skipped')) NOT NULL DEFAULT 'pending',
            dependencies_json TEXT DEFAULT '[]',
            risk_level TEXT DEFAULT 'LOW',
            requires_confirmation BOOLEAN DEFAULT FALSE,
            output_json TEXT DEFAULT '{}',
            verified BOOLEAN DEFAULT FALSE,
            verification_notes TEXT,
            error_message TEXT,
            executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    if "task_steps" in tables:
        common_step_cols = [c for c in [
            "id", "task_id", "step_number", "step_id", "specialist_name", "action",
            "parameters_json", "status", "dependencies_json", "risk_level",
            "requires_confirmation", "output_json", "verified", "verification_notes",
            "error_message", "executed_at", "updated_at"
        ] if c in existing_step_cols]
        step_cols_str = ", ".join(common_step_cols)
        conn.execute(f"INSERT INTO task_steps_migrated ({step_cols_str}) SELECT {step_cols_str} FROM task_steps;")
        conn.execute("DROP TABLE task_steps;")

    conn.execute("ALTER TABLE task_steps_migrated RENAME TO task_steps;")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_steps_task ON task_steps(task_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_steps_status ON task_steps(status);")
    conn.execute("PRAGMA foreign_keys = ON;")


def _migration_7_tool_engine_verification_and_recovery(conn: sqlite3.Connection) -> None:
    """
    Migration 7 — Phase 6: Tool Engine, Verification and Error Recovery.
    Enriches task_steps with:
    - tool_id: identifier of registered tool
    - verification_status: VERIFIED, FAILED, UNVERIFIABLE, PARTIALLY_VERIFIED, PENDING
    - verification_evidence_json: structured observations, timestamps, and confidence
    - error_code: standardized tool error code taxonomy
    - retry_count: execution attempt counter
    - idempotency_key: token guarding against duplicate execution
    """
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(task_steps);")
    existing_step_cols = {row["name"] if isinstance(row, sqlite3.Row) else row[1] for row in cursor.fetchall()}

    columns_to_add = [
        ("tool_id", "TEXT"),
        ("verification_status", "TEXT DEFAULT 'PENDING'"),
        ("verification_evidence_json", "TEXT DEFAULT '{}'"),
        ("error_code", "TEXT"),
        ("retry_count", "INTEGER DEFAULT 0"),
        ("idempotency_key", "TEXT"),
    ]

    for col_name, col_type in columns_to_add:
        if col_name not in existing_step_cols:
            conn.execute(f"ALTER TABLE task_steps ADD COLUMN {col_name} {col_type};")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_steps_tool ON task_steps(tool_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_steps_verification ON task_steps(verification_status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_steps_idempotency ON task_steps(idempotency_key);")


def _migration_8_mcp_and_agent_execution(conn: sqlite3.Connection) -> None:
    """
    Migration 8: Model Context Protocol (MCP) and Controlled Agent Execution schema.
    Adds tables for external MCP servers, dynamic capability registration,
    audit event logging, and bounded agent executions.
    """
    conn.execute("""
    CREATE TABLE IF NOT EXISTS mcp_servers (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT DEFAULT '',
        transport_type TEXT NOT NULL CHECK(transport_type IN ('stdio', 'sse', 'http', 'custom')),
        endpoint_or_command TEXT NOT NULL,
        args_json TEXT DEFAULT '[]',
        env_json TEXT DEFAULT '{}',
        auth_type TEXT DEFAULT 'none',
        auth_secret_ref TEXT DEFAULT NULL,
        trust_status TEXT NOT NULL DEFAULT 'UNTRUSTED' CHECK(trust_status IN ('DISCOVERED', 'UNTRUSTED', 'REVIEW_REQUIRED', 'APPROVED', 'DISABLED', 'REVOKED', 'ERROR')),
        is_enabled INTEGER DEFAULT 1,
        permission_policy_json TEXT DEFAULT '{}',
        last_connected_at TIMESTAMP DEFAULT NULL,
        health_status TEXT DEFAULT 'disconnected',
        error_message TEXT DEFAULT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        created_by TEXT NOT NULL DEFAULT 'local_user'
    );
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS mcp_capabilities (
        id TEXT PRIMARY KEY,
        server_id TEXT NOT NULL REFERENCES mcp_servers(id) ON DELETE CASCADE,
        capability_type TEXT NOT NULL CHECK(capability_type IN ('tool', 'resource', 'prompt')),
        name TEXT NOT NULL,
        original_name TEXT NOT NULL,
        description TEXT DEFAULT '',
        schema_json TEXT DEFAULT '{}',
        risk_level TEXT NOT NULL DEFAULT 'LOW' CHECK(risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
        requires_confirmation INTEGER DEFAULT 0,
        is_enabled INTEGER DEFAULT 1,
        discovered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(server_id, capability_type, name)
    );
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS mcp_audit_logs (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        server_id TEXT NOT NULL,
        tool_id TEXT DEFAULT NULL,
        event_type TEXT NOT NULL,
        risk_level TEXT DEFAULT 'LOW',
        details_json TEXT DEFAULT '{}',
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS controlled_agent_executions (
        id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        objective TEXT NOT NULL,
        allowed_tools_json TEXT DEFAULT '[]',
        allowed_servers_json TEXT DEFAULT '[]',
        max_steps INTEGER DEFAULT 10,
        max_tool_calls INTEGER DEFAULT 15,
        max_duration_seconds INTEGER DEFAULT 60,
        step_count INTEGER DEFAULT 0,
        tool_call_count INTEGER DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT')),
        output_json TEXT DEFAULT '{}',
        evidence_json TEXT DEFAULT '[]',
        error_message TEXT DEFAULT NULL,
        started_at TIMESTAMP DEFAULT NULL,
        completed_at TIMESTAMP DEFAULT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.execute("CREATE INDEX IF NOT EXISTS idx_mcp_servers_trust ON mcp_servers(trust_status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mcp_capabilities_server ON mcp_capabilities(server_id, capability_type);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mcp_audit_server ON mcp_audit_logs(server_id, timestamp);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_executions_task ON controlled_agent_executions(task_id, user_id);")


def _ensure_devices_table_unconstrained(conn: sqlite3.Connection) -> None:
    """
    Upgrades legacy devices table constraint CHECK(device_type IN ('android', 'windows', 'browser'))
    to allow unconstrained cross-device form factors (desktop, laptop, mobile, tablet, linux, macos, etc.).
    """
    cursor = conn.cursor()
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='devices';")
    devices_row = cursor.fetchone()
    devices_sql = devices_row[0] if devices_row else ""
    if "CHECK(device_type IN ('android', 'windows', 'browser'))" in devices_sql:
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS devices_migrated (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                device_name TEXT NOT NULL,
                device_type TEXT NOT NULL,
                public_key TEXT,
                paired_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT TRUE,
                platform_name TEXT DEFAULT 'unknown',
                capabilities_json TEXT DEFAULT '[]',
                client_version TEXT DEFAULT '4.0.0',
                ip_address TEXT DEFAULT NULL,
                user_agent TEXT DEFAULT NULL
            );
        """)
        conn.execute("""
            INSERT INTO devices_migrated (
                id, user_id, device_name, device_type, public_key, paired_at, last_seen, is_active,
                platform_name, capabilities_json, client_version, ip_address, user_agent
            ) SELECT
                id, user_id, device_name, device_type, public_key, paired_at, last_seen, is_active,
                platform_name, capabilities_json, client_version, ip_address, user_agent
            FROM devices;
        """)
        conn.execute("DROP TABLE devices;")
        conn.execute("ALTER TABLE devices_migrated RENAME TO devices;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_devices_user ON devices(user_id, is_active);")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.commit()


def _migration_9_cross_device_platform(conn: sqlite3.Connection) -> None:
    """
    Phase 8: Frontend Integration & Cross-Device Architecture.
    Enhances device registry with cross-platform capability metadata,
    and establishes persistent message queue for cross-device events and telemetry.
    """
    # 1. Add platform extensions to devices table if missing
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(devices);")
    existing_cols = {row[1] for row in cursor.fetchall()}

    if "platform_name" not in existing_cols:
        conn.execute("ALTER TABLE devices ADD COLUMN platform_name TEXT DEFAULT 'unknown';")
    if "capabilities_json" not in existing_cols:
        conn.execute("ALTER TABLE devices ADD COLUMN capabilities_json TEXT DEFAULT '[]';")
    if "client_version" not in existing_cols:
        conn.execute("ALTER TABLE devices ADD COLUMN client_version TEXT DEFAULT '4.0.0';")
    if "ip_address" not in existing_cols:
        conn.execute("ALTER TABLE devices ADD COLUMN ip_address TEXT DEFAULT NULL;")
    if "user_agent" not in existing_cols:
        conn.execute("ALTER TABLE devices ADD COLUMN user_agent TEXT DEFAULT NULL;")

    # 1b. Unconstrain legacy device_type check constraint
    _ensure_devices_table_unconstrained(conn)

    # 2. Cross-Device Message & Action Queue
    conn.execute("""
    CREATE TABLE IF NOT EXISTS cross_device_messages (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        source_device_id TEXT NOT NULL,
        target_device_id TEXT DEFAULT NULL,
        event_type TEXT NOT NULL,
        payload_json TEXT DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING', 'DELIVERED', 'EXECUTED', 'FAILED')),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        delivered_at TIMESTAMP DEFAULT NULL
    );
    """)

    # 3. Device Telemetry Cache
    conn.execute("""
    CREATE TABLE IF NOT EXISTS device_telemetry_cache (
        device_id TEXT PRIMARY KEY,
        telemetry_json TEXT NOT NULL DEFAULT '{}',
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 4. Indexes
    conn.execute("CREATE INDEX IF NOT EXISTS idx_devices_user ON devices(user_id, is_active);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cross_device_status ON cross_device_messages(user_id, status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cross_device_target ON cross_device_messages(target_device_id, status);")


def _migration_10_voice_interaction_subsystem(conn: sqlite3.Connection) -> None:
    """
    Phase 9: Voice Subsystem (STT, TTS, Wake Word, and Orchestrator Integration).
    Creates persistent audit and interaction log table for voice directives.
    """
    # 1. Voice Interaction Logs
    conn.execute("""
    CREATE TABLE IF NOT EXISTS voice_interaction_logs (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        transcript TEXT NOT NULL,
        detected_language TEXT DEFAULT 'en',
        intent_name TEXT DEFAULT NULL,
        confidence REAL DEFAULT 1.0,
        stt_provider TEXT DEFAULT 'whisper_local',
        tts_provider TEXT DEFAULT 'sapi5',
        duration_ms INTEGER DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'COMPLETED',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 2. Indexes
    conn.execute("CREATE INDEX IF NOT EXISTS idx_voice_logs_user ON voice_interaction_logs(user_id, created_at);")


def _migration_11_durable_automation_and_reminders(conn: sqlite3.Connection) -> None:
    """
    Phase 10: Durable Automation and Reminders Subsystem.
    Creates persistent tables for reminders, scheduled automations, and execution audit history.
    """
    # 1. Reminders
    conn.execute("""
    CREATE TABLE IF NOT EXISTS reminders (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        description TEXT DEFAULT '',
        scheduled_at TIMESTAMP NOT NULL,
        timezone TEXT DEFAULT 'UTC',
        recurrence_type TEXT DEFAULT 'none',
        recurrence_rule TEXT DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'PENDING',
        acknowledged_at TIMESTAMP,
        snoozed_until TIMESTAMP,
        last_triggered_at TIMESTAMP,
        next_run_at TIMESTAMP,
        locked_at TIMESTAMP,
        lock_token TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 2. Scheduled Automations
    conn.execute("""
    CREATE TABLE IF NOT EXISTS automations (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        description TEXT DEFAULT '',
        tool_name TEXT NOT NULL,
        tool_params_json TEXT DEFAULT '{}',
        schedule_type TEXT NOT NULL DEFAULT 'once',
        recurrence_rule TEXT DEFAULT '{}',
        scheduled_at TIMESTAMP,
        timezone TEXT DEFAULT 'UTC',
        next_run_at TIMESTAMP,
        status TEXT NOT NULL DEFAULT 'ACTIVE',
        requires_confirmation BOOLEAN DEFAULT FALSE,
        max_retries INTEGER DEFAULT 0,
        retry_count INTEGER DEFAULT 0,
        retry_backoff_seconds INTEGER DEFAULT 30,
        concurrency_policy TEXT DEFAULT 'FORBID_OVERLAP',
        locked_at TIMESTAMP,
        lock_token TEXT,
        last_run_at TIMESTAMP,
        last_status TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 3. Execution History & Audit Logs
    conn.execute("""
    CREATE TABLE IF NOT EXISTS automation_execution_logs (
        id TEXT PRIMARY KEY,
        item_id TEXT NOT NULL,
        execution_type TEXT NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        scheduled_time TIMESTAMP NOT NULL,
        start_time TIMESTAMP NOT NULL,
        end_time TIMESTAMP,
        status TEXT NOT NULL,
        result_json TEXT DEFAULT '{}',
        error_message TEXT,
        retry_attempt INTEGER DEFAULT 0,
        idempotency_key TEXT UNIQUE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 4. Scheduled Confirmation Tokens
    conn.execute("""
    CREATE TABLE IF NOT EXISTS scheduled_confirmation_tokens (
        token TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        automation_id TEXT NOT NULL REFERENCES automations(id) ON DELETE CASCADE,
        execution_log_id TEXT NOT NULL,
        tool_name TEXT NOT NULL,
        params_hash TEXT NOT NULL,
        expires_at TIMESTAMP NOT NULL,
        consumed INTEGER DEFAULT 0,
        consumed_at TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 5. Indexes
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reminders_user_status ON reminders(user_id, status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reminders_next_run ON reminders(next_run_at, status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_automations_user_status ON automations(user_id, status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_automations_next_run ON automations(next_run_at, status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_exec_logs_item ON automation_execution_logs(item_id, created_at);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_exec_logs_user ON automation_execution_logs(user_id, created_at);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_exec_logs_idempotency ON automation_execution_logs(idempotency_key);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sched_tokens_lookup ON scheduled_confirmation_tokens(automation_id, token, consumed);")


def _migration_12_supervisor_and_multi_agent_workflows(conn: sqlite3.Connection) -> None:
    """
    Phase 11: Supervisor and Advanced Multi-Agent Workflows.
    Creates persistent tables for supervisor workflow DAGs, subtask execution tracking,
    and structured agent coordination audit logs.
    """
    # 1. Supervisor Workflows
    conn.execute("""
    CREATE TABLE IF NOT EXISTS supervisor_workflows (
        id TEXT PRIMARY KEY,
        parent_task_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        goal TEXT NOT NULL,
        subtasks_json TEXT NOT NULL DEFAULT '[]',
        dependency_graph_json TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'PROPOSED',
        result_summary TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 2. Supervisor Subtask Executions
    conn.execute("""
    CREATE TABLE IF NOT EXISTS supervisor_subtask_executions (
        id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL REFERENCES supervisor_workflows(id) ON DELETE CASCADE,
        subtask_id TEXT NOT NULL,
        parent_task_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        specialist_id TEXT NOT NULL,
        action TEXT NOT NULL,
        parameters_json TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'PENDING',
        result_json TEXT NOT NULL DEFAULT '{}',
        evidence_json TEXT NOT NULL DEFAULT '[]',
        error_message TEXT,
        verified BOOLEAN DEFAULT FALSE,
        started_at TIMESTAMP,
        completed_at TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 3. Coordination Audit Logs
    conn.execute("""
    CREATE TABLE IF NOT EXISTS supervisor_coordination_logs (
        id TEXT PRIMARY KEY,
        workflow_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        message_payload_json TEXT NOT NULL DEFAULT '{}',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 4. Performance Indexes
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sup_wf_user ON supervisor_workflows(user_id, status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sup_wf_parent ON supervisor_workflows(parent_task_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sup_subtask_wf ON supervisor_subtask_executions(workflow_id, status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sup_subtask_spec ON supervisor_subtask_executions(specialist_id, status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sup_logs_wf ON supervisor_coordination_logs(workflow_id, created_at);")


MIGRATIONS: List[Migration] = [
    Migration(version=1, description="Base relational schema", apply=_migration_1_base_schema),
    Migration(version=2, description="Multilingual & voice settings extensions", apply=_migration_2_multilingual_and_voice_settings),
    Migration(version=3, description="Device application discovery cache table", apply=_migration_3_discovered_apps_schema),
    Migration(version=4, description="Phase 1A auth indexes and integrity enforcement", apply=_migration_4_auth_indexes_and_seed),
    Migration(version=5, description="Phase 3: Context Engine, Memory & Retrieval Foundations schema", apply=_migration_5_context_and_memory_engine),
    Migration(version=6, description="Phase 5: Orchestrator & Task Lifecycle Foundation schema", apply=_migration_6_orchestrator_and_task_lifecycle),
    Migration(version=7, description="Phase 6: Tool Engine, Verification and Error Recovery schema", apply=_migration_7_tool_engine_verification_and_recovery),
    Migration(version=8, description="Phase 7: MCP Integration and Controlled Agent Execution schema", apply=_migration_8_mcp_and_agent_execution),
    Migration(version=9, description="Phase 8: Cross-Device Platform Architecture and Device Registry schema", apply=_migration_9_cross_device_platform),
    Migration(version=10, description="Phase 9: Voice interaction subsystem and audit logs schema", apply=_migration_10_voice_interaction_subsystem),
    Migration(version=11, description="Phase 10: Durable automation, reminders, and execution history schema", apply=_migration_11_durable_automation_and_reminders),
    Migration(version=12, description="Phase 11: Supervisor and advanced multi-agent workflows schema", apply=_migration_12_supervisor_and_multi_agent_workflows),
]


def run_migrations(db_path: Path | str | None = None) -> MigrationResult:
    """
    Central authoritative migration runner.
    Inspects user_version, runs pre-migration backup for existing databases,
    executes pending migrations in order within transactions, and verifies integrity.
    """
    target_path = Path(db_path) if db_path else get_storage_manager().database_path
    target_path.parent.mkdir(parents=True, exist_ok=True)
    is_fresh_db = not target_path.exists() or target_path.stat().st_size == 0

    conn = sqlite3.connect(
        str(target_path),
        timeout=15.0,
        detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
    )
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("PRAGMA journal_mode = WAL;")

        # 1. Read current version
        initial_version = get_user_version(conn)

        # 2. If database is already at or above target schema version, return
        if initial_version >= CURRENT_SCHEMA_VERSION:
            logger.debug(f"Database schema is up to date (version {initial_version})")
            _ensure_devices_table_unconstrained(conn)
            return MigrationResult(
                initial_version=initial_version,
                final_version=initial_version,
                migrations_applied=[],
                success=True,
            )

        # 3. For existing databases being upgraded, check integrity and create safety backup
        backup_path: Optional[Path] = None
        if not is_fresh_db:
            verify_integrity(conn)
            backup_path = create_pre_migration_backup(conn, initial_version)

        # 4. Filter and execute pending migrations in order
        pending = [m for m in MIGRATIONS if m.version > initial_version]
        applied: List[int] = []

        for mig in pending:
            logger.info(f"Applying migration {mig.version}: {mig.description}...")
            try:
                # Execute migration within an isolated transaction
                conn.execute("BEGIN IMMEDIATE;")
                mig.apply(conn)
                set_user_version(conn, mig.version)
                conn.commit()
                applied.append(mig.version)
                logger.info(f"Migration {mig.version} applied successfully.")
            except Exception as exc:
                conn.rollback()
                logger.error(f"Migration {mig.version} failed: {exc}", exc_info=True)
                raise MigrationError(f"Migration {mig.version} failed ({mig.description}): {exc}") from exc

        # 5. Post-migration integrity check
        verify_integrity(conn)
        final_version = get_user_version(conn)

        logger.info(f"Database migrations complete. Version {initial_version} -> {final_version}")
        return MigrationResult(
            initial_version=initial_version,
            final_version=final_version,
            migrations_applied=applied,
            backup_path=backup_path,
            success=True,
        )

    finally:
        conn.close()

