"""
FUSION-AI — Orchestrator & Task Lifecycle Models (Phase 5)
Defines validated Pydantic models for lifecycle states, risk levels,
task plans, plan steps, and task records.
"""

from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class TaskLifecycleState(str, Enum):
    """
    Formal state model governing the lifecycle of every request and task.
    State transitions are strictly validated.
    """
    RECEIVED = "received"                          # Request has arrived at the orchestrator
    AUTHENTICATED = "authenticated"                # User identity and session validated
    CONTEXT_RETRIEVED = "context_retrieved"        # Authorized short-term and persistent memory loaded
    UNDERSTOOD = "understood"                      # Intent and entities resolved via Phase 4 NLU
    PLANNING = "planning"                          # Step decomposition and dependency mapping
    NEEDS_INPUT = "needs_input"                    # Blocked waiting for missing parameters / user clarification
    AWAITING_CONFIRMATION = "awaiting_confirmation"# Blocked waiting for user confirmation on sensitive action
    READY = "ready"                                # Plan validated and ready for execution
    RUNNING = "running"                            # Actively executing planned specialist actions
    EXECUTED_UNVERIFIED = "executed_unverified"    # Actions executed, awaiting verification
    COMPLETED = "completed"                        # Successfully finished and verified
    FAILED = "failed"                              # Terminated with an error
    CANCELLED = "cancelled"                        # Aborted by user or emergency stop
    INTERRUPTED = "interrupted"                    # Interrupted mid-flight by system shutdown/restart

    # Backward compatibility alias
    PENDING = "pending"


class RiskLevel(str, Enum):
    """Safety classification determining confirmation checkpoints."""
    LOW = "LOW"            # Read-only operations, telemetry, non-mutating
    MEDIUM = "MEDIUM"      # Reversible state changes (tasks, notes, harmless apps)
    HIGH = "HIGH"          # Destructive or sensitive (delete file, terminate app, winget install)
    CRITICAL = "CRITICAL"  # System-critical modifications or security changes


class InvalidStateTransitionError(Exception):
    """Raised when an illegal lifecycle transition is attempted."""
    def __init__(self, current_state: TaskLifecycleState, target_state: TaskLifecycleState, task_id: str):
        super().__init__(
            f"Invalid lifecycle transition for task '{task_id}': cannot move from '{current_state.value}' to '{target_state.value}'."
        )
        self.current_state = current_state
        self.target_state = target_state
        self.task_id = task_id


class PlanStep(BaseModel):
    """A discrete, validated step within a task execution plan."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    step_id: str = Field(..., description="Unique step identifier, e.g. stp_1")
    step_number: int = Field(..., ge=1, description="Sequential 1-based order index")
    description: str = Field(..., description="Human-readable description of this step")
    specialist: str = Field(..., description="Target specialist name (e.g. SystemAutomationSpecialist)")
    action: str = Field(..., description="Tool or action name to execute")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Action input arguments")
    dependencies: List[str] = Field(default_factory=list, description="Step IDs that must complete first")
    risk_level: RiskLevel = Field(default=RiskLevel.LOW, description="Safety classification")
    requires_confirmation: bool = Field(default=False, description="Whether confirmation is required before run")
    confirmed: bool = Field(default=False, description="Whether explicit approval has been granted")
    expected_outcome: Optional[str] = Field(default=None, description="Expected result or postcondition")
    status: Literal["pending", "running", "success", "failed", "cancelled", "skipped"] = Field(
        default="pending", description="Step execution status"
    )
    result: Optional[Dict[str, Any]] = Field(default=None, description="Output payload from specialist execution")
    error: Optional[str] = Field(default=None, description="Error message if step failed")

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class TaskPlan(BaseModel):
    """The complete execution plan for a user request."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    task_id: str = Field(..., description="Unique task identifier")
    objective: str = Field(..., description="Overall goal statement")
    intent: Dict[str, Any] = Field(default_factory=dict, description="Structured Phase 4 intent metadata")
    preconditions: List[str] = Field(default_factory=list, description="Required preconditions before execution")
    steps: List[PlanStep] = Field(default_factory=list, description="Ordered plan steps")
    risk_level: RiskLevel = Field(default=RiskLevel.LOW, description="Highest risk level among all steps")
    requires_confirmation: bool = Field(default=False, description="True if any step requires approval")
    created_at: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class TaskRecord(BaseModel):
    """Full persistent representation of a task and its lifecycle history."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    id: str = Field(..., description="Unique task identifier")
    user_id: str = Field(..., description="Owner user ID")
    prompt: str = Field(..., description="Original user prompt")
    language: str = Field(default="en", description="Interaction language: en, mr, or hi")
    status: TaskLifecycleState = Field(default=TaskLifecycleState.RECEIVED, description="Current lifecycle state")
    risk_level: RiskLevel = Field(default=RiskLevel.LOW, description="Overall risk level")
    requires_confirmation: bool = Field(default=False, description="True if approval is pending")
    intent: Optional[Dict[str, Any]] = Field(default=None, description="Structured intent metadata")
    plan: Optional[TaskPlan] = Field(default=None, description="Resolved execution plan")
    conversation_id: Optional[str] = Field(default=None, description="Associated conversation thread")
    project_id: Optional[str] = Field(default=None, description="Associated project ID")
    missing_slots: List[str] = Field(default_factory=list, description="Missing parameters if in NEEDS_INPUT")
    clarification_prompt: Optional[str] = Field(default=None, description="Question asked to resolve missing slots")
    result_summary: Optional[str] = Field(default=None, description="Final user-facing summary")
    error_message: Optional[str] = Field(default=None, description="Error details if failed")
    created_at: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))
    completed_at: Optional[str] = Field(default=None, description="Timestamp of completion or termination")

    def to_dict(self) -> Dict[str, Any]:
        d = self.model_dump()
        d["status"] = self.status.value
        d["risk_level"] = self.risk_level.value
        return d

