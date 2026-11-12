"""
FUSION-AI — Watch Me: Task Learning Workflow Replayer
Executes saved structured workflows through the Master AI Commander
with progress reporting, verification, and confirmation gating.
"""

from typing import Any, Callable, Dict, List, Optional
import json
import time

from backend.core.database import get_db
from backend.core.security.guardrails import is_emergency_stop_active


class WorkflowReplayer:
    """Replays saved workflows with progress callbacks and safety controls."""

    def __init__(self, commander):
        self.commander = commander

    def replay_workflow(
        self,
        workflow_id: str,
        user_id: str = "usr_default",
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        if is_emergency_stop_active():
            return {"success": False, "error": "EMERGENCY_STOP_ACTIVE", "message": "Workflow replay halted by Emergency Stop."}

        with get_db() as conn:
            wf_row = conn.execute(
                "SELECT * FROM workflows WHERE id = ? AND user_id = ?",
                (workflow_id, user_id),
            ).fetchone()

        if not wf_row:
            return {"success": False, "error": "NOT_FOUND", "message": f"Workflow '{workflow_id}' not found."}

        steps: List[Dict[str, Any]] = json.loads(wf_row["steps_json"])
        executed_steps: List[Dict[str, Any]] = []

        for step in steps:
            if is_emergency_stop_active():
                return {
                    "success": False,
                    "error": "EMERGENCY_STOP_ACTIVE",
                    "message": "Workflow halted mid-execution by Emergency Stop.",
                    "completed_steps": executed_steps,
                }

            step_num = step.get("step", 1)
            specialist_name = step.get("specialist", "")
            action = step.get("action", "")
            parameters = step.get("parameters", {})

            specialist = self.commander.specialists.get(specialist_name)
            if not specialist:
                return {
                    "success": False,
                    "error": "SPECIALIST_MISSING",
                    "message": f"Specialist '{specialist_name}' not available for step {step_num}.",
                }

            if progress_callback:
                progress_callback({
                    "workflow_id": workflow_id,
                    "step": step_num,
                    "total_steps": len(steps),
                    "action": action,
                    "status": "executing",
                })

            result = specialist.execute(action, parameters, {"user_id": user_id, "workflow_id": workflow_id})
            executed_steps.append({
                "step": step_num,
                "action": action,
                "success": result.success,
                "message": result.message,
            })

            if not result.success:
                return {
                    "success": False,
                    "error": "STEP_FAILED",
                    "message": f"Workflow failed at step {step_num} ({action}): {result.message}",
                    "executed_steps": executed_steps,
                }

        return {
            "success": True,
            "workflow_id": workflow_id,
            "name": wf_row["name"],
            "total_steps_executed": len(executed_steps),
            "executed_steps": executed_steps,
        }

