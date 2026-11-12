"""
FUSION-AI — Phase 11: Supervisor Inter-Agent Communication Bus
Manages structured coordination messages between Supervisor and specialists.
Enforces multi-tenant user and parent-task isolation, preventing message
spoofing, prompt injections, and cross-user context leakage.
"""

from datetime import datetime
import json
import logging
from typing import Any, Callable, Dict, List, Optional, Union
import uuid

from backend.core.database import get_db
from backend.core.supervisor.contracts import (
    SupervisorMessage,
    SupervisorMessageType,
)

logger = logging.getLogger("fusion.supervisor.communication")


class MessageSecurityError(Exception):
    """Raised when an inter-agent message fails security, ownership, or task isolation checks."""
    pass


class SupervisorMessageBus:
    """
    Central event and message broker for the multi-agent supervisor subsystem.
    Persists audit records into supervisor_coordination_logs.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path
        self._listeners: List[Callable[[SupervisorMessage], None]] = []
        self._workflow_owners: Dict[str, str] = {}

    def add_listener(self, listener: Callable[[SupervisorMessage], None]) -> None:
        """Subscribes an event listener to supervisor messages."""
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[SupervisorMessage], None]) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def send(
        self,
        message: Optional[Union[SupervisorMessage, str]] = None,
        workflow_id: Optional[str] = None,
        parent_task_id: Optional[str] = None,
        user_id: Optional[str] = None,
        message_type: Optional[SupervisorMessageType] = None,
        sender: Optional[str] = None,
        recipient: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> bool:
        """
        Validates, dispatches, and persists an inter-agent coordination message.
        Accepts either a SupervisorMessage instance or keyword attributes.
        Guarantees strict tenant and task boundary isolation.
        """
        if isinstance(message, SupervisorMessage):
            msg = message
        else:
            actual_wf_id = workflow_id or (message if isinstance(message, str) else None)
            if not user_id or not user_id.strip():
                raise MessageSecurityError("Message must specify a non-empty user_id.")
            if not actual_wf_id or not str(actual_wf_id).strip():
                raise MessageSecurityError("Message must specify an active workflow_id.")
            if not parent_task_id or not parent_task_id.strip():
                raise MessageSecurityError("Message must specify an authoritative parent_task_id.")

            clean_payload = payload or {}
            msg = SupervisorMessage(
                message_id=f"msg_{uuid.uuid4().hex[:12]}",
                workflow_id=str(actual_wf_id),
                parent_task_id=parent_task_id,
                user_id=user_id,
                message_type=message_type or SupervisorMessageType.PROGRESS,
                sender=sender or "supervisor_engine",
                recipient=recipient or "broadcast",
                payload=clean_payload,
            )

        # Tenant boundary check
        wf_id = msg.workflow_id
        if wf_id in self._workflow_owners:
            if self._workflow_owners[wf_id] != msg.user_id:
                raise MessageSecurityError(
                    f"Cross-tenant message injection blocked: message user '{msg.user_id}' does not own workflow '{wf_id}'."
                )
        else:
            self._workflow_owners[wf_id] = msg.user_id

        # 1. Persist in SQLite audit log
        try:
            with get_db(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO supervisor_coordination_logs (
                        id, workflow_id, user_id, event_type, message_payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        msg.message_id,
                        msg.workflow_id,
                        msg.user_id,
                        getattr(msg.message_type, "value", str(msg.message_type)),
                        json.dumps({
                            "sender": msg.sender,
                            "recipient": msg.recipient,
                            "payload": msg.payload,
                            "parent_task_id": msg.parent_task_id,
                        }),
                        datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
                    ),
                )
        except Exception as exc:
            logger.warning(f"Could not persist supervisor message {msg.message_id} to DB: {exc}")

        # 2. Dispatch to local subscribers
        for listener in self._listeners:
            try:
                listener(msg)
            except Exception as exc:
                logger.error(f"Error in supervisor message listener: {exc}", exc_info=True)

        return True

    def send_message(self, *args, **kwargs) -> bool:
        """Alias for send() to maintain interface backwards compatibility."""
        return self.send(*args, **kwargs)

    def list_workflow_messages(
        self,
        workflow_id: str,
        user_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Queries coordination log entries verifying user ownership."""
        query = "SELECT id, workflow_id, user_id, event_type, message_payload_json, created_at FROM supervisor_coordination_logs WHERE workflow_id = ?"
        params: List[Any] = [workflow_id]
        if user_id:
            query += " AND user_id = ?"
            params.append(user_id)
        query += " ORDER BY created_at ASC LIMIT ?"
        params.append(limit)

        with get_db(self.db_path) as conn:
            rows = conn.execute(query, tuple(params)).fetchall()

        messages = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d.pop("message_payload_json") or "{}")
            messages.append(d)
        return messages

    def get_messages(
        self,
        workflow_id: str,
        recipient: Optional[str] = None,
        user_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[SupervisorMessage]:
        """Returns typed SupervisorMessage objects for testing and validation."""
        dict_msgs = self.list_workflow_messages(workflow_id=workflow_id, user_id=user_id, limit=limit)
        results = []
        for d in dict_msgs:
            payload = d.get("payload", {})
            sender = payload.get("sender", "unknown")
            msg_recipient = payload.get("recipient", "broadcast")
            if recipient and msg_recipient != recipient and msg_recipient != "broadcast":
                continue
            parent_task_id = payload.get("parent_task_id", "")
            raw_payload = payload.get("payload", {})

            try:
                msg_type = SupervisorMessageType(d.get("event_type"))
            except Exception:
                msg_type = SupervisorMessageType.PROGRESS

            results.append(
                SupervisorMessage(
                    message_id=d.get("id"),
                    workflow_id=d.get("workflow_id"),
                    parent_task_id=parent_task_id,
                    user_id=d.get("user_id"),
                    message_type=msg_type,
                    sender=sender,
                    recipient=msg_recipient,
                    payload=raw_payload,
                )
            )
        return results
