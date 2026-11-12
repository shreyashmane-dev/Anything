"""
FUSION-AI — Productivity & Execution API Router
Provides comprehensive endpoints for:
- Task items, reminders, quick notes, and scheduled agenda
- Live metrics (total, completed, pending, overdue, upcoming)
- Item lifecycle: create, toggle completion, delete, update
- Daily operational briefings
"""

from datetime import datetime
from typing import Any, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    CreateProductivityItemRequest,
    UpdateProductivityItemRequest,
    ReminderRequest,
    NoteRequest,
    CreateItemRequest,
)
from backend.core.commander import get_commander
from backend.core.database import get_db

router = APIRouter(prefix="/api/productivity", tags=["productivity"])
commander = get_commander()


@router.get("/briefing")
async def get_briefing(user: dict[str, Any] = Depends(get_current_user)):
    specialist = commander.specialists["ProductivitySpecialist"]
    result = specialist.execute("get_daily_briefing", {}, {"user_id": user["id"]})
    return result.to_dict()


@router.get("/items")
async def list_items(
    type: Optional[str] = None,
    user: dict[str, Any] = Depends(get_current_user),
):
    user_id = user["id"]
    with get_db() as conn:
        if type and type != "all":
            rows = conn.execute(
                "SELECT * FROM productivity_items WHERE user_id = ? AND type = ? ORDER BY created_at DESC",
                (user_id, type),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM productivity_items WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()

    items = [dict(r) for r in rows]
    return {
        "success": True,
        "items": items,
        "count": len(items),
        "output": {"tasks": items},  # backward compatibility for legacy clients
    }


@router.get("/stats")
async def get_stats(user: dict[str, Any] = Depends(get_current_user)):
    user_id = user["id"]
    now_iso = datetime.utcnow().isoformat()
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM productivity_items WHERE user_id = ?", (user_id,)).fetchone()[0]
        completed = conn.execute("SELECT COUNT(*) FROM productivity_items WHERE user_id = ? AND is_completed = TRUE", (user_id,)).fetchone()[0]
        pending = conn.execute("SELECT COUNT(*) FROM productivity_items WHERE user_id = ? AND is_completed = FALSE", (user_id,)).fetchone()[0]
        overdue = conn.execute(
            "SELECT COUNT(*) FROM productivity_items WHERE user_id = ? AND is_completed = FALSE AND due_at IS NOT NULL AND due_at < ?",
            (user_id, now_iso),
        ).fetchone()[0]
        reminders = conn.execute(
            "SELECT COUNT(*) FROM productivity_items WHERE user_id = ? AND type = 'reminder' AND is_completed = FALSE",
            (user_id,),
        ).fetchone()[0]
        notes = conn.execute(
            "SELECT COUNT(*) FROM productivity_items WHERE user_id = ? AND type = 'note'",
            (user_id,),
        ).fetchone()[0]

    return {
        "total": total,
        "completed": completed,
        "pending": pending,
        "overdue": overdue,
        "upcoming_reminders": reminders,
        "notes_count": notes,
    }


@router.post("/items")
async def create_item(
    request: Request,
    body: CreateItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    validate_origin(request)
    user_id = user["id"]
    item_id = f"prod_{uuid.uuid4().hex[:10]}"
    valid_type = body.type.lower() if body.type.lower() in ("task", "reminder", "note", "briefing") else "task"

    with get_db() as conn:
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
            VALUES (?, ?, ?, ?, ?, ?, FALSE)
            """,
            (item_id, user_id, valid_type, body.title.strip(), body.content or "", body.due_at),
        )

    return {
        "success": True,
        "item": {
            "id": item_id,
            "type": valid_type,
            "title": body.title.strip(),
            "content": body.content,
            "due_at": body.due_at,
            "is_completed": False,
        },
    }


@router.patch("/items/{item_id}/toggle")
async def toggle_item(
    request: Request,
    item_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    validate_origin(request)
    user_id = user["id"]
    with get_db() as conn:
        row = conn.execute(
            "SELECT is_completed FROM productivity_items WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found.")

        new_status = not bool(row[0])
        conn.execute(
            "UPDATE productivity_items SET is_completed = ? WHERE id = ? AND user_id = ?",
            (new_status, item_id, user_id),
        )

    return {"success": True, "id": item_id, "is_completed": new_status}


@router.delete("/items/{item_id}")
async def delete_item(
    request: Request,
    item_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    validate_origin(request)
    user_id = user["id"]
    with get_db() as conn:
        res = conn.execute(
            "DELETE FROM productivity_items WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        )
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found.")

    return {"success": True, "deleted_id": item_id}


@router.post("/reminders")
async def create_reminder(request: Request, body: ReminderRequest, user: dict[str, Any] = Depends(get_current_user)):
    validate_origin(request)
    specialist = commander.specialists["ProductivitySpecialist"]
    result = specialist.execute("create_reminder", {"title": body.title, "content": body.content}, {"user_id": user["id"]})
    return result.to_dict()


@router.post("/notes")
async def create_note(request: Request, body: NoteRequest, user: dict[str, Any] = Depends(get_current_user)):
    validate_origin(request)
    specialist = commander.specialists["ProductivitySpecialist"]
    result = specialist.execute("create_note", {"title": body.title, "content": body.content}, {"user_id": user["id"]})
    return result.to_dict()
