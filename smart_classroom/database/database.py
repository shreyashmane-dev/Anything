"""
Database Manager for Smart Classroom Attendance System.
Handles SQLite connection, schema initialization, and transactional queries.
"""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class DatabaseManager:
    """Manages SQLite database connections and executions."""

    def __init__(self, db_path: Optional[str] = None):
        """
        Initialize the database manager with an optional custom path.
        Defaults to smart_classroom/data/attendance.db.
        """
        if db_path:
            self.db_path = Path(db_path)
        else:
            # Default to smart_classroom/data/attendance.db relative to this file
            base_dir = Path(__file__).resolve().parent.parent
            self.db_path = base_dir / "data" / "attendance.db"

        # Ensure target data directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.schema_path = Path(__file__).resolve().parent / "schema.sql"

    @contextmanager
    def get_connection(self):
        """
        Context manager for SQLite database connection.
        Enables foreign keys and returns rows as dictionaries/sqlite3.Row.
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Initialize the database using schema.sql."""
        if not self.schema_path.exists():
            raise FileNotFoundError(f"Schema file not found at: {self.schema_path}")

        with open(self.schema_path, "r", encoding="utf-8") as f:
            schema_script = f.read()

        with self.get_connection() as conn:
            conn.executescript(schema_script)

    def execute(self, query: str, params: Tuple[Any, ...] = ()) -> int:
        """Execute a query (INSERT, UPDATE, DELETE) and return affected row count."""
        with self.get_connection() as conn:
            cursor = conn.execute(query, params)
            return cursor.rowcount

    def insert(self, query: str, params: Tuple[Any, ...] = ()) -> int:
        """Execute an INSERT statement and return the inserted row id."""
        with self.get_connection() as conn:
            cursor = conn.execute(query, params)
            return cursor.lastrowid

    def fetchone(self, query: str, params: Tuple[Any, ...] = ()) -> Optional[sqlite3.Row]:
        """Fetch a single record or None."""
        with self.get_connection() as conn:
            cursor = conn.execute(query, params)
            return cursor.fetchone()

    def fetchall(self, query: str, params: Tuple[Any, ...] = ()) -> List[sqlite3.Row]:
        """Fetch all records matching query."""
        with self.get_connection() as conn:
            cursor = conn.execute(query, params)
            return cursor.fetchall()

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """Retrieve a setting value by key."""
        row = self.fetchone("SELECT value FROM settings WHERE key = ?", (key,))
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        """Insert or replace a setting key-value pair."""
        query = """
            INSERT INTO settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value;
        """
        self.execute(query, (key, value))

    def verify_tables(self) -> Dict[str, bool]:
        """Check whether all expected tables exist in the database."""
        expected_tables = [
            "students",
            "attendance_sessions",
            "attendance_records",
            "email_logs",
            "settings",
        ]
        results = {}
        with self.get_connection() as conn:
            for table in expected_tables:
                cursor = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                    (table,),
                )
                results[table] = cursor.fetchone() is not None
        return results


# Global singleton instance for easy import across modules
db = DatabaseManager()
