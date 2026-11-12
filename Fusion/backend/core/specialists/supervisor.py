"""
FUSION-AI — Supervisor Specialist Adapter
Wraps the Phase 11 WorkflowSupervisor to conform to the BaseSpecialist interface
for integration with CentralOrchestrator and TaskPlanner.
"""

from typing import Any, Dict, List, Optional, TYPE_CHECKING
import logging

from backend.core.specialists.base import BaseSpecialist, SpecialistResult

if TYPE_CHECKING:
    from backend.core.supervisor.core import WorkflowSupervisor

logger = logging.getLogger("fusion.specialists.supervisor")


class SupervisorSpecialist(BaseSpecialist):
    """
    Supervisor specialist coordinating multi-agent workflows.
    Integrates with CentralOrchestrator while preserving the invariant that
    CentralOrchestrator remains the top-level lifecycle coordinator.
    """

    def __init__(self, db_path: Optional[str] = None, supervisor: Optional[Any] = None):
        super().__init__(
            name="SupervisorSpecialist",
            description="Coordinates multi-agent subtask DAG workflows across specialists.",
            category="ORCHESTRATION",
        )
        self.db_path = db_path
        self._supervisor = supervisor
        self.supported_actions = {
            "coordinate_multi_agent_workflow": self._coordinate_workflow,
            "decompose_task": self._decompose_task,
        }

    @property
    def supervisor(self):
        if self._supervisor is None:
            from backend.core.supervisor.core import get_workflow_supervisor
            self._supervisor = get_workflow_supervisor(self.db_path)
        return self._supervisor

    def _coordinate_workflow(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any],
    ) -> SpecialistResult:
        """
        Coordinates execution of a multi-agent workflow.
        Decomposes prompt if no explicit plan is provided.
        """
        user_id = context.get("user_id", "usr_default")
        parent_task_id = context.get("task_id", "task_auto")
        prompt = parameters.get("prompt") or context.get("prompt", "")

        try:
            workflow_plan = parameters.get("workflow_plan")
            if not workflow_plan:
                workflow_plan = self.supervisor.decompose_task(
                    parent_task_id=parent_task_id,
                    prompt=prompt,
                    user_id=user_id,
                )

            confirmed_subtask_id = parameters.get("confirmed_subtask_id")
            result = self.supervisor.coordinate_workflow(
                workflow_plan=workflow_plan,
                user_id=user_id,
                confirmed_subtask_id=confirmed_subtask_id,
                context=context,
            )

            res_dict = result.to_dict()
            if result.status == "COMPLETED":
                return SpecialistResult(
                    success=True,
                    message=result.summary,
                    data=res_dict,
                )
            elif result.status == "AWAITING_CONFIRMATION":
                return SpecialistResult(
                    success=False,
                    message=result.summary,
                    data=res_dict,
                    requires_confirmation=True,
                    confirmation_prompt=result.summary,
                )
            else:
                return SpecialistResult(
                    success=False,
                    message=result.summary,
                    error=result.status,
                    data=res_dict,
                )
        except Exception as exc:
            logger.error("Supervisor coordination error: %s", exc, exc_info=True)
            return SpecialistResult(
                success=False,
                message=f"Supervisor workflow error: {exc}",
                error="SUPERVISOR_ERROR",
            )

    def _decompose_task(
        self,
        parameters: Dict[str, Any],
        context: Dict[str, Any],
    ) -> SpecialistResult:
        """Decomposes a directive into subtasks without executing."""
        user_id = context.get("user_id", "usr_default")
        parent_task_id = context.get("task_id", "task_auto")
        prompt = parameters.get("prompt") or context.get("prompt", "")

        try:
            plan = self.supervisor.decompose_task(
                parent_task_id=parent_task_id,
                prompt=prompt,
                user_id=user_id,
            )
            return SpecialistResult(
                success=True,
                message=f"Task decomposed into {len(plan.subtasks)} subtask(s).",
                data=plan.to_dict(),
            )
        except Exception as exc:
            return SpecialistResult(
                success=False,
                message=f"Decomposition error: {exc}",
                error="DECOMPOSITION_ERROR",
            )
