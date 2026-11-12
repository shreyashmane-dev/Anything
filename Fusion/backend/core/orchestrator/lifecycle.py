"""
FUSION-AI — Task Lifecycle State Machine & Transition Enforcer (Phase 5)
Enforces a formal state machine across the entire lifecycle of a request.
Guarantees validated state transitions, prevents illegal state hops,
and persists timestamped state records to SQLite storage.
"""

from typing import Any, Dict, List, Optional, Set
import json
import logging
from datetime import datetime

from backend.core.database import get_db
from backend.core.orchestrator.models import (
    InvalidStateTransitionError,
    TaskLifecycleState,
    TaskRecord,
)

logger = logging.getLogger("fusion.orchestrator.lifecycle")

# Permitted state transition DAG
VALID_TRANSITIONS: Dict[TaskLifecycleState, Set[TaskLifecycleState]] = {
    TaskLifecycleState.RECEIVED: {
        TaskLifecycleState.AUTHENTICATED,
        TaskLifecycleState.FAILED,
        TaskLifecycleState.CANCELLED,
    },
    TaskLifecycleState.AUTHENTICATED: {
        TaskLifecycleState.CONTEXT_RETRIEVED,
        TaskLifecycleState.UNDERSTOOD,
        TaskLifecycleState.FAILED,
        TaskLifecycleState.CANCELLED,
    },
    TaskLifecycleState.CONTEXT_RETRIEVED: {
        TaskLifecycleState.UNDERSTOOD,
        TaskLifecycleState.FAILED,
        TaskLifecycleState.CANCELLED,
    },
    TaskLifecycleState.UNDERSTOOD: {
        TaskLifecycleState.PLANNING,
        TaskLifecycleState.NEEDS_INPUT,
        TaskLifecycleState.READY,
        TaskLifecycleState.COMPLETED,
        TaskLifecycleState.FAILED,
        TaskLifecycleState.CANCELLED,
    },
    TaskLifecycleState.PLANNING: {
        TaskLifecycleState.READY,
        TaskLifecycleState.AWAITING_CONFIRMATION,
        TaskLifecycleState.NEEDS_INPUT,
        TaskLifecycleState.FAILED,
        TaskLifecycleState.CANCELLED,
    },
    TaskLifecycleState.NEEDS_INPUT: {
        TaskLifecycleState.UNDERSTOOD,
        TaskLifecycleState.PLANNING,
        TaskLifecycleState.READY,
        TaskLifecycleState.CANCELLED,
        TaskLifecycleState.FAILED,
    },
    TaskLifecycleState.AWAITING_CONFIRMATION: {
        TaskLifecycleState.READY,
        TaskLifecycleState.RUNNING,
        TaskLifecycleState.CANCELLED,
        TaskLifecycleState.FAILED,
    },
    TaskLifecycleState.READY: {
        TaskLifecycleState.RUNNING,
        TaskLifecycleState.CANCELLED,
        TaskLifecycleState.FAILED,
    },
    TaskLifecycleState.RUNNING: {
        TaskLifecycleState.EXECUTED_UNVERIFIED,
        TaskLifecycleState.COMPLETED,
        TaskLifecycleState.AWAITING_CONFIRMATION,
        TaskLifecycleState.FAILED,
        TaskLifecycleState.CANCELLED,
        TaskLifecycleState.INTERRUPTED,
    },
    TaskLifecycleState.EXECUTED_UNVERIFIED: {
        TaskLifecycleState.COMPLETED,
        TaskLifecycleState.FAILED,
        TaskLifecycleState.CANCELLED,
    },
    # Terminal states:
    TaskLifecycleState.COMPLETED: set(),
    TaskLifecycleState.FAILED: {TaskLifecycleState.READY},  # Allows retry
    TaskLifecycleState.CANCELLED: set(),
    TaskLifecycleState.INTERRUPTED: {TaskLifecycleState.READY, TaskLifecycleState.CANCELLED},  # Allows recovery
    # Backward compatibility:
    TaskLifecycleState.PENDING: {
        TaskLifecycleState.RUNNING,
        TaskLifecycleState.READY,
        TaskLifecycleState.CANCELLED,
        TaskLifecycleState.FAILED,
    },
}


class LifecycleManager:
    """Coordinates and validates state transitions for all active and persisted tasks."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def can_transition(self, current: TaskLifecycleState, target: TaskLifecycleState) -> bool:
        """Returns True if the transition from current to target is legally allowed."""
        if current == target:
            return True
        allowed = VALID_TRANSITIONS.get(current, set())
        return target in allowed

    def validate_transition(self, current: TaskLifecycleState, target: TaskLifecycleState, task_id: str) -> None:
        """Raises InvalidStateTransitionError if the attempted transition is illegal."""
        if not self.can_transition(current, target):
            logger.error(f"Illegal state transition attempted for task '{task_id}': {current.value} -> {target.value}")
            raise InvalidStateTransitionError(current, target, task_id)

    def transition_task(
        self,
        task_id: str,
        target_state: TaskLifecycleState,
        result_summary: Optional[str] = None,
        error_message: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> None:
        """
        Executes and records a validated state transition in SQLite.
        Guarantees transactional consistency and auditability.
        """
        with get_db(self.db_path) as conn:
            # 1. Fetch current status
            query = "SELECT status, user_id FROM task_executions WHERE id = ?"
            params: List[Any] = [task_id]
            if user_id:
                query += " AND user_id = ?"
                params.append(user_id)

            row = conn.execute(query, tuple(params)).fetchone()
            if not row:
                raise KeyError(f"Task '{task_id}' not found in database.")

            raw_status = row["status"] if isinstance(row, dict) else row[0]
            current_state = next((s for s in TaskLifecycleState if s.value == raw_status), TaskLifecycleState.RECEIVED)

            # 2. Validate transition
            self.validate_transition(current_state, target_state, task_id)

            # 3. Update task status in SQLite
            now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            is_terminal = target_state in (
                TaskLifecycleState.COMPLETED,
                TaskLifecycleState.FAILED,
                TaskLifecycleState.CANCELLED,
            )

            update_sql = """
                UPDATE task_executions
                SET status = ?,
                    updated_at = ?
            """
            update_params: List[Any] = [target_state.value, now_str]

            if result_summary is not None:
                update_sql += ", result_summary = ?"
                update_params.append(result_summary)
            if error_message is not None:
                update_sql += ", error_message = ?"
                update_params.append(error_message)
            if is_terminal:
                update_sql += ", completed_at = ?"
                update_params.append(now_str)

            update_sql += " WHERE id = ?"
            update_params.append(task_id)

            conn.execute(update_sql, tuple(update_params))

        logger.info(f"Task '{task_id}' transitioned: {current_state.value} -> {target_state.value}")

    def get_task_state(self, task_id: str, user_id: Optional[str] = None) -> TaskLifecycleState:
        """Fetches current lifecycle state of a task from SQLite."""
        with get_db(self.db_path) as conn:
            query = "SELECT status FROM task_executions WHERE id = ?"
            params: List[Any] = [task_id]
            if user_id:
                query += " AND user_id = ?"
                params.append(user_id)
            row = conn.execute(query, tuple(params)).fetchone()
            if not row:
                raise KeyError(f"Task '{task_id}' not found in database.")
            raw_status = row["status"] if isinstance(row, dict) else row[0]
            return next((s for s in TaskLifecycleState if s.value == raw_status), TaskLifecycleState.RECEIVED)

