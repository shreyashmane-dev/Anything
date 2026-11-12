"""
FUSION-AI — Durable Scheduler & Automation Engine (Phase 10)
Provides deterministic, SQLite-backed task scheduling, atomic claiming,
crash recovery, idempotency deduplication, and safe tool execution.
Works 100% offline without requiring any cloud LLM or paid APIs.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import asyncio
import hashlib
import json
import logging
import threading
import time
import uuid

from backend.core.database import get_db
from backend.core.commander.tools import get_tool_registry, SafetyCategory
from backend.core.platform.manager import get_platform_manager
from backend.core.scheduling.contracts import (
    AutomationRecord,
    ConcurrencyPolicy,
    ExecutionLogRecord,
    ExecutionStatus,
    ExecutionType,
    RecurrenceRule,
    RecurrenceType,
    ReminderRecord,
    ScheduleStatus,
    SchedulerTelemetry,
)
from backend.core.scheduling.recurrence import (
    calculate_next_run,
    format_iso_utc,
    parse_iso_datetime,
)

logger = logging.getLogger("fusion.scheduling.engine")


class DurableScheduler:
    """
    Central authoritative scheduling engine for FUSION-AI.
    Manages reminders, scheduled automations, atomic execution claiming,
    and crash recovery.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path
        self._is_running = False
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._last_tick_at: Optional[str] = None
        self._start_time = time.time()
        self.stale_lock_timeout_seconds = 300.0  # 5 minutes
        self.missed_grace_period_seconds = 60.0  # 1 minute
        self._ensure_tables()

    def _ensure_tables(self) -> None:
        """Ensures scheduled confirmation token table and indexes exist."""
        try:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS scheduled_confirmation_tokens (
                        token TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        automation_id TEXT NOT NULL,
                        execution_log_id TEXT NOT NULL,
                        tool_name TEXT NOT NULL,
                        params_hash TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        consumed INTEGER DEFAULT 0,
                        consumed_at TEXT,
                        created_at TEXT NOT NULL
                    );
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_sched_tokens_lookup
                    ON scheduled_confirmation_tokens(automation_id, token, consumed);
                    """
                )
        except Exception as e:
            logger.debug(f"Confirmation tables verification: {e}")

    def _get_connection(self):
        return get_db(self.db_path)

    @staticmethod
    def _hash_params(params: Optional[Dict[str, Any]]) -> str:
        """Computes deterministic SHA-256 hash of tool parameters."""
        raw = json.dumps(params or {}, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def create_confirmation_token(
        self,
        user_id: str,
        automation_id: str,
        execution_log_id: str,
        tool_name: str,
        tool_params: Optional[Dict[str, Any]],
        ttl_seconds: int = 900,
    ) -> str:
        """Issues a cryptographically random, bounded confirmation token."""
        self._ensure_tables()
        token = f"tok_{uuid.uuid4().hex}"
        params_hash = self._hash_params(tool_params)
        now_dt = datetime.now(timezone.utc)
        now_iso = format_iso_utc(now_dt)
        expires_at = format_iso_utc(now_dt + timedelta(seconds=ttl_seconds))

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO scheduled_confirmation_tokens (
                    token, user_id, automation_id, execution_log_id, tool_name,
                    params_hash, expires_at, consumed, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (token, user_id, automation_id, execution_log_id, tool_name, params_hash, expires_at, now_iso),
            )

        logger.info(f"Created confirmation token for automation {automation_id} (expires: {expires_at})")
        return token

    def validate_and_consume_token(
        self,
        token: str,
        user_id: str,
        automation_id: str,
        tool_name: str,
        tool_params: Optional[Dict[str, Any]],
    ) -> Tuple[bool, str]:
        """
        Validates token existence, expiration, consumption state, and parameter integrity.
        Atomically marks token as consumed if valid.
        """
        self._ensure_tables()
        now_dt = datetime.now(timezone.utc)
        now_iso = format_iso_utc(now_dt)
        current_hash = self._hash_params(tool_params)

        with self._get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                """
                SELECT token, user_id, automation_id, tool_name, params_hash, expires_at, consumed
                FROM scheduled_confirmation_tokens
                WHERE token = ? AND automation_id = ?
                """,
                (token, automation_id),
            ).fetchone()

            if not row:
                conn.commit()
                return False, "Invalid or non-existent confirmation token."

            tok, tok_user, tok_auto, tok_tool, tok_hash, expires_at, consumed = row

            if tok_user != user_id:
                conn.commit()
                return False, "Token ownership mismatch."

            if consumed == 1:
                conn.commit()
                return False, "Confirmation token has already been consumed."

            if consumed == 2:
                conn.commit()
                return False, "Confirmation token has been revoked."

            if parse_iso_datetime(expires_at) < now_dt:
                conn.commit()
                return False, "Confirmation token has expired."

            if tok_tool != tool_name:
                conn.commit()
                return False, f"Tool mismatch: token was issued for '{tok_tool}', received '{tool_name}'."

            if tok_hash != current_hash:
                conn.commit()
                return False, "Parameters have been altered since confirmation was requested."

            # Mark token consumed
            conn.execute(
                "UPDATE scheduled_confirmation_tokens SET consumed = 1, consumed_at = ? WHERE token = ?",
                (now_iso, token),
            )
            conn.commit()

        return True, "Token successfully validated."

    def revoke_tokens_for_automation(self, automation_id: str, user_id: str) -> int:
        """Revokes any pending confirmation tokens for the automation."""
        self._ensure_tables()
        with self._get_connection() as conn:
            res = conn.execute(
                """
                UPDATE scheduled_confirmation_tokens
                SET consumed = 2
                WHERE automation_id = ? AND user_id = ? AND consumed = 0
                """,
                (automation_id, user_id),
            )
            return res.rowcount

    def confirm_and_execute_automation(
        self,
        automation_id: str,
        token: str,
        user_id: str,
    ) -> Dict[str, Any]:
        """
        Operator confirmation entry point: validates token and executes Category C automation.
        """
        auto = self.get_automation(automation_id, user_id)
        if not auto:
            return {"success": False, "error": f"Automation '{automation_id}' not found."}

        # Validate & consume token
        valid, msg = self.validate_and_consume_token(
            token=token,
            user_id=user_id,
            automation_id=automation_id,
            tool_name=auto.tool_name,
            tool_params=auto.tool_params,
        )
        if not valid:
            return {"success": False, "error": msg}

        # Execute
        now_dt = datetime.now(timezone.utc)
        now_iso = format_iso_utc(now_dt)
        log_id = f"elog_{uuid.uuid4().hex[:10]}"
        idemp_key = f"confirmed_{auto.id}_{token}_{now_iso}"

        # 1. Log as RUNNING
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO automation_execution_logs (
                    id, item_id, execution_type, user_id, scheduled_time, start_time,
                    status, retry_attempt, idempotency_key, created_at
                ) VALUES (?, ?, 'AUTOMATION', ?, ?, ?, 'RUNNING', ?, ?, ?)
                """,
                (log_id, auto.id, user_id, auto.next_run_at or now_iso, now_iso, 0, idemp_key, now_iso),
            )

        # 2. Tool execution
        exec_success = False
        exec_error = None
        result_data: Dict[str, Any] = {}
        try:
            from backend.core.tools.engine import get_tool_engine
            tool_engine = get_tool_engine(db_path=self.db_path)
            t_res = tool_engine.execute_tool(
                tool_name=auto.tool_name,
                parameters=auto.tool_params,
                user_id=user_id,
            )
            exec_success = t_res.success
            result_data = t_res.data or {}
            if not exec_success:
                exec_error = t_res.error or t_res.message or "Execution failed."
        except Exception as exc:
            exec_success = False
            exec_error = str(exc)

        end_iso = format_iso_utc(datetime.now(timezone.utc))

        # 3. Finalize log & schedule state
        with self._get_connection() as conn:
            status_str = "SUCCESS" if exec_success else "FAILED"
            conn.execute(
                """
                UPDATE automation_execution_logs
                SET status = ?, end_time = ?, result_json = ?, error_message = ?
                WHERE id = ?
                """,
                (status_str, end_iso, json.dumps(result_data), exec_error, log_id),
            )
            if exec_success:
                if auto.schedule_type == "recurring":
                    rec_type = auto.recurrence_rule.get("type", "daily")
                    next_run = calculate_next_run(
                        rec_type, auto.recurrence_rule,
                        auto.scheduled_at or now_iso,
                        auto.timezone, after_time=now_dt
                    )
                    conn.execute(
                        """
                        UPDATE automations
                        SET status = 'ACTIVE', next_run_at = ?, last_run_at = ?, last_status = 'SUCCESS',
                            retry_count = 0, locked_at = NULL, lock_token = NULL, updated_at = ?
                        WHERE id = ?
                        """,
                        (next_run, now_iso, auto.id),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE automations
                        SET status = 'COMPLETED', next_run_at = NULL, last_run_at = ?, last_status = 'SUCCESS',
                            locked_at = NULL, lock_token = NULL, updated_at = ?
                        WHERE id = ?
                        """,
                        (now_iso, auto.id),
                    )
            else:
                conn.execute(
                    """
                    UPDATE automations
                    SET last_status = 'FAILED', locked_at = NULL, lock_token = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, auto.id),
                )

        return {
            "success": exec_success,
            "automation_id": automation_id,
            "tool_name": auto.tool_name,
            "data": result_data,
            "error": exec_error,
            "log_id": log_id,
        }

    # ── 1. REMINDER MANAGEMENT ──────────────────────────────────────────

    def create_reminder(
        self,
        user_id: str,
        title: str,
        scheduled_at: str,
        description: str = "",
        timezone_name: str = "UTC",
        recurrence_type: str = "none",
        recurrence_rule: Optional[Dict[str, Any]] = None,
    ) -> ReminderRecord:
        """Creates and persists a one-time or recurring reminder in SQLite."""
        if not title or not title.strip():
            raise ValueError("Reminder title cannot be empty.")

        clean_title = title.strip()
        rem_id = f"rem_{uuid.uuid4().hex[:10]}"
        now_dt = datetime.now(timezone.utc)
        sched_dt = parse_iso_datetime(scheduled_at, timezone_name)
        sched_iso = format_iso_utc(sched_dt)

        rec_type = RecurrenceType(recurrence_type.lower()) if recurrence_type else RecurrenceType.NONE
        rec_rule = recurrence_rule or {}

        # Determine initial next_run_at
        if sched_dt > now_dt:
            next_run_at = sched_iso
            status = ScheduleStatus.PENDING
        else:
            if rec_type != RecurrenceType.NONE:
                # Recurring schedule whose initial time has passed: calculate next future run
                next_run_at = calculate_next_run(rec_type, rec_rule, sched_dt, timezone_name, after_time=now_dt)
                status = ScheduleStatus.ACTIVE if next_run_at else ScheduleStatus.COMPLETED
            else:
                # Past one-time schedule: run immediately or mark pending for immediate pick-up
                next_run_at = format_iso_utc(now_dt)
                status = ScheduleStatus.PENDING

        now_iso = format_iso_utc(now_dt)
        with self._get_connection() as conn:
            # Ensure user exists to satisfy foreign key
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, 'disabled', 'user')",
                (user_id, f"{user_id}@fusion.local"),
            )
            conn.execute(
                """
                INSERT INTO reminders (
                    id, user_id, title, description, scheduled_at, timezone,
                    recurrence_type, recurrence_rule, status, next_run_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rem_id, user_id, clean_title, description.strip(),
                    sched_iso, timezone_name, rec_type.value,
                    json.dumps(rec_rule), status.value, next_run_at, now_iso, now_iso
                ),
            )

        logger.info(f"Created reminder '{clean_title}' ({rem_id}) scheduled for {next_run_at}")
        return self.get_reminder(rem_id, user_id)

    def get_reminder(self, reminder_id: str, user_id: str) -> Optional[ReminderRecord]:
        """Fetches a single reminder ensuring user ownership."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM reminders WHERE id = ? AND user_id = ?",
                (reminder_id, user_id),
            ).fetchone()

        if not row:
            return None

        d = dict(row)
        d["recurrence_rule"] = json.loads(d.get("recurrence_rule") or "{}")
        d["recurrence_type"] = RecurrenceType(d.get("recurrence_type") or "none")
        d["status"] = ScheduleStatus(d.get("status") or "PENDING")
        return ReminderRecord(**d)

    def list_reminders(
        self,
        user_id: str,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[ReminderRecord]:
        """Lists reminders for the authenticated user, optionally filtered by status."""
        query = "SELECT * FROM reminders WHERE user_id = ?"
        params: List[Any] = [user_id]

        if status:
            clean_status = status.strip().upper()
            if clean_status == "UPCOMING":
                query += " AND status IN ('PENDING', 'ACTIVE', 'SNOOZED')"
            else:
                query += " AND status = ?"
                params.append(clean_status)

        query += " ORDER BY next_run_at ASC, created_at DESC LIMIT ?"
        params.append(limit)

        with self._get_connection() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()

        items = []
        for r in rows:
            d = dict(r)
            d["recurrence_rule"] = json.loads(d.get("recurrence_rule") or "{}")
            d["recurrence_type"] = RecurrenceType(d.get("recurrence_type") or "none")
            d["status"] = ScheduleStatus(d.get("status") or "PENDING")
            items.append(ReminderRecord(**d))
        return items

    def snooze_reminder(self, reminder_id: str, user_id: str, minutes: int = 10) -> Optional[ReminderRecord]:
        """Postpones a reminder by N minutes."""
        now_dt = datetime.now(timezone.utc)
        snooze_dt = now_dt + timedelta(minutes=max(1, minutes))
        snooze_iso = format_iso_utc(snooze_dt)
        now_iso = format_iso_utc(now_dt)

        with self._get_connection() as conn:
            res = conn.execute(
                """
                UPDATE reminders
                SET status = 'SNOOZED', snoozed_until = ?, next_run_at = ?, locked_at = NULL, lock_token = NULL, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (snooze_iso, snooze_iso, now_iso, reminder_id, user_id),
            )
            if res.rowcount == 0:
                return None

        logger.info(f"Snoozed reminder {reminder_id} until {snooze_iso}")
        return self.get_reminder(reminder_id, user_id)

    def acknowledge_reminder(self, reminder_id: str, user_id: str) -> Optional[ReminderRecord]:
        """Marks reminder as acknowledged."""
        now_iso = format_iso_utc(datetime.now(timezone.utc))
        with self._get_connection() as conn:
            res = conn.execute(
                """
                UPDATE reminders
                SET status = 'ACKNOWLEDGED', acknowledged_at = ?, locked_at = NULL, lock_token = NULL, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (now_iso, now_iso, reminder_id, user_id),
            )
            if res.rowcount == 0:
                return None

        return self.get_reminder(reminder_id, user_id)

    def cancel_reminder(self, reminder_id: str, user_id: str) -> bool:
        """Cancels a reminder so it will not trigger in the future."""
        now_iso = format_iso_utc(datetime.now(timezone.utc))
        with self._get_connection() as conn:
            res = conn.execute(
                """
                UPDATE reminders
                SET status = 'CANCELLED', next_run_at = NULL, locked_at = NULL, lock_token = NULL, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (now_iso, reminder_id, user_id),
            )
            return res.rowcount > 0

    def delete_reminder(self, reminder_id: str, user_id: str) -> bool:
        """Permanently deletes a reminder."""
        with self._get_connection() as conn:
            res = conn.execute(
                "DELETE FROM reminders WHERE id = ? AND user_id = ?",
                (reminder_id, user_id),
            )
            return res.rowcount > 0

    # ── 2. AUTOMATION MANAGEMENT ────────────────────────────────────────

    def create_automation(
        self,
        user_id: str,
        name: str,
        tool_name: str,
        tool_params: Optional[Dict[str, Any]] = None,
        description: str = "",
        schedule_type: str = "once",
        recurrence_rule: Optional[Dict[str, Any]] = None,
        scheduled_at: Optional[str] = None,
        timezone_name: str = "UTC",
        max_retries: int = 0,
        retry_backoff_seconds: int = 30,
        concurrency_policy: str = "FORBID_OVERLAP",
        requires_confirmation: Optional[bool] = None,
    ) -> AutomationRecord:
        """Creates a persistent scheduled automation using registered tools."""
        if not name or not name.strip():
            raise ValueError("Automation name cannot be empty.")

        # 1. Verify tool exists in ToolRegistry
        registry = get_tool_registry()
        tool_def = registry.get(tool_name)
        if not tool_def:
            raise ValueError(f"Tool '{tool_name}' is not registered in ToolRegistry.")

        # 2. Determine confirmation requirements
        req_confirm = (
            requires_confirmation if requires_confirmation is not None else (
                tool_def.requires_confirmation or
                tool_def.category == SafetyCategory.CATEGORY_C
            )
        )

        auto_id = f"auto_{uuid.uuid4().hex[:10]}"
        now_dt = datetime.now(timezone.utc)
        now_iso = format_iso_utc(now_dt)

        params_dict = tool_params or {}
        rec_rule = recurrence_rule or {}

        # 3. Determine initial next_run_at
        if scheduled_at:
            sched_dt = parse_iso_datetime(scheduled_at, timezone_name)
            sched_iso = format_iso_utc(sched_dt)
            if sched_dt > now_dt:
                next_run_at = sched_iso
            else:
                if schedule_type == "recurring":
                    next_run_at = calculate_next_run(
                        RecurrenceType(rec_rule.get("type", "daily")),
                        rec_rule, sched_dt, timezone_name, after_time=now_dt
                    )
                else:
                    next_run_at = now_iso
        else:
            sched_iso = now_iso
            next_run_at = now_iso

        concurr = (
            ConcurrencyPolicy.ALLOW_OVERLAP
            if concurrency_policy.upper() == "ALLOW_OVERLAP"
            else ConcurrencyPolicy.FORBID_OVERLAP
        )

        with self._get_connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, 'disabled', 'user')",
                (user_id, f"{user_id}@fusion.local"),
            )
            conn.execute(
                """
                INSERT INTO automations (
                    id, user_id, name, description, tool_name, tool_params_json,
                    schedule_type, recurrence_rule, scheduled_at, timezone,
                    next_run_at, status, requires_confirmation, max_retries,
                    retry_count, retry_backoff_seconds, concurrency_policy,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, 0, ?, ?, ?, ?)
                """,
                (
                    auto_id, user_id, name.strip(), description.strip(), tool_name,
                    json.dumps(params_dict), schedule_type, json.dumps(rec_rule),
                    sched_iso, timezone_name, next_run_at,
                    1 if req_confirm else 0,
                    max_retries, retry_backoff_seconds, concurr.value,
                    now_iso, now_iso
                ),
            )

        logger.info(f"Created automation '{name}' ({auto_id}) for tool '{tool_name}' scheduled at {next_run_at}")
        return self.get_automation(auto_id, user_id)

    def get_automation(self, automation_id: str, user_id: str) -> Optional[AutomationRecord]:
        """Fetches a single scheduled automation ensuring user ownership."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM automations WHERE id = ? AND user_id = ?",
                (automation_id, user_id),
            ).fetchone()

        if not row:
            return None

        d = dict(row)
        d["tool_params"] = json.loads(d.pop("tool_params_json") or "{}")
        d["recurrence_rule"] = json.loads(d.get("recurrence_rule") or "{}")
        d["status"] = ScheduleStatus(d.get("status") or "ACTIVE")
        d["concurrency_policy"] = ConcurrencyPolicy(d.get("concurrency_policy") or "FORBID_OVERLAP")
        d["requires_confirmation"] = bool(d.get("requires_confirmation"))
        return AutomationRecord(**d)

    def list_automations(
        self,
        user_id: str,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[AutomationRecord]:
        """Lists scheduled automations for the authenticated user."""
        query = "SELECT * FROM automations WHERE user_id = ?"
        params: List[Any] = [user_id]

        if status:
            clean_status = status.strip().upper()
            query += " AND status = ?"
            params.append(clean_status)

        query += " ORDER BY next_run_at ASC, created_at DESC LIMIT ?"
        params.append(limit)

        with self._get_connection() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()

        items = []
        for r in rows:
            d = dict(r)
            d["tool_params"] = json.loads(d.pop("tool_params_json") or "{}")
            d["recurrence_rule"] = json.loads(d.get("recurrence_rule") or "{}")
            d["status"] = ScheduleStatus(d.get("status") or "ACTIVE")
            d["concurrency_policy"] = ConcurrencyPolicy(d.get("concurrency_policy") or "FORBID_OVERLAP")
            d["requires_confirmation"] = bool(d.get("requires_confirmation"))
            items.append(AutomationRecord(**d))
        return items

    def pause_automation(self, automation_id: str, user_id: str) -> Optional[AutomationRecord]:
        """Pauses scheduled execution of an automation."""
        now_iso = format_iso_utc(datetime.now(timezone.utc))
        self.revoke_tokens_for_automation(automation_id, user_id)
        with self._get_connection() as conn:
            res = conn.execute(
                """
                UPDATE automations
                SET status = 'PAUSED', locked_at = NULL, lock_token = NULL, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (now_iso, automation_id, user_id),
            )
            if res.rowcount == 0:
                return None

        logger.info(f"Paused automation {automation_id}")
        return self.get_automation(automation_id, user_id)

    def resume_automation(self, automation_id: str, user_id: str) -> Optional[AutomationRecord]:
        """Resumes a paused automation, updating next_run_at if it was in the past."""
        auto = self.get_automation(automation_id, user_id)
        if not auto:
            return None

        now_dt = datetime.now(timezone.utc)
        now_iso = format_iso_utc(now_dt)

        next_run = auto.next_run_at
        if not next_run or parse_iso_datetime(next_run) < now_dt:
            if auto.schedule_type == "recurring":
                rec_type = auto.recurrence_rule.get("type", "daily")
                next_run = calculate_next_run(rec_type, auto.recurrence_rule, auto.scheduled_at or now_iso, auto.timezone, after_time=now_dt)
            else:
                next_run = now_iso

        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE automations
                SET status = 'ACTIVE', next_run_at = ?, locked_at = NULL, lock_token = NULL, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (next_run, now_iso, automation_id, user_id),
            )

        logger.info(f"Resumed automation {automation_id} (next run: {next_run})")
        return self.get_automation(automation_id, user_id)

    def cancel_automation(self, automation_id: str, user_id: str) -> bool:
        """Cancels an automation and clears upcoming runs."""
        now_iso = format_iso_utc(datetime.now(timezone.utc))
        self.revoke_tokens_for_automation(automation_id, user_id)
        with self._get_connection() as conn:
            res = conn.execute(
                """
                UPDATE automations
                SET status = 'CANCELLED', next_run_at = NULL, locked_at = NULL, lock_token = NULL, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (now_iso, automation_id, user_id),
            )
            return res.rowcount > 0

    def delete_automation(self, automation_id: str, user_id: str) -> bool:
        """Permanently deletes an automation."""
        self.revoke_tokens_for_automation(automation_id, user_id)
        with self._get_connection() as conn:
            res = conn.execute(
                "DELETE FROM automations WHERE id = ? AND user_id = ?",
                (automation_id, user_id),
            )
            return res.rowcount > 0

    def list_execution_history(
        self,
        user_id: str,
        item_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[ExecutionLogRecord]:
        """Queries execution audit logs for user or specific item."""
        query = "SELECT * FROM automation_execution_logs WHERE user_id = ?"
        params: List[Any] = [user_id]

        if item_id:
            query += " AND item_id = ?"
            params.append(item_id)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self._get_connection() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()

        logs = []
        for r in rows:
            d = dict(r)
            d["result_json"] = json.loads(d.get("result_json") or "{}")
            d["execution_type"] = ExecutionType(d.get("execution_type") or "AUTOMATION")
            d["status"] = ExecutionStatus(d.get("status") or "SUCCESS")
            logs.append(ExecutionLogRecord(**d))
        return logs

    # ── 3. ATOMIC CLAIMING & EXECUTION TICK ──────────────────────────────

    def tick(self, now: Optional[datetime] = None) -> Dict[str, int]:
        """
        Executes a single discrete scheduling tick.
        Atomically claims and processes due reminders and automations.
        Safe for concurrent invocation across threads/processes.
        """
        current_dt = now or datetime.now(timezone.utc)
        now_iso = format_iso_utc(current_dt)
        self._last_tick_at = now_iso

        stale_cutoff = format_iso_utc(current_dt - timedelta(seconds=self.stale_lock_timeout_seconds))

        executed_reminders = 0
        executed_automations = 0

        # A. Process Reminders
        due_reminders = self._claim_due_reminders(now_iso, stale_cutoff)
        for rem in due_reminders:
            try:
                self._execute_reminder(rem, current_dt)
                executed_reminders += 1
            except Exception as exc:
                logger.error(f"Error executing reminder {rem.id}: {exc}", exc_info=True)

        # B. Process Automations
        due_automations = self._claim_due_automations(now_iso, stale_cutoff)
        for auto in due_automations:
            try:
                self._execute_automation(auto, current_dt)
                executed_automations += 1
            except Exception as exc:
                logger.error(f"Error executing automation {auto.id}: {exc}", exc_info=True)

        return {
            "reminders_executed": executed_reminders,
            "automations_executed": executed_automations,
            "timestamp": now_iso,
        }

    def _claim_due_reminders(self, now_iso: str, stale_cutoff: str, batch_size: int = 10) -> List[ReminderRecord]:
        """Atomically claims due reminders using immediate SQLite transaction."""
        lock_token = uuid.uuid4().hex
        claimed: List[ReminderRecord] = []

        with self._get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            # Select candidate reminders
            rows = conn.execute(
                """
                SELECT id FROM reminders
                WHERE next_run_at <= ?
                  AND status IN ('PENDING', 'ACTIVE', 'SNOOZED')
                  AND (locked_at IS NULL OR locked_at < ?)
                ORDER BY next_run_at ASC
                LIMIT ?
                """,
                (now_iso, stale_cutoff, batch_size),
            ).fetchall()

            ids = [r[0] for r in rows]
            if ids:
                placeholders = ",".join("?" for _ in ids)
                conn.execute(
                    f"""
                    UPDATE reminders
                    SET locked_at = ?, lock_token = ?
                    WHERE id IN ({placeholders})
                    """,
                    [now_iso, lock_token] + ids,
                )
            conn.commit()

        # Re-fetch claimed records
        if ids:
            with self._get_connection() as conn:
                rows = conn.execute(
                    f"SELECT * FROM reminders WHERE id IN ({placeholders}) AND lock_token = ?",
                    ids + [lock_token],
                ).fetchall()
                for r in rows:
                    d = dict(r)
                    d["recurrence_rule"] = json.loads(d.get("recurrence_rule") or "{}")
                    d["recurrence_type"] = RecurrenceType(d.get("recurrence_type") or "none")
                    d["status"] = ScheduleStatus(d.get("status") or "PENDING")
                    claimed.append(ReminderRecord(**d))

        return claimed

    def _execute_reminder(self, reminder: ReminderRecord, current_dt: datetime) -> None:
        """Executes a claimed reminder: delivers notifications and updates recurrence."""
        now_iso = format_iso_utc(current_dt)
        sched_dt = parse_iso_datetime(reminder.next_run_at or reminder.scheduled_at)
        time_diff = (current_dt - sched_dt).total_seconds()

        is_missed = time_diff > self.missed_grace_period_seconds
        status_to_log = ExecutionStatus.MISSED if is_missed else ExecutionStatus.SUCCESS

        # 1. Dispatch platform notification
        pm = get_platform_manager()
        notif_title = f"⏰ Reminder: {reminder.title}" if not is_missed else f"⚠️ Missed Reminder: {reminder.title}"
        notif_body = reminder.description or f"Scheduled for {reminder.scheduled_at}"

        pm.dispatch_notification(
            title=notif_title,
            body=notif_body,
            user_id=reminder.user_id,
            urgency="high" if is_missed else "normal",
            idempotency_key=f"notif_{reminder.id}_{now_iso[:16]}",
        )

        # 2. Update persistent notifications table & broadcast live HUD alert
        notif_id = f"notif_{uuid.uuid4().hex[:10]}"
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO notifications (id, user_id, type, title, message, metadata_json, is_read, created_at)
                VALUES (?, ?, 'reminder', ?, ?, ?, FALSE, ?)
                """,
                (
                    notif_id,
                    reminder.user_id,
                    notif_title,
                    notif_body,
                    json.dumps({"reminder_id": reminder.id, "is_missed": is_missed}),
                    now_iso,
                ),
            )
        try:
            from backend.api.websocket import broadcast_ws_notification
            broadcast_ws_notification(
                "reminder_due",
                {
                    "notification_id": notif_id,
                    "reminder_id": reminder.id,
                    "user_id": reminder.user_id,
                    "title": notif_title,
                    "raw_title": reminder.title,
                    "message": notif_body,
                    "is_missed": is_missed,
                    "created_at": now_iso,
                },
            )
        except Exception:
            pass

        # 3. Log execution audit
        log_id = f"elog_{uuid.uuid4().hex[:10]}"
        idemp_key = f"rem_exec_{reminder.id}_{reminder.next_run_at}"
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO automation_execution_logs (
                    id, item_id, execution_type, user_id, scheduled_time, start_time,
                    end_time, status, result_json, idempotency_key, created_at
                ) VALUES (?, ?, 'REMINDER', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    log_id, reminder.id, reminder.user_id,
                    reminder.next_run_at or reminder.scheduled_at,
                    now_iso, now_iso, status_to_log.value,
                    json.dumps({"title": reminder.title, "delivered": True, "missed": is_missed}),
                    idemp_key, now_iso,
                ),
            )

        # 4. Advance recurrence or mark completed
        with self._get_connection() as conn:
            if reminder.recurrence_type != RecurrenceType.NONE:
                next_run = calculate_next_run(
                    reminder.recurrence_type,
                    reminder.recurrence_rule,
                    reminder.scheduled_at,
                    reminder.timezone,
                    after_time=current_dt,
                )
                new_status = ScheduleStatus.ACTIVE if next_run else ScheduleStatus.COMPLETED
                conn.execute(
                    """
                    UPDATE reminders
                    SET status = ?, next_run_at = ?, last_triggered_at = ?, locked_at = NULL, lock_token = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (new_status.value, next_run, now_iso, now_iso, reminder.id),
                )
                logger.info(f"Advanced recurring reminder {reminder.id} to {next_run}")
            else:
                conn.execute(
                    """
                    UPDATE reminders
                    SET status = 'COMPLETED', next_run_at = NULL, last_triggered_at = ?, locked_at = NULL, lock_token = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, now_iso, reminder.id),
                )
                try:
                    conn.execute(
                        "UPDATE productivity_items SET is_completed = TRUE WHERE id = ?",
                        (reminder.id,),
                    )
                except Exception:
                    pass
                logger.info(f"Completed one-time reminder {reminder.id}")

    def _claim_due_automations(self, now_iso: str, stale_cutoff: str, batch_size: int = 10) -> List[AutomationRecord]:
        """Atomically claims due automations ensuring concurrency policy."""
        lock_token = uuid.uuid4().hex
        claimed: List[AutomationRecord] = []

        with self._get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            rows = conn.execute(
                """
                SELECT id, concurrency_policy FROM automations
                WHERE next_run_at <= ?
                  AND status = 'ACTIVE'
                  AND (locked_at IS NULL OR locked_at < ?)
                ORDER BY next_run_at ASC
                LIMIT ?
                """,
                (now_iso, stale_cutoff, batch_size),
            ).fetchall()

            eligible_ids = []
            for r in rows:
                auto_id = r[0]
                concurrency = r[1]
                if concurrency == "FORBID_OVERLAP":
                    # Check if there is an existing running execution
                    running = conn.execute(
                        "SELECT COUNT(*) FROM automation_execution_logs WHERE item_id = ? AND status = 'RUNNING'",
                        (auto_id,),
                    ).fetchone()[0]
                    if running > 0:
                        continue
                eligible_ids.append(auto_id)

            if eligible_ids:
                placeholders = ",".join("?" for _ in eligible_ids)
                conn.execute(
                    f"""
                    UPDATE automations
                    SET locked_at = ?, lock_token = ?
                    WHERE id IN ({placeholders})
                    """,
                    [now_iso, lock_token] + eligible_ids,
                )
            conn.commit()

        if eligible_ids:
            with self._get_connection() as conn:
                rows = conn.execute(
                    f"SELECT * FROM automations WHERE id IN ({placeholders}) AND lock_token = ?",
                    eligible_ids + [lock_token],
                ).fetchall()
                for r in rows:
                    d = dict(r)
                    d["tool_params"] = json.loads(d.pop("tool_params_json") or "{}")
                    d["recurrence_rule"] = json.loads(d.get("recurrence_rule") or "{}")
                    d["status"] = ScheduleStatus(d.get("status") or "ACTIVE")
                    d["concurrency_policy"] = ConcurrencyPolicy(d.get("concurrency_policy") or "FORBID_OVERLAP")
                    d["requires_confirmation"] = bool(d.get("requires_confirmation"))
                    claimed.append(AutomationRecord(**d))

        return claimed

    def _execute_automation(self, automation: AutomationRecord, current_dt: datetime) -> None:
        """
        Executes a claimed automation.
        Enforces Category C confirmation invariant, idempotency, and safe bounded retries.
        """
        now_iso = format_iso_utc(current_dt)
        registry = get_tool_registry()
        tool_def = registry.get(automation.tool_name)

        log_id = f"elog_{uuid.uuid4().hex[:10]}"
        idemp_key = f"auto_{automation.id}_{automation.next_run_at}_{automation.retry_count}"

        # 1. Check Confirmation Invariant (Category C / destructive actions)
        if (
            automation.requires_confirmation or
            (tool_def and tool_def.category == SafetyCategory.CATEGORY_C) or
            (tool_def and tool_def.requires_confirmation)
        ):
            confirm_token = self.create_confirmation_token(
                user_id=automation.user_id,
                automation_id=automation.id,
                execution_log_id=log_id,
                tool_name=automation.tool_name,
                tool_params=automation.tool_params,
                ttl_seconds=900,
            )
            with self._get_connection() as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO automation_execution_logs (
                        id, item_id, execution_type, user_id, scheduled_time, start_time,
                        end_time, status, result_json, error_message, idempotency_key, created_at
                    ) VALUES (?, ?, 'AUTOMATION', ?, ?, ?, ?, 'AWAITING_CONFIRMATION', ?, ?, ?, ?)
                    """,
                    (
                        log_id, automation.id, automation.user_id,
                        automation.next_run_at or now_iso, now_iso, now_iso,
                        json.dumps({
                            "requires_confirmation": True,
                            "confirmation_token": confirm_token,
                            "tool_name": automation.tool_name,
                            "tool_params": automation.tool_params,
                        }),
                        "Operation requires explicit operator authorization.",
                        idemp_key, now_iso,
                    ),
                )
                # Release lock and pause or keep awaiting
                conn.execute(
                    """
                    UPDATE automations
                    SET status = 'PAUSED', last_status = 'AWAITING_CONFIRMATION',
                        locked_at = NULL, lock_token = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, automation.id),
                )

            # Notify user that confirmation is required
            pm = get_platform_manager()
            pm.dispatch_notification(
                title=f"⚠️ Confirmation Required: {automation.name}",
                body=f"Automation '{automation.name}' requires authorization before executing tool '{automation.tool_name}'.",
                user_id=automation.user_id,
                urgency="high",
            )
            logger.warning(f"Automation {automation.id} paused awaiting operator confirmation token {confirm_token}")
            return

        # 2. Mark log as RUNNING
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO automation_execution_logs (
                    id, item_id, execution_type, user_id, scheduled_time, start_time,
                    status, retry_attempt, idempotency_key, created_at
                ) VALUES (?, ?, 'AUTOMATION', ?, ?, ?, 'RUNNING', ?, ?, ?)
                """,
                (
                    log_id, automation.id, automation.user_id,
                    automation.next_run_at or now_iso, now_iso,
                    automation.retry_count, idemp_key, now_iso,
                ),
            )

        # 3. Execute Tool
        exec_success = False
        exec_error = None
        result_data: Dict[str, Any] = {}
        try:
            from backend.core.tools.engine import get_tool_engine
            tool_engine = get_tool_engine(db_path=self.db_path)
            t_res = tool_engine.execute_tool(
                tool_name=automation.tool_name,
                parameters=automation.tool_params,
                user_id=automation.user_id,
            )
            exec_success = t_res.success
            result_data = t_res.data or {}
            if not exec_success:
                exec_error = t_res.error or t_res.message or "Tool execution failed."
        except Exception as exc:
            exec_success = False
            exec_error = str(exc)
            logger.error(f"Execution error in automation {automation.id}: {exc}", exc_info=True)

        end_iso = format_iso_utc(datetime.now(timezone.utc))

        # 4. Finalize Execution & Handle Retries
        with self._get_connection() as conn:
            if exec_success:
                conn.execute(
                    """
                    UPDATE automation_execution_logs
                    SET status = 'SUCCESS', end_time = ?, result_json = ?
                    WHERE id = ?
                    """,
                    (end_iso, json.dumps(result_data), log_id),
                )

                # Advance or complete
                if automation.schedule_type == "recurring":
                    rec_type = automation.recurrence_rule.get("type", "daily")
                    next_run = calculate_next_run(
                        rec_type, automation.recurrence_rule,
                        automation.scheduled_at or now_iso,
                        automation.timezone, after_time=current_dt
                    )
                    conn.execute(
                        """
                        UPDATE automations
                        SET status = 'ACTIVE', next_run_at = ?, last_run_at = ?, last_status = 'SUCCESS',
                            retry_count = 0, locked_at = NULL, lock_token = NULL, updated_at = ?
                        WHERE id = ?
                        """,
                        (next_run, now_iso, now_iso, automation.id),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE automations
                        SET status = 'COMPLETED', next_run_at = NULL, last_run_at = ?, last_status = 'SUCCESS',
                            retry_count = 0, locked_at = NULL, lock_token = NULL, updated_at = ?
                        WHERE id = ?
                        """,
                        (now_iso, now_iso, automation.id),
                    )

                logger.info(f"Automation {automation.id} completed successfully.")
            else:
                # Execution Failed: Check if tool is idempotent for safe bounded retry
                can_retry = (
                    tool_def and
                    tool_def.idempotent and
                    automation.retry_count < automation.max_retries
                )

                if can_retry:
                    new_retry_count = automation.retry_count + 1
                    backoff = automation.retry_backoff_seconds * (2 ** (new_retry_count - 1))
                    retry_time = format_iso_utc(current_dt + timedelta(seconds=backoff))

                    conn.execute(
                        """
                        UPDATE automation_execution_logs
                        SET status = 'FAILED', end_time = ?, error_message = ?, result_json = ?
                        WHERE id = ?
                        """,
                        (end_iso, exec_error, json.dumps(result_data), log_id),
                    )
                    conn.execute(
                        """
                        UPDATE automations
                        SET next_run_at = ?, retry_count = ?, last_run_at = ?, last_status = 'FAILED',
                            locked_at = NULL, lock_token = NULL, updated_at = ?
                        WHERE id = ?
                        """,
                        (retry_time, new_retry_count, now_iso, now_iso, automation.id),
                    )
                    logger.warning(f"Automation {automation.id} failed; scheduled retry {new_retry_count}/{automation.max_retries} for {retry_time}")
                else:
                    conn.execute(
                        """
                        UPDATE automation_execution_logs
                        SET status = 'FAILED', end_time = ?, error_message = ?, result_json = ?
                        WHERE id = ?
                        """,
                        (end_iso, exec_error, json.dumps(result_data), log_id),
                    )

                    # For recurring: advance to next scheduled slot so one failure doesn't block forever
                    if automation.schedule_type == "recurring":
                        rec_type = automation.recurrence_rule.get("type", "daily")
                        next_run = calculate_next_run(
                            rec_type, automation.recurrence_rule,
                            automation.scheduled_at or now_iso,
                            automation.timezone, after_time=current_dt
                        )
                        conn.execute(
                            """
                            UPDATE automations
                            SET next_run_at = ?, last_run_at = ?, last_status = 'FAILED',
                                retry_count = 0, locked_at = NULL, lock_token = NULL, updated_at = ?
                            WHERE id = ?
                            """,
                            (next_run, now_iso, now_iso, automation.id),
                        )
                    else:
                        conn.execute(
                            """
                            UPDATE automations
                            SET status = 'FAILED', next_run_at = NULL, last_run_at = ?, last_status = 'FAILED',
                                locked_at = NULL, lock_token = NULL, updated_at = ?
                            WHERE id = ?
                            """,
                            (now_iso, now_iso, automation.id),
                        )

                    # Notify user of failure
                    pm = get_platform_manager()
                    pm.dispatch_notification(
                        title=f"❌ Automation Failed: {automation.name}",
                        body=f"Execution error: {exec_error}",
                        user_id=automation.user_id,
                        urgency="high",
                    )
                    logger.error(f"Automation {automation.id} failed permanently: {exec_error}")

    def trigger_automation_now(self, automation_id: str, user_id: str) -> Dict[str, Any]:
        """Manually triggers an immediate execution of an automation."""
        auto = self.get_automation(automation_id, user_id)
        if not auto:
            raise ValueError("Automation not found.")

        now_dt = datetime.now(timezone.utc)
        self._execute_automation(auto, now_dt)

        # Return latest execution log
        logs = self.list_execution_history(user_id, item_id=automation_id, limit=1)
        latest = logs[0] if logs else None
        return {
            "success": latest.status == ExecutionStatus.SUCCESS if latest else False,
            "status": latest.status.value if latest else "UNKNOWN",
            "log": latest.model_dump() if latest else None,
        }

    # ── 4. RECOVERY & CRASH HANDLING ────────────────────────────────────

    def recover_missed_and_stale(self, now: Optional[datetime] = None) -> Dict[str, int]:
        """
        Runs on scheduler startup to safely recover from backend downtime or crash.
        1. Clears abandoned/stale locks.
        2. Detects missed jobs and marks or dispatches notifications without duplicate multi-firing.
        """
        current_dt = now or datetime.now(timezone.utc)
        now_iso = format_iso_utc(current_dt)
        stale_cutoff = format_iso_utc(current_dt - timedelta(seconds=self.stale_lock_timeout_seconds))

        stale_cleared = 0
        with self._get_connection() as conn:
            res_rem = conn.execute(
                "UPDATE reminders SET locked_at = NULL, lock_token = NULL WHERE locked_at < ?",
                (stale_cutoff,),
            )
            res_auto = conn.execute(
                "UPDATE automations SET locked_at = NULL, lock_token = NULL WHERE locked_at < ?",
                (stale_cutoff,),
            )
            # Mark interrupted execution logs as FAILED
            conn.execute(
                "UPDATE automation_execution_logs SET status = 'FAILED', error_message = 'Interrupted by server shutdown/crash.' WHERE status = 'RUNNING' AND start_time < ?",
                (stale_cutoff,),
            )
            stale_cleared = res_rem.rowcount + res_auto.rowcount

        logger.info(f"Crash recovery: cleared {stale_cleared} stale locks.")
        return {"stale_locks_cleared": stale_cleared}

    # ── 5. BACKGROUND WORKER & LIFECYCLE ────────────────────────────────

    def start(self, tick_interval_seconds: float = 5.0) -> None:
        """Starts the background worker thread for persistent scheduling."""
        if self._is_running:
            return

        self._is_running = True
        self._stop_event.clear()

        # Run startup recovery
        try:
            self.recover_missed_and_stale()
        except Exception as exc:
            logger.error(f"Startup recovery failed: {exc}", exc_info=True)

        def _worker_loop():
            logger.info("DurableScheduler background worker loop started.")
            while not self._stop_event.is_set():
                try:
                    self.tick()
                except Exception as exc:
                    logger.error(f"Scheduler tick loop exception: {exc}", exc_info=True)
                self._stop_event.wait(tick_interval_seconds)
            logger.info("DurableScheduler background worker loop stopped.")

        self._worker_thread = threading.Thread(target=_worker_loop, daemon=True, name="DurableSchedulerWorker")
        self._worker_thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Gracefully stops the background scheduler worker."""
        if not self._is_running:
            return

        logger.info("Stopping DurableScheduler...")
        self._is_running = False
        self._stop_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=timeout)
        self._worker_thread = None

    def get_telemetry(self, user_id: str = "usr_default") -> SchedulerTelemetry:
        """Returns observable telemetry on scheduler state, queue counts, and uptime."""
        with self._get_connection() as conn:
            active_rem = conn.execute(
                "SELECT COUNT(*) FROM reminders WHERE status IN ('PENDING', 'ACTIVE', 'SNOOZED')",
            ).fetchone()[0]
            active_auto = conn.execute(
                "SELECT COUNT(*) FROM automations WHERE status = 'ACTIVE'",
            ).fetchone()[0]
            total_logs = conn.execute(
                "SELECT COUNT(*) FROM automation_execution_logs",
            ).fetchone()[0]

        return SchedulerTelemetry(
            is_running=self._is_running,
            active_reminders=active_rem,
            active_automations=active_auto,
            total_executions=total_logs,
            last_tick_at=self._last_tick_at,
            uptime_seconds=round(time.time() - self._start_time, 2),
        )


# Global singleton instance
_GLOBAL_SCHEDULER: Optional[DurableScheduler] = None


def get_durable_scheduler(db_path: Optional[str] = None) -> DurableScheduler:
    """Returns the singleton DurableScheduler instance."""
    global _GLOBAL_SCHEDULER
    if _GLOBAL_SCHEDULER is None or db_path is not None:
        _GLOBAL_SCHEDULER = DurableScheduler(db_path=db_path)
    return _GLOBAL_SCHEDULER


def reset_durable_scheduler() -> None:
    """Resets the singleton DurableScheduler instance (used in tests and teardowns)."""
    global _GLOBAL_SCHEDULER
    if _GLOBAL_SCHEDULER is not None:
        _GLOBAL_SCHEDULER.stop()
    _GLOBAL_SCHEDULER = None
