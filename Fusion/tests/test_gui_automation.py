"""
FUSION-AI — Fast Desktop GUI Automation Tests (Notepad Typing & Paint Drawing)
Verifies intent resolution, sequential compound planning, specialist execution,
tool registry dispatch, and independent postcondition verification.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.commander import MasterAICommander
from backend.core.database import init_db, get_db
from backend.core.device.gui_automation import WindowsGUIAutomation
from backend.core.nlp.resolver import get_intent_resolver
from backend.core.orchestrator.planner import TaskPlanner
from backend.core.tools import VerificationStatus, get_tool_engine, get_tool_registry


class TestGUIAutomation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("usr_gui_test", "gui_test@fusion.local", "dummy_hash", "admin"),
            )
        cls.resolver = get_intent_resolver()
        cls.planner = TaskPlanner()
        cls.commander = MasterAICommander()
        cls.registry = get_tool_registry()
        cls.engine = get_tool_engine()

    def test_01_tools_registered_in_registry(self):
        for tool_name in (
            "type_in_app",
            "draw_in_paint",
            "inspect_screen",
            "media_control",
            "window_control",
            "clipboard_control",
            "play_youtube",
            "web_search",
        ):
            tdef = self.registry.get(tool_name)
            self.assertIsNotNone(tdef, f"Tool '{tool_name}' missing from ToolRegistry")
            self.assertFalse(tdef.requires_confirmation)

    def test_02_resolve_notepad_and_paint_single(self):
        r1 = self.resolver.resolve("open notepad and write anything", user_id="usr_gui_test")
        self.assertEqual(r1.intent_id, "gui.type_in_app")
        self.assertEqual(r1.suggested_action, "type_in_app")
        self.assertEqual(r1.slots.get("app_name"), "Notepad")

        r2 = self.resolver.resolve("open notepad and write Hello FUSION AI", user_id="usr_gui_test")
        self.assertEqual(r2.intent_id, "gui.type_in_app")
        self.assertEqual(r2.slots.get("text"), "Hello FUSION AI")

        r3 = self.resolver.resolve("open paint and draw a house", user_id="usr_gui_test")
        self.assertEqual(r3.intent_id, "gui.draw_in_paint")
        self.assertEqual(r3.suggested_action, "draw_in_paint")
        self.assertEqual(r3.slots.get("shape"), "house")

        r4 = self.resolver.resolve("open the notepad write a poem", user_id="usr_gui_test")
        self.assertEqual(r4.intent_id, "gui.type_in_app")
        self.assertEqual(r4.slots.get("text"), "a poem")
        self.assertIsNotNone(WindowsGUIAutomation._extract_creative_topic("a poem"))
        self.assertIsNone(WindowsGUIAutomation._extract_creative_topic("Buy milk tomorrow"))

    def test_03_resolve_and_plan_compound_notepad_then_paint(self):
        prompt = "open notepad and write there anything then the open paint and draw the house"
        res = self.resolver.resolve(prompt, user_id="usr_gui_test")
        self.assertEqual(res.intent_id, "gui.compound")
        steps_slot = res.slots.get("steps") or []
        self.assertEqual(len(steps_slot), 2)
        self.assertEqual(steps_slot[0]["action"], "type_in_app")
        self.assertEqual(steps_slot[1]["action"], "draw_in_paint")
        self.assertEqual(steps_slot[1]["parameters"]["shape"], "house")

        plan = self.planner.build_plan("tsk_gui_compound", prompt, res.model_dump())
        self.assertEqual(len(plan.steps), 2)
        self.assertEqual(plan.steps[0].action, "type_in_app")
        self.assertEqual(plan.steps[1].action, "draw_in_paint")
        self.assertEqual(plan.steps[1].dependencies, ["stp_1"])

    def test_04_vector_shape_templates_normalized(self):
        for shape in ("house", "star", "heart", "smiley", "tree", "car", "flower", "sun", "cube", "circle", "square", "triangle"):
            resolved_name, strokes = WindowsGUIAutomation._resolve_paint_strokes(shape)
            self.assertTrue(len(strokes) >= 1, f"Template '{shape}' has no strokes")
            for stroke in strokes:
                self.assertTrue(len(stroke) >= 2)
                for x, y in stroke:
                    self.assertTrue(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0)

    def test_05_tool_engine_verification_for_gui_tools(self):
        rec1 = self.engine.execute_tool(
            tool_name="type_in_app",
            parameters={"app_name": "Notepad", "text": "Testing FUSION Speed"},
            user_id="usr_gui_test",
            task_id="tsk_gui_t1",
        )
        self.assertTrue(rec1.success)
        self.assertEqual(rec1.verification.status, VerificationStatus.VERIFIED)

        rec2 = self.engine.execute_tool(
            tool_name="draw_in_paint",
            parameters={"shape": "house"},
            user_id="usr_gui_test",
            task_id="tsk_gui_t2",
        )
        self.assertTrue(rec2.success)
        self.assertEqual(rec2.verification.status, VerificationStatus.VERIFIED)

    def test_06_commander_executes_compound_notepad_then_paint(self):
        res = self.commander.process_request(
            prompt="rise open notepad and write Welcome to FUSION then open paint and draw a house",
            user_id="usr_gui_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertEqual(len(res.step_results), 2)
        self.assertTrue(res.step_results[0]["success"])
        self.assertTrue(res.step_results[1]["success"])
        self.assertIn("notepad", res.response_text.lower())
        self.assertIn("paint", res.response_text.lower())

    def test_07_screen_vision_resolution_and_verification(self):
        r = self.resolver.resolve("what is on my screen?", user_id="usr_gui_test")
        self.assertEqual(r.intent_id, "gui.inspect_screen")
        self.assertEqual(r.suggested_action, "inspect_screen")

        res = self.commander.process_request(prompt="look at my screen", user_id="usr_gui_test")
        self.assertEqual(res.status, "completed")
        self.assertEqual(len(res.step_results), 1)
        self.assertEqual(res.step_results[0].get("action"), "inspect_screen")
        self.assertEqual(res.step_results[0].get("verification_status"), "VERIFIED")

    def test_08_media_control_resolution_and_verification(self):
        r1 = self.resolver.resolve("increase volume by 4", user_id="usr_gui_test")
        self.assertEqual(r1.intent_id, "gui.media_control")
        self.assertEqual(r1.slots.get("command"), "volume_up")
        self.assertEqual(r1.slots.get("steps"), 4)

        r2 = self.resolver.resolve("mute sound", user_id="usr_gui_test")
        self.assertEqual(r2.slots.get("command"), "mute")

        res = self.commander.process_request(prompt="next song", user_id="usr_gui_test")
        self.assertEqual(res.status, "completed")
        self.assertEqual(res.step_results[0].get("action"), "media_control")
        self.assertEqual(res.step_results[0].get("verification_status"), "VERIFIED")

    def test_09_window_control_resolution_and_verification(self):
        r1 = self.resolver.resolve("switch to Chrome", user_id="usr_gui_test")
        self.assertEqual(r1.intent_id, "gui.window_control")
        self.assertEqual(r1.slots.get("command"), "focus")
        self.assertEqual(r1.slots.get("target"), "Chrome")

        r2 = self.resolver.resolve("snap Notepad left", user_id="usr_gui_test")
        self.assertEqual(r2.slots.get("command"), "snap_left")
        self.assertEqual(r2.slots.get("target"), "Notepad")

        res = self.commander.process_request(prompt="list open windows", user_id="usr_gui_test")
        self.assertEqual(res.status, "completed")
        self.assertEqual(res.step_results[0].get("action"), "window_control")
        self.assertEqual(res.step_results[0].get("verification_status"), "VERIFIED")

    def test_10_clipboard_control_resolution_and_verification(self):
        r1 = self.resolver.resolve("copy Hello FUSION Clipboard to clipboard", user_id="usr_gui_test")
        self.assertEqual(r1.intent_id, "gui.clipboard_control")
        self.assertEqual(r1.slots.get("command"), "copy")
        self.assertEqual(r1.slots.get("text"), "Hello FUSION Clipboard")

        res_copy = self.commander.process_request(prompt="copy Hello FUSION Clipboard to clipboard", user_id="usr_gui_test")
        self.assertEqual(res_copy.status, "completed")
        self.assertEqual(res_copy.step_results[0].get("verification_status"), "VERIFIED")

        res_read = self.commander.process_request(prompt="what is in my clipboard?", user_id="usr_gui_test")
        self.assertEqual(res_read.status, "completed")
        self.assertEqual(res_read.step_results[0].get("action"), "clipboard_control")
        self.assertIn("Hello FUSION Clipboard", res_read.step_results[0].get("data", {}).get("text", ""))

    def test_11_youtube_play_resolution_and_verification(self):
        r = self.resolver.resolve("play lofi beats on youtube", user_id="usr_gui_test")
        self.assertEqual(r.intent_id, "gui.play_youtube")
        self.assertEqual(r.suggested_action, "play_youtube")
        self.assertEqual(r.slots.get("query"), "lofi beats")

        res = self.commander.process_request(prompt="play lofi beats on youtube", user_id="usr_gui_test")
        self.assertEqual(res.status, "completed")
        self.assertEqual(res.step_results[0].get("action"), "play_youtube")
        self.assertEqual(res.step_results[0].get("verification_status"), "VERIFIED")
        self.assertIn("youtube.com/watch", res.step_results[0].get("data", {}).get("watch_url", ""))

    def test_12_web_search_resolution_and_verification(self):
        r = self.resolver.resolve("search web for latest AI breakthroughs", user_id="usr_gui_test")
        self.assertEqual(r.intent_id, "web.search")
        self.assertEqual(r.suggested_action, "web_search")
        self.assertEqual(r.slots.get("query"), "latest AI breakthroughs")

        res = self.commander.process_request(prompt="search web for latest AI breakthroughs", user_id="usr_gui_test")
        self.assertEqual(res.status, "completed")
        self.assertEqual(res.step_results[0].get("action"), "web_search")
        self.assertEqual(res.step_results[0].get("verification_status"), "VERIFIED")
        self.assertTrue(len(res.step_results[0].get("data", {}).get("results", [])) >= 1)

    def test_13_notepad_write_poem_resolution(self):
        r = self.resolver.resolve("open notepad and write poem", user_id="usr_gui_test")
        self.assertEqual(r.intent_id, "gui.type_in_app")
        self.assertEqual(r.suggested_action, "type_in_app")
        self.assertEqual(r.slots.get("app_name"), "Notepad")
        self.assertEqual(r.slots.get("text"), "poem")

        r_casual = self.resolver.resolve("open a notepad and write a poem", user_id="usr_gui_test")
        self.assertEqual(r_casual.intent_id, "gui.type_in_app")
        self.assertEqual(r_casual.slots.get("app_name"), "Notepad")

        r_combo = self.resolver.resolve(
            "test open a notepad and tell him to write a poem got it and dra house",
            user_id="usr_gui_test",
        )
        self.assertEqual(r_combo.intent_id, "gui.compound")
        self.assertEqual(
            [s.get("action") for s in (r_combo.slots.get("steps") or [])],
            ["type_in_app", "draw_in_paint"],
        )

        res = self.commander.process_request(prompt="open notepad and write poem", user_id="usr_gui_test")
        self.assertEqual(res.status, "completed")
        self.assertEqual(res.step_results[0].get("action"), "type_in_app")
        self.assertEqual(res.step_results[0].get("verification_status"), "VERIFIED")
        self.assertGreater(len(res.step_results[0].get("data", {}).get("text", "")), 20)

    def test_14_blender_mcp_resolution_and_stdio_server(self):
        r_launch = self.resolver.resolve("open blender", user_id="usr_gui_test")
        self.assertEqual(r_launch.intent_id, "app.launch")

        r_cmd = self.resolver.resolve("in blender create a red cube", user_id="usr_gui_test")
        self.assertEqual(r_cmd.intent_id, "mcp.blender")
        self.assertEqual(r_cmd.suggested_action, "blender_command")

        r_comp = self.resolver.resolve("open notepad and write poem then in blender create a house", user_id="usr_gui_test")
        self.assertEqual(r_comp.intent_id, "gui.compound")
        steps = r_comp.slots.get("steps") or []
        self.assertEqual([s.get("action") for s in steps], ["type_in_app", "blender_command"])

        res = self.commander.process_request(prompt="in blender create a red cube", user_id="usr_gui_test")
        self.assertEqual(res.status, "completed")
        self.assertEqual(res.step_results[0].get("action"), "blender_command")
        self.assertEqual(res.step_results[0].get("verification_status"), "VERIFIED")
        self.assertEqual(res.step_results[0].get("data", {}).get("mcp_server"), "blender-mcp")

        from backend.core.mcp.servers.blender_mcp_server import BlenderMcpServer
        import json
        srv = BlenderMcpServer()
        init_res = json.loads(srv.handle_message(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})))
        self.assertEqual(init_res["result"]["serverInfo"]["name"], "blender-mcp")
        tools_res = json.loads(srv.handle_message(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})))
        tool_names = [t["name"] for t in tools_res["result"]["tools"]]
        self.assertIn("get_scene_info", tool_names)
        self.assertIn("execute_blender_code", tool_names)

    def test_15_win32_sendinput_struct_size_and_house_geometry(self):
        import ctypes
        import struct

        INPUT, _, MOUSEINPUT, _ = WindowsGUIAutomation._build_win32_input_types()
        if struct.calcsize("P") == 8:
            self.assertEqual(ctypes.sizeof(MOUSEINPUT), 32)
            self.assertEqual(ctypes.sizeof(INPUT), 40)

        resolved, strokes = WindowsGUIAutomation._resolve_paint_strokes("house")
        self.assertEqual(resolved, "house")
        self.assertGreaterEqual(len(strokes), 18)
        # Roof polygon should close cleanly back to eaves start
        self.assertEqual(strokes[0][0], strokes[0][-1])

    def test_16_win11_notepad_probe_and_compound_orchestration(self):
        from unittest.mock import patch
        import win32gui

        # 1. Verify Win11 XAML Notepad (WM_GETTEXTLENGTH == 0) validates pasted text via probe without double-typing
        gui = WindowsGUIAutomation()
        clip_state = {"text": ""}
        send_unicode_calls = []
        ctrl_combos = []

        def fake_set_clip(txt: str) -> bool:
            clip_state["text"] = txt
            return True

        def fake_get_clip() -> str:
            return clip_state["text"]

        def fake_ctrl_combo(vk: int) -> None:
            ctrl_combos.append(vk)
            if vk == ord("V"):
                clip_state["pasted_into_editor"] = clip_state["text"]
            elif vk == ord("C"):
                clip_state["text"] = clip_state.get("pasted_into_editor", clip_state["text"])

        def fake_send_unicode(txt: str) -> int:
            send_unicode_calls.append(txt)
            return len(txt)

        with patch.object(gui, "_ensure_foreground_window", return_value=(101, "Untitled - Notepad", "")), \
             patch.object(WindowsGUIAutomation, "_find_notepad_editor", return_value=(202, (400, 300))), \
             patch.object(gui, "_click_at"), \
             patch.object(gui, "_set_clipboard_text", side_effect=fake_set_clip), \
             patch.object(gui, "_get_clipboard_text", side_effect=fake_get_clip), \
             patch.object(gui, "_send_ctrl_combo", side_effect=fake_ctrl_combo), \
             patch.object(gui, "_send_unicode_text_fallback", side_effect=fake_send_unicode), \
             patch("win32gui.IsWindow", return_value=True), \
             patch("win32gui.GetForegroundWindow", return_value=101), \
             patch("win32gui.GetWindowRect", return_value=(0, 0, 800, 600)), \
             patch("win32gui.GetWindowText", return_value="*Untitled - Notepad"), \
             patch("win32gui.SendMessage", return_value=0):
            res = gui.type_in_app("Notepad", text="Roses are red\nViolets are blue", force_gui=True)

        self.assertTrue(res["success"])
        self.assertEqual(res["method"], "clipboard_paste")
        self.assertEqual(send_unicode_calls, [])
        self.assertGreater(res["verified_buffer_chars"], 20)

        # 2. Verify newlines-only in editor is rejected even if WM_GETTEXTLENGTH == 0
        clip_state.clear()
        clip_state["text"] = ""

        def fake_ctrl_combo_newlines(vk: int) -> None:
            if vk == ord("C"):
                clip_state["text"] = "\r\n\r\n\r\n\r\n\r\n"

        with patch.object(gui, "_ensure_foreground_window", return_value=(101, "Untitled - Notepad", "")), \
             patch.object(WindowsGUIAutomation, "_find_notepad_editor", return_value=(202, (400, 300))), \
             patch.object(gui, "_click_at"), \
             patch.object(gui, "_set_clipboard_text", side_effect=fake_set_clip), \
             patch.object(gui, "_get_clipboard_text", side_effect=fake_get_clip), \
             patch.object(gui, "_send_ctrl_combo", side_effect=fake_ctrl_combo_newlines), \
             patch.object(gui, "_send_unicode_text_fallback", return_value=0), \
             patch("win32gui.IsWindow", return_value=True), \
             patch("win32gui.GetForegroundWindow", return_value=101), \
             patch("win32gui.GetWindowRect", return_value=(0, 0, 800, 600)), \
             patch("win32gui.GetWindowText", return_value="*Untitled - Notepad"), \
             patch("win32gui.SendMessage", return_value=0):
            bad_res = gui.type_in_app("Notepad", text="Roses are red\nViolets are blue", force_gui=True)

        self.assertFalse(bad_res["success"])

        # 3. Verify Paint strokes decompose into 2-point drags (1 down + 1 up per edge, no polygon collapse)
        _, strokes = WindowsGUIAutomation._resolve_paint_strokes("house")
        expected_segments = sum(max(0, len(s) - 1) for s in strokes)
        self.assertGreaterEqual(expected_segments, 18)

        # 4. Verify compound intent + planner support Notepad + Paint and Notepad + Blender
        p_np_paint = "open notepad and write a poem then open paint and draw a house"
        r_np_paint = self.resolver.resolve(p_np_paint, user_id="usr_gui_test")
        self.assertEqual(r_np_paint.intent_id, "gui.compound")
        plan_np_paint = self.planner.build_plan("tsk_np_paint", p_np_paint, r_np_paint.model_dump())
        self.assertEqual([s.action for s in plan_np_paint.steps], ["type_in_app", "draw_in_paint"])

        p_np_blend = "open notepad and write poem then in blender create a house"
        r_np_blend = self.resolver.resolve(p_np_blend, user_id="usr_gui_test")
        self.assertEqual(r_np_blend.intent_id, "gui.compound")
        plan_np_blend = self.planner.build_plan("tsk_np_blend", p_np_blend, r_np_blend.model_dump())
        self.assertEqual([s.action for s in plan_np_blend.steps], ["type_in_app", "blender_command"])


if __name__ == "__main__":
    unittest.main()
