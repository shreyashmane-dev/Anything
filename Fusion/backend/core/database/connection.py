"""
FUSION-AI — Database Connection Manager
Thread-safe SQLite connection factory with WAL mode, foreign keys, and dictionary rows.
"""

from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Any
import sqlite3
import os

from backend.core.storage.manager import get_storage_manager
from backend.core.database.schema import SCHEMA_SQL


def _robust_convert_timestamp(val: bytes) -> str:
    """Robust timestamp converter that gracefully handles both ISO8601 'T' and standard SQL formats."""
    return val.decode("utf-8")


sqlite3.register_converter("timestamp", _robust_convert_timestamp)
sqlite3.register_converter("TIMESTAMP", _robust_convert_timestamp)


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Returns an optimized SQLite connection with WAL mode and foreign keys enabled."""
    target_path = Path(db_path) if db_path else get_storage_manager().database_path
    target_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        str(target_path),
        timeout=10.0,
        detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def get_db(db_path: Path | str | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding a transactional SQLite connection."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _migrate_user_settings_columns(conn: sqlite3.Connection) -> None:
    """Migrates any missing voice and multilingual columns into existing user_settings table."""
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(user_settings)")
        existing_cols = {row["name"] for row in cursor.fetchall()}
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
                cursor.execute(f"ALTER TABLE user_settings ADD COLUMN {col_name} {col_def}")
    except Exception:
        pass


def _migrate_language_constraints(conn: sqlite3.Connection) -> None:
    """Migrates task_executions and messages tables to allow 'hi' (Hindi) in language CHECK constraints."""
    try:
        cursor = conn.cursor()
        row = cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='task_executions'").fetchone()
        if row and row["sql"] and "'hi'" not in row["sql"]:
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
        if row_m and row_m["sql"] and "'hi'" not in row_m["sql"]:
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
    except Exception as e:
        pass


def init_db(db_path: Path | str | None = None) -> None:
    """Initializes and forward-migrates the database schema using PRAGMA user_version."""
    from backend.core.database.migrations import run_migrations
    target_path = Path(db_path) if db_path else get_storage_manager().database_path
    run_migrations(target_path)

