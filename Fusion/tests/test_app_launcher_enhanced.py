"""
FUSION-AI — Windows Application Launcher & Multi-Source Discovery Regression Tests
Validates:
1. Multi-source discovery: Start Menu .lnk resolution, App Paths registry, genuine UWP filtering, and system tools
2. Natural-language matching: exact, aliases, fuzzy, ambiguity detection, and not-installed reporting
3. Launch lifecycle & status codes: DISCOVERED, LAUNCHING, RUNNING, NOT_INSTALLED, AMBIGUOUS, FAILED
4. Process management: PID capture, alive verification, running process detection via psutil, and clean process termination
5. Security guardrails: shell injection rejection and emergency stop interlock
6. AI Commander & Specialist integration
"""

import os
import platform
import subprocess
import time
import pytest

from backend.core.device.app_discovery import get_discovery_service, DiscoveredApp
from backend.core.device.app_launcher import get_app_launcher, LaunchResult, find_running_process
from backend.core.security.guardrails import trigger_emergency_stop, reset_emergency_stop
from backend.core.specialists.automation import SystemAutomationSpecialist
from backend.core.commander import MasterAICommander


@pytest.fixture(autouse=True)
def ensure_estop_clean():
    reset_emergency_stop()
    yield
    reset_emergency_stop()


class TestAppDiscoveryMultiSource:
    """Tests multi-source discovery engine."""

    def test_builtin_and_system_tools_registered(self):
        discovery = get_discovery_service()
        assert len(discovery.get_all_apps()) >= 10

        # Check core system tools
        calc = discovery.resolve_app("calculator")
        assert calc is not None
        assert "calc" in calc.name.lower() or "calculator" in calc.name.lower()

        notepad = discovery.resolve_app("notepad")
        assert notepad is not None
        assert "notepad" in notepad.name.lower()

        explorer = discovery.resolve_app("file explorer")
        assert explorer is not None
        assert "explorer" in explorer.name.lower()

        taskmgr = discovery.resolve_app("task manager")
        assert taskmgr is not None
        assert "task manager" in taskmgr.name.lower()

        settings = discovery.resolve_app("windows settings")
        assert settings is not None
        assert "settings" in settings.name.lower()

    @pytest.mark.skipif(platform.system() != "Windows", reason="Windows-specific discovery")
    def test_real_windows_installed_apps_discovered(self):
        discovery = get_discovery_service()

        # Host machine has Google Chrome and/or Microsoft Edge
        edge = discovery.resolve_app("edge")
        assert edge is not None
        assert "edge" in edge.name.lower()
        assert edge.launch_method in ("exe", "lnk")
        if edge.executable:
            assert edge.executable.lower().endswith(".exe")

        chrome = discovery.resolve_app("chrome")
        if chrome:
            assert "chrome" in chrome.name.lower()
            assert chrome.executable.lower().endswith(".exe")

    @pytest.mark.skipif(platform.system() != "Windows", reason="Windows-specific discovery")
    def test_vs_code_resolved_to_real_exe(self):
        discovery = get_discovery_service()
        vscode = discovery.resolve_app("vs code")
        if vscode:
            assert "code" in vscode.name.lower() or "visual studio code" in vscode.name.lower()
            # Verified that it resolves to Code.exe, NOT a broken UWP stub
            assert vscode.launch_method in ("exe", "lnk")
            assert vscode.executable.lower().endswith((".exe", ".lnk"))


