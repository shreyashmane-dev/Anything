"""
FUSION-AI — Phase 4 Intent Resolution and Natural Language Understanding Test Suite
Verifies:
1. Intent classification across comprehensive taxonomy (action, app, search, file, memory, etc.)
2. Named entity and parameter extraction with canonical normalization
3. Missing slots and ambiguity detection with appropriate clarification questions
4. Multilingual understanding across English, Marathi, and Hindi (Devanagari & Transliterated)
5. Contextual follow-up and pronoun reference resolution
6. Negation, cancellation, and user correction handling
7. Honest unsupported capability detection without false claims
8. Model-assisted safety, deterministic fallback, and zero-cost budget preservation
9. Integration with MasterAICommander and REST API contracts
"""

import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import init_db, get_db
from backend.core.nlp import (
    IntentResolver,
    IntentResolutionResult,
    IntentType,
    detect_language,
    lookup_canonical_app,
    get_intent_resolver,
)
from backend.core.commander import MasterAICommander
from backend.api.contracts import ResolveIntentRequest
from backend.api.agents import resolve_intent_endpoint


class MockClient:
    def __init__(self, host: str = "127.0.0.1"):
        self.host = host


class MockRequest:
    def __init__(self, origin: str = "http://localhost:3000", host: str = "127.0.0.1"):
        self.headers = {"origin": origin}
        self.client = MockClient(host)


def run_coro(coro):
    """Synchronously executes coroutine without Windows event-loop collisions."""
    try:
        return coro.send(None)
    except StopIteration as stop:
        return stop.value


