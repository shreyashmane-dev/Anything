"""
FUSION-AI — Test Suite for Natural, Concise, and Truthful Response System
Validates Workstream A requirements:
- Short, natural, human-friendly responses across all actions
- App launch: "Notepad launched.", "Chrome opened.", "Calculator opened.", "File Explorer opened."
- App close: "Notepad closed.", "Chrome closed."
- App already open: "Notepad is already open."
- App not found: "I couldn't find Notepad."
- Pronoun / Context reference resolution: "Close it." -> resolves to recent entity
- Multilingual natural formatting: Marathi and Hindi
- Total absence of diagnostic jargon (HWNDs, PIDs, internal DAG step numbers) from user responses
"""

import pytest
from backend.core.commander.response_formatter import (
    NaturalResponseFormatter,
    resolve_context_references,
    clean_app_name,
    LANG_EN,
    LANG_MR,
    LANG_HI,
)
from backend.core.commander.commander import MasterAICommander


class TestNaturalResponseFormatter:
    """Tests the centralized NaturalResponseFormatter for concise, natural messages."""

    def test_app_launch_concise_responses(self):
        # Notepad launches
        r_np = NaturalResponseFormatter.format_app_launch("notepad", "VISIBLE", language=LANG_EN)
        assert r_np == "Notepad launched."

        # Chrome opens
        r_ch = NaturalResponseFormatter.format_app_launch("google chrome", "VISIBLE", language=LANG_EN)
        assert r_ch == "Chrome opened."

        # Calculator opens
        r_calc = NaturalResponseFormatter.format_app_launch("calc", "VISIBLE", language=LANG_EN)
        assert r_calc == "Calculator opened."

        # File Explorer opens
        r_exp = NaturalResponseFormatter.format_app_launch("explorer", "VISIBLE", language=LANG_EN)
        assert r_exp == "File Explorer opened."

        # Settings opens
        r_set = NaturalResponseFormatter.format_app_launch("windows settings", "VISIBLE", language=LANG_EN)
        assert r_set == "Settings opened."

    def test_app_already_open(self):
        r_np = NaturalResponseFormatter.format_app_launch("notepad", "ALREADY_VISIBLE", language=LANG_EN)
        assert r_np == "Notepad is already open."

        r_ch = NaturalResponseFormatter.format_app_launch("chrome", "ALREADY_VISIBLE", language=LANG_EN)
        assert r_ch == "Chrome is already open."

    def test_app_not_installed(self):
        r = NaturalResponseFormatter.format_app_launch("photoshop", "NOT_INSTALLED", language=LANG_EN)
        assert r == "I couldn't find Photoshop."

    def test_app_ambiguous(self):
        r = NaturalResponseFormatter.format_app_launch("office", "AMBIGUOUS", candidates=["Word", "Excel"], language=LANG_EN)
        assert "Which application did you mean" in r
        assert "Word" in r and "Excel" in r

    def test_app_close(self):
        r_np = NaturalResponseFormatter.format_app_close("notepad", success=True, language=LANG_EN)
        assert r_np == "Notepad closed."

        r_ch = NaturalResponseFormatter.format_app_close("chrome", success=True, language=LANG_EN)
        assert r_ch == "Chrome closed."

        r_fail = NaturalResponseFormatter.format_app_close("notepad", success=False, error="Process not running", language=LANG_EN)
        assert "Notepad isn't currently open." in r_fail or "failed" in r_fail.lower()

    def test_productivity_concise_formatting(self):
        # Reminder created
        r_rem = NaturalResponseFormatter.format_productivity("create_reminder", "Doctor Appointment", success=True, language=LANG_EN)
        assert "Reminder" in r_rem

        # Note created
        r_note = NaturalResponseFormatter.format_productivity("create_note", "Project Ideas", success=True, language=LANG_EN)
        assert "note" in r_note.lower()

        # Task created
        r_task = NaturalResponseFormatter.format_productivity("create_task", "Review PR", success=True, language=LANG_EN)
        assert "task" in r_task.lower()

    def test_system_telemetry_concise_formatting(self):
        r_tel = NaturalResponseFormatter.format_system_telemetry({
            "cpu_percent": 14.5,
            "memory_percent": 48.2,
            "disk_percent": 62.0,
        }, language=LANG_EN)
        assert "CPU: 14%" in r_tel
        assert "RAM: 48%" in r_tel
        assert "Disk: 62%" in r_tel

    def test_zero_diagnostic_jargon_in_responses(self):
        """Verifies that HWND, PID, and internal DAG step numbers are eliminated."""
        bad_texts = [
            "Step 1 failed: Process with PID 1245 exited immediately.",
            "Activated window with HWND 0x1A40 and process ID 9821.",
            "Step 2: Completed execution of specialist SystemAutomationSpecialist.",
        ]
        for bad in bad_texts:
            clean = NaturalResponseFormatter.format_task_response(
                goal="Open notepad",
                steps=[{"step": 1, "specialist": "SystemAutomationSpecialist", "action": "open_app"}],
                step_results=[{"success": True, "action": "open_app", "message": bad, "data": {"hwnd": 12345, "pid": 6789}}],
                task_status="completed",
                language=LANG_EN,
                model_reply=bad,
            )
            assert "HWND" not in clean
            assert "PID" not in clean
            assert "Step 1" not in clean
            assert "Step 2" not in clean
            assert "Specialist" not in clean

    def test_multilingual_concise_formatting(self):
        # Marathi
        mr_np = NaturalResponseFormatter.format_app_launch("notepad", "VISIBLE", language=LANG_MR)
        assert "सुरू केले" in mr_np or "सुरू झाले" in mr_np or "उघडले" in mr_np

        mr_close = NaturalResponseFormatter.format_app_close("notepad", success=True, language=LANG_MR)
        assert "बंद केले" in mr_close

        # Hindi
        hi_np = NaturalResponseFormatter.format_app_launch("notepad", "VISIBLE", language=LANG_HI)
        assert "शुरू किया" in hi_np or "शुरू हो गया" in hi_np or "खुल गया" in hi_np or "खोल दिया" in hi_np

        hi_close = NaturalResponseFormatter.format_app_close("notepad", success=True, language=LANG_HI)
        assert "बंद कर दिया" in hi_close


