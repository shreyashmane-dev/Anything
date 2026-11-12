"""
FUSION-AI — Tool Engine, Verification and Error Recovery Package (Phase 6)
"""

from backend.core.tools.contracts import (
    RiskLevel,
    SafetyCategory,
    ToolDefinition,
    ToolErrorCode,
    ToolExecutionResult,
    ToolParameter,
    VerificationResult,
    VerificationStatus,
)
from backend.core.tools.registry import (
    ToolRegistry,
    get_tool_registry,
)
from backend.core.tools.verifier import ExecutionVerifier
from backend.core.tools.recovery import ExecutionRecoveryManager
from backend.core.tools.engine import (
    ToolExecutionEngine,
    get_tool_engine,
)

__all__ = [
    "RiskLevel",
    "SafetyCategory",
    "ToolDefinition",
    "ToolErrorCode",
    "ToolExecutionResult",
    "ToolParameter",
    "VerificationResult",
    "VerificationStatus",
    "ToolRegistry",
    "get_tool_registry",
    "ExecutionVerifier",
    "ExecutionRecoveryManager",
    "ToolExecutionEngine",
    "get_tool_engine",
]
