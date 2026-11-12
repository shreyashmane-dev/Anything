"""
FUSION-AI — Phase 11: Supervisor and Advanced Multi-Agent Workflows Contracts
Defines standardized Pydantic v2 data models for specialists, workflow DAGs,
subtask states, coordination messages, execution limits, and verified outputs.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
import time
from pydantic import BaseModel, ConfigDict, Field


class SpecialistRiskTier(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
    CATEGORY_A = "LOW"
    CATEGORY_B = "MEDIUM"
    CATEGORY_C = "HIGH"


class SpecialistStatus(str, Enum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"
    MAINTENANCE = "MAINTENANCE"


class SubtaskState(str, Enum):
    PROPOSED = "PROPOSED"
    ASSIGNED = "ASSIGNED"
    RUNNING = "RUNNING"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    TIMED_OUT = "TIMED_OUT"
    VERIFIED = "VERIFIED"
    INTERRUPTED = "INTERRUPTED"


class SupervisorMessageType(str, Enum):
    TASK_ASSIGNMENT = "TASK_ASSIGNMENT"
    PROGRESS_UPDATE = "PROGRESS_UPDATE"
    CLARIFICATION_REQUEST = "CLARIFICATION_REQUEST"
    RESULT_SUBMISSION = "RESULT_SUBMISSION"
    CANCEL_DIRECTIVE = "CANCEL_DIRECTIVE"
    DIRECTIVE = "DIRECTIVE"
    PROGRESS = "PROGRESS"
    DATA_TRANSFER = "DATA_TRANSFER"


class BaseSupervisorModel(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class SpecialistDefinition(BaseSupervisorModel):
    """Immutable metadata and capability declaration for a registered specialist."""
    specialist_id: str = Field(..., description="Unique stable specialist identifier")
    name: str = Field(..., description="Human-readable specialist name")
    description: str = Field(default="", description="Functional scope description")
    capabilities: List[str] = Field(default_factory=list, description="Declared domain capabilities")
    supported_actions: List[str] = Field(default_factory=list, description="Action keywords supported")
    risk_tier: SpecialistRiskTier = Field(default=SpecialistRiskTier.LOW, description="Safety risk classification")
    required_permissions: List[str] = Field(default_factory=list, description="Required platform permissions")
    allows_delegation: bool = Field(default=False, description="Whether this specialist may spawn sub-agents (default False)")
    max_execution_limits: Dict[str, int] = Field(
        default_factory=lambda: {"max_tool_calls": 5, "max_duration_seconds": 30},
        description="Ceilings on execution steps and time",
    )
    status: SpecialistStatus = Field(default=SpecialistStatus.ACTIVE, description="Specialist availability")


class SubtaskDefinition(BaseSupervisorModel):
    """Specification of an atomic subtask within a multi-agent workflow DAG."""
    subtask_id: str = Field(..., description="Unique identifier within the workflow")
    parent_task_id: str = Field(default="", description="Root task ID coordinating this subtask")
    title: str = Field(default="", description="Descriptive subtask title")
    description: str = Field(default="", description="Execution details")
    assigned_specialist_id: str = Field(default="", description="Target specialist ID")
    specialist_id: str = Field(default="", description="Synonym for assigned_specialist_id")
    action: str = Field(..., description="Concrete tool or action name")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Action arguments")
    dependencies: List[str] = Field(default_factory=list, description="Prerequisite subtask IDs")
    prerequisites: List[str] = Field(default_factory=list, description="Synonym for dependencies")
    priority: int = Field(default=1, description="Execution priority ordering")
    timeout_seconds: float = Field(default=30.0, description="Per-subtask execution timeout")
    requires_confirmation: bool = Field(default=False, description="Whether user confirmation is required")
    risk_tier: SpecialistRiskTier = Field(default=SpecialistRiskTier.LOW, description="Safety risk classification")
    expected_outcome: str = Field(default="", description="Outcome assertion criteria")
    delegation_depth: int = Field(default=0, description="Delegation tree depth")

    def model_post_init(self, __context: Any) -> None:
        if self.specialist_id and not self.assigned_specialist_id:
            self.assigned_specialist_id = self.specialist_id
        elif self.assigned_specialist_id and not self.specialist_id:
            self.specialist_id = self.assigned_specialist_id
        if self.prerequisites and not self.dependencies:
            self.dependencies = list(self.prerequisites)
        elif self.dependencies and not self.prerequisites:
            self.prerequisites = list(self.dependencies)
        if not self.title:
            self.title = self.description or self.action


class SubtaskProgress(BaseSupervisorModel):
    """Structured progress heartbeat emitted by an assigned specialist."""
    subtask_id: str
    workflow_id: str
    progress_percent: int = Field(default=0, ge=0, le=100)
    message: str = Field(default="")
    timestamp: float = Field(default_factory=time.time)


class SubtaskResult(BaseSupervisorModel):
    """Validated structured outcome produced by a specialist."""
    subtask_id: str
    specialist_id: str
    action: str
    success: bool
    status: SubtaskState = Field(default=SubtaskState.COMPLETED)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    verified: bool = False
    verification_evidence: List[Dict[str, Any]] = Field(default_factory=list)
    tool_calls_made: int = 0
    duration_seconds: float = 0.0
    timestamp: float = Field(default_factory=time.time)


class SupervisorLimits(BaseSupervisorModel):
    """Hard ceiling boundaries to prevent runaway agent delegation loops."""
    max_delegation_depth: int = Field(default=2, ge=1, le=5)
    max_subtasks: int = Field(default=10, ge=1, le=30)
    max_subtasks_per_workflow: int = Field(default=10, ge=1, le=30)
    max_specialists: int = Field(default=6, ge=1, le=12)
    max_duration_seconds: float = Field(default=60.0, ge=1.0, le=300.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    max_concurrent_subtasks: int = Field(default=4, ge=1, le=10)
    max_concurrent_specialists: int = Field(default=4, ge=1, le=10)
    subtask_timeout_seconds: float = Field(default=30.0, ge=0.1, le=300.0)
    workflow_timeout_seconds: float = Field(default=60.0, ge=1.0, le=600.0)

    def model_post_init(self, __context: Any) -> None:
        if self.max_subtasks_per_workflow != 10 and self.max_subtasks == 10:
            self.max_subtasks = self.max_subtasks_per_workflow
        elif self.max_subtasks != 10 and self.max_subtasks_per_workflow == 10:
            self.max_subtasks_per_workflow = self.max_subtasks
        if self.workflow_timeout_seconds != 60.0 and self.max_duration_seconds == 60.0:
            self.max_duration_seconds = self.workflow_timeout_seconds


class WorkflowPlan(BaseSupervisorModel):
    """Complete multi-agent workflow DAG plan."""
    workflow_id: str
    parent_task_id: str = Field(default="", description="Parent task ID")
    user_id: str = Field(default="", description="Initiating user ID")
    goal: str = Field(default="", description="High-level goal")
    objective: str = Field(default="", description="Synonym for goal")
    subtasks: List[SubtaskDefinition] = Field(default_factory=list)
    dependency_graph: Dict[str, List[str]] = Field(default_factory=dict)
    status: str = Field(default="PROPOSED")
    created_at: str = Field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

    def model_post_init(self, __context: Any) -> None:
        if self.objective and not self.goal:
            self.goal = self.objective
        elif self.goal and not self.objective:
            self.objective = self.goal


class WorkflowExecutionResult(BaseSupervisorModel):
    """Consolidated outcome of an executed multi-agent supervisor workflow."""
    workflow_id: str
    parent_task_id: str
    user_id: str
    status: str
    summary: str
    subtask_results: Dict[str, SubtaskResult] = Field(default_factory=dict)
    conflict_resolutions: List[Dict[str, Any]] = Field(default_factory=list)
    duration_seconds: float = 0.0
    verified: bool = False


class SupervisorMessage(BaseSupervisorModel):
    """Standardized inter-agent coordination message."""
    message_id: str
    workflow_id: str
    parent_task_id: str
    user_id: str
    message_type: SupervisorMessageType
    sender: str
    recipient: str
    payload: Dict[str, Any] = Field(default_factory=dict)
    timestamp: float = Field(default_factory=time.time)
