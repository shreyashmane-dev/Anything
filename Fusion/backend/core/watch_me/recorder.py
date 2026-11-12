"""
FUSION-AI — Watch Me: Task Learning Workflow Recorder
Records sequences of supported user actions into structured FusionWorkflowV1 schemas
and persists them into SQLite for automated replay.
"""

from typing import Any, Dict, List, Optional
import json
import time
import uuid

from backend.core.database import get_db
from backend.core.security.guardrails import requires_confirmation


class WorkflowRecordingSession:
    def __init__(self, session_id: str, name: str, description: str = "", trigger_keyword: str = ""):
        self.session_id = session_id
        self.name = name
        self.description = description
        self.trigger_keyword = trigger_keyword
        self.started_at = time.time()
        self.recorded_steps: List[Dict[str, Any]] = []

    def add_step(self, specialist: str, action: str, parameters: Dict[str, Any]) -> None:
        step_number = len(self.recorded_steps) + 1
        requires_conf = requires_confirmation(action)
        step_entry = {
            "step": step_number,
            "specialist": specialist,
            "action": action,
            "parameters": parameters,
            "requires_confirmation": requires_conf,
            "recorded_at": time.time(),
        }
        self.recorded_steps.append(step_entry)


class WorkflowRecorder:
    """Manages active workflow recording sessions."""

    def __init__(self):
        self._active_sessions: Dict[str, WorkflowRecordingSession] = {}

    def start_recording(
        self,
        name: str,
        description: str = "",
        trigger_keyword: str = "",
    ) -> str:
        session_id = f"rec_{uuid.uuid4().hex[:10]}"
        session = WorkflowRecordingSession(
            session_id=session_id,
            name=name,
            description=description,
            trigger_keyword=trigger_keyword,
        )
        self._active_sessions[session_id] = session
        return session_id

    def record_action(
        self,
        session_id: str,
        specialist: str,
        action: str,
        parameters: Dict[str, Any],
    ) -> bool:
        session = self._active_sessions.get(session_id)
        if not session:
            return False
        session.add_step(specialist, action, parameters)
        return True

    def stop_recording(self, session_id: str, user_id: str = "usr_default") -> Optional[Dict[str, Any]]:
        session = self._active_sessions.pop(session_id, None)
        if not session:
            return None

        workflow_id = f"wf_{uuid.uuid4().hex[:10]}"
        steps_json = json.dumps(session.recorded_steps)
        has_elevation = any(step.get("requires_confirmation", False) for step in session.recorded_steps)

        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO workflows (id, user_id, name, description, trigger_keyword, steps_json, requires_elevation)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workflow_id,
                    user_id,
                    session.name,
                    session.description,
                    session.trigger_keyword,
                    steps_json,
                    has_elevation,
                ),
            )

        return {
            "workflow_id": workflow_id,
            "name": session.name,
            "description": session.description,
            "trigger_keyword": session.trigger_keyword,
            "step_count": len(session.recorded_steps),
            "requires_elevation": has_elevation,
        }

    def is_recording(self, session_id: str) -> bool:
        return session_id in self._active_sessions