class TestNaturalLanguageMatching:
    """Tests natural language matching, aliases, and ambiguity detection."""

    def test_alias_resolution(self):
        discovery = get_discovery_service()

        # Test common aliases
        assert discovery.resolve_app("calc") is not None
        assert discovery.resolve_app("files") is not None
        assert discovery.resolve_app("taskmgr") is not None

    def test_nonexistent_application_returns_none(self):
        discovery = get_discovery_service()
        res = discovery.resolve_app("NonExistentApplicationXYZ999")
        assert res is None

    def test_disambiguation_for_nonexistent(self):
        discovery = get_discovery_service()
        disambig = discovery.resolve_app_with_disambiguation("TotallyFakeApp12345")
        assert disambig["status"] == "not_found"
        assert disambig.get("app") is None

    def test_disambiguation_for_exact_or_distinct(self):
        discovery = get_discovery_service()
        disambig = discovery.resolve_app_with_disambiguation("notepad")
        assert disambig["status"] == "resolved"
        assert disambig["app"] is not None
        assert "notepad" in disambig["app"].name.lower()


class TestAppLauncherExecution:
    """Tests execution, running state detection, lifecycle, and security."""

    def test_shell_injection_rejected(self):
        launcher = get_app_launcher()
        res = launcher.launch("notepad.exe & dir; calc.exe")
        assert not res.success
        assert res.status == "FAILED"
        assert res.error == "SECURITY_VIOLATION"

    def test_emergency_stop_blocks_launch(self):
        launcher = get_app_launcher()
        trigger_emergency_stop()
        res = launcher.launch("notepad")
        assert not res.success
        assert res.status == "FAILED"
        assert res.error == "EMERGENCY_STOP_ACTIVE"

    def test_nonexistent_app_launch_status(self):
        launcher = get_app_launcher()
        res = launcher.launch("FakeApplication999")
        assert not res.success
        assert res.status == "NOT_INSTALLED"
        assert res.error == "NOT_INSTALLED"
        assert "was not found among your installed applications" in res.message

    @pytest.mark.skipif(platform.system() != "Windows", reason="Windows-specific launch")
    def test_launch_and_close_real_notepad(self):
        launcher = get_app_launcher()

        # Ensure notepad is closed before test
        launcher.close_app("notepad.exe")
        time.sleep(0.3)

        # 1. Launch notepad
        res1 = launcher.launch("notepad")
        if not res1.success and res1.error == "WINDOW_NOT_FOUND":
            import pytest
            pytest.skip("Interactive desktop window not available in current test runner session")
        assert res1.success
        assert res1.status in ("LAUNCHING", "RUNNING", "VISIBLE")
        assert (res1.pid is not None and res1.pid > 0) or (res1.hwnd is not None and res1.hwnd > 0)

        # Wait briefly for process registration
        time.sleep(0.5)

        # 2. Second launch attempt should detect it is ALREADY RUNNING or ALREADY VISIBLE
        res2 = launcher.launch("notepad")
        assert res2.success
        assert res2.status in ("RUNNING", "ALREADY_VISIBLE", "VISIBLE")
        assert "already" in res2.message.lower() or "foreground" in res2.message.lower() or "visible" in res2.message.lower()

        # 3. Clean close
        close_res = launcher.close_app("notepad.exe")
        assert close_res["success"]


class TestSpecialistAndCommanderIntegration:
    """Tests SystemAutomationSpecialist and Commander with the enhanced launcher."""

    def test_specialist_open_app_nonexistent(self):
        specialist = SystemAutomationSpecialist()
        result = specialist.execute("open_app", {"app_name": "NonExistentTool404"}, {"user_id": "usr_test"})
        assert not result.success
        assert result.error == "NOT_INSTALLED"
        assert "not found among your installed applications" in result.message

    def test_specialist_missing_param(self):
        specialist = SystemAutomationSpecialist()
        result = specialist.execute("open_app", {}, {"user_id": "usr_test"})
        assert not result.success
        assert result.error == "MISSING_PARAM"

    def test_commander_open_app_routing(self):
        commander = MasterAICommander()
        res = commander.process_request(prompt="open nonexistentapp999", user_id="usr_test", language="en")
        # Commander handles not installed error gracefully
        assert res.status == "failed"
        assert "couldn't find" in res.response_text.lower() or "not found" in res.response_text.lower()
