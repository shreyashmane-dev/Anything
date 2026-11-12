"""
FUSION-AI — Tasks Queue & Execution Monitor API Router
Tracks DAG task executions, individual specialist step results,
task retry mechanisms, and cancellation controls.
"""

from typing import Any, Optional
import json
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    RetryTaskRequest,
    CancelTaskRequest,
    ProvideTaskInputRequest,
    ConfirmTaskStepRequest,
)
from backend.core.database import get_db
from backend.core.orchestrator import get_orchestrator

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("")
async def list_tasks(
    status: Optional[str] = None,
    limit: int = 50,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists recent task executions and their specialist subtask breakdown."""
    with get_db() as conn:
        sql = "SELECT * FROM task_executions WHERE user_id = ?"
        params: list[Any] = [user["id"]]

        if status and status != "all":
            sql += " AND status = ?"
            params.append(status)

        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        task_rows = conn.execute(sql, tuple(params)).fetchall()
        tasks = []

        for tr in task_rows:
            task = dict(tr)
            step_rows = conn.execute(
                """
                SELECT id, step_number, specialist_name, action, parameters_json, status, output_json, verified, executed_at
                FROM task_steps
                WHERE task_id = ?
                ORDER BY step_number ASC
                """,
                (task["id"],),
            ).fetchall()

            steps = []
            for sr in step_rows:
                s = dict(sr)
                s["parameters"] = json.loads(s.pop("parameters_json") or "{}")
                s["output"] = json.loads(s.pop("output_json") or "{}")
                steps.append(s)

            task["steps"] = steps
            tasks.append(task)

    return {"tasks": tasks}


@router.get("/{task_id}")
async def get_task_detail(
    task_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieves full execution details and step breakdown for a single task."""
    with get_db() as conn:
        task_row = conn.execute(
            "SELECT * FROM task_executions WHERE id = ? AND user_id = ?",
            (task_id, user["id"]),
        ).fetchone()

        if not task_row:
            raise HTTPException(status_code=404, detail="Task not found.")

        task = dict(task_row)
        step_rows = conn.execute(
            """
            SELECT id, step_number, step_id, specialist_name, action, parameters_json,
                   status, dependencies_json, risk_level, requires_confirmation,
                   output_json, verified, error_message, executed_at, updated_at,
                   tool_id, verification_status, verification_evidence_json, error_code, retry_count, idempotency_key
            FROM task_steps
            WHERE task_id = ?
            ORDER BY step_number ASC
            """,
            (task_id,),
        ).fetchall()

        steps = []
        for sr in step_rows:
            s = dict(sr)
            s["parameters"] = json.loads(s.pop("parameters_json") or "{}")
            s["dependencies"] = json.loads(s.pop("dependencies_json") or "[]")
            s["output"] = json.loads(s.pop("output_json") or "{}")
            if s.get("verification_evidence_json"):
                try:
                    s["verification_evidence"] = json.loads(s.pop("verification_evidence_json") or "{}")
                except Exception:
                    s["verification_evidence"] = {}
            steps.append(s)

        task["steps"] = steps
        if task.get("intent_json"):
            try:
                task["intent"] = json.loads(task["intent_json"])
            except Exception:
                task["intent"] = None
        if task.get("plan_json"):
            try:
                task["plan"] = json.loads(task["plan_json"])
            except Exception:
                task["plan"] = None
        if task.get("missing_slots_json"):
            try:
                task["missing_slots"] = json.loads(task["missing_slots_json"])
            except Exception:
                task["missing_slots"] = []

        return task


@router.get("/{task_id}/verification")
async def get_task_verification(
    task_id: str,
    db_path: Optional[str] = None,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieves independent verification evidence, probe results, and confidence for a task's steps."""
    with get_db(db_path) as conn:
        task_row = conn.execute(
            "SELECT id, prompt, status, result_summary, created_at FROM task_executions WHERE id = ? AND user_id = ?",
            (task_id, user["id"]),
        ).fetchone()

        if not task_row:
            raise HTTPException(status_code=404, detail="Task not found.")

        step_rows = conn.execute(
            """
            SELECT id, step_number, step_id, tool_id, action, status, verified,
                   verification_status, verification_evidence_json, error_code, error_message, updated_at
            FROM task_steps
            WHERE task_id = ?
            ORDER BY step_number ASC
            """,
            (task_id,),
        ).fetchall()

        steps_verification = []
        for sr in step_rows:
            s = dict(sr)
            try:
                s["verification_evidence"] = json.loads(s.pop("verification_evidence_json") or "{}")
            except Exception:
                s["verification_evidence"] = {}
            steps_verification.append(s)

        verified_count = len([s for s in steps_verification if s.get("verification_status") == "VERIFIED"])
        failed_count = len([s for s in steps_verification if s.get("verification_status") == "FAILED"])

        return {
            "task_id": task_id,
            "status": task_row["status"],
            "total_steps": len(steps_verification),
            "verified_steps": verified_count,
            "failed_steps": failed_count,
            "all_verified": (verified_count == len(steps_verification) and len(steps_verification) > 0),
            "steps": steps_verification,
        }


@router.post("/{task_id}/provide_input")
async def provide_task_input(
    task_id: str,
    request: Request,
    body: ProvideTaskInputRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Resumes an execution paused at NEEDS_INPUT by supplying missing parameters."""
    validate_origin(request)
    orchestrator = get_orchestrator()
    try:
        result = orchestrator.provide_missing_input(
            task_id=task_id,
            user_id=user["id"],
            input_data=body.input_data,
            content=body.content,
        )
        return {
            "success": True,
            "task_id": task_id,
            "status": result.status,
            "response": result.response_text,
            "step_results": result.step_results,
            "plan": result.plan,
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process input: {str(e)}")


@router.post("/{task_id}/confirm")
async def confirm_task_step(
    task_id: str,
    request: Request,
    body: ConfirmTaskStepRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Authorizes or rejects an execution paused at AWAITING_CONFIRMATION."""
    validate_origin(request)
    orchestrator = get_orchestrator()
    try:
        step_num = body.step_number or 1
        result = orchestrator.confirm_task_step(
            task_id=task_id,
            step_number=step_num,
            approved=body.confirmed,
            user_id=user["id"],
            action=body.action,
            parameters=body.parameters,
        )
        return {
            "success": True,
            "task_id": task_id,
            "status": result.status,
            "response": result.response_text,
            "step_results": result.step_results,
            "plan": result.plan,
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process confirmation: {str(e)}")


@router.post("/retry")
async def retry_task(
    request: Request,
    body: RetryTaskRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Reschedules a failed task for re-execution."""
    validate_origin(request)
    with get_db() as conn:
        task = conn.execute(
            "SELECT id, prompt, language FROM task_executions WHERE id = ? AND user_id = ?",
            (body.task_id, user["id"]),
        ).fetchone()

        if not task:
            raise HTTPException(status_code=404, detail="Task not found.")

        conn.execute(
            "UPDATE task_executions SET status = 'pending', error_message = NULL WHERE id = ?",
            (body.task_id,),
        )

    return {"success": True, "message": "Task queued for retry.", "task_id": body.task_id}


@router.post("/cancel")
async def cancel_task(
    request: Request,
    body: CancelTaskRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Cancels a pending or running task execution."""
    validate_origin(request)
    orchestrator = get_orchestrator()
    try:
        orchestrator.cancel_task(body.task_id, user_id=user["id"])
        return {"success": True, "message": "Task cancelled successfully.", "task_id": body.task_id}
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        # Fallback to direct DB cancellation if orchestrator state transition fails
        with get_db() as conn:
            cursor = conn.execute(
                "UPDATE task_executions SET status = 'cancelled' WHERE id = ? AND user_id = ? AND status IN ('pending', 'running', 'received', 'planning', 'needs_input', 'awaiting_confirmation')",
                (body.task_id, user["id"]),
            )
            if cursor.rowcount == 0:
                raise HTTPException(status_code=400, detail="Task is not in a cancellable state.")
        return {"success": True, "message": "Task cancelled successfully.", "task_id": body.task_id}


@router.post("/{task_id}/cancel")
async def cancel_task_by_id(
    task_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Cancels a task execution by ID in path."""
    validate_origin(request)
    orchestrator = get_orchestrator()
    try:
        orchestrator.cancel_task(task_id, user_id=user["id"])
        return {"success": True, "message": "Task cancelled successfully.", "task_id": task_id}
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found.")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

