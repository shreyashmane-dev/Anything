"""
FUSION-AI — AI Commander & Multi-Agent System Verification Test
Verifies: Task decomposition, specialist dispatch, step verification,
English and Marathi instruction execution, and emergency stop interlock.
"""

import sys
import unittest
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import init_db, get_db
from backend.core.commander import MasterAICommander
from backend.core.security import trigger_emergency_stop, reset_emergency_stop


class TestMasterAICommander(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("usr_test_agent", "test_agent@fusion.local", "dummy_hash", "admin"),
            )
        cls.commander = MasterAICommander()

    def setUp(self):
        reset_emergency_stop()

    def test_01_list_specialists(self):
        """Verifies that all 6 executable specialists are registered."""
        specialists = self.commander.list_specialists()
        self.assertEqual(len(specialists), 6)
        names = {s["name"] for s in specialists}
        expected = {
            "SystemAutomationSpecialist",
            "AndroidBridgeSpecialist",
            "ProductivitySpecialist",
            "MemorySpecialist",
            "ResearchComparisonSpecialist",
            "QualityVerificationSpecialist",
        }
        self.assertEqual(names, expected)

    def test_02_execute_productivity_directive_english(self):
        """Executes a productivity task in English and verifies database persistence."""
        result = self.commander.process_request(
            prompt="Note: Complete the project architecture documentation today.",
            user_id="usr_test_agent",
            language="en",
        )
        self.assertEqual(result.status, "completed")
        self.assertIn("Note saved", result.response_text)
        self.assertTrue(len(result.step_results) >= 2)  # Action step + Verification step

        # Check task persistence in SQLite
        with get_db() as conn:
            task_row = conn.execute("SELECT * FROM task_executions WHERE id = ?", (result.task_id,)).fetchone()
            self.assertIsNotNone(task_row)
            self.assertEqual(task_row["status"], "completed")

            # Check steps recorded
            steps = conn.execute("SELECT * FROM task_steps WHERE task_id = ?", (result.task_id,)).fetchall()
            self.assertTrue(len(steps) >= 2)

    def test_03_execute_directive_marathi(self):
        """Executes an instruction in Marathi (कॅल्क्युलेटर उघडा) and verifies Marathi response."""
        result = self.commander.process_request(
            prompt="कॅल्क्युलेटर उघडा",
            user_id="usr_test_agent",
            language="mr",
        )
        self.assertEqual(result.status, "completed")
        self.assertTrue(
            "कॅल्क्युलेटर उघडत आहे" in result.response_text
            or "कॅल्क्युलेटर आधीच उघडलेले आहे" in result.response_text
        )

    def test_04_confirmation_gating_for_sensitive_action(self):
        """Verifies that sensitive actions halt and require explicit confirmation."""
        result = self.commander.process_request(
            prompt="Send SMS to contact with message test",
            user_id="usr_test_agent",
            language="en",
        )
        self.assertEqual(result.status, "pending_confirmation")
        self.assertTrue(result.requires_confirmation)
        self.assertIsNotNone(result.confirmation_prompt)

    def test_05_emergency_stop_halts_execution(self):
        """Verifies that active emergency stop blocks request execution."""
        try:
            trigger_emergency_stop()
            result = self.commander.process_request(
                prompt="Launch Notepad",
                user_id="usr_test_agent",
                language="en",
            )
            self.assertEqual(result.status, "blocked")
            self.assertEqual(result.error, "EMERGENCY_STOP_ACTIVE")
        finally:
            reset_emergency_stop()


if __name__ == "__main__":
    unittest.main()
