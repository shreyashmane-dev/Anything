"""
FUSION-AI — Directive Resolution & Request-to-Response Regression Tests
Verifies that all representative queries produce meaningful answers, specialist
actions, and multi-agent workflows without falling back to "General directive processed."
"""

import sys
import unittest
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import init_db, get_db
from backend.core.commander import MasterAICommander
from backend.core.specialists.automation import SystemAutomationSpecialist
from backend.core.specialists.research import ResearchComparisonSpecialist


class TestDirectiveResolution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("usr_directive_test", "directive_test@fusion.local", "dummy_hash", "admin"),
            )
        cls.commander = MasterAICommander()

    def test_01_math_calculation_english(self):
        """Verify 'What is 25 multiplied by 8?' computes 200."""
        res = self.commander.process_request(
            prompt="What is 25 multiplied by 8?",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("200", res.response_text)
        self.assertNotIn("General directive processed", res.response_text)

    def test_02_math_calculation_marathi(self):
        """Verify Marathi arithmetic expressions."""
        res = self.commander.process_request(
            prompt="15 गुणिले 4 किती होतात?",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("60", res.response_text)
        self.assertNotIn("General directive processed", res.response_text)

    def test_03_explain_topic_ai(self):
        """Verify 'Explain what artificial intelligence is.' returns comprehensive explanation."""
        res = self.commander.process_request(
            prompt="Explain what artificial intelligence is.",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("Artificial Intelligence", res.response_text)
        self.assertNotIn("General directive processed", res.response_text)

    def test_04_find_information_ml(self):
        """Verify 'Find information about machine learning.' returns domain knowledge."""
        res = self.commander.process_request(
            prompt="Find information about machine learning.",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("Machine Learning", res.response_text)
        self.assertNotIn("General directive processed", res.response_text)

    def test_05_create_reminder(self):
        """Verify 'Create a reminder for tomorrow at 8 PM.' schedules a reminder."""
        res = self.commander.process_request(
            prompt="Create a reminder for tomorrow at 8 PM.",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("Reminder set", res.response_text)
        self.assertNotIn("General directive processed", res.response_text)

    def test_06_list_reminders(self):
        """Verify 'List my reminders.' returns reminder collection."""
        res = self.commander.process_request(
            prompt="List my reminders.",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("reminders", res.response_text.lower())
        self.assertNotIn("General directive processed", res.response_text)

    def test_07_open_notepad(self):
        """Verify 'Open Notepad.' dispatches to open_app."""
        res = self.commander.process_request(
            prompt="Open Notepad.",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("Notepad", res.response_text)
        self.assertNotIn("General directive processed", res.response_text)

    def test_08_plan_study_schedule(self):
        """Verify 'Help me plan my study schedule.' generates structured study intervals."""
        res = self.commander.process_request(
            prompt="Help me plan my study schedule.",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("Study Schedule", res.response_text)
        self.assertIn("09:00", res.response_text)
        self.assertNotIn("General directive processed", res.response_text)

    def test_09_compound_multi_agent_workflow(self):
        """Verify compound research and note request coordinates via Supervisor."""
        res = self.commander.process_request(
            prompt="Research python performance and save note with findings",
            user_id="usr_directive_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("Supervisor", res.response_text)
        self.assertNotIn("General directive processed", res.response_text)

    def test_10_execute_general_rejection(self):
        """Verify SystemAutomationSpecialist rejects generic directive attempts with explicit error."""
        spec = SystemAutomationSpecialist()
        result = spec.execute("execute_general", {"prompt": "some unrecognized command"}, {})
        self.assertFalse(result.success)
        self.assertEqual(result.error, "UNRECOGNIZED_DIRECTIVE")
        self.assertNotIn("General directive processed", result.message)


if __name__ == "__main__":
    unittest.main()