class TestPhase4IntentResolution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("usr_test_nlp", "nlp_test@fusion.local", "dummy_hash", "admin"),
            )
        cls.resolver = get_intent_resolver()
        cls.commander = MasterAICommander()

    # ── 1. Taxonomy & Intent Classification ───────────────────────────────────

    def test_01_classify_conversation_greeting(self):
        """Verifies polite chit-chat, greetings, and status inquiries."""
        for prompt in ["Hi, how are you?", "Hello", "Namaste", "Good morning"]:
            res = self.resolver.resolve(prompt)
            self.assertEqual(res.intent_type, IntentType.CONVERSATION)
            self.assertEqual(res.intent_id, "general.conversation")
            self.assertTrue(res.confidence > 0.85)

    def test_02_classify_information_questions(self):
        """Verifies general knowledge, definition, and explanation questions."""
        res = self.resolver.resolve("What is machine learning?")
        self.assertEqual(res.intent_type, IntentType.QUESTION)
        self.assertEqual(res.intent_id, "general.question")
        self.assertIn("machine learning", res.slots.get("query", "").lower())

    def test_03_classify_app_launch_canonicalization(self):
        """Verifies desktop app launch recognition and canonical name mapping."""
        # Exact name
        res1 = self.resolver.resolve("Open Notepad.")
        self.assertEqual(res1.intent_type, IntentType.APP_LAUNCH)
        self.assertEqual(res1.slots.get("app_name"), "Notepad")
        self.assertEqual(res1.suggested_action, "open_app")

        # Alias / Abbreviation
        res2 = self.resolver.resolve("Launch calc now")
        self.assertEqual(res2.intent_type, IntentType.APP_LAUNCH)
        self.assertEqual(res2.slots.get("app_name"), "Calculator")

        # Typo tolerance
        res3 = self.resolver.resolve("start notepd")
        self.assertEqual(res3.intent_type, IntentType.APP_LAUNCH)
        self.assertEqual(res3.slots.get("app_name"), "Notepad")

    def test_04_classify_app_close(self):
        """Verifies desktop app termination requests."""
        res = self.resolver.resolve("Close Google Chrome")
        self.assertEqual(res.intent_type, IntentType.APP_CLOSE)
        self.assertEqual(res.slots.get("app_name"), "Chrome")
        self.assertEqual(res.suggested_action, "close_app")

    def test_05_classify_productivity_tasks_and_reminders(self):
        """Verifies task addition, reminder scheduling, notes, and briefings."""
        # Task with due date
        res_task = self.resolver.resolve("Add task: Submit monthly financial report tomorrow")
        self.assertEqual(res_task.intent_type, IntentType.PRODUCTIVITY)
        self.assertEqual(res_task.intent_id, "productivity.create_task")
        self.assertEqual(res_task.slots.get("due_at"), "tomorrow")

        # Reminder
        res_rem = self.resolver.resolve("Remind me to call the vendor at 5pm")
        self.assertEqual(res_rem.intent_type, IntentType.PRODUCTIVITY)
        self.assertEqual(res_rem.intent_id, "productivity.create_reminder")
        self.assertIn("call the vendor", res_rem.slots.get("title", ""))

        # Quick note
        res_note = self.resolver.resolve("Note: Server IP address is 192.168.1.100")
        self.assertEqual(res_note.intent_type, IntentType.PRODUCTIVITY)
        self.assertEqual(res_note.intent_id, "productivity.create_note")
        self.assertIn("192.168.1.100", res_note.slots.get("content", ""))

        # Daily briefing
        res_brief = self.resolver.resolve("Show me my daily briefing and schedule")
        self.assertEqual(res_brief.intent_type, IntentType.PRODUCTIVITY)
        self.assertEqual(res_brief.intent_id, "productivity.daily_briefing")

    def test_06_classify_memory_remember_and_forget(self):
        """Verifies explicit persistent memory intent and forget directives."""
        res_rem = self.resolver.resolve("Remember that I prefer concise answers.")
        self.assertEqual(res_rem.intent_type, IntentType.MEMORY)
        self.assertEqual(res_rem.intent_id, "memory.remember")
        self.assertEqual(res_rem.slots.get("content"), "I prefer concise answers.")

        res_forget = self.resolver.resolve("Don't remember that.")
        self.assertEqual(res_forget.intent_type, IntentType.MEMORY)
        self.assertEqual(res_forget.intent_id, "memory.forget")
        self.assertTrue(res_forget.is_negated)

    def test_07_classify_file_operations(self):
        """Verifies sandboxed file operations."""
        res_read = self.resolver.resolve("Read report.txt")
        self.assertEqual(res_read.intent_type, IntentType.FILE_OPERATION)
        self.assertEqual(res_read.intent_id, "file.read")
        self.assertEqual(res_read.slots.get("filepath"), "report.txt")

        res_del = self.resolver.resolve("Delete output.log")
        self.assertEqual(res_del.intent_type, IntentType.FILE_OPERATION)
        self.assertEqual(res_del.intent_id, "file.delete")
        self.assertEqual(res_del.slots.get("filepath"), "output.log")

    def test_08_classify_system_telemetry(self):
        """Verifies hardware and system telemetry requests."""
        res = self.resolver.resolve("Check system status and cpu usage")
        self.assertEqual(res.intent_type, IntentType.ACTION)
        self.assertEqual(res.intent_id, "system.telemetry")
        self.assertEqual(res.suggested_action, "get_system_telemetry")

    def test_09_classify_search_and_compare(self):
        """Verifies research comparison requests."""
        res = self.resolver.resolve("Compare Python vs Rust performance")
        self.assertEqual(res.intent_type, IntentType.SEARCH)
        self.assertEqual(res.intent_id, "search.compare")
        self.assertIn("Python vs Rust", res.slots.get("topic", ""))

    # ── 2. Ambiguity & Missing Information Handling ───────────────────────────

    def test_10_missing_app_name_triggers_clarification(self):
        """Verifies that requests like 'Open' without an app name trigger clarification."""
        res = self.resolver.resolve("Open")
        self.assertEqual(res.intent_type, IntentType.APP_LAUNCH)
        self.assertTrue(res.requires_clarification)
        self.assertTrue(res.ambiguity_detected)
        self.assertIn("app_name", res.missing_slots)
        self.assertIsNotNone(res.clarification_question)
        self.assertIn("Which application", res.clarification_question)

    def test_11_missing_file_path_triggers_clarification(self):
        """Verifies that 'Delete file' without a filename triggers clarification."""
        res = self.resolver.resolve("Delete file")
        self.assertEqual(res.intent_type, IntentType.FILE_OPERATION)
        self.assertTrue(res.requires_clarification)
        self.assertIn("filepath", res.missing_slots)
        self.assertIsNotNone(res.clarification_question)

    def test_12_missing_reminder_title_triggers_clarification(self):
        """Verifies that 'Remind me' without subject triggers clarification."""
        res = self.resolver.resolve("Remind me")
        self.assertEqual(res.intent_type, IntentType.PRODUCTIVITY)
        self.assertTrue(res.requires_clarification)
        self.assertIn("title", res.missing_slots)

    # ── 3. Negation, Cancellation, and Correction ─────────────────────────────

    def test_13_negation_detection(self):
        """Verifies negation in directives prevents unintended execution."""
        res = self.resolver.resolve("Don't open Notepad.")
        self.assertTrue(res.is_negated)
        self.assertEqual(res.intent_type, IntentType.APP_LAUNCH)
        self.assertEqual(res.slots.get("app_name"), "Notepad")

    def test_14_cancellation_directive(self):
        """Verifies explicit cancellation requests."""
        for prompt in ["Actually, cancel that.", "Stop", "Abort", "Nevermind"]:
            res = self.resolver.resolve(prompt)
            self.assertEqual(res.intent_type, IntentType.CANCELLATION)
            self.assertEqual(res.intent_id, "general.cancellation")

    def test_15_correction_directive(self):
        """Verifies user parameter and target corrections."""
        res = self.resolver.resolve("Actually, I meant tomorrow, not today.")
        self.assertEqual(res.intent_type, IntentType.CORRECTION)
        self.assertEqual(res.slots.get("new_target"), "tomorrow")
        self.assertEqual(res.slots.get("old_target"), "today")

        res_app_corr = self.resolver.resolve("Open Calculator instead")
        self.assertEqual(res_app_corr.intent_type, IntentType.CORRECTION)
        self.assertEqual(res_app_corr.slots.get("app_name"), "Calculator")

    # ── 4. Multilingual Understanding ─────────────────────────────────────────

    def test_16_marathi_devanagari_understanding(self):
        """Verifies native Marathi Devanagari directives."""
        # App Launch
        res_calc = self.resolver.resolve("कॅल्क्युलेटर उघडा")
        self.assertEqual(res_calc.detected_language, "mr")
        self.assertEqual(res_calc.intent_type, IntentType.APP_LAUNCH)
        self.assertEqual(res_calc.slots.get("app_name"), "Calculator")

        # Question
        res_q = self.resolver.resolve("मशीन लर्निंग काय आहे?")
        self.assertEqual(res_q.detected_language, "mr")
        self.assertEqual(res_q.intent_type, IntentType.QUESTION)

        # Do not remember
        res_neg = self.resolver.resolve("हे लक्षात ठेवू नका")
        self.assertEqual(res_neg.detected_language, "mr")
        self.assertTrue(res_neg.is_negated)

        # Ambiguous missing slot in Marathi
        res_ambig = self.resolver.resolve("उघडा")
        self.assertEqual(res_ambig.detected_language, "mr")
        self.assertTrue(res_ambig.requires_clarification)
        self.assertIn("तुम्हाला कोणते", res_ambig.clarification_question)

    def test_17_hindi_devanagari_understanding(self):
        """Verifies native Hindi Devanagari directives."""
        # App Launch
        res_calc = self.resolver.resolve("कैलकुलेटर खोलो")
        self.assertEqual(res_calc.detected_language, "hi")
        self.assertEqual(res_calc.intent_type, IntentType.APP_LAUNCH)
        self.assertEqual(res_calc.slots.get("app_name"), "Calculator")

        # Question
        res_q = self.resolver.resolve("आर्टिफिशियल इंटेलिजेंस क्या है?")
        self.assertEqual(res_q.detected_language, "hi")
        self.assertEqual(res_q.intent_type, IntentType.QUESTION)

        # Negation
        res_neg = self.resolver.resolve("यह याद मत रखना")
        self.assertEqual(res_neg.detected_language, "hi")
        self.assertTrue(res_neg.is_negated)

    def test_18_transliterated_marathi_and_hindi(self):
        """Verifies Romanized/Transliterated Hindi and Marathi understanding."""
        # Marathi Romanized
        res_mr = self.resolver.resolve("Calculator ughada krupaya")
        self.assertEqual(res_mr.detected_language, "mr")
        self.assertEqual(res_mr.intent_type, IntentType.APP_LAUNCH)
        self.assertEqual(res_mr.slots.get("app_name"), "Calculator")

        # Hindi Romanized
        res_hi = self.resolver.resolve("Notepad kholo jaldi")
        self.assertEqual(res_hi.detected_language, "hi")
        self.assertEqual(res_hi.intent_type, IntentType.APP_LAUNCH)
        self.assertEqual(res_hi.slots.get("app_name"), "Notepad")

    # ── 5. Context-Aware Follow-ups & Reference Resolution ───────────────────

    def test_19_context_pronoun_reference_resolution(self):
        """Verifies contextual pronoun resolution using authorized conversation history."""
        context = [
            {"sender": "user", "content": "Open Google Chrome"},
            {"sender": "assistant", "content": "Chrome opened."},
        ]

        # Follow-up: "Close it."
        res = self.resolver.resolve("Close it.", conversation_context=context)
        self.assertEqual(res.intent_type, IntentType.APP_CLOSE)
        self.assertEqual(res.slots.get("app_name"), "Chrome")
        self.assertTrue(res.is_follow_up)
        self.assertEqual(res.context_references.get("referenced_app"), "Chrome")

        # File reference
        context_file = [
            {"sender": "user", "content": "Create notes.txt"},
            {"sender": "assistant", "content": "File notes.txt written successfully."},
        ]
        res_file = self.resolver.resolve("Delete that file", conversation_context=context_file)
        self.assertEqual(res_file.intent_type, IntentType.FILE_OPERATION)
        self.assertEqual(res_file.slots.get("filepath"), "notes.txt")

    # ── 6. Unsupported Domain Detection (Truthful Capability Grounding) ───────

    def test_20_unsupported_domains_flagged_truthfully(self):
        """Verifies FUSION-AI does not falsely claim support for outside services."""
        unsupported_queries = [
            ("Order a pepperoni pizza from Domino's", "food"),
            ("Book a flight to London tomorrow", "travel"),
            ("Buy 5 shares of Apple stock", "finance"),
            ("Fly the drone to waypoint alpha", "drone"),
        ]
        for query, domain in unsupported_queries:
            res = self.resolver.resolve(query)
            self.assertEqual(res.intent_type, IntentType.UNSUPPORTED)
            self.assertFalse(res.is_supported)
            self.assertIsNotNone(res.unsupported_reason)
            self.assertIn("not support", res.unsupported_reason.lower())

    # ── 7. Commander Request Pipeline Integration ─────────────────────────────

    def test_21_commander_pipeline_with_intent_clarification(self):
        """Verifies Commander halts on ambiguous directives and requests clarification."""
        result = self.commander.process_request(prompt="Open", user_id="usr_test_nlp", language="en")
        self.assertEqual(result.status, "needs_clarification")
        self.assertIn("Which application", result.response_text)
        self.assertIsNotNone(result.intent)
        self.assertEqual(result.intent.get("intent_type"), "app_launch")

    def test_22_commander_pipeline_with_negation(self):
        """Verifies Commander respects negation directives and does not run tools."""
        result = self.commander.process_request(prompt="Don't open Notepad.", user_id="usr_test_nlp", language="en")
        self.assertEqual(result.status, "completed")
        self.assertIn("will not perform", result.response_text)
        self.assertEqual(len(result.step_results), 0)

    def test_23_commander_pipeline_with_unsupported_intent(self):
        """Verifies Commander reports unsupported requests honestly."""
        result = self.commander.process_request(prompt="Book a flight ticket to Paris", user_id="usr_test_nlp", language="en")
        self.assertEqual(result.status, "unsupported")
        self.assertEqual(result.error, "UNSUPPORTED_INTENT")
        self.assertIn("not support", result.response_text.lower())

    def test_24_commander_conversation_greeting(self):
        """Verifies Commander responds politely to general greetings."""
        result = self.commander.process_request(prompt="Hello, good morning!", user_id="usr_test_nlp", language="en")
        self.assertEqual(result.status, "completed")
        self.assertIn("assist you", result.response_text.lower())

    # ── 8. REST API Endpoint Contract ─────────────────────────────────────────

    def test_25_api_intent_resolve_endpoint(self):
        """Verifies POST /api/intent/resolve endpoint adheres to Pydantic contract."""
        req = MockRequest()
        body = ResolveIntentRequest(prompt="Open Calculator", language="en")
        user = {"id": "usr_test_nlp", "role": "admin"}

        res = run_coro(resolve_intent_endpoint(req, body, user))
        self.assertTrue(res["success"])
        intent_data = res["intent"]
        self.assertEqual(intent_data["intent_type"], "app_launch")
        self.assertEqual(intent_data["slots"]["app_name"], "Calculator")
        self.assertTrue(intent_data["is_supported"])

    def test_26_browser_url_and_search_on_chrome_directives(self):
        """Verifies 'open <target> on chrome' resolves to app.launch_url instead of opening blank Chrome."""
        r_yt = self.resolver.resolve("open youtube on chrome")
        self.assertEqual(r_yt.intent_id, "app.launch_url")
        self.assertEqual(r_yt.suggested_action, "open_url")
        self.assertEqual(r_yt.slots.get("app_name"), "Chrome")
        self.assertEqual(r_yt.slots.get("url"), "https://www.youtube.com")

        r_search = self.resolver.resolve("open something on chrome")
        self.assertEqual(r_search.intent_id, "app.launch_url")
        self.assertEqual(r_search.suggested_action, "open_url")
        self.assertEqual(r_search.slots.get("app_name"), "Chrome")
        self.assertEqual(r_search.slots.get("url"), "https://www.google.com/search?q=something")

        # Launching Chrome directly without a target still uses app.launch / open_app
        r_chrome = self.resolver.resolve("open chrome")
        self.assertEqual(r_chrome.intent_id, "app.launch")
        self.assertEqual(r_chrome.suggested_action, "open_app")
        self.assertEqual(r_chrome.slots.get("app_name"), "Chrome")

        # Full Commander pipeline executes open_url cleanly
        cmd_res = self.commander.process_request(prompt="open youtube on chrome", user_id="usr_test_nlp", language="en")
        self.assertEqual(cmd_res.status, "completed")
        self.assertTrue(any(s.get("action") == "open_url" and s.get("success") for s in cmd_res.step_results))


if __name__ == "__main__":
    unittest.main()

