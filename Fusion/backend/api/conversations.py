"""
FUSION-AI — Conversations & AI Chat API Router
Provides multi-turn persistent conversational sessions, message histories,
streaming/markdown response generation, and conversation lifecycle management.
"""

from typing import Any, List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    CreateConversationRequest,
    SendMessageRequest,
)
from backend.core.commander import get_commander
from backend.core.database import get_db

router = APIRouter(prefix="/api/conversations", tags=["conversations"])
commander = get_commander()


@router.get("")
async def list_conversations(user: dict[str, Any] = Depends(get_current_user)):
    """Lists all user conversations with message count and last updated timestamp."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.title, c.created_at, c.updated_at,
                   COUNT(m.id) as message_count,
                   (SELECT content FROM messages WHERE conversation_id = c.id ORDER BY created_at DESC LIMIT 1) as last_message
            FROM conversations c
            LEFT JOIN messages m ON m.conversation_id = c.id
            WHERE c.user_id = ?
            GROUP BY c.id
            ORDER BY c.updated_at DESC
            """,
            (user["id"],),
        ).fetchall()

    return {"conversations": [dict(r) for r in rows]}


@router.post("")
async def create_conversation(
    request: Request,
    body: CreateConversationRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Creates a fresh conversation thread."""
    validate_origin(request)
    conv_id = f"conv_{uuid.uuid4().hex[:10]}"
    title = body.title.strip() if body.title and body.title.strip() else "New Conversation"

    with get_db() as conn:
        conn.execute(
            "INSERT INTO conversations (id, user_id, title) VALUES (?, ?, ?)",
            (conv_id, user["id"], title),
        )

    return {"success": True, "conversation": {"id": conv_id, "title": title}}


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Fetches a conversation thread and its complete ordered message history."""
    with get_db() as conn:
        conv = conn.execute(
            "SELECT id, title, created_at, updated_at FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user["id"]),
        ).fetchone()

        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")

        msg_rows = conn.execute(
            """
            SELECT id, sender, language, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
            """,
            (conversation_id,),
        ).fetchall()

    return {
        "conversation": dict(conv),
        "messages": [dict(m) for m in msg_rows],
    }


@router.post("/{conversation_id}/messages")
async def send_message(
    request: Request,
    conversation_id: str,
    body: SendMessageRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Sends a message into a conversation and generates an authoritative response."""
    validate_origin(request)
    user_prompt = body.content.strip()
    if not user_prompt:
        raise HTTPException(status_code=400, detail="Message content cannot be empty.")

    with get_db() as conn:
        conv = conn.execute(
            "SELECT id, title FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user["id"]),
        ).fetchone()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")

        # Load prior conversation history for multi-turn conversational context
        prior_rows = conn.execute(
            """
            SELECT sender, content
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
            LIMIT 10
            """,
            (conversation_id,),
        ).fetchall()
        conversation_history = [{"sender": r["sender"], "content": r["content"]} for r in prior_rows]

        # Save user message
        user_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        conn.execute(
            """
            INSERT INTO messages (id, conversation_id, sender, language, content)
            VALUES (?, ?, 'user', ?, ?)
            """,
            (user_msg_id, conversation_id, body.language or "en", user_prompt),
        )

        # Update conversation title if default
        if conv["title"] == "New Conversation":
            auto_title = user_prompt[:32] + ("..." if len(user_prompt) > 32 else "")
            conn.execute(
                "UPDATE conversations SET title = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (auto_title, conversation_id),
            )
        else:
            conn.execute(
                "UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (conversation_id,),
            )

    # Dispatch to Master AI Commander with multi-turn conversation context
    result = commander.process_request(
        prompt=user_prompt,
        user_id=user["id"],
        language=body.language or "en",
        conversation_context=conversation_history,
    )
    ai_response = result.response_text or "Directive processed successfully."

    # Save assistant message
    asst_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO messages (id, conversation_id, sender, language, content)
            VALUES (?, ?, 'assistant', ?, ?)
            """,
            (asst_msg_id, conversation_id, body.language or "en", ai_response),
        )

    return {
        "user_message": {
            "id": user_msg_id,
            "sender": "user",
            "content": user_prompt,
        },
        "assistant_message": {
            "id": asst_msg_id,
            "sender": "assistant",
            "content": ai_response,
            "task_id": result.task_id,
            "status": result.status,
            "plan": result.plan,
        },
    }


@router.delete("/{conversation_id}")
async def delete_conversation(
    request: Request,
    conversation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Deletes an entire conversation thread and its message history."""
    validate_origin(request)
    with get_db() as conn:
        cursor = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user["id"]),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Conversation not found.")

    return {"success": True, "deleted_id": conversation_id}