class TestContextReferenceResolution:
    """Tests multi-turn pronoun resolution e.g., 'Open Chrome' -> 'Close it'."""

    def test_resolve_close_it_with_prior_app(self):
        context = [
            {"sender": "user", "content": "Open Chrome."},
            {"sender": "assistant", "content": "Chrome opened."},
        ]
        resolved = resolve_context_references("Close it.", context)
        assert "close chrome" in resolved.lower()

    def test_resolve_open_it_with_prior_app(self):
        context = [
            {"sender": "user", "content": "Where is Notepad?"},
            {"sender": "assistant", "content": "Notepad is installed."},
        ]
        resolved = resolve_context_references("Open it.", context)
        assert "open notepad" in resolved.lower()

    def test_resolve_delete_it_with_file(self):
        context = [
            {"sender": "user", "content": "Read report.txt"},
            {"sender": "assistant", "content": "File report.txt read successfully."},
        ]
        resolved = resolve_context_references("Delete it.", context)
        assert "delete report.txt" in resolved.lower()

    def test_resolve_without_pronouns_is_noop(self):
        prompt = "Open Calculator."
        resolved = resolve_context_references(prompt, [])
        assert resolved == prompt


class TestCommanderNaturalResponses:
    """Tests end-to-end AI Commander requests producing natural user responses."""

    def test_commander_notepad_open_and_close_with_context(self):
        commander = MasterAICommander()

        # 1. Open Notepad
        res1 = commander.process_request(prompt="Open Notepad.", user_id="test_user", language="en")
        assert res1.status == "completed"
        # Should be concise "Notepad launched." or "Notepad is already open."
        assert res1.response_text in ("Notepad launched.", "Notepad opened.", "Notepad is already open.", "Notepad started, but I couldn't confirm that it opened.")

        # 2. Contextual "Close it." (Category C sensitive action -> requires confirmation)
        conv_context = [
            {"sender": "user", "content": "Open Notepad."},
            {"sender": "assistant", "content": res1.response_text},
        ]
        res2 = commander.process_request(prompt="Close it.", user_id="test_user", language="en", conversation_context=conv_context)
        assert res2.status == "pending_confirmation"
        assert "close" in res2.response_text.lower() or "terminate" in res2.response_text.lower() or "notepad" in res2.response_text.lower()
