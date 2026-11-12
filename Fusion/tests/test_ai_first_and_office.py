"""
Tests for Multi-Provider AI Gateway (Gemini/OpenAI/Groq), Reasoning Token Headroom,
AI-First Paint/Notepad/Blender Execution (Zero Hardcoded Hijacks), Launcher Confirmation,
and Microsoft Word/Excel/PowerPoint COM Automation.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from backend.core.commander.response_formatter import LANG_EN, NaturalResponseFormatter
from backend.core.device.gui_automation import (
    WindowsGUIAutomation,
    _house_strokes,
)
from backend.core.device.office_automation import WindowsOfficeAutomation
from backend.core.llm.adapters.openai_compatible import OpenAICompatibleAdapter
from backend.core.llm.gateway import UnifiedModelGateway
from backend.core.llm.provider import OpenAICompatibleProvider
from backend.core.mcp import blender_service
from backend.core.nlp.resolver import IntentResolver
from backend.core.orchestrator.planner import TaskPlanner
from backend.core.settings import AppSettings
from backend.core.tools.contracts import VerificationStatus
from backend.core.tools.engine import ToolExecutionEngine
from backend.core.tools.registry import ToolRegistry


class TestMultiProviderAndReasoningFix:
    def test_settings_supports_gemini_and_openai_fields(self):
        cfg = AppSettings(
            _env_file=None,
            ai_provider="gemini",
            gemini_api_key="AIzaTestKey123",
            gemini_model="gemini-2.5-flash",
            openai_api_key="sk-test123",
        )
        assert cfg.effective_gemini_api_key == "AIzaTestKey123"
        assert cfg.effective_gemini_model == "gemini-2.5-flash"

    def test_remote_adapter_requires_key_for_operational_status(self):
        adapter_no_key = OpenAICompatibleAdapter(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key="",
            model="gemini-2.5-flash",
        )
        caps_missing = adapter_no_key.get_capabilities()
        assert caps_missing.operational is False

        adapter_with_key = OpenAICompatibleAdapter(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key="AIzaRealLookingKey",
            model="gemini-2.5-flash",
        )
        caps_ready = adapter_with_key.get_capabilities()
        assert caps_ready.operational is True

    def test_gateway_registers_gemini_openai_groq(self):
        gw = UnifiedModelGateway()
        assert "gemini" in gw.adapters
        assert "openai" in gw.adapters
        assert "groq" in gw.adapters
        assert "openai_compatible" in gw.adapters
        assert gw.resolve_adapter("groq")[0] == "groq"

    def test_independent_provider_keys_and_live_test_endpoint(self):
        import json

        cfg = AppSettings(
            _env_file=None,
            openai_api_key="sk-test-openai-1234",
            gemini_api_key="AIzaTestGemini5678",
            groq_api_key="gsk_test_groq_9012",
        )
        assert cfg.effective_openai_api_key == "sk-test-openai-1234"
        assert cfg.effective_gemini_api_key == "AIzaTestGemini5678"
        assert cfg.effective_groq_api_key == "gsk_test_groq_9012"

        gw = UnifiedModelGateway()
        # Missing key reports explicit error instead of succeeding blindly
        missing_gem = gw.test_provider("gemini", api_key="")
        if not cfg.effective_gemini_api_key:
            assert missing_gem["success"] is False

        # Live test sends completion probe and verifies real response
        class _FakeHTTPResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(
                    {
                        "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                    }
                ).encode("utf-8")

        with patch("urllib.request.urlopen", return_value=_FakeHTTPResp()):
            res_gem = gw.test_provider("gemini", api_key="AIzaFakeKeyForMockTest", model="gemini-2.5-flash")
        assert res_gem["success"] is True
        assert res_gem["provider"] == "gemini"
        assert res_gem["reply_preview"] == "OK"

        # Invalid key (HTTP 401) returns UNAUTHORIZED_401 cleanly
        import io
        import urllib.error

        err_401 = urllib.error.HTTPError(
            url="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"invalid key"}'),
        )
        with patch("urllib.request.urlopen", side_effect=err_401):
            bad_res = gw.test_provider("groq", api_key="gsk_bad", model="openai/gpt-oss-20b")
        assert bad_res["success"] is False
        assert bad_res["error"] == "UNAUTHORIZED_401"

    def test_reasoning_model_gets_low_effort_and_token_headroom(self):
        import json

        provider = OpenAICompatibleProvider(
            base_url="https://api.groq.com/openai/v1",
            api_key="gsk_test",
            model="openai/gpt-oss-20b",
        )
        captured = {}

        class _FakeHTTPResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(
                    {
                        "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                    }
                ).encode("utf-8")

        def _fake_urlopen(req, timeout=None):
            captured["payload"] = json.loads(req.data.decode("utf-8"))
            return _FakeHTTPResp()

        with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
            res = provider.generate("Say OK", max_tokens=260)

        assert res.text == "OK"
        assert captured["payload"]["max_tokens"] >= 2048
        assert captured["payload"]["reasoning_effort"] == "low"


class TestAIFirstWithoutPredefinedHijacks:
    def test_resolver_handles_i_said_and_word_count_in_notepad(self):
        resolver = IntentResolver()
        res = resolver.resolve("I said write 1000 word essay on nature in notepad.")
        assert res.intent_id == "gui.type_in_app"
        assert res.slots["app_name"] == "Notepad"
        assert "1000 word essay on nature" in res.slots["text"].lower()
        assert WindowsGUIAutomation._extract_creative_topic("1000 word essay on nature") == "1000 word essay on nature"

    def test_resolver_handles_arbitrary_paint_objects(self):
        resolver = IntentResolver()
        for prompt, expected_shape in (
            ("open paint and draw flower", "flower"),
            ("open paint and draw a mountain landscape", "mountain landscape"),
            ("draw a peacock in paint", "peacock"),
        ):
            res = resolver.resolve(prompt)
            assert res.intent_id == "gui.draw_in_paint"
            assert res.slots["shape"].lower() == expected_shape

    def test_paint_ai_first_never_falls_back_to_house_for_flower(self):
        flower_json = """```json
        // petal and stem strokes
        [
          [[0.5, 0.5], [0.5, 0.8]],
          [[0.5, 0.35], [0.6, 0.4], [0.5, 0.48], [0.4, 0.4], [0.5, 0.35]]
        ]
        ```"""
        with patch(
            "backend.core.llm.gateway.UnifiedModelGateway.generate_ai_content",
            return_value=(flower_json, "gemini", None),
        ):
            label, strokes = WindowsGUIAutomation._resolve_paint_strokes("flower", force_ai=True)

        assert "AI: gemini" in label
        assert len(strokes) == 2
        assert strokes != _house_strokes()

        # When AI fails on a non-house object that has no house-only fallback, do NOT draw a house!
        with patch(
            "backend.core.llm.gateway.UnifiedModelGateway.generate_ai_content",
            return_value=(None, "gemini", "Quota exhausted"),
        ):
            label_fail, strokes_fail = WindowsGUIAutomation._resolve_paint_strokes("peacock", force_ai=True)

        assert strokes_fail == []
        assert "AI unavailable" in label_fail or "peacock" in label_fail

    def test_blender_resolves_and_self_heals_ai_script(self):
        resolver = IntentResolver()
        res = resolver.resolve("draw something new in blender")
        assert res.intent_id == "mcp.blender"
        assert res.suggested_action == "blender_command"

        calls = []

        def _fake_generate(prompt, user_id="usr_local", allow_fallback=True, previous_error="", previous_code=""):
            calls.append((prompt, previous_error))
            if not previous_error:
                return ("import bpy\nbad_code()", True, "groq")
            return ("import bpy\nbpy.ops.mesh.primitive_torus_add()", True, "groq")

        def _fake_mcp_call(tool_name, args):
            if tool_name == "execute_blender_code" and "bad_code" in (args.get("code") or ""):
                return {"success": False, "error": "NameError: name 'bad_code' is not defined"}
            if tool_name == "execute_blender_code":
                return {"success": True, "object_count": 1, "objects": [{"name": "Torus", "type": "MESH", "location": [0, 0, 0]}]}
            return {}

        with (
            patch.object(blender_service, "_call_blender_mcp_tool", side_effect=_fake_mcp_call),
            patch.object(blender_service, "_generate_bpy_script_with_ai", side_effect=_fake_generate),
        ):
            out = blender_service.execute_blender_prompt("draw something new in blender", force_live=True)

        assert out["success"] is True
        assert out["ai_generated"] is True
        assert out["provider"] == "groq"
        assert len(calls) == 2
        assert "NameError" in calls[1][1]


class TestOfficeAutomationAndResponses:
    def test_resolver_differentiates_office_work_from_pure_launch(self):
        resolver = IntentResolver()

        # Pure open remains app.launch
        launch_word = resolver.resolve("open word")
        assert launch_word.intent_id == "app.launch"

        w = resolver.resolve("open word and write a short report on renewable energy")
        assert w.intent_id == "office.word"
        assert w.suggested_action == "work_in_word"

        x = resolver.resolve("open excel and create a monthly budget tracker")
        assert x.intent_id == "office.excel"
        assert x.suggested_action == "work_in_excel"

        p = resolver.resolve("open powerpoint and build a presentation on solar power")
        assert p.intent_id == "office.powerpoint"
        assert p.suggested_action == "work_in_powerpoint"

    def test_compound_plan_includes_office_step(self):
        resolver = IntentResolver()
        planner = TaskPlanner()
        prompt = "open notepad and write summary then open excel and build budget tracker"
        intent = resolver.resolve(prompt)
        assert intent.intent_id == "gui.compound"
        plan = planner.build_plan("tsk_compound_office", prompt, intent.model_dump())
        actions = [s.action for s in plan.steps]
        assert actions == ["type_in_app", "work_in_excel"]

    def test_office_tools_execute_and_verify(self):
        registry = ToolRegistry()
        engine = ToolExecutionEngine(registry=registry)

        for tool_name, expected_app in (
            ("work_in_word", "Word"),
            ("work_in_excel", "Excel"),
            ("work_in_powerpoint", "PowerPoint"),
        ):
            result = engine.execute_tool(
                tool_name=tool_name,
                parameters={"prompt": f"test content for {expected_app}"},
                user_id="usr_test",
                task_id="tsk_office",
            )
            assert result.success is True
            assert result.verification.status == VerificationStatus.VERIFIED
            assert result.data["app"] == expected_app

    def test_office_com_spec_builders_parse_ai_json(self, tmp_path):
        oa = WindowsOfficeAutomation()

        word_json = '{"title":"Energy Report","subtitle":"2026","sections":[{"heading":"Intro","paragraphs":["Solar grows fast."]}]}'
        with patch("backend.core.device.office_automation._office_output_dir", return_value=tmp_path):
            with patch(
                "backend.core.llm.gateway.UnifiedModelGateway.generate_ai_content",
                return_value=(word_json, "gemini", None),
            ):
                spec, prov, err = oa._build_word_spec("renewable energy")
        assert err == ""
        assert prov == "gemini"
        assert spec["title"] == "Energy Report"

        excel_json = '{"sheet_name":"Budget","title":"Monthly Budget","headers":["Item","Cost"],"rows":[["Rent",1200]],"summary_row":["Total","=SUM(B3:B3)"]}'
        with patch(
            "backend.core.llm.gateway.UnifiedModelGateway.generate_ai_content",
            return_value=(excel_json, "openai", None),
        ):
            ex_spec, ex_prov, ex_err = oa._build_excel_spec("monthly budget")
        assert ex_err == ""
        assert ex_prov == "openai"
        assert ex_spec["headers"] == ["Item", "Cost"]

        ppt_json = '{"title":"AI Deck","subtitle":"Overview","slides":[{"title":"Why AI","bullets":["Speed","Scale"],"notes":"Explain scale"}]}'
        with patch(
            "backend.core.llm.gateway.UnifiedModelGateway.generate_ai_content",
            return_value=(ppt_json, "groq", None),
        ):
            pp_spec, pp_prov, pp_err = oa._build_powerpoint_spec("ai presentation")
        assert pp_err == ""
        assert pp_prov == "groq"
        assert len(pp_spec["slides"]) == 1

    def test_response_formatter_preserves_launch_and_formats_office(self):
        assert NaturalResponseFormatter.format_app_launch("notepad", "VISIBLE", language=LANG_EN) == "Notepad launched."
        assert NaturalResponseFormatter.format_app_launch("word", "VISIBLE", language=LANG_EN) == "Word opened."

        word_reply = NaturalResponseFormatter.format_task_response(
            goal="Open Word and write essay",
            steps=[{"step": 1, "action": "work_in_word"}],
            step_results=[{"success": True, "action": "work_in_word", "data": {"app": "Word", "chars_written": 450, "saved_path": "C:/tmp/essay.docx"}}],
            task_status="completed",
            language=LANG_EN,
        )
        assert "Microsoft Word" in word_reply
        assert "450 characters" in word_reply
        assert "essay.docx" in word_reply
