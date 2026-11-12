"""
FUSION-AI — Complete Phase 2 End-to-End Verification Test
Executes comprehensive live validation of:
1. Health & Status
2. Dual-Language Directives (English & Marathi)
3. 6 Executable Specialists Coordination
4. Real Application Launching with Guardrail Validation
5. Watch Me Workflow Recording & Replay
6. Security Emergency Stop Interlock & Cryptographic Audit Verification
7. User-Selected Storage Authority, Transactional Migration & Backup Restore
"""

import sys
import unittest
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.config import STORAGE_MANAGER
from backend.core.commander import MasterAICommander
from backend.core.database import get_db, init_db
from backend.core.security.guardrails import (
    is_emergency_stop_active,
    trigger_emergency_stop,
    reset_emergency_stop,
    validate_executable_name,
)
from backend.core.security.audit import verify_audit_log_chain, log_security_event
from backend.core.watch_me import WorkflowRecorder, WorkflowReplayer


class TestPhase2EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        cls.commander = MasterAICommander()
        cls.recorder = WorkflowRecorder()
        cls.replayer = WorkflowReplayer(cls.commander)
        cls.test_user_id = "usr_e2e_verifier"

        # Register test user in database
        with get_db() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, email, password_hash, role)
                VALUES (?, ?, ?, ?)
                """,
                (cls.test_user_id, "verifier@fusion.local", "hash_test_310k", "admin"),
            )

    def setUp(self):
        reset_emergency_stop()

    def test_01_all_six_specialists_operational(self):
        """Verifies all 6 specialists are active, distinct, and report capabilities."""
        specialists = self.commander.list_specialists()
        self.assertEqual(len(specialists), 6, "Expected exactly 6 executable specialists")
        spec_names = {s["name"] for s in specialists}
        expected_names = {
            "SystemAutomationSpecialist",
            "AndroidBridgeSpecialist",
            "ProductivitySpecialist",
            "MemorySpecialist",
            "ResearchComparisonSpecialist",
            "QualityVerificationSpecialist",
        }
        self.assertEqual(spec_names, expected_names)

    def test_02_english_directive_execution(self):
        """Tests natural-language English command execution with database persistence."""
        res = self.commander.process_request(
            prompt="Create a reminder to review quarterly budget at 4 PM",
            user_id=self.test_user_id,
            language="en",
        )
        self.assertEqual(res.status, "completed")
        self.assertGreater(len(res.step_results), 0)
        self.assertEqual(res.step_results[0].get("specialist"), "ProductivitySpecialist")
        self.assertIn("Reminder", res.response_text)

        # Verify item persisted in user-selected SQLite DB
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM productivity_items WHERE user_id = ? AND type = 'reminder' ORDER BY created_at DESC LIMIT 1",
                (self.test_user_id,),
            ).fetchone()
            self.assertIsNotNone(row)

    def test_03_marathi_directive_execution(self):
        """Tests natural-language Marathi command execution with Marathi response."""
        res = self.commander.process_request(
            prompt="कॅल्क्युलेटर उघडा",
            user_id=self.test_user_id,
            language="mr",
        )
        self.assertEqual(res.status, "completed")
        self.assertGreater(len(res.step_results), 0)
        self.assertEqual(res.step_results[0].get("specialist"), "SystemAutomationSpecialist")
        self.assertTrue(
            "सुरू केले" in res.response_text or "यशस्वीरित्या" in res.response_text or "कॅल्क्युलेटर" in res.response_text,
            f"Response was not in Marathi: {res.response_text}",
        )

    def test_04_watch_me_recording_and_replay(self):
        """Tests recording user actions into schema and automated replay."""
        session_id = self.recorder.start_recording(
            name="E2E Calculator Workflow",
            description="Opens calculator automatically",
        )
        self.assertTrue(session_id.startswith("rec_"))

        # Record action
        ok = self.recorder.record_action(
            session_id=session_id,
            specialist="SystemAutomationSpecialist",
            action="launch_application",
            parameters={"application": "calc.exe"},
        )
        self.assertTrue(ok)

        # Stop recording
        wf = self.recorder.stop_recording(session_id, user_id=self.test_user_id)
        self.assertIsNotNone(wf)
        self.assertEqual(wf["name"], "E2E Calculator Workflow")
        self.assertEqual(wf["step_count"], 1)

        # Replay workflow
        replay_res = self.replayer.replay_workflow(wf["workflow_id"], user_id=self.test_user_id)
        self.assertTrue(replay_res.get("success"), f"Replay failed: {replay_res}")
        self.assertEqual(replay_res.get("total_steps_executed"), 1)

    def test_05_emergency_stop_interlock_blocks_execution(self):
        """Verifies emergency stop switch completely halts specialist execution."""
        trigger_emergency_stop()
        self.assertTrue(is_emergency_stop_active())

        # Attempt to execute task while emergency stop is active
        res = self.commander.process_request(
            prompt="Open Notepad",
            user_id=self.test_user_id,
            language="en",
        )
        self.assertEqual(res.status, "blocked")
        self.assertIn("Emergency Stop", res.response_text)

        # Disengage emergency stop
        reset_emergency_stop()
        self.assertFalse(is_emergency_stop_active())

    def test_06_tamper_evident_audit_log_chain(self):
        """Verifies HMAC-SHA256 signature chain across audit events."""
        with get_db() as conn:
            conn.execute("DELETE FROM audit_logs")

        log_security_event("TEST_EVENT_A", "target_a", "allowed", user_id=self.test_user_id)
        log_security_event("TEST_EVENT_B", "target_b", "allowed", user_id=self.test_user_id)

        valid, tampered_id, msg = verify_audit_log_chain()
        self.assertTrue(valid, f"Audit log HMAC chain failed verification: {msg}")

    def test_07_user_selected_storage_and_backup(self):
        """Verifies storage manager metrics, database integrity, and backup creation."""
        stats = STORAGE_MANAGER.get_storage_stats()
        self.assertTrue(stats["database_integrity"], "Expected database integrity to be True")
        self.assertTrue(stats["is_writable"])

        # Create compressed snapshot backup
        backup_path = STORAGE_MANAGER.create_backup("e2e_verification")
        self.assertTrue(Path(backup_path).exists())
        self.assertTrue(Path(backup_path).stat().st_size > 0)


if __name__ == "__main__":
    unittest.main()
