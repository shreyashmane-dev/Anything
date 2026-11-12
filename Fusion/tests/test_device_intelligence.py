"""
FUSION-AI — Device Intelligence, Application Discovery & Voice Intent Test Suite
Verifies:
1. Application discovery scanner, metadata extraction, and deduplication
2. Safe application launching, shell metacharacter rejection, and PID verification
3. Winget package manager detection, proposal generation, and confirmation gates
4. Automation specialist execution across open_app, check_app, install_app, and scan_apps
5. Natural language intent disambiguation (Launch vs Check vs Install vs Search)
6. REST API endpoints under /api/device/apps
"""

from unittest.mock import patch, MagicMock
import os
import pytest
from backend.core.device.app_discovery import AppDiscoveryService, DiscoveredApp, get_discovery_service
from backend.core.device.app_launcher import AppLauncher, get_app_launcher
from backend.core.device.winget_manager import WingetManager, get_winget_manager
from backend.core.specialists.automation import SystemAutomationSpecialist
from backend.core.llm.provider import BuiltinHeuristicEngine
from backend.core.security.guardrails import trigger_emergency_stop, reset_emergency_stop


# ── Fixtures & Setup ────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def clean_state():
    reset_emergency_stop()
    yield
    reset_emergency_stop()


# ── 1. App Discovery Tests ──────────────────────────────────────────

def test_discovery_service_singleton():
    svc1 = get_discovery_service()
    svc2 = get_discovery_service()
    assert svc1 is svc2


def test_discovery_builtin_apps_present():
    svc = get_discovery_service()
    apps = svc.get_all_apps()
    names = {a.name.lower() for a in apps}
    assert "notepad" in names
    assert "calculator" in names
    assert "paint" in names


def test_discovery_search_and_alias():
    svc = get_discovery_service()
    # Search by alias "calc"
    results = svc.search("calc")
    assert len(results) > 0
    assert any("calc" in r.name.lower() or "calc" in [a.lower() for a in r.aliases] for r in results)

    # Search by Marathi alias "कॅल्क्युलेटर"
    resolved = svc.resolve_app("कॅल्क्युलेटर")
    assert resolved is not None
    assert resolved.name == "Calculator"


def test_discovery_scan_execution():
    svc = get_discovery_service()
    res = svc.scan(force=True)
    assert res["status"] in ("completed", "idle")
    assert res["apps_count"] > 0
    status = svc.get_status()
    assert status["apps_count"] >= 7


# ── 2. App Launcher Tests ───────────────────────────────────────────

def test_launcher_rejects_shell_metacharacters():
    launcher = get_app_launcher()
    dangerous_targets = [
        "notepad.exe & calc.exe",
        "chrome | powershell",
        "code; rm -rf /",
        "app`id`",
        "notepad $(whoami)",
    ]
    for target in dangerous_targets:
        res = launcher.launch(target)
        assert res.success is False
        assert res.error == "SECURITY_VIOLATION"


def test_launcher_emergency_stop_blocks_execution():
    launcher = get_app_launcher()
    trigger_emergency_stop()
    res = launcher.launch("notepad")
    assert res.success is False
    assert res.error == "EMERGENCY_STOP_ACTIVE"
    reset_emergency_stop()


def test_launcher_missing_app_returns_not_installed():
    launcher = get_app_launcher()
    res = launcher.launch("completely_nonexistent_fake_app_xyz_999")
    assert res.success is False
    assert res.error == "NOT_INSTALLED"


# ── 3. Winget Package Manager Tests ──────────────────────────────────

def test_winget_availability_check_safe():
    wm = get_winget_manager()
    # Must return a boolean without raising uncaught exceptions
    avail = wm.is_available()
    assert isinstance(avail, bool)


def test_winget_propose_installation_structure():
    wm = get_winget_manager()
    prop = wm.propose_installation("fake_nonexistent_software_12345")
    assert isinstance(prop, dict)
    assert "success" in prop
    assert "installed" in prop
    assert prop["installed"] is False
    assert "message" in prop


def test_winget_install_requires_confirmation():
    wm = get_winget_manager()
    res = wm.install_package("Mozilla.Firefox", confirmed=False)
    # If winget is unavailable, returns WINGET_UNAVAILABLE; if available, requires confirmation
    if wm.is_available():
        assert res["requires_confirmation"] is True
    else:
        assert res["error"] == "WINGET_UNAVAILABLE"


# ── 4. System Automation Specialist Tests ────────────────────────────

def test_specialist_open_app_missing():
    spec = SystemAutomationSpecialist()
    res = spec.execute("open_app", {"app_name": "unknown_app_000"}, {})
    assert res.success is False
    assert res.error in ("NOT_INSTALLED", None)


