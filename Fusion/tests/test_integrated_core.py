"""
FUSION-AI — Test Suite for Integrated Core Components
Tests ADB hardware management, Android bridge integration, app alias security,
and desktop process lifecycle.
"""

import unittest
from unittest.mock import MagicMock, patch

from backend.core.companion.adb_manager import ADBManager
from backend.core.specialists.android import AndroidBridgeSpecialist
from backend.core.specialists.automation import SystemAutomationSpecialist
from backend.core.security.guardrails import (
    validate_executable_name,
    SecurityViolation,
)


class TestIntegratedCore(unittest.TestCase):
    def setUp(self):
        self.adb = ADBManager(adb_path="mock_adb")
        self.android_spec = AndroidBridgeSpecialist(adb_manager=self.adb)
        self.automation_spec = SystemAutomationSpecialist()

    def test_app_aliases_resolution(self):
        """Verifies friendly names resolve to allowed Windows binaries."""
        self.assertEqual(validate_executable_name("calculator"), "calc.exe")
        self.assertEqual(validate_executable_name("calc"), "calc.exe")
        self.assertEqual(validate_executable_name("notepad"), "notepad.exe")
        self.assertEqual(validate_executable_name("task manager"), "taskmgr.exe")
        self.assertEqual(validate_executable_name("vs code"), "code.exe")
        self.assertEqual(validate_executable_name("chrome"), "chrome.exe")

    def test_unauthorized_executable_blocked(self):
        """Ensures arbitrary binaries raise SecurityViolation."""
        with self.assertRaises(SecurityViolation):
            validate_executable_name("powershell_malicious.exe")
        with self.assertRaises(SecurityViolation):
            validate_executable_name("mimikatz.exe")

    @patch.object(ADBManager, "is_adb_available", return_value=True)
    @patch.object(ADBManager, "_run_adb")
    def test_adb_list_devices(self, mock_run, mock_avail):
        """Verifies ADB devices parsing."""
        mock_run.return_value = {
            "success": True,
            "stdout": "List of devices attached\nRF8N1234567 device product:pixel7 model:Pixel_7 device:panther\n192.168.1.55:5555 device product:galaxy model:SM_G998B device:o1s",
            "stderr": "",
            "code": 0,
        }

        devices = self.adb.list_devices()
        self.assertEqual(len(devices), 2)
        self.assertEqual(devices[0]["serial"], "RF8N1234567")
        self.assertEqual(devices[0]["model"], "Pixel 7")
        self.assertFalse(devices[0]["is_wireless"])

        self.assertEqual(devices[1]["serial"], "192.168.1.55:5555")
        self.assertEqual(devices[1]["model"], "SM G998B")
        self.assertTrue(devices[1]["is_wireless"])

    @patch.object(ADBManager, "is_adb_available", return_value=True)
    @patch.object(ADBManager, "_run_adb")
    def test_adb_battery_stats(self, mock_run, mock_avail):
        """Verifies battery dumpsys parsing."""
        mock_run.return_value = {
            "success": True,
            "stdout": "Current Battery Service state:\n  AC powered: true\n  status: 2\n  health: 2\n  present: true\n  level: 94\n  scale: 100\n  temperature: 312\n",
            "stderr": "",
            "code": 0,
        }

        battery = self.adb.get_battery_stats("serial123")
        self.assertEqual(battery["level"], 94)
        self.assertEqual(battery["status"], "Charging")
        self.assertEqual(battery["temperature_c"], 31.2)

    @patch.object(ADBManager, "is_adb_available", return_value=True)
    def test_android_specialist_with_live_adb(self, mock_avail):
        """Verifies specialist prefers live ADB device over simulated fallback."""
        with patch.object(self.adb, "list_devices") as mock_list, \
             patch.object(self.adb, "get_battery_stats") as mock_bat:
            mock_list.return_value = [{
                "serial": "adb_usb_001",
                "model": "Pixel 7 Pro",
                "state": "device",
                "details": "model:Pixel_7_Pro",
                "is_wireless": False,
            }]
            mock_bat.return_value = {"level": 82, "status": "Discharging", "temperature_c": 29.5}

            result = self.android_spec.execute("get_device_status", {}, {"user_id": "usr_default"})
            self.assertTrue(result.success)
            self.assertEqual(result.data["type"], "adb_hardware")
            self.assertEqual(result.data["name"], "Pixel 7 Pro")
            self.assertEqual(result.data["battery"], 82)

    @patch("psutil.process_iter")
    @patch("subprocess.run")
    def test_automation_close_app(self, mock_sub, mock_iter):
        """Verifies closing allowlisted apps."""
        mock_proc = MagicMock()
        mock_proc.info = {"name": "notepad.exe", "pid": 1234}
        mock_iter.return_value = [mock_proc]
        mock_sub.return_value = MagicMock(returncode=0)
        res = self.automation_spec.execute("close_app", {"app_name": "notepad"}, {})
        self.assertTrue(res.success)
        self.assertIn("notepad.exe", res.message)

    def test_automation_close_app_unauthorized_blocked(self):
        """Verifies closing non-allowlisted apps is blocked."""
        res = self.automation_spec.execute("close_app", {"app_name": "unknown_exploit"}, {})
        self.assertFalse(res.success)
        self.assertEqual(res.error, "SECURITY_VIOLATION")


if __name__ == "__main__":
    unittest.main()

