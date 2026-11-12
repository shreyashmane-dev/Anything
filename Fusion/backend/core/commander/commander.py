"""
FUSION-AI — Master AI Commander & Multi-Agent Coordinator
Orchestrates task decomposition, specialist delegation, step execution,
emergency stop monitoring, and result verification in English and Marathi.
"""

from typing import Any, Callable, Dict, List, Optional
import json
import logging
import re
import time
import uuid

logger = logging.getLogger("fusion.commander")

from backend.core.database import get_db
from backend.core.llm.provider import UnifiedModelGateway, LANG_EN, LANG_MR
from backend.core.security.guardrails import is_emergency_stop_active, SecurityViolation
from backend.core.security.audit import log_security_event
from backend.core.commander.tools import get_tool_registry, SafetyCategory
from backend.core.commander.response_formatter import NaturalResponseFormatter, resolve_context_references
from backend.core.nlp import get_intent_resolver, IntentType
from backend.core.memory import (
    get_memory_service,
    MemoryCategory,
    MemorySource,
    is_do_not_remember_directive,
)
from backend.core.specialists import (
    BaseSpecialist,
    SpecialistResult,
    SystemAutomationSpecialist,
    AndroidBridgeSpecialist,
    ProductivitySpecialist,
    MemorySpecialist,
    ResearchComparisonSpecialist,
    QualityVerificationSpecialist,
)


class TaskExecutionResult:
    def __init__(
        self,
        task_id: str,
        status: str,
        response_text: str,
        plan: Dict[str, Any],
        step_results: List[Dict[str, Any]],
        requires_confirmation: bool = False,
        confirmation_prompt: Optional[str] = None,
        pending_step: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        intent: Optional[Dict[str, Any]] = None,
    ):
        self.task_id = task_id
        self.status = status
        self.response_text = response_text
        self.plan = plan
        self.step_results = step_results
        self.requires_confirmation = requires_confirmation
        self.confirmation_prompt = confirmation_prompt
        self.pending_step = pending_step
        self.error = error
        self.intent = intent

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "status": self.status,
            "response": self.response_text,
            "plan": self.plan,
            "step_results": self.step_results,
            "requires_confirmation": self.requires_confirmation,
            "confirmation_prompt": self.confirmation_prompt,
            "pending_step": self.pending_step,
            "error": self.error,
            "intent": self.intent,
        }


class MasterAICommander:
    """The central intelligence coordinator for FUSION-AI."""

    def __init__(self, event_listener: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.gateway = UnifiedModelGateway()
        self.intent_resolver = get_intent_resolver(gateway=self.gateway)
        self.event_listener = event_listener

        # Register the 6 concrete executable specialists
        self.specialists: Dict[str, BaseSpecialist] = {
            "SystemAutomationSpecialist": SystemAutomationSpecialist(),
            "AndroidBridgeSpecialist": AndroidBridgeSpecialist(),
            "ProductivitySpecialist": ProductivitySpecialist(),
            "MemorySpecialist": MemorySpecialist(),
            "ResearchComparisonSpecialist": ResearchComparisonSpecialist(),
            "QualityVerificationSpecialist": QualityVerificationSpecialist(),
        }

        # Central authoritative Phase 5 orchestrator
        from backend.core.orchestrator import CentralOrchestrator
        self.orchestrator = CentralOrchestrator(
            gateway=self.gateway,
            specialists=self.specialists,
            event_listener=self.event_listener,
        )

    def list_specialists(self) -> List[Dict[str, Any]]:
        """Returns metadata for all active specialists."""
        return [
            {
                "name": spec.name,
                "description": spec.description,
                "category": spec.category,
                "status": "active",
                "tools": spec.get_supported_tools(),
            }
            for spec in self.specialists.values()
        ]

    def _emit_event(self, event_type: str, data: Dict[str, Any]) -> None:
        if self.event_listener:
            try:
                self.event_listener({"type": event_type, "timestamp": time.time(), **data})
            except Exception:
                pass

    def process_request(
        self,
        prompt: str,
        user_id: str = "usr_default",
        language: str = LANG_EN,
        confirmed_step_number: Optional[int] = None,
        conversation_context: Optional[List[Dict[str, str]]] = None,
        provider_preference: Optional[str] = None,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> TaskExecutionResult:
        """
        Coordinates request lifecycle via CentralOrchestrator across formal states:
        RECEIVED -> AUTHENTICATED -> CONTEXT_RETRIEVED -> UNDERSTOOD -> PLANNING
        -> [NEEDS_INPUT / AWAITING_CONFIRMATION / READY] -> RUNNING
        -> EXECUTED_UNVERIFIED -> COMPLETED
        """
        res = self.orchestrator.process_request(
            prompt=prompt,
            user_id=user_id,
            language=language,
            confirmed_step_number=confirmed_step_number,
            conversation_context=conversation_context,
            provider_preference=provider_preference,
            project_id=project_id,
            conversation_id=conversation_id,
        )
        compat_status = res.status
        if res.status == "needs_input":
            compat_status = "needs_clarification"
        elif res.status == "awaiting_confirmation":
            compat_status = "pending_confirmation"

        return TaskExecutionResult(
            task_id=res.task_id,
            status=compat_status,
            response_text=res.response_text,
            plan=res.plan,
            step_results=res.step_results,
            requires_confirmation=res.requires_confirmation,
            confirmation_prompt=res.confirmation_prompt,
            pending_step=res.pending_step,
            error=res.error,
            intent=res.intent,
        )

    def _record_step(
        self,
        task_id: str,
        step_number: int,
        specialist_name: str,
        action: str,
        parameters: Dict[str, Any],
        success: bool,
        output: Dict[str, Any],
    ) -> None:
        step_id = f"stp_{uuid.uuid4().hex[:10]}"
        status_val = "success" if success else "failed"
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO task_steps (id, task_id, step_number, specialist_name, action, parameters_json, status, output_json, verified)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    step_id,
                    task_id,
                    step_number,
                    specialist_name,
                    action,
                    json.dumps(parameters),
                    status_val,
                    json.dumps(output),
                    success,
                ),
            )

    def _update_task_status(self, task_id: str, status: str, summary: str) -> None:
        with get_db() as conn:
            conn.execute(
                """
                UPDATE task_executions
                SET status = ?, result_summary = ?, completed_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (status, summary, task_id),
            )


_commander_instance: Optional[MasterAICommander] = None


def get_commander() -> MasterAICommander:
    """Returns the shared authoritative MasterAICommander singleton."""
    global _commander_instance
    if _commander_instance is None:
        _commander_instance = MasterAICommander()
    return _commander_instance


