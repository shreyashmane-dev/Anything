"""
FUSION-AI — Database Migration & PRAGMA user_version Verification Suite
Tests:
- Fresh database initialization (v0 -> v4).
- Legacy/pre-Phase 1A database upgrade and column migration.
- Existing Phase 1A database upgrade.
- Repeated/idempotent migration execution.
- Failed migration transactional rollback & error reporting.
- Complete user data and session preservation.
- Pre-migration backup creation & integrity verification.
"""

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import (
    init_db,
    get_connection,
    get_db,
    run_migrations,
    get_user_version,
    CURRENT_SCHEMA_VERSION,
    MigrationResult,
    MigrationError,
)
from backend.core.storage.manager import get_storage_manager
from backend.core.security.auth import AuthStore


class TestDatabaseMigrations(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="fusion_db_mig_test_"))
        self.storage = get_storage_manager(override_root=self.temp_dir)
        self.db_path = self.storage.database_path

    def tearDown(self):
        import backend.core.storage.manager as sm
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_fresh_database_initialization(self):
        """Verifies that a fresh database is initialized to CURRENT_SCHEMA_VERSION (v4)."""
        self.assertFalse(self.db_path.exists())
        result = run_migrations(self.db_path)

        self.assertTrue(result.success)
        self.assertEqual(result.initial_version, 0)
        self.assertEqual(result.final_version, CURRENT_SCHEMA_VERSION)
        self.assertEqual(result.migrations_applied, list(range(1, CURRENT_SCHEMA_VERSION + 1)))
        self.assertTrue(self.db_path.exists())

        # Verify PRAGMA user_version matches
        conn = sqlite3.connect(str(self.db_path))
        try:
            ver = conn.execute("PRAGMA user_version;").fetchone()[0]
            self.assertEqual(ver, CURRENT_SCHEMA_VERSION)
            # Verify tables exist
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for expected_table in [
                "users", "sessions", "conversations", "messages", "user_settings", "memories", "discovered_apps",
                "mcp_servers", "mcp_capabilities", "mcp_audit_logs", "controlled_agent_executions",
                "cross_device_messages", "device_telemetry_cache", "voice_interaction_logs",
                "reminders", "automations", "automation_execution_logs",
                "supervisor_workflows", "supervisor_subtask_executions", "supervisor_coordination_logs"
            ]:
                self.assertIn(expected_table, tables)
        finally:
            conn.close()

    def test_02_repeated_initialization_is_idempotent(self):
        """Verifies that calling run_migrations on an already-migrated database is safe and no-op."""
        res1 = run_migrations(self.db_path)
        self.assertEqual(res1.final_version, CURRENT_SCHEMA_VERSION)

        res2 = run_migrations(self.db_path)
        self.assertTrue(res2.success)
        self.assertEqual(res2.initial_version, CURRENT_SCHEMA_VERSION)
        self.assertEqual(res2.final_version, CURRENT_SCHEMA_VERSION)
        self.assertEqual(res2.migrations_applied, [])
        self.assertIsNone(res2.backup_path)  # No backup needed for no-op

    def test_03_pre_phase1a_legacy_database_migration_with_data_preservation(self):
        """Simulates an older unversioned pre-Phase 1A database and verifies upgrade to v4."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        try:
            # Create old unversioned schema (user_version = 0) missing some newer columns
            conn.execute("""
                CREATE TABLE users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user'
                );
            """)
            conn.execute("""
                CREATE TABLE user_settings (
                    user_id TEXT PRIMARY KEY REFERENCES users(id),
                    theme TEXT DEFAULT 'dark',
                    language TEXT DEFAULT 'en'
                );
            """)
            conn.execute("""
                CREATE TABLE memories (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL
                );
            """)
            # Insert crucial user records
            conn.execute("INSERT INTO users VALUES ('usr_legacy', 'legacy@fusion.ai', 'hash123', 'admin');")
            conn.execute("INSERT INTO user_settings VALUES ('usr_legacy', 'midnight', 'mr');")
            conn.execute("INSERT INTO memories VALUES ('mem_1', 'usr_legacy', 'Favorite Color', 'Cyan');")
            conn.commit()
            self.assertEqual(conn.execute("PRAGMA user_version;").fetchone()[0], 0)
        finally:
            conn.close()

        # Run migration runner
        result = run_migrations(self.db_path)
        self.assertTrue(result.success)
        self.assertEqual(result.final_version, CURRENT_SCHEMA_VERSION)
        self.assertIsNotNone(result.backup_path)
        self.assertTrue(result.backup_path.exists())

        # Verify data preservation
        conn2 = sqlite3.connect(str(self.db_path))
        conn2.row_factory = sqlite3.Row
        try:
            # Check user preserved
            u_row = conn2.execute("SELECT email, role FROM users WHERE id = 'usr_legacy'").fetchone()
            self.assertEqual(u_row["email"], "legacy@fusion.ai")
            self.assertEqual(u_row["role"], "admin")

            # Check settings preserved and extended with new columns
            s_row = conn2.execute("SELECT * FROM user_settings WHERE user_id = 'usr_legacy'").fetchone()
            self.assertEqual(s_row["theme"], "midnight")
            self.assertEqual(s_row["language"], "mr")
            self.assertIn("voice_activation_mode", s_row.keys())
            self.assertIn("openai_enabled", s_row.keys())

            # Check memory preserved
            m_row = conn2.execute("SELECT content FROM memories WHERE id = 'mem_1'").fetchone()
            self.assertEqual(m_row["content"], "Cyan")

            # Check authoritative owner seeded
            seed_row = conn2.execute("SELECT role FROM users WHERE id = 'usr_commander_seed'").fetchone()
            self.assertIsNotNone(seed_row)
            self.assertEqual(seed_row["role"], "admin")
        finally:
            conn2.close()

    def test_04_pre_migration_backup_creation_and_integrity(self):
        """Verifies that an atomic backup is taken before upgrading an existing database."""
        # Setup existing database
        run_migrations(self.db_path)
        # Add test record
        with get_db(self.db_path) as conn:
            conn.execute("INSERT INTO users (id, email, password_hash, role) VALUES ('usr_bk_test', 'bk@local', 'h', 'user');")

        # Manually reset user_version to 2 to trigger migration 3 and 4
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("PRAGMA user_version = 2;")
        conn.commit()
        conn.close()

        # Run migration
        res = run_migrations(self.db_path)
        self.assertTrue(res.success)
        self.assertIsNotNone(res.backup_path)
        self.assertTrue(res.backup_path.exists())
        self.assertIn("v2", res.backup_path.name)

        # Verify backup contains the record and passes integrity check
        bk_conn = sqlite3.connect(str(res.backup_path))
        try:
            integ = bk_conn.execute("PRAGMA integrity_check;").fetchone()[0]
            self.assertEqual(integ, "ok")
            bk_user = bk_conn.execute("SELECT id FROM users WHERE id = 'usr_bk_test'").fetchone()
            self.assertIsNotNone(bk_user)
        finally:
            bk_conn.close()

    def test_05_failed_migration_rolls_back_without_corrupting_version(self):
        """Verifies that an exception during migration rolls back the transaction and does not bump version."""
        # Initialize up to version 2
        init_db(self.db_path)
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("PRAGMA user_version = 2;")
        conn.commit()
        conn.close()

        # Patch a broken migration step into runner
        from backend.core.database import migrations
        broken_mig = migrations.Migration(
            version=3,
            description="Broken test migration",
            apply=lambda c: c.execute("SYNTAX ERROR INVALID SQL !!!"),
        )
        original_migrations = migrations.MIGRATIONS
        try:
            migrations.MIGRATIONS = [m for m in original_migrations if m.version < 3] + [broken_mig]
            with self.assertRaises(MigrationError):
                run_migrations(self.db_path)

            # Verify version was NOT updated to 3
            conn_after = sqlite3.connect(str(self.db_path))
            try:
                ver = conn_after.execute("PRAGMA user_version;").fetchone()[0]
                self.assertEqual(ver, 2)
            finally:
                conn_after.close()
        finally:
            migrations.MIGRATIONS = original_migrations

    def test_06_auth_sessions_preserved_across_migrations(self):
        """Verifies that active user sessions remain valid and accessible after migrations."""
        init_db(self.db_path)
        auth_store = AuthStore()
        token = auth_store.issue_session("usr_commander_seed")
        self.assertIsNotNone(token)

        # Authenticate before
        user_before = auth_store.authenticate_session(token)
        self.assertIsNotNone(user_before)
        self.assertEqual(user_before["id"], "usr_commander_seed")

        # Re-run migrations (no-op or forward check)
        run_migrations(self.db_path)

        # Authenticate after
        user_after = auth_store.authenticate_session(token)
        self.assertIsNotNone(user_after)
        self.assertEqual(user_after["id"], "usr_commander_seed")

    def test_07_phase10_to_phase11_migration_preserves_data(self):
        """
        Sets up a database at schema version 11 (Phase 10), inserts reminders and automations,
        runs run_migrations to upgrade to version 12 (Phase 11 Supervisor),
        and verifies complete data preservation, schema upgrade, and repeat-safe idempotency.
        """
        from backend.core.database import migrations
        # Run migrations 1 through 11
        original_migrations = migrations.MIGRATIONS
        try:
            migrations.MIGRATIONS = [m for m in original_migrations if m.version <= 11]
            res_v11 = run_migrations(self.db_path)
            self.assertEqual(res_v11.final_version, 11)

            # Insert Phase 10 sample data
            conn = sqlite3.connect(str(self.db_path))
            try:
                conn.execute(
                    """
                    INSERT INTO reminders (id, user_id, title, scheduled_at, status, timezone)
                    VALUES ('rem_test_01', 'usr_commander_seed', 'Verify Phase 11', '2026-11-10 18:00:00', 'PENDING', 'UTC')
                    """
                )
                conn.execute(
                    """
                    INSERT INTO automations (id, user_id, name, tool_name, status, timezone)
                    VALUES ('aut_test_01', 'usr_commander_seed', 'Daily Health Check', 'system_health', 'ACTIVE', 'UTC')
                    """
                )
                conn.commit()
            finally:
                conn.close()

            # Now restore full migrations list (includes migration 12)
            migrations.MIGRATIONS = original_migrations
            res_v12 = run_migrations(self.db_path)
            self.assertTrue(res_v12.success)
            self.assertEqual(res_v12.initial_version, 11)
            self.assertEqual(res_v12.final_version, 12)
            self.assertIn(12, res_v12.migrations_applied)

            # Verify Phase 10 records are completely intact
            conn2 = sqlite3.connect(str(self.db_path))
            try:
                rem_row = conn2.execute("SELECT id, title, status FROM reminders WHERE id = 'rem_test_01'").fetchone()
                self.assertIsNotNone(rem_row)
                self.assertEqual(rem_row[0], "rem_test_01")
                self.assertEqual(rem_row[1], "Verify Phase 11")
                self.assertEqual(rem_row[2], "PENDING")

                aut_row = conn2.execute("SELECT id, name, status FROM automations WHERE id = 'aut_test_01'").fetchone()
                self.assertIsNotNone(aut_row)
                self.assertEqual(aut_row[0], "aut_test_01")
                self.assertEqual(aut_row[1], "Daily Health Check")
                self.assertEqual(aut_row[2], "ACTIVE")

                # Verify Phase 11 tables exist and are functional
                tables = [r[0] for r in conn2.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                self.assertIn("supervisor_workflows", tables)
                self.assertIn("supervisor_subtask_executions", tables)
                self.assertIn("supervisor_coordination_logs", tables)

                # Test insertion into supervisor tables
                conn2.execute(
                    """
                    INSERT INTO supervisor_workflows (id, parent_task_id, user_id, goal, status)
                    VALUES ('wf_mig_test', 'tsk_mig_01', 'usr_commander_seed', 'Migration test workflow', 'PENDING')
                    """
                )
                conn2.commit()
                wf_row = conn2.execute("SELECT id, status FROM supervisor_workflows WHERE id = 'wf_mig_test'").fetchone()
                self.assertIsNotNone(wf_row)
                self.assertEqual(wf_row[0], "wf_mig_test")
            finally:
                conn2.close()

            # Verify idempotency of migration 12 on second run
            res_repeat = run_migrations(self.db_path)
            self.assertTrue(res_repeat.success)
            self.assertEqual(res_repeat.initial_version, 12)
            self.assertEqual(res_repeat.final_version, 12)
            self.assertEqual(res_repeat.migrations_applied, [])
        finally:
            migrations.MIGRATIONS = original_migrations


if __name__ == "__main__":
    unittest.main()

