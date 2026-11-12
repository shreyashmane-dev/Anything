"""
FUSION-AI — Durable Reminders API Router (Phase 10)
Provides REST endpoints for persistent reminder management,
snooze, acknowledgment, recurrence configuration, and status queries.
"""

from typing import Any, Dict, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    CreateReminderRequest,
    SnoozeReminderRequest,
    UpdateReminderRequest,
)
from backend.core.scheduling import get_durable_scheduler, format_iso_utc
from backend.core.nlp.extractors import parse_natural_due_date, extract_recurrence

router = APIRouter(prefix="/api/reminders", tags=["reminders"])


@router.get("")
async def list_reminders(
    status: Optional[str] = None,
    limit: int = 50,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Lists reminders for the authenticated user, optionally filtered by status (UPCOMING, COMPLETED, MISSED, CANCELLED)."""
    scheduler = get_durable_scheduler()
    items = scheduler.list_reminders(user["id"], status=status, limit=limit)
    return {
        "success": True,
        "reminders": [r.model_dump() for r in items],
        "count": len(items),
    }


@router.post("")
async def create_reminder(
    request: Request,
    body: CreateReminderRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Creates a persistent one-time or recurring reminder."""
    validate_origin(request)
    scheduler = get_durable_scheduler()

    # Determine scheduled_at
    sched_at = body.scheduled_at
    rec_type = body.recurrence_type or "none"
    rec_rule = body.recurrence_rule or {}

    if not sched_at:
        # Attempt natural parsing from title
        natural_due = parse_natural_due_date(body.title, body.timezone or "UTC")
        if natural_due:
            sched_at = natural_due
        else:
            sched_at = format_iso_utc(datetime.now(timezone.utc))

    if rec_type == "none":
        # Check if recurrence is specified in title
        extracted_type, extracted_rule = extract_recurrence(body.title)
        if extracted_type != "none":
            rec_type = extracted_type
            rec_rule = extracted_rule

    try:
        record = scheduler.create_reminder(
            user_id=user["id"],
            title=body.title.strip(),
            scheduled_at=sched_at,
            description=body.description or "",
            timezone_name=body.timezone or "UTC",
            recurrence_type=rec_type,
            recurrence_rule=rec_rule,
        )
        return {"success": True, "reminder": record.model_dump()}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create reminder: {exc}")


@router.get("/{reminder_id}")
async def get_reminder(
    reminder_id: str,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Fetches details of a specific reminder ensuring ownership."""
    scheduler = get_durable_scheduler()
    record = scheduler.get_reminder(reminder_id, user["id"])
    if not record:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return {"success": True, "reminder": record.model_dump()}


@router.post("/{reminder_id}/snooze")
async def snooze_reminder(
    request: Request,
    reminder_id: str,
    body: Optional[SnoozeReminderRequest] = None,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Postpones a reminder by specified minutes."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    minutes = body.minutes if body else 10
    record = scheduler.snooze_reminder(reminder_id, user["id"], minutes=minutes)
    if not record:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return {"success": True, "reminder": record.model_dump()}


@router.post("/{reminder_id}/acknowledge")
async def acknowledge_reminder(
    request: Request,
    reminder_id: str,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Marks reminder as acknowledged."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    record = scheduler.acknowledge_reminder(reminder_id, user["id"])
    if not record:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return {"success": True, "reminder": record.model_dump()}


@router.delete("/{reminder_id}")
async def cancel_reminder(
    request: Request,
    reminder_id: str,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Cancels and deletes a reminder."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    ok = scheduler.delete_reminder(reminder_id, user["id"])
    if not ok:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return {"success": True, "deleted_id": reminder_id}