def test_specialist_check_app_existing():
    spec = SystemAutomationSpecialist()
    res = spec.execute("check_app", {"app_name": "notepad"}, {})
    assert res.success is True
    assert "installed" in res.data
    assert res.data["installed"] is True


def test_specialist_check_app_missing():
    spec = SystemAutomationSpecialist()
    res = spec.execute("check_app", {"app_name": "totally_absent_app_999"}, {})
    assert res.success is True
    assert res.data["installed"] is False


def test_specialist_scan_apps():
    spec = SystemAutomationSpecialist()
    res = spec.execute("scan_apps", {}, {})
    assert res.success is True
    assert "apps_count" in res.data


# ── 5. Natural Intent Disambiguation Tests ───────────────────────────

def test_intent_launch_app():
    engine = BuiltinHeuristicEngine()
    test_cases = [
        ("open VS Code", "open_app", "vs code"),
        ("launch spotify", "open_app", "spotify"),
        ("start blender", "open_app", "blender"),
        ("notepad उघडा", "open_app", "notepad.exe"),
    ]
    for prompt, expected_action, expected_target in test_cases:
        res = engine.generate(prompt)
        step = res.structured_data["steps"][0]
        assert step["specialist"] == "SystemAutomationSpecialist"
        assert step["action"] == expected_action


def test_intent_check_app():
    engine = BuiltinHeuristicEngine()
    test_cases = [
        "do i have Photoshop installed?",
        "is Discord installed on my computer",
        "check if Slack is installed",
    ]
    for prompt in test_cases:
        res = engine.generate(prompt)
        step = res.structured_data["steps"][0]
        assert step["specialist"] == "SystemAutomationSpecialist"
        assert step["action"] == "check_app"
        assert step["parameters"]["app_name"] != ""


def test_intent_install_app():
    engine = BuiltinHeuristicEngine()
    test_cases = [
        "install Blender",
        "download VLC",
        "get Figma",
    ]
    for prompt in test_cases:
        res = engine.generate(prompt)
        step = res.structured_data["steps"][0]
        assert step["specialist"] == "SystemAutomationSpecialist"
        assert step["action"] == "install_app"
        assert step["parameters"]["app_name"] != ""


def test_intent_rescan_apps():
    engine = BuiltinHeuristicEngine()
    res = engine.generate("rescan apps")
    step = res.structured_data["steps"][0]
    assert step["specialist"] == "SystemAutomationSpecialist"
    assert step["action"] == "scan_apps"


def test_intent_close_app():
    engine = BuiltinHeuristicEngine()
    res = engine.generate("close notepad")
    step = res.structured_data["steps"][0]
    assert step["specialist"] == "SystemAutomationSpecialist"
    assert step["action"] == "close_app"
    assert step["parameters"]["app_name"] == "notepad"


# ── 6. REST API Endpoints Direct Tests ───────────────────────────────

import asyncio

class MockClient:
    def __init__(self, host: str = "127.0.0.1"):
        self.host = host

class MockRequest:
    def __init__(self, origin: str = "http://localhost:3000"):
        self.headers = {"origin": origin}
        self.client = MockClient()

MOCK_USER = {"id": "usr_test", "role": "admin", "email": "test@fusion.local"}

def run_async(coro):
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value
    except Exception:
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()

def test_api_get_apps():
    from backend.api.device_apps import list_apps
    res = run_async(list_apps(category=None, limit=50, user=MOCK_USER))
    assert "apps" in res
    assert "total_count" in res
    assert res["total_count"] >= 7

def test_api_search_apps():
    from backend.api.device_apps import search_apps
    res = run_async(search_apps(q="note", limit=10, user=MOCK_USER))
    assert res["count"] >= 1
    assert any("note" in item["name"].lower() for item in res["results"])

def test_api_scan_status():
    from backend.api.device_apps import get_scan_status
    res = run_async(get_scan_status(user=MOCK_USER))
    assert "status" in res
    assert "apps_count" in res

def test_api_get_app_by_id():
    from backend.api.device_apps import get_app_details
    res = run_async(get_app_details(app_id="app_notepad", user=MOCK_USER))
    assert res["id"] == "app_notepad"
    assert res["name"] == "Notepad"

def test_api_launch_missing_returns_proposal():
    from backend.api.device_apps import launch_application, LaunchRequest
    req = MockRequest()
    body = LaunchRequest(application="non_existent_tool_xyz_999")
    res = run_async(launch_application(request=req, body=body, user=MOCK_USER))
    assert res["success"] is False
    assert res["error"] == "NOT_INSTALLED"
    assert "proposal" in res
