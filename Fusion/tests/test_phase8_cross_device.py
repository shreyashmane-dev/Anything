"""
FUSION-AI — Phase 8 Cross-Device Architecture & Platform Adapters Test Suite
Verifies:
- Hardware-independent platform adapter abstractions (Windows, Android, Web, POSIX, Mock).
- PlatformManager capability negotiation and comparative capability matrix.
- Migration 9 database schema and persistent device registration in SQLite.
- Cross-device telemetry caching, heartbeats, and notifications.
- REST API endpoints at /api/device with authenticated session authorization.
"""

import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.server import app
from backend.api.auth import get_current_user
from backend.core.database import run_migrations
from backend.core.storage.manager import get_storage_manager
import backend.core.storage.manager as sm
from backend.core.platform.contracts import (
    DeviceCapability,
    DeviceType,
    PlatformInfo,
    PlatformTelemetry,
    PlatformType,
)
from backend.core.platform.mock import MockPlatformAdapter
from backend.core.platform.posix import POSIXPlatformAdapter
from backend.core.platform.windows import WindowsPlatformAdapter
from backend.core.platform.android import AndroidPlatformAdapter
from backend.core.platform.web import WebPlatformAdapter
from backend.core.platform.manager import PlatformManager, get_platform_manager


class TestPlatformAdapters(unittest.TestCase):
    """Unit tests for platform adapter contracts and concrete implementations."""

    def test_01_mock_platform_adapter_capabilities_and_telemetry(self):
        mock_adapter = MockPlatformAdapter(
            simulated_platform=PlatformType.LINUX,
            simulated_device=DeviceType.LAPTOP,
        )
        self.assertEqual(mock_adapter.platform_type, PlatformType.LINUX)
        self.assertTrue(mock_adapter.is_available())

        info = mock_adapter.get_platform_info()
        self.assertIsInstance(info, PlatformInfo)
        self.assertEqual(info.platform_type, PlatformType.LINUX)
        self.assertEqual(info.device_type, DeviceType.LAPTOP)
        self.assertIn(DeviceCapability.CAN_LAUNCH_APPS, info.capabilities)
        self.assertIn(DeviceCapability.HAS_BATTERY, info.capabilities)

        telem = mock_adapter.get_telemetry()
        self.assertIsInstance(telem, PlatformTelemetry)
        self.assertEqual(telem.cpu_cores, 8)
        self.assertIsNotNone(telem.battery_percent)

        # Application lifecycle
        apps = mock_adapter.list_applications(search="calc")
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps[0]["id"], "mock_calc")

        launch_res = mock_adapter.launch_application("mock_calc")
        self.assertTrue(launch_res["success"])
        self.assertIn("mock_calc", mock_adapter.launched_targets)

        term_res = mock_adapter.terminate_application("mock_calc")
        self.assertTrue(term_res["success"])
        self.assertIn("mock_calc", mock_adapter.terminated_targets)

        # Notifications
        notif_res = mock_adapter.show_notification("Alert", "Test alert", "high")
        self.assertTrue(notif_res)
        self.assertEqual(len(mock_adapter.dispatched_notifications), 1)

    def test_02_posix_platform_adapter_isolation(self):
        """Verifies POSIX platform adapter cleanly operates without Win32 dependencies."""
        posix_adapter = POSIXPlatformAdapter()
        self.assertIn(posix_adapter.platform_type, (PlatformType.LINUX, PlatformType.MACOS))

        info = posix_adapter.get_platform_info()
        self.assertIsInstance(info, PlatformInfo)
        self.assertIn(DeviceCapability.CAN_LAUNCH_APPS, info.capabilities)
        self.assertIn(DeviceCapability.HAS_FILESYSTEM, info.capabilities)

        telem = posix_adapter.get_telemetry()
        self.assertIsInstance(telem, PlatformTelemetry)
        self.assertGreater(telem.cpu_cores, 0)

    def test_03_web_and_android_adapters(self):
        """Verifies Web and Android companion adapter contracts."""
        web = WebPlatformAdapter()
        self.assertEqual(web.platform_type, PlatformType.WEB)
        web_info = web.get_platform_info()
        self.assertTrue(web_info.is_browser)
        self.assertIn(DeviceCapability.HAS_NOTIFICATIONS, web_info.capabilities)

        android = AndroidPlatformAdapter()
        self.assertEqual(android.platform_type, PlatformType.ANDROID)
        # Disconnected state reflects real platform evidence
        android_info = android.get_platform_info()
        self.assertTrue(android_info.is_mobile)
        if not android.is_available():
            self.assertEqual(len(android_info.capabilities), 0)

        # Connected state via mock evidence
        with patch.object(android.adb, "is_adb_available", return_value=True):
            with patch.object(android.adb, "list_devices", return_value=[{"serial": "emulator-5554", "model": "Pixel 7"}]):
                conn_info = android.get_platform_info()
                self.assertIn(DeviceCapability.HAS_BATTERY, conn_info.capabilities)
                self.assertIn("Pixel 7", conn_info.hostname)


