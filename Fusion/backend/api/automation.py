"""
FUSION-AI — Watch Me: Task Learning API Router
Provides workflow recording, persistence, listing, and automated replay.
"""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    RecordStartRequest,
    RecordStepRequest,
    RecordStopRequest,
    CreateScheduledAutomationRequest,
    ConfirmAutomationRequest,
)
from backend.core.commander import get_commander
from backend.core.database import get_db
from backend.core.scheduling import get_durable_scheduler
from backend.core.watch_me import WorkflowRecorder, WorkflowReplayer

router = APIRouter(prefix="/api/automation", tags=["automation"])
commander = get_commander()
recorder = WorkflowRecorder()
replayer = WorkflowReplayer(commander)


@router.post("/record/start")
async def start_recording(request: Request, body: RecordStartRequest, user: dict[str, Any] = Depends(get_current_user)):
    validate_origin(request)
    session_id = recorder.start_recording(
        name=body.name,
        description=body.description or "",
        trigger_keyword=body.trigger_keyword or "",
    )
    return {"success": True, "recording": True, "session_id": session_id}


@router.post("/record/step")
async def record_step(request: Request, body: RecordStepRequest, user: dict[str, Any] = Depends(get_current_user)):
    validate_origin(request)
    ok = recorder.record_action(
        session_id=body.session_id,
        specialist=body.specialist,
        action=body.action,
        parameters=body.parameters or {},
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Active recording session not found.")
    return {"success": True}


@router.post("/record/stop")
async def stop_recording(request: Request, body: RecordStopRequest, user: dict[str, Any] = Depends(get_current_user)):
    validate_origin(request)
    result = recorder.stop_recording(body.session_id, user_id=user["id"])
    if not result:
        raise HTTPException(status_code=404, detail="Session not found or already closed.")
    return {"success": True, "workflow": result}


@router.get("/workflows")
async def list_workflows(user: dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, description, trigger_keyword, requires_elevation, created_at FROM workflows WHERE user_id = ? ORDER BY created_at DESC",
            (user["id"],),
        ).fetchall()
    return {"workflows": [dict(r) for r in rows]}


@router.post("/workflows/{workflow_id}/replay")
async def replay_workflow(request: Request, workflow_id: str, user: dict[str, Any] = Depends(get_current_user)):
    validate_origin(request)
    result = replayer.replay_workflow(workflow_id, user_id=user["id"])
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message", "Replay failed."))
    return result


# ── Scheduled Automations (Phase 10) ─────────────────────────────────

@router.get("/scheduled")
async def list_scheduled_automations(
    status: Optional[str] = None,
    limit: int = 50,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists scheduled automations for the authenticated user."""
    scheduler = get_durable_scheduler()
    items = scheduler.list_automations(user["id"], status=status, limit=limit)
    return {
        "success": True,
        "automations": [a.model_dump() for a in items],
        "count": len(items),
    }


@router.post("/scheduled")
async def create_scheduled_automation(
    request: Request,
    body: CreateScheduledAutomationRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Creates a new durable scheduled automation."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    try:
        record = scheduler.create_automation(
            user_id=user["id"],
            name=body.name,
            tool_name=body.tool_name,
            tool_params=body.tool_params,
            description=body.description or "",
            schedule_type=body.schedule_type or "once",
            recurrence_rule=body.recurrence_rule or {},
            scheduled_at=body.scheduled_at,
            timezone_name=body.timezone or "UTC",
            max_retries=body.max_retries or 0,
            retry_backoff_seconds=body.retry_backoff_seconds or 30,
            concurrency_policy=body.concurrency_policy or "FORBID_OVERLAP",
        )
        return {"success": True, "automation": record.model_dump()}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create automation: {exc}")


@router.get("/scheduled/{automation_id}")
async def get_scheduled_automation(
    automation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieves details of a scheduled automation."""
    scheduler = get_durable_scheduler()
    record = scheduler.get_automation(automation_id, user["id"])
    if not record:
        raise HTTPException(status_code=404, detail="Automation not found.")
    return {"success": True, "automation": record.model_dump()}


@router.post("/scheduled/{automation_id}/pause")
async def pause_scheduled_automation(
    request: Request,
    automation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Pauses future execution of a scheduled automation."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    record = scheduler.pause_automation(automation_id, user["id"])
    if not record:
        raise HTTPException(status_code=404, detail="Automation not found.")
    return {"success": True, "automation": record.model_dump()}


@router.post("/scheduled/{automation_id}/resume")
async def resume_scheduled_automation(
    request: Request,
    automation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Resumes future execution of a paused automation."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    record = scheduler.resume_automation(automation_id, user["id"])
    if not record:
        raise HTTPException(status_code=404, detail="Automation not found.")
    return {"success": True, "automation": record.model_dump()}


@router.post("/scheduled/{automation_id}/trigger")
async def trigger_scheduled_automation(
    request: Request,
    automation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Manually triggers an immediate execution of an automation."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    try:
        result = scheduler.trigger_automation_now(automation_id, user["id"])
        return {"success": True, "result": result}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Trigger failed: {exc}")


@router.post("/scheduled/{automation_id}/confirm")
async def confirm_scheduled_automation(
    request: Request,
    automation_id: str,
    body: ConfirmAutomationRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Authorizes and executes a paused Category C automation using a confirmation token."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    if not body.confirmed:
        scheduler.revoke_tokens_for_automation(automation_id, user["id"])
        return {"success": True, "message": "Automation execution rejected by operator."}

    result = scheduler.confirm_and_execute_automation(
        automation_id=automation_id,
        token=body.token,
        user_id=user["id"],
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Confirmation failed."))
    return {"success": True, "result": result}


@router.delete("/scheduled/{automation_id}")
async def cancel_scheduled_automation(
    request: Request,
    automation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Cancels and deletes a scheduled automation."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    ok = scheduler.delete_automation(automation_id, user["id"])
    if not ok:
        raise HTTPException(status_code=404, detail="Automation not found.")
    return {"success": True, "deleted_id": automation_id}


@router.get("/history")
async def list_automation_history(
    item_id: Optional[str] = None,
    limit: int = 50,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists execution history and audit logs for reminders and automations."""
    scheduler = get_durable_scheduler()
    logs = scheduler.list_execution_history(user["id"], item_id=item_id, limit=limit)
    return {
        "success": True,
        "history": [l.model_dump() for l in logs],
        "count": len(logs),
    }


@router.get("/scheduler/status")
async def get_scheduler_status(user: dict[str, Any] = Depends(get_current_user)):
    """Observable telemetry regarding durable scheduler state, queues, and uptime."""
    scheduler = get_durable_scheduler()
    telemetry = scheduler.get_telemetry(user["id"])
    return {"success": True, "status": telemetry.model_dump()}


@router.post("/scheduler/start")
async def start_scheduler(request: Request, user: dict[str, Any] = Depends(get_current_user)):
    """Starts the DurableScheduler background worker if not already running."""
    validate_origin(request)
    scheduler = get_durable_scheduler()
    if not scheduler._is_running:
        scheduler.start()
    telemetry = scheduler.get_telemetry(user["id"])
    return {
        "success": True,
        "status": telemetry.model_dump(),
        "message": "DurableScheduler active and processing queues.",
    }


@router.get("/services/status")
async def get_services_status(user: dict[str, Any] = Depends(get_current_user)):
    """Returns operational readiness across automation scheduler, agents, supervisor, MCP, voice, and companions."""
    from backend.core.services_bootstrap import get_all_services_status
    return get_all_services_status(user_id=user["id"])


@router.post("/start-all")
async def start_all_automation_and_functions(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Starts/activates automation scheduler, resumes paused automations, and initializes all FUSION-AI subsystems."""
    validate_origin(request)
    from backend.core.services_bootstrap import start_all_functions
    return await start_all_functions(
        user_id=user["id"],
        resume_paused=True,
        connect_mcp=True,
        warmup_voice=True,
    )
