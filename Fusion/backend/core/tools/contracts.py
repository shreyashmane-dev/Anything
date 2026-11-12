"""
FUSION-AI — Tool Engine Contracts, Schemas & Error Taxonomy (Phase 6)
Defines the authoritative data models, risk tiers, verification contracts,
and error classification for the central tool execution engine.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from datetime import datetime
from pydantic import BaseModel, Field


class SafetyCategory(str, Enum):
    """Broad safety classification for tooling."""
    CATEGORY_A = "A_READ_ONLY"      # Read-only operations, zero state change -> Immediate
    CATEGORY_B = "B_REVERSIBLE"     # Safe, non-destructive, reversible user state operations -> Immediate
    CATEGORY_C = "C_SENSITIVE"      # Destructive, system-modifying, irreversible operations -> Confirmation Required


class RiskLevel(str, Enum):
    """Granular execution risk rating."""
    LOW = "LOW"                     # Read-only or completely harmless side effects
    MEDIUM = "MEDIUM"               # Safe, easily reversible user-level operations (notes, tasks)
    HIGH = "HIGH"                   # Modifies processes, filesystem, or sends external communications (SMS)
    CRITICAL = "CRITICAL"           # Irreversible, destructive, or administrative changes (delete, kill, format)


class VerificationStatus(str, Enum):
    """Truthful outcome verification classification."""
    VERIFIED = "VERIFIED"                       # Postconditions independently checked and proven satisfied
    FAILED = "FAILED"                           # Postconditions independently checked and proven unsatisfied
    UNVERIFIABLE = "UNVERIFIABLE"               # Operation succeeded, but no external probe exists to verify postcondition
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"   # Some postconditions proven, others ambiguous
    PENDING = "PENDING"                         # Execution in progress or verification not yet attempted


class ToolErrorCode(str, Enum):
    """Structured error taxonomy for tool execution and verification failures."""
    TOOL_NOT_FOUND = "TOOL_NOT_FOUND"
    TOOL_UNAVAILABLE = "TOOL_UNAVAILABLE"
    UNSUPPORTED_PLATFORM = "UNSUPPORTED_PLATFORM"
    INVALID_ARGUMENTS = "INVALID_ARGUMENTS"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    AUTHENTICATION_FAILURE = "AUTHENTICATION_FAILURE"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    CONFIRMATION_REJECTED = "CONFIRMATION_REJECTED"
    TIMEOUT = "TIMEOUT"
    CANCELLATION = "CANCELLATION"
    ADAPTER_FAILURE = "ADAPTER_FAILURE"
    EXTERNAL_APP_FAILURE = "EXTERNAL_APP_FAILURE"
    SANDBOX_VIOLATION = "SANDBOX_VIOLATION"
    RESOURCE_UNAVAILABLE = "RESOURCE_UNAVAILABLE"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    DATABASE_PERSISTENCE_FAILURE = "DATABASE_PERSISTENCE_FAILURE"
    DUPLICATE_EXECUTION = "DUPLICATE_EXECUTION"
    DEPENDENCY_FAILURE = "DEPENDENCY_FAILURE"
    UNKNOWN_INTERNAL_ERROR = "UNKNOWN_INTERNAL_ERROR"


class ToolParameter(BaseModel):
    """Definition and constraints for a single tool argument."""
    name: str
    type: str = "string"
    description: str = ""
    required: bool = False
    default: Any = None


class VerificationResult(BaseModel):
    """Independent probe evaluating the postconditions of a tool execution."""
    status: VerificationStatus = VerificationStatus.PENDING
    method: str = "probe"
    expected_postconditions: Dict[str, Any] = Field(default_factory=dict)
    actual_observations: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))
    failure_reason: Optional[str] = None
    confidence: float = 1.0
    evidence: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status.value,
            "method": self.method,
            "expected_postconditions": self.expected_postconditions,
            "actual_observations": self.actual_observations,
            "timestamp": self.timestamp,
            "failure_reason": self.failure_reason,
            "confidence": self.confidence,
            "evidence": self.evidence,
        }


class ToolDefinition(BaseModel):
    """Authoritative contract for a registered capability in FUSION-AI."""
    name: str
    description: str
    category: SafetyCategory
    specialist: str = "BaseSpecialist"
    action: str = ""
    parameters: List[ToolParameter] = Field(default_factory=list)
    requires_confirmation: bool = False
    risk_level: RiskLevel = RiskLevel.LOW
    version: str = "1.0.0"
    supported_platforms: List[str] = Field(default_factory=lambda: ["windows"])
    idempotent: bool = False
    verification_supported: bool = True
    timeout_seconds: float = 30.0
    max_retries: int = 0
    tags: List[str] = Field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category.value,
            "specialist": self.specialist,
            "action": self.action or self.name,
            "parameters": [p.model_dump() if hasattr(p, "model_dump") else p.dict() for p in self.parameters],
            "requires_confirmation": self.requires_confirmation,
            "risk_level": self.risk_level.value,
            "version": self.version,
            "supported_platforms": self.supported_platforms,
            "idempotent": self.idempotent,
            "verification_supported": self.verification_supported,
            "timeout_seconds": self.timeout_seconds,
            "max_retries": self.max_retries,
            "tags": self.tags,
        }

    def is_confirmation_required(self, confirmed: bool = False) -> bool:
        """Determines if confirmation is required before proceeding with execution."""
        if self.category == SafetyCategory.CATEGORY_C or self.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            return not confirmed
        return self.requires_confirmation and not confirmed

    def validate_inputs(self, arguments: Dict[str, Any]) -> Optional[str]:
        """Validates that provided parameters adhere to required constraints."""
        missing = []
        for param in self.parameters:
            if param.required and (param.name not in arguments or arguments[param.name] is None):
                missing.append(param.name)
        if missing:
            return f"Missing required parameter(s): {', '.join(missing)}"
        return None


class ToolExecutionResult(BaseModel):
    """Standardized output structure for controlled tool execution."""
    success: bool
    tool_id: str
    action: str
    data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    error_code: Optional[ToolErrorCode] = None
    verification: Optional[VerificationResult] = None
    retry_count: int = 0
    execution_time_ms: float = 0.0
    message: str = ""

    @property
    def error_message(self) -> Optional[str]:
        return self.error or (self.message if not self.success else None)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "tool_id": self.tool_id,
            "action": self.action,
            "data": self.data,
            "error": self.error,
            "error_code": self.error_code.value if self.error_code else None,
            "verification": self.verification.to_dict() if self.verification else None,
            "retry_count": self.retry_count,
            "execution_time_ms": self.execution_time_ms,
            "message": self.message,
        }
