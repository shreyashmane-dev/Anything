"""
FUSION-AI — Audit Repair Acceptance & Regression Tests
Covers real Windows application launching (all 7 target apps), natural-language
General Directives, confirmation gating, verifier truthfulness, and wake-word capability metadata.
"""

import platform
import pytest

from backend.core.commander import get_commander
from backend.core.tools.contracts import ToolErrorCode
from backend.core.tools.engine import ToolExecutionEngine
from backend.core.tools.registry import get_tool_registry
from backend.core.tools.verifier import ExecutionVerifier
from backend.core.voice.manager import VoiceManager


def test_commander_singleton_shared():
    """Verify get_commander() returns the single shared MasterAICommander instance."""
    c1 = get_commander()
    c2 = get_commander()
    assert c1 is c2


def test_general_directives_end_to_end():
    """Verify natural-language directives extract parameters, route deterministically, and verify outputs."""
    commander = get_commander()

    math_res = commander.process_request("What is 25 * 4?", user_id="test_audit_user")
    assert math_res.status == "completed"
    assert "100" in math_res.response_text

    explain_res = commander.process_request("Explain what transformer attention is.", user_id="test_audit_user")
    assert explain_res.status == "completed"
    assert "what " not in explain_res.response_text.lower()
    assert "transformer attention" in explain_res.response_text.lower()

    note_res = commander.process_request(
        "Create a note titled Audit Repair Test with content Verifying parameter extraction.",
        user_id="test_audit_user",
    )
    assert note_res.status == "completed"
    assert note_res.step_results[0]["verification"]["status"] == "VERIFIED"
    assert note_res.step_results[0]["verification"]["actual_observations"]["stored_title"] == "Audit Repair Test"

    rem_res = commander.process_request(
        "Remind me to review audit logs tomorrow at 9am.",
        user_id="test_audit_user",
    )
    assert rem_res.status == "completed"
    assert rem_res.step_results[0]["verification"]["status"] == "VERIFIED"


def test_close_app_does_not_require_confirmation_while_delete_file_does():
    """Verify close_app runs without approval prompt while destructive delete_file still requires confirmation."""
    commander = get_commander()
    res_close = commander.process_request("Close Notepad.", user_id="test_audit_user")
    assert res_close.requires_confirmation is False
    assert res_close.status != "pending_confirmation"

    res_del = commander.process_request("Delete secret_notes.txt.", user_id="test_audit_user")
    assert res_del.status == "pending_confirmation"
    assert res_del.requires_confirmation is True
    assert res_del.pending_step is not None
    assert res_del.pending_step["action"] == "delete_file"


def test_verifier_and_engine_never_report_false_success_on_failed_launch(monkeypatch):
    """Verify ToolExecutionEngine & ExecutionVerifier fail cleanly when launcher reports failure."""
    registry = get_tool_registry()
    tool_def = registry.get("open_app")
    assert tool_def is not None

    verifier = ExecutionVerifier()
    ver = verifier.verify_postconditions(
        tool=tool_def,
        parameters={"app_name": "Task Manager"},
        output={"success": False, "status": "FAILED", "error": "EXIT_CODE_2147500036"},
    )
    assert str(ver.status).endswith("FAILED") or getattr(ver.status, "value", ver.status) == "FAILED"

    orig_get_adapter = registry.get_adapter

    class _FailingAdapter:
        def check_availability(self, action):
            return True, "ok"

        def execute(self, action, parameters, context):
            return {"success": False, "status": "WINDOW_NOT_FOUND", "error": "WINDOW_NOT_FOUND"}

    monkeypatch.setattr(
        registry,
        "get_adapter",
        lambda name: _FailingAdapter() if name == "open_app" else orig_get_adapter(name),
    )
    engine = ToolExecutionEngine(registry=registry, verifier=verifier)
    res = engine.execute_tool("open_app", {"app_name": "Paint"}, user_id="test_audit_user", step_id="stp_fail")
    assert res.success is False
    assert getattr(res.error_code, "value", res.error_code) in (
        ToolErrorCode.VERIFICATION_FAILED.value,
        ToolErrorCode.ADAPTER_FAILURE.value,
    )


def test_voice_wakeword_status_distinguishes_transcript_vs_acoustic():
    """Verify WakeWordStatus explicitly marks continuous acoustic detection unavailable and lists fallbacks."""
    vm = VoiceManager()
    status = vm.get_wakeword_status().model_dump()
    assert status["detection_mode"] == "transcript_based"
    assert status["continuous_acoustic"] is False
    assert "vad_fallback" in status["fallback_modes"]
    assert "ptt" in status["fallback_modes"]


@pytest.mark.skipif(platform.system() != "Windows", reason="Real Windows application launch acceptance test")
@pytest.mark.parametrize(
    "prompt",
    [
        "Open Chrome.",
        "Open Notepad.",
        "Open Calculator.",
        "Open File Explorer.",
        "Open VS Code.",
        "Open Task Manager.",
        "Open Paint.",
    ],
)
def test_real_windows_app_launch_acceptance(prompt: str):
    """Real Windows acceptance test for all 7 target desktop applications."""
    commander = get_commander()
    res = commander.process_request(prompt, user_id="test_audit_windows")
    assert res.status == "completed", f"{prompt} failed: {res.response_text} | steps={res.step_results}"
    assert res.step_results, f"{prompt} returned no step results"
    ver = res.step_results[0].get("verification") or {}
    assert ver.get("status") == "VERIFIED", f"{prompt} verification failed: {ver}"
