"""
FUSION-AI — Watch Me: Task Learning Verification Test
Tests: Workflow recording, action capture, SQLite persistence, and replay execution.
"""

import sys
import unittest
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import init_db, get_db
from backend.core.commander import MasterAICommander
from backend.core.watch_me import WorkflowRecorder, WorkflowReplayer


class TestWatchMeTaskLearning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("usr_test_watchme", "watchme@fusion.local", "dummy_hash", "admin"),
            )
        cls.commander = MasterAICommander()
        cls.recorder = WorkflowRecorder()
        cls.replayer = WorkflowReplayer(cls.commander)

    def test_01_record_and_save_workflow(self):
        """Records a 2-step workflow and verifies SQLite persistence."""
        session_id = self.recorder.start_recording(
            name="Daily Quick Briefing Routine",
            description="Creates a note and generates morning briefing",
            trigger_keyword="start morning routine",
        )
        self.assertTrue(self.recorder.is_recording(session_id))

        # Record step 1: create note
        self.recorder.record_action(
            session_id=session_id,
            specialist="ProductivitySpecialist",
            action="create_note",
            parameters={"title": "Routine Checklist", "content": "Review daily priorities"},
        )

        # Record step 2: get daily briefing
        self.recorder.record_action(
            session_id=session_id,
            specialist="ProductivitySpecialist",
            action="get_daily_briefing",
            parameters={},
        )

        saved = self.recorder.stop_recording(session_id, user_id="usr_test_watchme")
        self.assertIsNotNone(saved)
        self.assertEqual(saved["name"], "Daily Quick Briefing Routine")
        self.assertEqual(saved["step_count"], 2)

        # Verify saved in SQLite
        with get_db() as conn:
            row = conn.execute("SELECT * FROM workflows WHERE id = ?", (saved["workflow_id"],)).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["name"], "Daily Quick Briefing Routine")

        # Now test replaying the saved workflow
        progress_events = []
        result = self.replayer.replay_workflow(
            workflow_id=saved["workflow_id"],
            user_id="usr_test_watchme",
            progress_callback=lambda ev: progress_events.append(ev),
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["total_steps_executed"], 2)
        self.assertEqual(len(progress_events), 2)


if __name__ == "__main__":
    unittest.main()

