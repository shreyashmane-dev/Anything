"""
FUSION-AI — Research & Comparison API Router
Handles multi-dimensional topic analysis, structured comparisons,
offline/online mode selection, and persistent research notebooks.
"""

from typing import Any, Dict, List, Optional
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import ResearchQueryRequest, SaveResearchRequest
from backend.core.commander import get_commander
from backend.core.database import get_db

router = APIRouter(prefix="/api/research", tags=["research"])
commander = get_commander()


@router.post("/query")
async def conduct_research(
    request: Request,
    body: ResearchQueryRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Conducts structured research and comparative analysis on a topic."""
    validate_origin(request)
    specialist = commander.specialists["ResearchComparisonSpecialist"]

    result = specialist.execute(
        action="research_topic",
        parameters={
            "topic": body.topic,
            "mode": body.mode or "offline",
            "depth": body.depth or "detailed",
        },
        context={"user_id": user["id"]},
    )

    data = result.data or {}
    record_id = f"res_{uuid.uuid4().hex[:10]}"

    # Auto-save to research_records
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO research_records (id, user_id, topic, findings_json, comparison_json, is_saved)
            VALUES (?, ?, ?, ?, ?, TRUE)
            """,
            (
                record_id,
                user["id"],
                body.topic,
                json.dumps(data.get("findings", {})),
                json.dumps(data.get("comparison", {})),
            ),
        )

    return {
        "success": result.success,
        "id": record_id,
        "topic": body.topic,
        "mode": body.mode or "offline",
        "findings": data.get("findings", {}),
        "comparison": data.get("comparison", {}),
        "summary": result.message,
    }


@router.get("/saved")
@router.get("/history")
async def list_saved_research(user: dict[str, Any] = Depends(get_current_user)):
    """Lists all saved research notebooks and comparative studies."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, topic, findings_json, comparison_json, is_saved, created_at
            FROM research_records
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user["id"],),
        ).fetchall()

    results = []
    for r in rows:
        d = dict(r)
        d["findings"] = json.loads(d.pop("findings_json") or "{}")
        d["comparison"] = json.loads(d.pop("comparison_json") or "{}")
        results.append(d)

    return {"research": results, "history": results}


@router.delete("/{record_id}")
async def delete_research_record(
    request: Request,
    record_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Deletes a saved research notebook."""
    validate_origin(request)
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM research_records WHERE id = ? AND user_id = ?", (record_id, user["id"]))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Research record not found.")

    return {"success": True, "deleted_id": record_id}

