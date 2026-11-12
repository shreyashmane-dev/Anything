"""
Tests for fast voice/STT configuration, 'fusion' wake-word detection, and end-to-end reminders.
"""

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from backend.core.database import init_db, get_db
from backend.core.nlp.extractors import parse_natural_due_date, extract_due_date
from backend.core.nlp.resolver import IntentResolver
from backend.core.scheduling import get_durable_scheduler, format_iso_utc
from backend.core.scheduling.engine import reset_durable_scheduler
from backend.core.specialists.productivity import ProductivitySpecialist
from backend.core.voice.stt.whisper_provider import WhisperSTTProvider
from backend.core.voice.wakeword.keyword_spotter import KeywordSpotterWakeWordProvider


class TestFastVoiceWakeAndReminders(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_fusion.db")
        init_db(self.db_path)
        reset_durable_scheduler()

    def tearDown(self):
        reset_durable_scheduler()
        self.tmp_dir.cleanup()

    def test_whisper_provider_defaults_tiny_and_fast_decode(self):
        provider = WhisperSTTProvider()
        self.assertEqual(provider.model_size, os.environ.get("FUSION_WHISPER_MODEL", "tiny"))

        mock_model = MagicMock()
        mock_model.transcribe.return_value = {"text": "set reminder to drink water", "duration": 1.2}
        provider._model = mock_model

        res = provider.transcribe(b"RIFF\x24\x00\x00\x00WAVEfmt ", language="en")
        self.assertTrue(res.success)
        self.assertEqual(res.transcript, "set reminder to drink water")
        _, kwargs = mock_model.transcribe.call_args
        self.assertFalse(kwargs["fp16"])
        self.assertFalse(kwargs["condition_on_previous_text"])
        self.assertEqual(kwargs["beam_size"], 1)
        self.assertEqual(kwargs["best_of"], 1)
        self.assertEqual(kwargs["temperature"], 0.0)

    def test_wakeword_fusion_standalone_and_inline(self):
        spotter = KeywordSpotterWakeWordProvider(enabled=True)
        solo = spotter.detect("fusion")
        self.assertIsNotNone(solo)
        self.assertTrue(solo["triggered"])
        self.assertEqual(solo["remaining_directive"], "")

        inline = spotter.detect("Fusion set a reminder to drink water in 2 minutes")
        self.assertIsNotNone(inline)
        self.assertTrue(inline["triggered"])
        self.assertIn("set a reminder", inline["remaining_directive"].lower())

    def test_natural_due_date_supports_short_units_and_words(self):
        self.assertIsNotNone(extract_due_date("set reminder in 2 mins to stretch"))
        self.assertIsNotNone(parse_natural_due_date("in 30 seconds", tz_name="Asia/Kolkata"))
        self.assertIsNotNone(parse_natural_due_date("after five minutes", tz_name="Asia/Kolkata"))
        self.assertIsNotNone(parse_natural_due_date("in half an hour", tz_name="Asia/Kolkata"))

    def test_resolver_reminder_title_cleanup_and_clarification_followup(self):
        resolver = IntentResolver()

        res = resolver.resolve("Set reminder to drink water in 2 minutes", timezone_hint="Asia/Kolkata")
        self.assertEqual(res.intent_id, "productivity.create_reminder")
        self.assertEqual(res.slots["title"].lower(), "drink water")
        self.assertIsNotNone(res.slots["due_at"])

        res_after = resolver.resolve("Remind me after 5 mins to call mom", timezone_hint="Asia/Kolkata")
        self.assertEqual(res_after.intent_id, "productivity.create_reminder")
        self.assertEqual(res_after.slots["title"].lower(), "call mom")
        self.assertIsNotNone(res_after.slots["due_at"])

        # Follow-up after bare "set reminder" clarification
        clar = resolver.resolve("set reminder", timezone_hint="Asia/Kolkata")
        self.assertTrue(clar.requires_clarification)

        followup = resolver.resolve(
            "drink water in 1 minute",
            conversation_context=[
                {"role": "user", "content": "set reminder"},
                {"role": "assistant", "content": clar.clarification_question},
            ],
            timezone_hint="Asia/Kolkata",
        )
        self.assertEqual(followup.intent_id, "productivity.create_reminder")
        self.assertFalse(followup.requires_clarification)
        self.assertEqual(followup.slots["title"].lower(), "drink water")

    def test_productivity_specialist_creates_and_executes_scheduled_reminder(self):
        spec = ProductivitySpecialist(db_path=self.db_path)
        scheduler = get_durable_scheduler(self.db_path)

        res = spec.execute(
            "create_reminder",
            {"title": "Stand up", "due_at": "in 1 minute", "timezone": "Asia/Kolkata"},
            {"user_id": "usr_rem_test"},
        )
        self.assertTrue(res.success)
        rem_id = res.data["id"]
        self.assertTrue(rem_id.startswith("rem_"))

        # Verify persisted in both reminders scheduler table and productivity_items
        rem = scheduler.get_reminder(rem_id, "usr_rem_test")
        self.assertIsNotNone(rem)
        self.assertEqual(rem.title, "Stand up")

        # Tick 2 minutes in the future and confirm execution + notification + sync
        future_dt = datetime.now(timezone.utc) + timedelta(minutes=2)
        tick_res = scheduler.tick(now=future_dt)
        self.assertGreaterEqual(tick_res["reminders_executed"], 1)

        with get_db(self.db_path) as conn:
            notif = conn.execute(
                "SELECT type, title, is_read FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
                ("usr_rem_test",),
            ).fetchone()
            self.assertIsNotNone(notif)
            self.assertEqual(notif["type"], "reminder")
            self.assertIn("Stand up", notif["title"])

            prod = conn.execute(
                "SELECT is_completed FROM productivity_items WHERE id = ?",
                (rem_id,),
            ).fetchone()
            self.assertIsNotNone(prod)
            self.assertEqual(bool(prod["is_completed"]), True)


if __name__ == "__main__":
    unittest.main()
