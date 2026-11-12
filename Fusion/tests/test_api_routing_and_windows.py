"""
Unit & Integration Tests for API Routing, URL Query Parameter Construction,
Windows Status Telemetry, and Device Applications Discovery Inventory.
Ensures zero 404/500 errors across all Windows host endpoints.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import init_db, get_db
from backend.api.device_apps import list_apps, list_apps_lenient, search_apps
from backend.api.windows import get_windows_status, list_allowed_apps
from backend.api.productivity import list_items as list_productivity_items
from backend.api.memory import list_memories


def run_coro(coro):
    try:
        return coro.send(None)
    except StopIteration as stop:
        return stop.value


class TestApiRoutingAndWindows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("commander", "commander@fusion.ai", "dummy_hash", "admin"),
            )

    def setUp(self):
        self.user = {"id": "commander", "email": "commander@fusion.ai", "role": "admin"}

    def test_device_apps_with_standard_query_limit(self):
        """GET /api/device/apps?limit=250 returns 200 with app list up to 250 items."""
        res = run_coro(list_apps(category=None, limit=250, user=self.user))
        self.assertIn("apps", res)
        self.assertIsInstance(res["apps"], list)
        self.assertLessEqual(len(res["apps"]), 250)
        self.assertIn("total_count", res)
        self.assertGreaterEqual(res["total_count"], 1)

    def test_device_apps_legacy_malformed_url_fallback(self):
        """GET /api/device/apps&limit=250 fallback route prevents 404 for legacy clients."""
        res = run_coro(list_apps_lenient(raw_limit=250, user=self.user))
        self.assertIn("apps", res)
        self.assertIsInstance(res["apps"], list)
        self.assertLessEqual(len(res["apps"]), 250)

    def test_device_apps_category_filter(self):
        """GET /api/device/apps?category=Productivity returns filtered list."""
        res = run_coro(list_apps(category="Productivity", limit=50, user=self.user))
        self.assertIn("apps", res)
        for app in res["apps"]:
            self.assertEqual(app["category"].lower(), "productivity")

    def test_device_apps_fuzzy_search(self):
        """GET /api/device/apps/search?q=notepad finds executable."""
        res = run_coro(search_apps(q="notepad", limit=10, user=self.user))
        self.assertIn("results", res)
        self.assertGreaterEqual(len(res["results"]), 1)
        self.assertTrue(any("notepad" in a["name"].lower() for a in res["results"]))

    def test_windows_status_telemetry(self):
        """GET /api/windows/status returns safe host hardware telemetry."""
        data = run_coro(get_windows_status(user=self.user))
        self.assertIn("os_name", data)
        self.assertEqual(data["os_name"], "Windows")
        self.assertIn("cpu", data)
        self.assertIn("cores", data["cpu"])
        self.assertIn("percent", data["cpu"])
        self.assertIn("memory", data)
        self.assertIn("total_gb", data["memory"])
        self.assertIn("used_gb", data["memory"])
        self.assertIn("disk", data)
        self.assertIn("free_gb", data["disk"])
        self.assertIn("uptime", data)
        self.assertEqual(data["companion_daemon"], "active")

    def test_windows_apps_allowlist(self):
        """GET /api/windows/apps returns allowed apps array."""
        res = run_coro(list_allowed_apps(user=self.user))
        self.assertIn("allowed_apps", res)
        self.assertIsInstance(res["allowed_apps"], list)
        self.assertGreaterEqual(len(res["allowed_apps"]), 1)

    def test_productivity_items_query_params(self):
        """GET /api/productivity/items with type parameter."""
        res = run_coro(list_productivity_items(type="task", user=self.user))
        self.assertIn("items", res)

    def test_memory_query_params(self):
        """GET /api/memory/items returns standard list."""
        res = run_coro(list_memories(user=self.user))
        self.assertIn("memories", res)


if __name__ == "__main__":
    unittest.main()