class TestPlatformManagerAndDeviceRegistry(unittest.TestCase):
    """Integration tests for PlatformManager, SQLite persistence, and device registry."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="fusion_platform_test_"))
        self.storage = get_storage_manager(override_root=self.temp_dir)
        self.db_path = self.storage.database_path
        run_migrations(self.db_path)

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES ('usr_tester_p8', 'tester@p8.local', 'hash', 'user');"
            )
            conn.commit()

        # Set up PlatformManager with deterministic Mock adapter
        self.mock_adapter = MockPlatformAdapter(
            simulated_platform=PlatformType.WINDOWS,
            simulated_device=DeviceType.DESKTOP,
        )
        self.manager = PlatformManager(override_host_adapter=self.mock_adapter)

    def tearDown(self):
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_capabilities_matrix_negotiation(self):
        matrix = self.manager.get_capabilities_matrix()
        self.assertEqual(matrix["host_platform"], "windows")
        self.assertEqual(matrix["host_device_type"], "desktop")
        self.assertIn("windows", matrix["supported_platforms"])
        self.assertIn("android", matrix["supported_platforms"])
        self.assertIn("web", matrix["supported_platforms"])
        self.assertIn("linux", matrix["supported_platforms"])

    def test_02_device_registration_and_persistence(self):
        user_id = "usr_tester_p8"

        # Register mobile companion
        dev1 = self.manager.register_device(
            user_id=user_id,
            device_name="Pixel 8 Pro",
            device_type="mobile",
            platform_name="android",
            capabilities=["can_launch_apps", "has_camera", "has_battery"],
            device_id="dev_pixel_001",
            ip_address="192.168.1.15",
            user_agent="FusionCompanion/1.0",
        )
        self.assertEqual(dev1.id, "dev_pixel_001")
        self.assertTrue(dev1.is_active)

        # Register web client
        dev2 = self.manager.register_device(
            user_id=user_id,
            device_name="Chrome Web Cockpit",
            device_type="browser",
            platform_name="web",
            capabilities=["has_notifications", "has_audio_input"],
            device_id="dev_chrome_002",
            ip_address="127.0.0.1",
        )
        self.assertEqual(dev2.id, "dev_chrome_002")

        # List devices for user
        devices = self.manager.list_devices(user_id)
        self.assertEqual(len(devices), 2)
        dev_ids = [d.id for d in devices]
        self.assertIn("dev_pixel_001", dev_ids)
        self.assertIn("dev_chrome_002", dev_ids)

        # Update heartbeat and cached telemetry
        ok = self.manager.update_heartbeat(
            device_id="dev_pixel_001",
            user_id=user_id,
            telemetry={"battery_percent": 92.0, "is_charging": False},
        )
        self.assertTrue(ok)

        # Unknown device heartbeat fails cleanly
        fail_ok = self.manager.update_heartbeat(
            device_id="dev_nonexistent",
            user_id=user_id,
        )
        self.assertFalse(fail_ok)

        # Cross-device notification
        notif_res = self.manager.dispatch_notification(
            title="Cross-Device Ping",
            body="Task completed on Desktop",
            user_id=user_id,
            urgency="high",
            target_device_id="dev_pixel_001",
        )
        self.assertTrue(notif_res["success"])
        self.assertFalse(notif_res["delivered"])  # Queued: not delivered!
        self.assertEqual(notif_res["status"], "PENDING")
        msg_id = notif_res["message_id"]

        # Acknowledge message transitions status to DELIVERED
        ack_ok = self.manager.acknowledge_message(msg_id, user_id)
        self.assertTrue(ack_ok)

        # Remove device
        del_ok = self.manager.remove_device("dev_chrome_002", user_id)
        self.assertTrue(del_ok)
        self.assertEqual(len(self.manager.list_devices(user_id)), 1)


class TestDeviceApiRouter(unittest.TestCase):
    """API endpoint tests for /api/device with authenticated sessions."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="fusion_device_api_test_"))
        self.storage = get_storage_manager(override_root=self.temp_dir)
        self.db_path = self.storage.database_path
        run_migrations(self.db_path)

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES ('usr_device_api_tester', 'dev@fusion.local', 'hash', 'user');"
            )
            conn.commit()

        self.test_user = {"id": "usr_device_api_tester", "email": "dev@fusion.local", "role": "user"}

        # Override auth dependency
        app.dependency_overrides[get_current_user] = lambda: self.test_user
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_get_device_info_and_telemetry(self):
        res_info = self.client.get("/api/device/info")
        self.assertEqual(res_info.status_code, 200)
        data_info = res_info.json()
        self.assertTrue(data_info["success"])
        self.assertIn("platform_info", data_info)
        self.assertIn("capabilities", data_info["platform_info"])

        res_telem = self.client.get("/api/device/telemetry")
        self.assertEqual(res_telem.status_code, 200)
        data_telem = res_telem.json()
        self.assertTrue(data_telem["success"])
        self.assertIn("cpu_cores", data_telem["telemetry"])
        self.assertIn("memory_percent", data_telem["telemetry"])

    def test_02_capabilities_matrix_endpoint(self):
        res = self.client.get("/api/device/capabilities")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertIn("supported_platforms", data["matrix"])

    def test_03_device_registration_lifecycle_via_api(self):
        headers = {"Origin": "http://localhost:3000"}

        # Register device
        reg_payload = {
            "device_id": "dev_test_tablet_01",
            "device_name": "Galaxy Tab S9",
            "device_type": "tablet",
            "platform_name": "android",
            "capabilities": ["can_launch_apps", "has_touch", "has_camera"],
            "client_version": "4.0.0",
        }
        res_reg = self.client.post("/api/device/register", json=reg_payload, headers=headers)
        self.assertEqual(res_reg.status_code, 200)
        data_reg = res_reg.json()
        self.assertTrue(data_reg["success"])
        self.assertEqual(data_reg["device"]["id"], "dev_test_tablet_01")

        # List devices
        res_list = self.client.get("/api/device/devices")
        self.assertEqual(res_list.status_code, 200)
        data_list = res_list.json()
        self.assertEqual(data_list["total"], 1)

        # Heartbeat
        hb_payload = {
            "device_id": "dev_test_tablet_01",
            "telemetry": {"battery_percent": 75.0, "is_charging": True},
        }
        res_hb = self.client.post("/api/device/heartbeat", json=hb_payload, headers=headers)
        self.assertEqual(res_hb.status_code, 200)

        # Dispatch notification
        notif_payload = {
            "title": "Sync Notice",
            "body": "Cross-device pairing verified",
            "urgency": "normal",
            "target_device_id": "dev_test_tablet_01",
        }
        res_notif = self.client.post("/api/device/notify", json=notif_payload, headers=headers)
        self.assertEqual(res_notif.status_code, 200)
        notif_json = res_notif.json()
        self.assertTrue(notif_json["success"])
        self.assertFalse(notif_json["delivered"])  # Queued, not delivered!
        self.assertEqual(notif_json["status"], "PENDING")
        msg_id = notif_json["message_id"]

        # Acknowledge notification delivery
        res_ack = self.client.post(f"/api/device/messages/{msg_id}/ack", headers=headers)
        self.assertEqual(res_ack.status_code, 200)
        self.assertEqual(res_ack.json()["status"], "DELIVERED")

        # Delete device
        res_del = self.client.delete("/api/device/devices/dev_test_tablet_01", headers=headers)
        self.assertEqual(res_del.status_code, 200)
        self.assertTrue(res_del.json()["success"])

        # Re-list: must be 0
        res_relist = self.client.get("/api/device/devices")
        self.assertEqual(res_relist.json()["total"], 0)

    def test_04_platform_identity_preservation_and_no_misleading_normalization(self):
        """Verifies Linux, macOS, and Browser are never reported as Windows or Android."""
        headers = {"Origin": "http://localhost:3000"}

        # 1. Linux desktop
        res_linux = self.client.post(
            "/api/device/register",
            json={"device_name": "Ubuntu Workstation", "device_type": "desktop", "platform_name": "linux"},
            headers=headers,
        )
        self.assertEqual(res_linux.status_code, 200)
        self.assertEqual(res_linux.json()["device"]["device_type"], "desktop")
        self.assertEqual(res_linux.json()["device"]["platform_name"], "linux")
        self.assertNotEqual(res_linux.json()["device"]["platform_name"], "windows")

        # 2. macOS laptop
        res_mac = self.client.post(
            "/api/device/register",
            json={"device_name": "MacBook Pro", "device_type": "laptop", "platform_name": "macos"},
            headers=headers,
        )
        self.assertEqual(res_mac.status_code, 200)
        self.assertEqual(res_mac.json()["device"]["device_type"], "laptop")
        self.assertEqual(res_mac.json()["device"]["platform_name"], "macos")
        self.assertNotEqual(res_mac.json()["device"]["platform_name"], "windows")

        # 3. Mobile browser
        res_browser = self.client.post(
            "/api/device/register",
            json={"device_name": "Chrome on Mobile", "device_type": "browser", "platform_name": "web"},
            headers=headers,
        )
        self.assertEqual(res_browser.status_code, 200)
        self.assertEqual(res_browser.json()["device"]["device_type"], "browser")
        self.assertEqual(res_browser.json()["device"]["platform_name"], "web")

    def test_05_platform_adapter_safety_and_process_protection(self):
        """Verifies process termination protection and Android package name validation."""
        win_adapter = WindowsPlatformAdapter()
        # Attempting to kill protected OS/runtime processes must be blocked
        term_res = win_adapter.terminate_application("python.exe")
        self.assertFalse(term_res["success"])
        self.assertIn("protected", term_res["error"].lower())

        term_res2 = win_adapter.terminate_application("csrss.exe")
        self.assertFalse(term_res2["success"])
        self.assertIn("protected", term_res2["error"].lower())

        # Android package validation
        android = AndroidPlatformAdapter()
        # Invalid package names with shell metacharacters or spaces must be rejected
        launch_bad = android.launch_application("com.evil; rm -rf /")
        self.assertFalse(launch_bad["success"])
        self.assertIn("invalid android package name", launch_bad["error"].lower())

        term_bad = android.terminate_application("bad package name!")
        self.assertFalse(term_bad["success"])
        self.assertIn("invalid android package name", term_bad["error"].lower())

        # Mock adapter must be marked as mock
        mock = MockPlatformAdapter()
        self.assertTrue(mock.get_platform_info().is_mock)

    def test_06_notification_delivery_semantics_and_user_isolation(self):
        """Verifies truthful delivery semantics, deduplication, and multi-tenant message isolation."""
        headers = {"Origin": "http://localhost:3000"}

        # Register device for current user
        reg_res = self.client.post(
            "/api/device/register",
            json={"device_id": "dev_iso_001", "device_name": "Isolated Dev", "device_type": "mobile", "platform_name": "android"},
            headers=headers,
        )
        self.assertEqual(reg_res.status_code, 200)

        # 1. Enqueue notification with idempotency key
        notif_res = self.client.post(
            "/api/device/notify",
            json={
                "title": "Alert 1",
                "body": "Check battery",
                "target_device_id": "dev_iso_001",
                "idempotency_key": "idem_msg_test_123",
            },
            headers=headers,
        )
        self.assertEqual(notif_res.status_code, 200)
        data = notif_res.json()
        self.assertEqual(data["status"], "PENDING")
        self.assertFalse(data["delivered"])

        # 2. Resend with same idempotency key: deduplicated without error
        resend_res = self.client.post(
            "/api/device/notify",
            json={
                "title": "Alert 1",
                "body": "Check battery",
                "target_device_id": "dev_iso_001",
                "idempotency_key": "idem_msg_test_123",
            },
            headers=headers,
        )
        self.assertEqual(resend_res.status_code, 200)
        self.assertTrue(resend_res.json().get("deduplicated"))

        # 3. Notification to non-existent device returns 404
        bad_notif = self.client.post(
            "/api/device/notify",
            json={"title": "Ghost", "body": "Hello", "target_device_id": "dev_ghost_999"},
            headers=headers,
        )
        self.assertEqual(bad_notif.status_code, 404)

        # 4. Multi-tenant isolation: switch user
        foreign_user = {"id": "usr_foreign_attacker", "email": "attacker@fusion.local", "role": "user"}
        app.dependency_overrides[get_current_user] = lambda: foreign_user

        # Foreign user cannot view or acknowledge other user's message
        ack_res = self.client.post("/api/device/messages/idem_msg_test_123/ack", headers=headers)
        self.assertEqual(ack_res.status_code, 404)

        msg_list = self.client.get("/api/device/messages")
        self.assertEqual(msg_list.status_code, 200)
        self.assertEqual(msg_list.json()["total"], 0)


if __name__ == "__main__":
    unittest.main()
