"""
FUSION-AI — Productivity Specialist
Manages user tasks, reminders, quick notes, and daily operational briefings in SQLite.
"""

from datetime import datetime
import re
from typing import Any, Dict
import uuid

from backend.core.database import get_db
from backend.core.specialists.base import BaseSpecialist, SpecialistResult


class ProductivitySpecialist(BaseSpecialist):
    def __init__(self, db_path: str = None):
        super().__init__(
            name="ProductivitySpecialist",
            description="Manages personal schedule, quick notes, daily briefings, and task tracking.",
            category="productivity",
        )
        self.db_path = db_path
        self.supported_actions = {
            "create_task": self._create_task,
            "add_task": self._create_task,
            "create_reminder": self._create_reminder,
            "list_reminders": self._list_reminders,
            "cancel_reminder": self._cancel_reminder,
            "snooze_reminder": self._snooze_reminder,
            "create_note": self._create_note,
            "get_daily_briefing": self._get_daily_briefing,
            "list_tasks": self._list_tasks,
            "complete_task": self._complete_task,
            "plan_schedule": self._plan_schedule,
            "study_schedule": self._plan_schedule,
        }

    def _get_db(self, context: Dict[str, Any] = None):
        path = self.db_path or (context.get("db_path") if context else None)
        return get_db(path)

    def _create_task(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        title = params.get("title", params.get("text", params.get("task", "New Task")))
        due_at = params.get("due_at", params.get("due_time", None))
        content = params.get("content", "")
        item_id = f"task_{uuid.uuid4().hex[:10]}"

        with self._get_db(context) as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, email, password_hash, role)
                VALUES (?, ?, 'disabled', 'user')
                """,
                (user_id, f"{user_id}@fusion.local"),
            )
            conn.execute(
                """
                INSERT INTO productivity_items (id, user_id, type, title, content, due_at, is_completed)
                VALUES (?, ?, 'task', ?, ?, ?, FALSE)
                """,
                (item_id, user_id, title, content, due_at),
            )

        due_msg = f" (due: {due_at})" if due_at else ""
        return SpecialistResult(
            success=True,
            message=f"Task created: '{title}'{due_msg}.",
            data={"id": item_id, "title": title, "due_at": due_at, "type": "task"},
        )

    @staticmethod
    def _default_local_timezone() -> str:
        import os
        import time

        env_tz = os.environ.get("TZ") or os.environ.get("USER_TIMEZONE")
        if env_tz:
            return env_tz
        try:
            if hasattr(time, "tzname") and time.tzname and time.tzname[0] in ("India Standard Time", "IST"):
                return "Asia/Kolkata"
        except Exception:
            pass
        return "UTC"

    def _create_reminder(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        title = str(params.get("title") or params.get("text") or "Upcoming reminder").strip() or "Upcoming reminder"
        due_at = params.get("due_at", params.get("due_time", None))
        recurrence_type = params.get("recurrence_type", "none")
        recurrence_rule = params.get("recurrence_rule", {})
        timezone_name = params.get("timezone") or context.get("timezone") or self._default_local_timezone()

        from backend.core.nlp.extractors import parse_natural_due_date
        from backend.core.scheduling import get_durable_scheduler, format_iso_utc, parse_iso_datetime
        from datetime import datetime, timezone
        scheduler = get_durable_scheduler(self.db_path)

        # Resolve ISO-8601 or natural-language due_at into a valid UTC ISO timestamp
        sched_iso: str = ""
        if due_at:
            raw_due = str(due_at).strip()
            if re.match(r"^\d{4}-\d{2}-\d{2}(?:[T\s]\d{1,2}:\d{2}|$)", raw_due):
                try:
                    sched_iso = format_iso_utc(parse_iso_datetime(raw_due, timezone_name))
                except Exception:
                    sched_iso = ""
            if not sched_iso:
                natural = parse_natural_due_date(raw_due, tz_name=timezone_name)
                if natural:
                    sched_iso = natural
                else:
                    try:
                        sched_iso = format_iso_utc(parse_iso_datetime(raw_due, timezone_name))
                    except Exception:
                        sched_iso = ""
        if not sched_iso:
            natural_from_title = parse_natural_due_date(title, tz_name=timezone_name)
            sched_iso = natural_from_title or format_iso_utc(datetime.now(timezone.utc))

        record = scheduler.create_reminder(
            user_id=user_id,
            title=title,
            scheduled_at=sched_iso,
            description=params.get("content", ""),
            timezone_name=timezone_name,
            recurrence_type=recurrence_type,
            recurrence_rule=recurrence_rule,
        )
        item_id = record.id
        next_run = record.next_run_at or sched_iso

        # Backward compatibility sync with productivity_items
        with self._get_db(context) as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, email, password_hash, role)
                VALUES (?, ?, 'disabled', 'user')
                """,
                (user_id, f"{user_id}@fusion.local"),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO productivity_items (id, user_id, type, title, content, due_at, is_completed)
                VALUES (?, ?, 'reminder', ?, ?, ?, FALSE)
                """,
                (item_id, user_id, title, params.get("content", ""), next_run),
            )

        due_msg = f" scheduled for {next_run}" if next_run else ""
        return SpecialistResult(
            success=True,
            message=f"Reminder created: '{title}'{due_msg}.",
            data={
                "id": item_id,
                "title": title,
                "due_at": next_run,
                "next_run_at": next_run,
                "recurrence_type": recurrence_type,
                "type": "reminder",
            },
        )

    def _list_reminders(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        status = params.get("status")
        from backend.core.scheduling import get_durable_scheduler
        scheduler = get_durable_scheduler(self.db_path)
        items = scheduler.list_reminders(user_id, status=status)
        return SpecialistResult(
            success=True,
            message=f"Retrieved {len(items)} reminders.",
            data={"reminders": [r.model_dump() for r in items], "count": len(items)},
        )

    def _cancel_reminder(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        reminder_id = params.get("id") or params.get("reminder_id")
        if not reminder_id:
            # Check by title
            title = params.get("title") or params.get("text")
            if title:
                from backend.core.scheduling import get_durable_scheduler
                scheduler = get_durable_scheduler(self.db_path)
                rems = scheduler.list_reminders(user_id, status="UPCOMING")
                for r in rems:
                    if title.lower() in r.title.lower():
                        reminder_id = r.id
                        break
        if not reminder_id:
            return SpecialistResult(success=False, message="Could not find matching reminder to cancel.", error="NOT_FOUND")

        from backend.core.scheduling import get_durable_scheduler
        scheduler = get_durable_scheduler(self.db_path)
        ok = scheduler.cancel_reminder(reminder_id, user_id)
        if ok:
            return SpecialistResult(success=True, message=f"Reminder '{reminder_id}' has been cancelled.")
        return SpecialistResult(success=False, message="Failed to cancel reminder.", error="FAILED")

    def _snooze_reminder(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        reminder_id = params.get("id") or params.get("reminder_id", "")
        minutes = int(params.get("minutes", 10))
        from backend.core.scheduling import get_durable_scheduler
        scheduler = get_durable_scheduler(self.db_path)
        record = scheduler.snooze_reminder(reminder_id, user_id, minutes=minutes)
        if record:
            return SpecialistResult(success=True, message=f"Reminder snoozed until {record.snoozed_until}.", data=record.model_dump())
        return SpecialistResult(success=False, message="Failed to snooze reminder.", error="NOT_FOUND")

    def _create_note(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        title = params.get("title", "Quick Note")
        content = params.get("content", params.get("text", ""))
        item_id = f"note_{uuid.uuid4().hex[:10]}"

        with self._get_db(context) as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, email, password_hash, role)
                VALUES (?, ?, 'disabled', 'user')
                """,
                (user_id, f"{user_id}@fusion.local"),
            )
            conn.execute(
                """
                INSERT INTO productivity_items (id, user_id, type, title, content, is_completed)
                VALUES (?, ?, 'note', ?, ?, FALSE)
                """,
                (item_id, user_id, title, content),
            )

        return SpecialistResult(
            success=True,
            message="Note saved securely to your personal vault.",
            data={"id": item_id, "title": title, "type": "note"},
        )

    def _get_daily_briefing(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        with self._get_db(context) as conn:
            items = conn.execute(
                """
                SELECT id, type, title, content, due_at, is_completed
                FROM productivity_items
                WHERE user_id = ? AND is_completed = FALSE
                ORDER BY created_at DESC LIMIT 10
                """,
                (user_id,),
            ).fetchall()

        briefing_items = [dict(r) for r in items]
        summary_text = (
            f"You have {len(briefing_items)} active agenda items."
            if briefing_items
            else "Your agenda is currently clear. Ready for new tasks."
        )

        return SpecialistResult(
            success=True,
            message=summary_text,
            data={"count": len(briefing_items), "items": briefing_items, "generated_at": datetime.utcnow().isoformat()},
        )

    def _list_tasks(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        with self._get_db(context) as conn:
            rows = conn.execute(
                "SELECT * FROM productivity_items WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()

        return SpecialistResult(
            success=True,
            message=f"Retrieved {len(rows)} productivity items.",
            data={"items": [dict(r) for r in rows]},
        )

    def _complete_task(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        item_id = params.get("id", "")
        with self._get_db(context) as conn:
            conn.execute("UPDATE productivity_items SET is_completed = TRUE WHERE id = ?", (item_id,))

        return SpecialistResult(success=True, message=f"Item '{item_id}' marked as completed.")

    def _plan_schedule(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        topic = params.get("topic") or params.get("prompt") or "Study Schedule"
        topic_clean = re.sub(r"^(?:help\s+me\s+plan\s+(?:my\s+)?|plan\s+(?:my\s+)?|plan\s+)", "", str(topic), flags=re.IGNORECASE).strip()
        topic_clean = re.sub(r"[\?\!\.]+$", "", topic_clean).strip()
        if not topic_clean:
            topic_clean = "Study & Focus"

        blocks = [
            {"time": "09:00 - 10:30", "focus": f"Deep Focus: Core Concepts of {topic_clean.title()}"},
            {"time": "10:30 - 10:45", "focus": "Active Recovery Break"},
            {"time": "10:45 - 12:00", "focus": f"Practice & Problem Solving: {topic_clean.title()}"},
            {"time": "14:00 - 15:30", "focus": "Application, Exercises & Implementation"},
            {"time": "16:00 - 17:00", "focus": "Summary, Review & Spaced Repetition"},
        ]
        summary = (
            f"Here is your structured plan for {topic_clean.title()}:\n"
            "• 09:00 - 10:30: Deep Focus on Core Concepts\n"
            "• 10:45 - 12:00: Problem Solving & Active Practice\n"
            "• 14:00 - 15:30: Practical Application & Implementation\n"
            "• 16:00 - 17:00: Summary, Revision & Spaced Repetition"
        )
        return SpecialistResult(
            success=True,
            message=summary,
            data={"topic": topic_clean, "blocks": blocks, "summary": summary},
        )

