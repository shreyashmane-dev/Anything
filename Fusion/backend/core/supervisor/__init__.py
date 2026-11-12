"""
FUSION-AI — Phase 11: Supervisor and Advanced Multi-Agent Workflows
Authoritative package exports.
"""

from backend.core.supervisor.contracts import (
    SpecialistDefinition,
    SpecialistRiskTier,
    SpecialistStatus,
    SubtaskDefinition,
    SubtaskProgress,
    SubtaskResult,
    SubtaskState,
    SupervisorLimits,
    SupervisorMessage,
    SupervisorMessageType,
    WorkflowExecutionResult,
    WorkflowPlan,
)
from backend.core.supervisor.registry import (
    SpecialistRegistry,
    SpecialistRegistrationError,
    get_specialist_registry,
)
from backend.core.supervisor.validator import (
    CircularDependencyError,
    WorkflowValidationError,
    WorkflowValidator,
)
from backend.core.supervisor.communication import (
    MessageSecurityError,
    SupervisorMessageBus,
)
from backend.core.supervisor.core import (
    WorkflowSupervisor,
    get_workflow_supervisor,
)

__all__ = [
    "SpecialistDefinition",
    "SpecialistRiskTier",
    "SpecialistStatus",
    "SubtaskDefinition",
    "SubtaskProgress",
    "SubtaskResult",
    "SubtaskState",
    "SupervisorLimits",
    "SupervisorMessage",
    "SupervisorMessageType",
    "WorkflowExecutionResult",
    "WorkflowPlan",
    "SpecialistRegistry",
    "SpecialistRegistrationError",
    "get_specialist_registry",
    "CircularDependencyError",
    "WorkflowValidationError",
    "WorkflowValidator",
    "MessageSecurityError",
    "SupervisorMessageBus",
    "WorkflowSupervisor",
    "get_workflow_supervisor",
]
