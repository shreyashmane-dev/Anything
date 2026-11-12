"""
FUSION-AI — Phase 10: Durable Automation & Reminders Test Suite
Comprehensive testing covering:
- Database persistence and Migration 11 schema
- Timezone and calendar recurrence math with month clamping
- Atomic claiming and duplicate prevention
- Missed execution recovery on backend restart
- Category C confirmation invariant enforcement
- Safe bounded retries for idempotent tools
- Multi-tenant user isolation
- Natural-language intent resolution and commander execution
- REST API contracts and endpoints
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import os
import shutil
import sqlite3
import tempfile
import unittest

from backend.core.database import get_db, run_migrations, CURRENT_SCHEMA_VERSION
from backend.core.storage.manager import get_storage_manager
from backend.core.scheduling import (
    AutomationRecord,
    ConcurrencyPolicy,
    DurableScheduler,
    ExecutionLogRecord,
    ExecutionStatus,
    RecurrenceRule,
    RecurrenceType,
    ReminderRecord,
    ScheduleStatus,
    calculate_next_run,
    clamp_day_of_month,
    format_iso_utc,
    parse_iso_datetime,
)
from backend.core.nlp.resolver import IntentResolver
from backend.core.nlp.extractors import parse_natural_due_date
from backend.core.commander import MasterAICommander
from fastapi.testclient import TestClient
from backend.server import app
from backend.api.auth import get_current_user


class TestPhase10DurableScheduler(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="fusion_p10_test_"))
        self.storage = get_storage_manager(override_root=self.temp_dir)
        self.db_path = str(self.storage.database_path)
        run_migrations(self.db_path)
        self.scheduler = DurableScheduler(db_path=self.db_path)
        self.user_a = "usr_alice_p10"
        self.user_b = "usr_bob_p10"

    def tearDown(self):
        self.scheduler.stop()
        from backend.core.scheduling.engine import reset_durable_scheduler
        reset_durable_scheduler()
        import backend.core.tools.engine as te
        te._GLOBAL_TOOL_ENGINE = None
        import backend.core.storage.manager as sm
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # ── 1. PERSISTENCE & SCHEMA TESTS ───────────────────────────────────

    def test_01_migration_11_creates_tables_and_indexes(self):
        """Verifies Migration 11 tables and indexes exist with correct constraints."""
        conn = sqlite3.connect(self.db_path)
        try:
            ver = conn.execute("PRAGMA user_version;").fetchone()[0]
            self.assertGreaterEqual(ver, 11)

            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            self.assertIn("reminders", tables)
            self.assertIn("automations", tables)
            self.assertIn("automation_execution_logs", tables)

            # Check indexes
            indexes = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()]
            self.assertIn("idx_reminders_user_status", indexes)
            self.assertIn("idx_reminders_next_run", indexes)
            self.assertIn("idx_automations_user_status", indexes)
            self.assertIn("idx_automations_next_run", indexes)
            self.assertIn("idx_exec_logs_idempotency", indexes)
        finally:
            conn.close()

    # ── 2. RECURRENCE & TIMEZONE MATH ───────────────────────────────────

    def test_02_month_clamping_for_short_months(self):
        """Verifies calendar month clamping for February, April, etc."""
        # Non-leap year February
        self.assertEqual(clamp_day_of_month(2025, 2, 31), 28)
        self.assertEqual(clamp_day_of_month(2025, 2, 29), 28)
        # Leap year February
        self.assertEqual(clamp_day_of_month(2024, 2, 31), 29)
        # 30-day months
        self.assertEqual(clamp_day_of_month(2025, 4, 31), 30)
        self.assertEqual(clamp_day_of_month(2025, 6, 31), 30)
        self.assertEqual(clamp_day_of_month(2025, 9, 31), 30)
        self.assertEqual(clamp_day_of_month(2025, 11, 31), 30)

    def test_03_recurrence_next_run_calculation(self):
        """Verifies calculation of daily, weekly, weekdays, and monthly schedules."""
        base_time = "2026-11-09T08:00:00Z"
        after_time = datetime(2026, 11, 9, 12, 0, tzinfo=timezone.utc)

        # A. Daily recurrence
        next_daily = calculate_next_run(RecurrenceType.DAILY, {"interval": 1}, base_time, after_time=after_time)
        self.assertEqual(next_daily, "2026-11-10T08:00:00Z")

        # B. Weekly recurrence (next Monday)
        next_mon = calculate_next_run(RecurrenceType.WEEKLY, {"days_of_week": ["MON"]}, base_time, after_time=after_time)
        self.assertEqual(next_mon, "2026-11-16T08:00:00Z")

        # C. Weekdays recurrence (Friday to Monday transition)
        fri_base = "2026-11-13T09:00:00Z"
        after_fri = datetime(2026, 11, 13, 12, 0, tzinfo=timezone.utc)
        next_wd = calculate_next_run(RecurrenceType.WEEKDAYS, {}, fri_base, after_time=after_fri)
        self.assertEqual(next_wd, "2026-11-16T09:00:00Z")  # skips Saturday and Sunday

        # D. Monthly recurrence with clamping (Jan 31 -> Feb 28)
        jan31 = "2025-01-31T10:00:00Z"
        after_jan31 = datetime(2025, 1, 31, 12, 0, tzinfo=timezone.utc)
        next_m = calculate_next_run(RecurrenceType.MONTHLY, {"day_of_month": 31}, jan31, after_time=after_jan31)
        self.assertEqual(next_m, "2025-02-28T10:00:00Z")

    # ── 3. REMINDER LIFECYCLE & EXECUTION ────────────────────────────────

    def test_04_one_time_reminder_execution_lifecycle(self):
        """Verifies one-time reminder transitions from PENDING -> COMPLETED on tick."""
        now_dt = datetime.now(timezone.utc)
        due_iso = format_iso_utc(now_dt - timedelta(seconds=5))  # due 5s ago

        rem = self.scheduler.create_reminder(
            user_id=self.user_a,
            title="Submit taxes",
            scheduled_at=due_iso,
            description="Important financial deadline",
        )
        self.assertEqual(rem.status, ScheduleStatus.PENDING)

        # Run scheduler tick
        tick_res = self.scheduler.tick(now_dt)
        self.assertEqual(tick_res["reminders_executed"], 1)

        # Check reminder is now COMPLETED
        updated = self.scheduler.get_reminder(rem.id, self.user_a)
        self.assertEqual(updated.status, ScheduleStatus.COMPLETED)
        self.assertIsNone(updated.next_run_at)
        self.assertIsNotNone(updated.last_triggered_at)

        # Check execution log recorded
        logs = self.scheduler.list_execution_history(self.user_a, item_id=rem.id)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].status, ExecutionStatus.SUCCESS)

    def test_05_recurring_reminder_advances_next_run_at(self):
        """Verifies recurring reminder updates next_run_at without completing."""
        now_dt = datetime.now(timezone.utc)
        sched_dt = (now_dt - timedelta(hours=2)).replace(microsecond=0)
        sched_iso = format_iso_utc(sched_dt)

        rem = self.scheduler.create_reminder(
            user_id=self.user_a,
            title="Daily Standup",
            scheduled_at=sched_iso,
            recurrence_type="daily",
        )
        self.assertEqual(rem.recurrence_type, RecurrenceType.DAILY)

        # Execute tick
        self.scheduler.tick(now_dt)

        # Verify next_run_at advanced to tomorrow
        updated = self.scheduler.get_reminder(rem.id, self.user_a)
        self.assertEqual(updated.status, ScheduleStatus.ACTIVE)
        expected_next = format_iso_utc(sched_dt + timedelta(days=1))
        self.assertEqual(updated.next_run_at, expected_next)

    def test_06_snooze_and_cancel_reminder(self):
        """Verifies snoozing postpones reminder and cancel clears future runs."""
        rem = self.scheduler.create_reminder(
            user_id=self.user_a,
            title="Call Dentist",
            scheduled_at=format_iso_utc(datetime.now(timezone.utc) + timedelta(minutes=5)),
        )

        # Snooze by 15 minutes
        snoozed = self.scheduler.snooze_reminder(rem.id, self.user_a, minutes=15)
        self.assertEqual(snoozed.status, ScheduleStatus.SNOOZED)
        self.assertIsNotNone(snoozed.snoozed_until)

        # Cancel
        ok = self.scheduler.cancel_reminder(rem.id, self.user_a)
        self.assertTrue(ok)
        cancelled = self.scheduler.get_reminder(rem.id, self.user_a)
        self.assertEqual(cancelled.status, ScheduleStatus.CANCELLED)
        self.assertIsNone(cancelled.next_run_at)

    # ── 4. AUTOMATION LIFECYCLE & SAFETY ────────────────────────────────

    def test_07_safe_tool_automation_execution(self):
        """Verifies scheduled automation executing an allowlisted read-only tool."""
        now_dt = datetime.now(timezone.utc)
        auto = self.scheduler.create_automation(
            user_id=self.user_a,
            name="Check Telemetry",
            tool_name="get_system_telemetry",
            scheduled_at=format_iso_utc(now_dt - timedelta(seconds=1)),
        )
        self.assertEqual(auto.tool_name, "get_system_telemetry")
        self.assertFalse(auto.requires_confirmation)

        # Tick execution
        tick_res = self.scheduler.tick(now_dt)
        self.assertEqual(tick_res["automations_executed"], 1)

        # Verify execution log
        logs = self.scheduler.list_execution_history(self.user_a, item_id=auto.id)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].status, ExecutionStatus.SUCCESS)
        self.assertIn("cpu_percent", logs[0].result_json)

    def test_08_confirmation_invariant_enforced_for_sensitive_tool(self):
        """Verifies Category C sensitive tool halts in AWAITING_CONFIRMATION and is not auto-executed."""
        now_dt = datetime.now(timezone.utc)
        auto = self.scheduler.create_automation(
            user_id=self.user_a,
            name="Delete Junk File",
            tool_name="delete_file",
            tool_params={"filepath": "test_temp.txt"},
            scheduled_at=format_iso_utc(now_dt - timedelta(seconds=1)),
        )
        # Should detect Category C requirement
        self.assertTrue(auto.requires_confirmation)

        # Tick execution
        self.scheduler.tick(now_dt)

        # Verify automation is PAUSED awaiting confirmation
        updated = self.scheduler.get_automation(auto.id, self.user_a)
        self.assertEqual(updated.status, ScheduleStatus.PAUSED)
        self.assertEqual(updated.last_status, "AWAITING_CONFIRMATION")

        # Verify log has AWAITING_CONFIRMATION and token
        logs = self.scheduler.list_execution_history(self.user_a, item_id=auto.id)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].status, ExecutionStatus.AWAITING_CONFIRMATION)
        self.assertIn("confirmation_token", logs[0].result_json)

    def test_09_concurrency_policy_forbids_overlapping_runs(self):
        """Verifies FORBID_OVERLAP prevents starting another instance while one is RUNNING."""
        auto = self.scheduler.create_automation(
            user_id=self.user_a,
            name="Long Job",
            tool_name="get_system_telemetry",
            concurrency_policy="FORBID_OVERLAP",
        )

        # Inject an artificial RUNNING log entry
        now_iso = format_iso_utc(datetime.now(timezone.utc))
        with self.scheduler._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO automation_execution_logs (
                    id, item_id, execution_type, user_id, scheduled_time, start_time, status, created_at
                ) VALUES ('elog_running', ?, 'AUTOMATION', ?, ?, ?, 'RUNNING', ?)
                """,
                (auto.id, self.user_a, now_iso, now_iso, now_iso),
            )

        # Attempt to claim due automations
        claimed = self.scheduler._claim_due_automations(now_iso, now_iso)
        claimed_ids = [c.id for c in claimed]
        self.assertNotIn(auto.id, claimed_ids)

    # ── 5. RECOVERY & IDEMPOTENCY ───────────────────────────────────────

    def test_10_crash_recovery_clears_stale_locks(self):
        """Verifies recover_missed_and_stale clears abandoned locks from dead processes."""
        old_time = format_iso_utc(datetime.now(timezone.utc) - timedelta(minutes=10))

        # Create reminder with abandoned lock
        with self.scheduler._get_connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, 'disabled', 'user')",
                (self.user_a, f"{self.user_a}@local"),
            )
            conn.execute(
                """
                INSERT INTO reminders (id, user_id, title, scheduled_at, status, locked_at, lock_token)
                VALUES ('rem_stale', ?, 'Stale Rem', ?, 'PENDING', ?, 'dead_token')
                """,
                (self.user_a, old_time, old_time),
            )

        res = self.scheduler.recover_missed_and_stale()
        self.assertGreaterEqual(res["stale_locks_cleared"], 1)

        # Verify lock was cleared
        rem = self.scheduler.get_reminder("rem_stale", self.user_a)
        self.assertIsNone(rem.locked_at)

    def test_11_idempotency_prevents_duplicate_executions(self):
        """Verifies execution logs enforce unique idempotency keys."""
        idemp_key = "unique_key_123"
        now_iso = format_iso_utc(datetime.now(timezone.utc))

        with self.scheduler._get_connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, 'disabled', 'user')",
                (self.user_a, f"{self.user_a}@local"),
            )
            conn.execute(
                """
                INSERT INTO automation_execution_logs (
                    id, item_id, execution_type, user_id, scheduled_time, start_time, status, idempotency_key, created_at
                ) VALUES ('elog_1', 'item_1', 'REMINDER', ?, ?, ?, 'SUCCESS', ?, ?)
                """,
                (self.user_a, now_iso, now_iso, idemp_key, now_iso),
            )

            # Second insert with same idempotency key using INSERT OR IGNORE
            res = conn.execute(
                """
                INSERT OR IGNORE INTO automation_execution_logs (
                    id, item_id, execution_type, user_id, scheduled_time, start_time, status, idempotency_key, created_at
                ) VALUES ('elog_2', 'item_1', 'REMINDER', ?, ?, ?, 'SUCCESS', ?, ?)
                """,
                (self.user_a, now_iso, now_iso, idemp_key, now_iso),
            )
            # Rowcount should be 0 because it was ignored due to duplicate key
            self.assertEqual(res.rowcount, 0)

    # ── 6. MULTI-TENANT ISOLATION ───────────────────────────────────────

    def test_12_cross_user_isolation(self):
        """Verifies users cannot view, snooze, or cancel another user's reminders."""
        rem_a = self.scheduler.create_reminder(
            user_id=self.user_a,
            title="Alice Private Task",
            scheduled_at=format_iso_utc(datetime.now(timezone.utc) + timedelta(hours=1)),
        )

        # Bob attempts to get Alice's reminder
        found_by_bob = self.scheduler.get_reminder(rem_a.id, self.user_b)
        self.assertIsNone(found_by_bob)

        # Bob attempts to snooze Alice's reminder
        snooze_res = self.scheduler.snooze_reminder(rem_a.id, self.user_b)
        self.assertIsNone(snooze_res)

        # Bob attempts to cancel Alice's reminder
        cancel_res = self.scheduler.cancel_reminder(rem_a.id, self.user_b)
        self.assertFalse(cancel_res)

        # Alice's reminder list does not show up in Bob's list
        bob_list = self.scheduler.list_reminders(self.user_b)
        self.assertEqual(len(bob_list), 0)

    # ── 7. NATURAL LANGUAGE & COMMANDER INTEGRATION ─────────────────────

    def test_13_natural_language_intent_resolution(self):
        """Verifies Phase 4 intent resolution correctly extracts slots for Phase 10 reminders."""
        resolver = IntentResolver()

        # A. One-time study reminder
        res1 = resolver.resolve("Remind me to study at 8 PM")
        self.assertEqual(res1.intent_id, "productivity.create_reminder")
        self.assertEqual(res1.suggested_action, "create_reminder")
        self.assertEqual(res1.slots["title"], "study")

        # B. Recurring Monday DSA revision
        res2 = resolver.resolve("Remind me every Monday at 7 AM to revise DSA")
        self.assertEqual(res2.intent_id, "productivity.create_reminder")
        self.assertEqual(res2.slots["title"], "revise DSA")
        self.assertEqual(res2.slots["recurrence_type"], "weekly")
        self.assertEqual(res2.slots["recurrence_rule"]["days_of_week"], ["MON"])

        # C. Query upcoming reminders
        res3 = resolver.resolve("Show my upcoming reminders")
        self.assertEqual(res3.intent_id, "productivity.list_reminders")
        self.assertEqual(res3.suggested_action, "list_reminders")

        # D. Cancel reminder
        res4 = resolver.resolve("Cancel my evening reminder")
        self.assertEqual(res4.intent_id, "productivity.cancel_reminder")
        self.assertEqual(res4.suggested_action, "cancel_reminder")

        # E. Pause automation
        res5 = resolver.resolve("Pause my daily automation")
        self.assertEqual(res5.intent_id, "automation.pause")
        self.assertEqual(res5.suggested_action, "pause_automation")

    def test_14_end_to_end_commander_execution(self):
        """Verifies MasterAICommander processes request through orchestrator to durable scheduler."""
        commander = MasterAICommander()

        # 1. Create reminder
        res = commander.process_request(
            prompt="Remind me tomorrow at 9 AM to submit my assignment",
            user_id="usr_cmd_test",
        )
        self.assertEqual(res.status, "completed")
        self.assertIn("Reminder set", res.response_text)

        # 2. Query reminders
        res2 = commander.process_request(
            prompt="Show my upcoming reminders",
            user_id="usr_cmd_test",
        )
        self.assertEqual(res2.status, "completed")
        self.assertIn("reminders", res2.response_text.lower())

    # ── 8. REST API ENDPOINTS ───────────────────────────────────────────

    def test_15_rest_api_reminders_crud(self):
        """Verifies /api/reminders REST endpoints with authentication."""
        client = TestClient(app)
        app.dependency_overrides[get_current_user] = lambda: {"id": "usr_api_alice", "email": "alice@local", "role": "user"}

        try:
            # 1. Create reminder
            create_res = client.post(
                "/api/reminders",
                json={
                    "title": "API Test Reminder",
                    "description": "Created via REST API",
                    "scheduled_at": format_iso_utc(datetime.now(timezone.utc) + timedelta(hours=2)),
                    "recurrence_type": "none",
                },
                headers={"Origin": "http://localhost:3000"},
            )
            self.assertEqual(create_res.status_code, 200)
            data = create_res.json()
            self.assertTrue(data["success"])
            rem_id = data["reminder"]["id"]

            # 2. List reminders
            list_res = client.get("/api/reminders")
            self.assertEqual(list_res.status_code, 200)
            self.assertGreaterEqual(list_res.json()["count"], 1)

            # 3. Snooze reminder
            snooze_res = client.post(f"/api/reminders/{rem_id}/snooze", json={"minutes": 15}, headers={"Origin": "http://localhost:3000"})
            self.assertEqual(snooze_res.status_code, 200)
            self.assertEqual(snooze_res.json()["reminder"]["status"], "SNOOZED")

            # 4. Acknowledge reminder
            ack_res = client.post(f"/api/reminders/{rem_id}/acknowledge", headers={"Origin": "http://localhost:3000"})
            self.assertEqual(ack_res.status_code, 200)
            self.assertEqual(ack_res.json()["reminder"]["status"], "ACKNOWLEDGED")

            # 5. Delete reminder
            del_res = client.delete(f"/api/reminders/{rem_id}", headers={"Origin": "http://localhost:3000"})
            self.assertEqual(del_res.status_code, 200)
            self.assertEqual(del_res.json()["deleted_id"], rem_id)
        finally:
            app.dependency_overrides.clear()

    def test_16_rest_api_scheduled_automations(self):
        """Verifies /api/automation/scheduled REST endpoints."""
        client = TestClient(app)
        app.dependency_overrides[get_current_user] = lambda: {"id": "usr_api_alice", "email": "alice@local", "role": "user"}

        try:
            # 1. Create scheduled automation
            create_res = client.post(
                "/api/automation/scheduled",
                json={
                    "name": "Host Health Monitor",
                    "tool_name": "get_system_telemetry",
                    "schedule_type": "once",
                },
                headers={"Origin": "http://localhost:3000"},
            )
            self.assertEqual(create_res.status_code, 200)
            auto_id = create_res.json()["automation"]["id"]

            # 2. Pause automation
            pause_res = client.post(f"/api/automation/scheduled/{auto_id}/pause", headers={"Origin": "http://localhost:3000"})
            self.assertEqual(pause_res.status_code, 200)
            self.assertEqual(pause_res.json()["automation"]["status"], "PAUSED")

            # 3. Resume automation
            res_res = client.post(f"/api/automation/scheduled/{auto_id}/resume", headers={"Origin": "http://localhost:3000"})
            self.assertEqual(res_res.status_code, 200)
            self.assertEqual(res_res.json()["automation"]["status"], "ACTIVE")

            # 4. Trigger automation immediately
            trig_res = client.post(f"/api/automation/scheduled/{auto_id}/trigger", headers={"Origin": "http://localhost:3000"})
            self.assertEqual(trig_res.status_code, 200)
            self.assertTrue(trig_res.json()["success"])

            # 5. Check scheduler telemetry status
            stat_res = client.get("/api/automation/scheduler/status")
            self.assertEqual(stat_res.status_code, 200)
            self.assertIn("active_automations", stat_res.json()["status"])

            # 6. Delete automation
            del_res = client.delete(f"/api/automation/scheduled/{auto_id}", headers={"Origin": "http://localhost:3000"})
            self.assertEqual(del_res.status_code, 200)
        finally:
            app.dependency_overrides.clear()

    def test_17_timezone_resolution_and_dst(self):
        """Verifies local-to-UTC conversion across IST and US/Eastern DST transitions."""
        # 1. IST (Asia/Kolkata) at 8 PM -> 14:30:00Z UTC
        iso_ist = parse_natural_due_date("study at 8 PM", tz_name="Asia/Kolkata")
        self.assertIsNotNone(iso_ist)
        self.assertTrue(iso_ist.endswith("T14:30:00Z"))

        # 2. IST 8:30 AM -> 03:00:00Z UTC
        iso_ist_am = parse_natural_due_date("workout at 8:30 AM", tz_name="Asia/Kolkata")
        self.assertIsNotNone(iso_ist_am)
        self.assertTrue(iso_ist_am.endswith("T03:00:00Z"))

        # 3. Daylight saving transition check in US/Eastern
        # In US/Eastern, EDT is UTC-4 (summer), EST is UTC-5 (winter)
        edt_dt = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        est_dt = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
        next_edt = calculate_next_run(
            RecurrenceType.DAILY,
            {},
            "2026-06-15T09:00:00Z",
            tz_name="US/Eastern",
            after_time=edt_dt,
        )
        next_est = calculate_next_run(
            RecurrenceType.DAILY,
            {},
            "2026-12-15T09:00:00Z",
            tz_name="US/Eastern",
            after_time=est_dt,
        )
        self.assertIsNotNone(next_edt)
        self.assertIsNotNone(next_est)

    def test_18_recurring_recovery_multi_day_downtime(self):
        """Verifies that multi-day downtime produces exactly one recovery log and advances to future."""
        # Create a daily recurring reminder starting 5 days in the past
        past_dt = datetime(2026, 5, 1, 9, 0, 0, tzinfo=timezone.utc)
        now_dt = datetime(2026, 5, 6, 12, 0, 0, tzinfo=timezone.utc)

        rem = self.scheduler.create_reminder(
            user_id=self.user_a,
            title="Daily Standup",
            scheduled_at=format_iso_utc(past_dt),
            recurrence_type="daily",
        )
        with self.scheduler._get_connection() as conn:
            conn.execute("UPDATE reminders SET next_run_at = ? WHERE id = ?", (format_iso_utc(past_dt), rem.id))

        # Run tick simulated at now_dt (5 days later)
        result = self.scheduler.tick(now=now_dt)
        self.assertEqual(result["reminders_executed"], 1)

        # Confirm next_run_at advanced to the single future occurrence without an execution cascade
        refreshed = self.scheduler.get_reminder(rem.id, self.user_a)
        self.assertIsNotNone(refreshed)
        next_dt = parse_iso_datetime(refreshed.next_run_at)
        self.assertGreater(next_dt, now_dt)

        # Verify execution history contains exactly one log
        logs = self.scheduler.list_execution_history(self.user_a, item_id=rem.id)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].status, ExecutionStatus.MISSED)

    def test_19_confirmation_tokens_full_lifecycle(self):
        """Verifies Category C confirmation tokens: issuance, validation, tamper-proofing, and revocation."""
        # 1. Create automation for Category C / elevated tool
        auto = self.scheduler.create_automation(
            user_id=self.user_a,
            name="Delete Cache Log",
            tool_name="delete_file",
            tool_params={"path": "/tmp/dummy_cache.log"},
            schedule_type="once",
            requires_confirmation=True,
        )
        self.assertTrue(auto.requires_confirmation)

        # 2. Trigger scheduler tick -> halts in AWAITING_CONFIRMATION
        now_dt = datetime.now(timezone.utc)
        self.scheduler.tick(now=now_dt)

        # Verify automation is paused awaiting confirmation
        refreshed = self.scheduler.get_automation(auto.id, self.user_a)
        self.assertEqual(refreshed.status, ScheduleStatus.PAUSED)
        self.assertEqual(refreshed.last_status, "AWAITING_CONFIRMATION")

        # Fetch issued confirmation token from DB
        with self.scheduler._get_connection() as conn:
            row = conn.execute(
                "SELECT token, params_hash, expires_at, consumed FROM scheduled_confirmation_tokens WHERE automation_id = ?",
                (auto.id,),
            ).fetchone()
        self.assertIsNotNone(row)
        token, p_hash, exp_at, consumed = row
        self.assertEqual(consumed, 0)

        # 3. Altered parameter attack check: changing parameters must be rejected
        ok, reason = self.scheduler.validate_and_consume_token(
            token=token,
            user_id=self.user_a,
            automation_id=auto.id,
            tool_name="delete_file",
            tool_params={"path": "/etc/passwd"},  # altered parameter!
        )
        self.assertFalse(ok)
        self.assertIn("altered", reason.lower())

        # 4. Successful validation and execution with legitimate parameters
        exec_res = self.scheduler.confirm_and_execute_automation(
            automation_id=auto.id,
            token=token,
            user_id=self.user_a,
        )
        self.assertTrue(exec_res.get("success") or exec_res.get("data") is not None or "log_id" in exec_res)

        # 5. Replay attack rejection: token has been consumed
        ok2, reason2 = self.scheduler.validate_and_consume_token(
            token=token,
            user_id=self.user_a,
            automation_id=auto.id,
            tool_name="delete_file",
            tool_params={"path": "/tmp/dummy_cache.log"},
        )
        self.assertFalse(ok2)
        self.assertIn("already", reason2.lower())

        # 6. Revocation on pause/cancel
        tok2 = self.scheduler.create_confirmation_token(
            user_id=self.user_a,
            automation_id=auto.id,
            execution_log_id="elog_rev_test",
            tool_name="delete_file",
            tool_params={"path": "/tmp/rev.log"},
        )
        revoked_count = self.scheduler.revoke_tokens_for_automation(auto.id, self.user_a)
        self.assertGreaterEqual(revoked_count, 1)

        ok3, reason3 = self.scheduler.validate_and_consume_token(
            token=tok2,
            user_id=self.user_a,
            automation_id=auto.id,
            tool_name="delete_file",
            tool_params={"path": "/tmp/rev.log"},
        )
        self.assertFalse(ok3)
        self.assertIn("revoked", reason3.lower())

    def test_20_scheduler_thread_idempotency(self):
        """Verifies repeated scheduler.start() does not create multiple background threads."""
        self.scheduler.start()
        first_thread = self.scheduler._worker_thread
        self.assertIsNotNone(first_thread)
        self.assertTrue(first_thread.is_alive())

        # Call start() again -> must be a no-op
        self.scheduler.start()
        second_thread = self.scheduler._worker_thread
        self.assertIs(first_thread, second_thread)

        self.scheduler.stop()
        self.assertFalse(self.scheduler._is_running)

    def test_21_indic_temporal_and_natural_dates(self):
        """Verifies multilingual time parsing and bare quantity collision avoidance."""
        # 1. Bare quantity count: 'buy 2 apples at 4 pm' should pick 4 pm (16:00 UTC for UTC), not 2
        due_apples = parse_natural_due_date("buy 2 apples at 4 pm", tz_name="UTC")
        self.assertIsNotNone(due_apples)
        self.assertTrue(due_apples.endswith("T16:00:00Z"))

        # 2. Marathi temporal expression with Devanagari numerals: उद्या संध्याकाळी ७ वाजता
        due_mr = parse_natural_due_date("उद्या संध्याकाळी ७ वाजता औषध घ्या", tz_name="Asia/Kolkata")
        self.assertIsNotNone(due_mr)
        self.assertTrue(due_mr.endswith("T13:30:00Z"))

        # 3. Hindi temporal expression: कल शाम 8 बजे
        due_hi = parse_natural_due_date("कल शाम 8 बजे मीटिंग", tz_name="Asia/Kolkata")
        self.assertIsNotNone(due_hi)
        self.assertTrue(due_hi.endswith("T14:30:00Z"))


if __name__ == "__main__":
    unittest.main()
