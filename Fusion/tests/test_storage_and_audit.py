"""
FUSION-AI — Storage Architecture, Migration, & Tamper-Evident Audit Test Suite
Tests: User-selected storage directory resolution, destination validation,
transactional data migration, rollback safety, backup/restore,
and HMAC hash-chain audit log tamper detection.
"""

import sys
import tempfile
import unittest
import shutil
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.storage.manager import StorageManager, get_storage_manager
from backend.core.database import init_db, get_db
from backend.core.security.audit import log_security_event, verify_audit_log_chain


class TestStorageAndAudit(unittest.TestCase):
    def setUp(self):
        self.temp_dir_source = Path(tempfile.mkdtemp(prefix="fusion_storage_test_src_"))
        self.temp_dir_dest = Path(tempfile.mkdtemp(prefix="fusion_storage_test_dst_"))
        self.storage = get_storage_manager(override_root=self.temp_dir_source)

    def tearDown(self):
        # Reset storage manager to default and restore canonical bootstrap
        import json
        import backend.core.storage.manager as sm
        canonical_root = Path(__file__).resolve().parent.parent / "backend" / "data"
        if sm.WORKSPACE_BOOTSTRAP_FILE.exists():
            try:
                sm.WORKSPACE_BOOTSTRAP_FILE.write_text(
                    json.dumps({
                        "storage_root": str(canonical_root.resolve()),
                        "version": 1,
                        "updated_at": "2026-11-08T11:00:00"
                    }, indent=2),
                    encoding="utf-8"
                )
            except Exception as e:
                print(f"Error resetting bootstrap: {e}")
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir_source, ignore_errors=True)
        shutil.rmtree(self.temp_dir_dest, ignore_errors=True)

    def test_01_storage_directory_layout(self):
        """Verifies that all required subdirectories are created inside chosen root."""
        self.assertTrue(self.storage.database_path.parent.exists())
        self.assertTrue(self.storage.user_files_dir.exists())
        self.assertTrue(self.storage.workflows_dir.exists())
        self.assertTrue(self.storage.voice_dir.exists())
        self.assertTrue(self.storage.logs_dir.exists())
        self.assertTrue(self.storage.backups_dir.exists())
        self.assertTrue((self.storage.root / "storage_manifest.json").exists())

    def test_02_destination_validation(self):
        """Verifies validation blocks system directories and accepts writable user paths."""
        # System directory should be rejected
        ok, reason = self.storage.validate_destination(Path("C:\\Windows"))
        self.assertFalse(ok)
        self.assertIn("system", reason.lower())

        # Clean user path is valid
        valid_dest = self.temp_dir_dest / "New_Fusion_Dir"
        ok, _ = self.storage.validate_destination(valid_dest)
        self.assertTrue(ok)

    def test_03_transactional_migration(self):
        """Verifies safe migration of database and user files with integrity check."""
        # 1. Initialize DB and add test data
        init_db(self.storage.database_path)
        with get_db(self.storage.database_path) as conn:
            conn.execute(
                "INSERT INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("usr_migrate_test", "mig@fusion.local", "hash", "user"),
            )

        # 2. Add sample user file
        sample_file = self.storage.user_files_dir / "migration_doc.txt"
        sample_file.write_text("Crucial personal data to migrate", encoding="utf-8")

        # 3. Execute migration to destination
        new_storage_root = self.temp_dir_dest / "Migrated_Fusion_Store"
        result = self.storage.migrate_storage(new_storage_root)

        self.assertTrue(result.success)
        self.assertEqual(result.destination, str(new_storage_root.resolve()))
        self.assertTrue(result.files_migrated >= 2)

        # 4. Verify data exists in new location and integrity is sound
        migrated_db = new_storage_root / "database" / "fusion.sqlite3"
        self.assertTrue(migrated_db.exists())

        with get_db(migrated_db) as conn:
            row = conn.execute("SELECT email FROM users WHERE id = 'usr_migrate_test'").fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["email"], "mig@fusion.local")

        migrated_doc = new_storage_root / "user_files" / "migration_doc.txt"
        self.assertTrue(migrated_doc.exists())
        self.assertEqual(migrated_doc.read_text(encoding="utf-8"), "Crucial personal data to migrate")

        # 5. Check integrity check passes
        integrity_ok, _ = self.storage.check_database_integrity()
        self.assertTrue(integrity_ok)

    def test_04_backup_and_restore_cycle(self):
        """Verifies backup archive creation and safe restore."""
        init_db(self.storage.database_path)
        test_file = self.storage.user_files_dir / "backup_test.txt"
        test_file.write_text("Backup content verification", encoding="utf-8")

        # Create backup
        archive = self.storage.create_backup()
        self.assertTrue(archive.exists())
        self.assertTrue(archive.name.endswith(".zip"))

        # Modify active content
        test_file.write_text("Corrupted content", encoding="utf-8")

        # Restore from backup
        ok, msg = self.storage.restore_backup(archive)
        self.assertTrue(ok)
        self.assertEqual(test_file.read_text(encoding="utf-8"), "Backup content verification")

    def test_05_tamper_evident_audit_log_verification(self):
        """Verifies HMAC hash-chaining and detection of tampered records."""
        init_db(self.storage.database_path)

        # Log 3 events
        ev1 = log_security_event("LOGIN", "/api/auth", "allowed", user_id="usr_1")
        ev2 = log_security_event("LAUNCH_APP", "notepad.exe", "allowed", user_id="usr_1")
        ev3 = log_security_event("BACKUP_CREATED", "/backups", "confirmed", user_id="usr_1")

        # Chain should be valid
        is_valid, tampered_id, msg = verify_audit_log_chain()
        self.assertTrue(is_valid)
        self.assertIsNone(tampered_id)

        # Simulate attacker tampering with event 2 in the SQLite database directly
        with get_db() as conn:
            conn.execute("UPDATE audit_logs SET action = 'UNAUTHORIZED_MUTATION' WHERE id = ?", (ev2,))

        # Chain verification must now detect the tampering!
        is_valid_after, tampered_id_detected, error_msg = verify_audit_log_chain()
        self.assertFalse(is_valid_after)
        self.assertEqual(tampered_id_detected, ev2)
        self.assertIn("Tampering detected", error_msg)


if __name__ == "__main__":
    unittest.main()
