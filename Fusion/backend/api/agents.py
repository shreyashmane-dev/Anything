"""
FUSION-AI — Agent & AI Commander API Router
Coordinates natural-language task dispatch, specialist monitoring,
and sensitive action authorization in English and Marathi.
"""

from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    ChatDirectiveRequest,
    ConfirmActionRequest,
    ChatRequest,
    ConfirmRequest,
    ResolveIntentRequest,
)
from backend.core.commander import get_commander
from backend.core.database import get_db
from backend.core.security.audit import log_security_event

router = APIRouter(prefix="/api", tags=["agents"])
commander = get_commander()


@router.get("/agents")
async def list_agents():
    """Lists the 6 active executable specialists and their capabilities."""
    specialists = commander.list_specialists()
    return {
        "total": len(specialists),
        "active": len(specialists),
        "agents": specialists,
    }


@router.get("/agents/status")
@router.get("/agents-status")
async def get_agents_status(user: dict[str, Any] = Depends(get_current_user)):
    """Returns runtime telemetry for active specialist agents and execution queues."""
    specialists = commander.list_specialists()
    with get_db() as conn:
        total_execs = conn.execute("SELECT COUNT(id) FROM task_executions").fetchone()[0]
        active_tasks = conn.execute("SELECT COUNT(id) FROM task_executions WHERE status IN ('pending', 'running')").fetchone()[0]
    return {
        "status": "operational",
        "active_agents": len(specialists),
        "total_specialists": len(specialists),
        "active_tasks": active_tasks,
        "total_executions": total_execs,
        "emergency_stopped": False,
        "specialists": specialists,
    }


@router.post("/chat")
async def chat(request: Request, body: ChatRequest, user: dict[str, Any] = Depends(get_current_user)):
    """Receives user directive, preserves conversation memory, and coordinates multi-agent execution."""
    validate_origin(request)
    user_id = user["id"]
    lang = body.language or "en"

    conv_id = body.conversation_id
    if not conv_id and isinstance(body.context, dict):
        conv_id = body.context.get("conversation_id")
    if not conv_id:
        conv_id = f"conv_hud_{user_id}"

    conversation_history: List[Dict[str, Any]] = list(body.conversation_context or [])
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO conversations (id, user_id, title) VALUES (?, ?, ?)",
                (conv_id, user_id, "FUSION HUD Session"),
            )
            if not conversation_history:
                prior_rows = conn.execute(
                    """
                    SELECT sender, content
                    FROM messages
                    WHERE conversation_id = ?
                    ORDER BY created_at DESC LIMIT 10
                    """,
                    (conv_id,),
                ).fetchall()
                conversation_history = [{"sender": r["sender"], "content": r["content"]} for r in reversed(prior_rows)]

            user_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, sender, language, content)
                VALUES (?, ?, 'user', ?, ?)
                """,
                (user_msg_id, conv_id, lang, body.prompt),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (conv_id,),
            )
    except Exception:
        pass

    result = commander.process_request(
        prompt=body.prompt,
        user_id=user_id,
        language=lang,
        conversation_id=conv_id,
        conversation_context=conversation_history or None,
    )

    ai_reply = result.response_text or ""
    if ai_reply:
        try:
            asst_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
            with get_db() as conn:
                conn.execute(
                    """
                    INSERT INTO messages (id, conversation_id, sender, language, content)
                    VALUES (?, ?, 'assistant', ?, ?)
                    """,
                    (asst_msg_id, conv_id, lang, ai_reply),
                )
        except Exception:
            pass

    payload = result.to_dict()
    payload["conversation_id"] = conv_id
    return payload


@router.post("/confirm")
async def confirm_action(request: Request, body: ConfirmRequest, user: dict[str, Any] = Depends(get_current_user)):
    """Authorizes or rejects a pending sensitive specialist step."""
    validate_origin(request)
    if not body.approved:
        log_security_event("ACTION_REJECTED", f"/api/confirm/{body.task_id}", "denied", user_id=user["id"])
        return {"success": True, "status": "cancelled", "message": "User denied action authorization."}

    log_security_event("ACTION_CONFIRMED", f"/api/confirm/{body.task_id}", "confirmed", user_id=user["id"])
    return {"success": True, "status": "confirmed", "task_id": body.task_id}


@router.post("/intent/resolve")
async def resolve_intent_endpoint(
    request: Request,
    body: ResolveIntentRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Resolves natural language requests into structured, validated intent results."""
    validate_origin(request)
    resolver = commander.intent_resolver
    res = resolver.resolve(
        prompt=body.prompt,
        conversation_context=body.conversation_context,
        user_id=user["id"],
        language_hint=body.language,
        allow_model_assisted=bool(body.allow_model_assisted),
    )
    return {"success": True, "intent": res.to_dict()}


