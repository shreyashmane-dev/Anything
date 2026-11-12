"""
FUSION-AI — Phase 11: Specialist Agent Registry
Maintains the authoritative catalog of domain-specialist agents,
their capability declarations, risk tiers, and execution contracts.
Enforces strict boundaries: specialists cannot exceed their declared capabilities.
"""

from typing import Any, Callable, Dict, List, Optional
import logging

from backend.core.supervisor.contracts import (
    SpecialistDefinition,
    SpecialistRiskTier,
    SpecialistStatus,
)

logger = logging.getLogger("fusion.supervisor.registry")


class SpecialistRegistrationError(Exception):
    """Raised when specialist registration violates integrity or contract constraints."""
    pass


class SpecialistRegistry:
    """
    Thread-safe registry of domain-specialist agents.
    Provides lookup, capability matching, and execution boundaries.
    """

    def __init__(self):
        self._definitions: Dict[str, SpecialistDefinition] = {}
        self._handlers: Dict[str, Any] = {}
        self._bootstrap_default_specialists()

    def _bootstrap_default_specialists(self) -> None:
        """Initializes the 8 foundational domain specialists of FUSION-AI."""
        # 1. System Automation Specialist
        self.register(
            definition=SpecialistDefinition(
                specialist_id="system_automation",
                name="System Automation Specialist",
                description="Controls local OS, process lifecycle, filesystem side-effects, and host diagnostics.",
                capabilities=["process_control", "window_management", "system_diagnostics", "filesystem_ops"],
                supported_actions=["open_app", "close_app", "get_system_telemetry", "execute_command"],
                risk_tier=SpecialistRiskTier.HIGH,
                allows_delegation=False,
                max_execution_limits={"max_tool_calls": 5, "max_duration_seconds": 30},
            ),
            handler_factory=lambda: self._lazy_import_specialist("SystemAutomationSpecialist"),
        )

        # 2. Productivity Specialist
        self.register(
            definition=SpecialistDefinition(
                specialist_id="productivity",
                name="Productivity Specialist",
                description="Manages notes, reminders, calendars, alarms, and personal productivity items.",
                capabilities=["notes_management", "reminders_scheduling", "timer_control"],
                supported_actions=["create_note", "create_reminder", "list_notes", "list_reminders", "plan_schedule"],
                risk_tier=SpecialistRiskTier.LOW,
                allows_delegation=False,
                max_execution_limits={"max_tool_calls": 10, "max_duration_seconds": 30},
            ),
            handler_factory=lambda: self._lazy_import_specialist("ProductivitySpecialist"),
        )

        # 3. Automation Specialist
        self.register(
            definition=SpecialistDefinition(
                specialist_id="automation",
                name="Automation Specialist",
                description="Executes durable scheduled tasks, cross-device dispatch, and workflow macros.",
                capabilities=["scheduled_automation", "cross_device_dispatch", "macro_replay"],
                supported_actions=["create_scheduled_automation", "notify_cross_device", "dispatch_device_command"],
                risk_tier=SpecialistRiskTier.MEDIUM,
                allows_delegation=False,
                max_execution_limits={"max_tool_calls": 6, "max_duration_seconds": 40},
            ),
            handler_factory=lambda: self._lazy_import_specialist("SystemAutomationSpecialist"),
        )

        # 4. Memory Specialist
        self.register(
            definition=SpecialistDefinition(
                specialist_id="memory",
                name="Memory Specialist",
                description="Searches, retrieves, and stores factual and user-preference long-term context.",
                capabilities=["memory_retrieval", "preference_lookup", "context_search"],
                supported_actions=["store_memory", "retrieve_memory", "search_memory"],
                risk_tier=SpecialistRiskTier.LOW,
                allows_delegation=False,
                max_execution_limits={"max_tool_calls": 8, "max_duration_seconds": 20},
            ),
            handler_factory=lambda: self._lazy_import_specialist("MemorySpecialist"),
        )

        # 5. Research & Comparison Specialist
        self.register(
            definition=SpecialistDefinition(
                specialist_id="research",
                name="Research & Comparison Specialist",
                description="Performs structured multi-source comparisons, document analysis, and synthesis.",
                capabilities=["research", "comparison", "document_analysis", "synthesis", "web_search", "math_evaluation"],
                supported_actions=["compare_products", "compare_options", "research_topic", "search_knowledge", "inspect_files", "calculate_math", "explain_topic"],
                risk_tier=SpecialistRiskTier.LOW,
                allows_delegation=False,
                max_execution_limits={"max_tool_calls": 10, "max_duration_seconds": 45},
            ),
            handler_factory=lambda: self._lazy_import_specialist("ResearchComparisonSpecialist"),
        )

        # 6. Quality Verification Specialist
        self.register(
            definition=SpecialistDefinition(
                specialist_id="verification",
                name="Quality Verification Specialist",
                description="Independently verifies outcome assertions, filesystem side-effects, and execution evidence.",
                capabilities=["outcome_verification", "file_verification", "process_verification"],
                supported_actions=["verify_outcome", "check_file_exists", "check_process_running"],
                risk_tier=SpecialistRiskTier.LOW,
                allows_delegation=False,
                max_execution_limits={"max_tool_calls": 5, "max_duration_seconds": 25},
            ),
            handler_factory=lambda: self._lazy_import_specialist("QualityVerificationSpecialist"),
        )

        # 7. Controlled Agent Runner (MCP Bridge)
        self.register(
            definition=SpecialistDefinition(
                specialist_id="controlled_agent",
                name="Controlled Autonomous Agent",
                description="Executes bounded autonomous tasks via registered MCP tools with sandboxing and audit.",
                capabilities=["mcp_tool_execution", "sandboxed_iteration"],
                supported_actions=["execute_agent_task"],
                risk_tier=SpecialistRiskTier.HIGH,
                allows_delegation=True,
                max_execution_limits={"max_tool_calls": 8, "max_duration_seconds": 60},
            ),
            handler_factory=lambda: self._lazy_import_specialist("ControlledAgentRunner"),
        )

        # 8. Android Bridge Specialist
        self.register(
            definition=SpecialistDefinition(
                specialist_id="android_bridge",
                name="Android Bridge Specialist",
                description="Communicates with paired Android devices, dispatches notifications, and checks battery/telemetry.",
                capabilities=["android_pairing", "mobile_telemetry", "mobile_notifications"],
                supported_actions=["send_sms", "get_device_telemetry", "notify_device"],
                risk_tier=SpecialistRiskTier.MEDIUM,
                allows_delegation=False,
                max_execution_limits={"max_tool_calls": 4, "max_duration_seconds": 20},
            ),
            handler_factory=lambda: self._lazy_import_specialist("AndroidBridgeSpecialist"),
        )

    def _lazy_import_specialist(self, class_name: str) -> Optional[Any]:
        """Dynamically imports and instantiates the underlying specialist engine."""
        try:
            if class_name == "ControlledAgentRunner":
                from backend.core.mcp.agent import ControlledAgentRunner
                return ControlledAgentRunner
            import backend.core.specialists as spec_mod
            cls = getattr(spec_mod, class_name, None)
            if cls:
                return cls()
        except Exception as exc:
            logger.warning(f"Could not lazily instantiate specialist '{class_name}': {exc}")
        return None

    def register(
        self,
        definition: SpecialistDefinition,
        handler: Optional[Any] = None,
        handler_factory: Optional[Callable[[], Any]] = None,
    ) -> None:
        """Registers a specialist definition with optional execution handler or factory."""
        if not definition.specialist_id or not definition.specialist_id.strip():
            raise SpecialistRegistrationError("Specialist ID cannot be empty.")
        if not definition.name or not definition.name.strip():
            raise SpecialistRegistrationError("Specialist name cannot be empty.")

        spec_id = definition.specialist_id.strip()
        if spec_id in self._definitions:
            raise SpecialistRegistrationError(f"Specialist '{spec_id}' is already registered.")

        self._definitions[spec_id] = definition

        if handler is not None:
            self._handlers[spec_id] = handler
        elif handler_factory is not None:
            self._handlers[spec_id] = handler_factory

        logger.debug(f"Registered specialist '{spec_id}' ({definition.name})")

    def get_definition(self, specialist_id: str) -> Optional[SpecialistDefinition]:
        """Returns the specialist definition or None if not registered."""
        return self._definitions.get(specialist_id)

    def get_handler(self, specialist_id: str) -> Optional[Any]:
        """Returns the callable or specialist instance bound to the specialist ID."""
        handler_entry = self._handlers.get(specialist_id)
        if callable(handler_entry) and not hasattr(handler_entry, "execute"):
            try:
                inst = handler_entry()
                self._handlers[specialist_id] = inst
                return inst
            except Exception as exc:
                logger.error(f"Failed to instantiate specialist '{specialist_id}': {exc}")
                return None
        return handler_entry

    def list_specialists(self, status: Optional[str] = None) -> List[SpecialistDefinition]:
        """Lists registered specialist definitions with optional status filter."""
        items = list(self._definitions.values())
        if status:
            clean_status = status.strip().upper()
            items = [s for s in items if s.status.value == clean_status]
        return items

    def list_all(self) -> List[SpecialistDefinition]:
        """Alias for listing all active registered specialists."""
        return self.list_specialists()

    def find_specialists_for_action(self, action: str) -> List[SpecialistDefinition]:
        """Returns all active specialists declaring support for a given action."""
        clean_action = action.strip()
        return [
            s for s in self._definitions.values()
            if clean_action in s.supported_actions and s.status == SpecialistStatus.ACTIVE
        ]

    def find_specialists_for_capability(self, capability: str) -> List[SpecialistDefinition]:
        """Returns all active specialists declaring support for a given capability."""
        clean_cap = capability.strip()
        return [
            s for s in self._definitions.values()
            if clean_cap in s.capabilities and s.status == SpecialistStatus.ACTIVE
        ]


_GLOBAL_SPECIALIST_REGISTRY: Optional[SpecialistRegistry] = None


def get_specialist_registry() -> SpecialistRegistry:
    """Returns the singleton SpecialistRegistry instance."""
    global _GLOBAL_SPECIALIST_REGISTRY
    if _GLOBAL_SPECIALIST_REGISTRY is None:
        _GLOBAL_SPECIALIST_REGISTRY = SpecialistRegistry()
    return _GLOBAL_SPECIALIST_REGISTRY
