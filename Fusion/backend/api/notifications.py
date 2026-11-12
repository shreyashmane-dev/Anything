"""
FUSION-AI — Notifications Center API Router
Serves user notifications for task completions, failed operations,
agent approval requests, reminders, device connection changes, and security alerts.
"""

from typing import Any, Optional
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.api.auth import get_current_user, validate_origin
from backend.core.database import get_db

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def create_notification(
    user_id: str,
    notif_type: str,
    title: str,
    message: str,
    metadata: Optional[dict[str, Any]] = None,
) -> str:
    """Utility function to create a persistent notification from any subsystem."""
    notif_id = f"notif_{uuid.uuid4().hex[:10]}"
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO notifications (id, user_id, type, title, message, metadata_json, is_read)
            VALUES (?, ?, ?, ?, ?, ?, FALSE)
            """,
            (notif_id, user_id, notif_type, title, message, json.dumps(metadata or {})),
        )
    return notif_id


@router.get("")
async def list_notifications(
    unread_only: bool = False,
    limit: int = 50,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists notifications with unread count and payload metadata."""
    with get_db() as conn:
        sql = "SELECT * FROM notifications WHERE user_id = ?"
        params: list[Any] = [user["id"]]

        if unread_only:
            sql += " AND is_read = FALSE"

        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(sql, tuple(params)).fetchall()
        unread_count = conn.execute(
            "SELECT COUNT(id) FROM notifications WHERE user_id = ? AND is_read = FALSE",
            (user["id"],),
        ).fetchone()[0]

    notifs = []
    for r in rows:
        d = dict(r)
        d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
        notifs.append(d)

    return {
        "unread_count": unread_count,
        "notifications": notifs,
    }


@router.get("/unread-count")
async def get_unread_count(user: dict[str, Any] = Depends(get_current_user)):
    """Returns the unread notifications count for the authenticated user."""
    with get_db() as conn:
        count = conn.execute(
            "SELECT COUNT(id) FROM notifications WHERE user_id = ? AND is_read = FALSE",
            (user["id"],),
        ).fetchone()[0]
    return {"unread_count": count, "count": count}


@router.post("/{notification_id}/read")
async def mark_read(
    request: Request,
    notification_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Marks a single notification as read."""
    validate_origin(request)
    with get_db() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = TRUE WHERE id = ? AND user_id = ?",
            (notification_id, user["id"]),
        )
    return {"success": True, "id": notification_id}


@router.post("/read_all")
async def mark_all_read(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Marks all notifications as read for the user."""
    validate_origin(request)
    with get_db() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = TRUE WHERE user_id = ?",
            (user["id"],),
        )
    return {"success": True}


@router.delete("/{notification_id}")
async def dismiss_notification(
    request: Request,
    notification_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Deletes a single notification."""
    validate_origin(request)
    with get_db() as conn:
        conn.execute(
            "DELETE FROM notifications WHERE id = ? AND user_id = ?",
            (notification_id, user["id"]),
        )
    return {"success": True, "deleted_id": notification_id}


@router.delete("/clear")
async def clear_all_notifications(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Clears all notifications for the user."""
    validate_origin(request)
    with get_db() as conn:
        conn.execute("DELETE FROM notifications WHERE user_id = ?", (user["id"],))
    return {"success": True}

