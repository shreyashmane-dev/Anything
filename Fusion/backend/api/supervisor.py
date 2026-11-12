"""
FUSION-AI — Phase 11: Workflow Supervisor API Router
Provides REST endpoints for specialist discovery, workflow DAG management,
inter-agent communication audit logs, and multi-agent coordination.
"""

from typing import Any, Dict, Optional
import logging
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    ExecuteWorkflowRequest,
    CancelWorkflowRequest,
    DecomposeTaskRequest,
)
from backend.core.supervisor import get_workflow_supervisor, WorkflowPlan
from backend.core.supervisor.contracts import SubtaskDefinition

logger = logging.getLogger("fusion.api.supervisor")

router = APIRouter(prefix="/api/supervisor", tags=["supervisor"])


@router.get("/specialists")
async def list_specialists(user: Dict[str, Any] = Depends(get_current_user)):
    """Lists all registered specialist agents, their capabilities, and risk classifications."""
    supervisor = get_workflow_supervisor()
    specialists = supervisor.registry.list_all()
    return {
        "success": True,
        "specialists": [s.to_dict() for s in specialists],
        "count": len(specialists),
    }


@router.get("/workflows")
async def list_workflows(
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Lists workflow execution records for the authenticated user."""
    supervisor = get_workflow_supervisor()
    workflows = supervisor.list_workflows(user_id=user["id"], status=status, limit=limit, offset=offset)
    return {
        "success": True,
        "workflows": workflows,
        "count": len(workflows),
    }


@router.get("/workflows/{workflow_id}")
async def get_workflow(
    workflow_id: str,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Retrieves full details for a workflow including subtasks and statuses."""
    supervisor = get_workflow_supervisor()
    workflow = supervisor.get_workflow(workflow_id=workflow_id, user_id=user["id"])
    if not workflow:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found.")
    return {
        "success": True,
        "workflow": workflow,
    }


@router.post("/workflows/{workflow_id}/cancel")
async def cancel_workflow(
    workflow_id: str,
    request: Request,
    body: Optional[CancelWorkflowRequest] = None,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Cancels an active or awaiting confirmation workflow."""
    validate_origin(request)
    supervisor = get_workflow_supervisor()
    workflow = supervisor.get_workflow(workflow_id=workflow_id, user_id=user["id"])
    if not workflow:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found.")
    reason = body.reason if body else "Cancelled by user"
    cancelled = supervisor.cancel_workflow(workflow_id=workflow_id, user_id=user["id"], reason=reason)
    if not cancelled:
        raise HTTPException(status_code=400, detail=f"Could not cancel workflow '{workflow_id}'. It is already in terminal state.")
    return {
        "success": True,
        "message": f"Workflow '{workflow_id}' cancelled.",
    }


@router.get("/workflows/{workflow_id}/logs")
async def get_workflow_logs(
    workflow_id: str,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Retrieves inter-agent communication audit logs for a workflow."""
    supervisor = get_workflow_supervisor()
    # Check workflow ownership
    workflow = supervisor.get_workflow(workflow_id=workflow_id, user_id=user["id"])
    if not workflow:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found.")
    logs = supervisor.get_workflow_logs(workflow_id=workflow_id)
    return {
        "success": True,
        "workflow_id": workflow_id,
        "logs": logs,
        "count": len(logs),
    }


@router.post("/decompose")
async def decompose_task(
    request: Request,
    body: DecomposeTaskRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """Decomposes a complex directive into a validated subtask DAG without executing."""
    validate_origin(request)
    supervisor = get_workflow_supervisor()
    try:
        plan = supervisor.decompose_task(
            parent_task_id=f"plan_{user['id']}",
            prompt=body.prompt,
            user_id=user["id"],
        )
        return {
            "success": True,
            "plan": plan.to_dict(),
        }
    except Exception as exc:
        logger.error("Decomposition failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/execute")
async def execute_workflow(
    request: Request,
    body: ExecuteWorkflowRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Executes a multi-agent workflow.
    Accepts either a directive prompt (auto-decomposed) or an explicit workflow_plan dictionary.
    Handles Category C confirmation continuation when confirmed_subtask_id is supplied.
    """
    validate_origin(request)
    supervisor = get_workflow_supervisor()

    try:
        if body.workflow_plan:
            # Parse subtasks
            subtasks = [
                SubtaskDefinition(**s) if isinstance(s, dict) else s
                for s in body.workflow_plan.get("subtasks", [])
            ]
            plan = WorkflowPlan(
                workflow_id=body.workflow_plan.get("workflow_id"),
                parent_task_id=body.workflow_plan.get("parent_task_id") or f"task_{user['id']}",
                user_id=user["id"],
                objective=body.workflow_plan.get("objective") or body.prompt or "Multi-agent workflow",
                subtasks=subtasks,
            )
        elif body.prompt:
            plan = supervisor.decompose_task(
                parent_task_id=f"task_{user['id']}",
                prompt=body.prompt,
                user_id=user["id"],
            )
        else:
            raise HTTPException(status_code=400, detail="Either 'prompt' or 'workflow_plan' is required.")

        result = supervisor.coordinate_workflow(
            workflow_plan=plan,
            user_id=user["id"],
            confirmed_subtask_id=body.confirmed_subtask_id,
        )

        return {
            "success": result.status in ("COMPLETED", "AWAITING_CONFIRMATION"),
            "result": result.to_dict(),
        }
    except Exception as exc:
        logger.error("Workflow execution error: %s", exc, exc_info=True)
        raise HTTPException(status_code=400, detail=str(exc))
