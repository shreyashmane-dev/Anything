"""
FUSION-AI — Application Restart Recovery Subsystem (Phase 5)
Recovers unfinalized tasks safely after server restarts or abrupt shutdowns.
Marks active/interrupted tasks truthfully without re-executing uncertain side effects.
"""

from typing import Any, Dict, List, Optional
import logging
from datetime import datetime

from backend.core.database import get_db
from backend.core.orchestrator.models import TaskLifecycleState

logger = logging.getLogger("fusion.orchestrator.recovery")


class RestartRecoveryManager:
    """Detects and reconciles in-flight tasks upon system initialization or restart."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def recover_interrupted_tasks(self) -> List[str]:
        """
        Scans SQLite database for tasks left in transient non-terminal states
        (e.g. 'running', 'planning', 'ready', 'received', 'authenticated').
        Safely transitions them to 'interrupted' to prevent blind automated side-effects.
        Returns the list of recovered task IDs.
        """
        transient_states = (
            TaskLifecycleState.RUNNING.value,
            TaskLifecycleState.PLANNING.value,
            TaskLifecycleState.READY.value,
            TaskLifecycleState.RECEIVED.value,
            TaskLifecycleState.AUTHENTICATED.value,
            TaskLifecycleState.CONTEXT_RETRIEVED.value,
            TaskLifecycleState.UNDERSTOOD.value,
        )

        recovered_ids: List[str] = []
        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        with get_db(self.db_path) as conn:
            placeholders = ", ".join("?" for _ in transient_states)
            rows = conn.execute(
                f"""
                SELECT id, user_id, prompt, status
                FROM task_executions
                WHERE status IN ({placeholders})
                """,
                transient_states,
            ).fetchall()

            for r in rows:
                tid = r["id"] if isinstance(r, dict) else r[0]
                recovered_ids.append(tid)

            if recovered_ids:
                id_placeholders = ", ".join("?" for _ in recovered_ids)
                conn.execute(
                    f"""
                    UPDATE task_executions
                    SET status = '{TaskLifecycleState.INTERRUPTED.value}',
                        error_message = 'Task interrupted by application shutdown; manual resumption or verification required.',
                        updated_at = ?,
                        completed_at = ?
                    WHERE id IN ({id_placeholders})
                    """,
                    [now_str, now_str] + recovered_ids,
                )

        if recovered_ids:
            logger.info(f"RestartRecoveryManager: Reconciled {len(recovered_ids)} interrupted tasks: {recovered_ids}")
        else:
            logger.debug("RestartRecoveryManager: No interrupted tasks found.")

        # Reconcile multi-agent supervisor workflows safely
        try:
            from backend.core.supervisor.core import get_workflow_supervisor
            sup = get_workflow_supervisor(self.db_path)
            sup.recover_interrupted_workflows()
        except Exception as e:
            logger.warning(f"RestartRecoveryManager: Failed to recover interrupted supervisor workflows: {e}")

        return recovered_ids

