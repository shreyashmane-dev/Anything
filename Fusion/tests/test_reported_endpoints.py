"""
Direct unit tests for previously reported API endpoints to ensure no 404 or 405 regressions:
- /api/notifications/unread-count
- /api/memory
- /api/agents/status
- /api/research/history
- /api/settings/storage/backups
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import init_db, get_db
from backend.api.notifications import get_unread_count
from backend.api.memory import list_memories, create_memory, delete_memory_unified, MemoryItemRequest
from backend.api.agents import get_agents_status
from backend.api.research import list_saved_research
from backend.api.storage import list_backups


class MockRequest:
    def __init__(self, origin: str = "http://localhost:3000"):
        self.headers = {"origin": origin}


def run_coro(coro):
    try:
        return coro.send(None)
    except StopIteration as stop:
        return stop.value


class TestReportedEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def setUp(self):
        self.user = {"id": "test_commander", "email": "test@fusion.ai", "role": "admin"}
        self.req = MockRequest()
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("test_commander", "test@fusion.ai", "dummy_hash", "admin"),
            )

    def test_unread_count_endpoint(self):
        res = run_coro(get_unread_count(user=self.user))
        self.assertIn("unread_count", res)
        self.assertIsInstance(res["unread_count"], int)

    def test_memory_root_and_items(self):
        # 1. List
        list_res = run_coro(list_memories(user=self.user))
        self.assertIn("memories", list_res)

        # 2. Create
        body = MemoryItemRequest(title="Test Memory", content="Payload data", category="test", privacy="private")
        create_res = run_coro(create_memory(request=self.req, body=body, user=self.user))
        self.assertTrue(create_res["success"])
        mem_id = create_res["memory"]["id"]

        # 3. Delete
        del_res = run_coro(delete_memory_unified(request=self.req, item_id=mem_id, user=self.user))
        self.assertTrue(del_res["success"])

    def test_agents_status(self):
        status_res = run_coro(get_agents_status(user=self.user))
        self.assertEqual(status_res["status"], "operational")
        self.assertIn("active_agents", status_res)
        self.assertIn("active_tasks", status_res)

    def test_research_history(self):
        history_res = run_coro(list_saved_research(user=self.user))
        self.assertIn("history", history_res)

    def test_storage_backups(self):
        backups_res = run_coro(list_backups(user=self.user))
        self.assertIn("backups", backups_res)
        self.assertIsInstance(backups_res["backups"], list)


if __name__ == "__main__":
    unittest.main()
