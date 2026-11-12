"""
FUSION-AI — Typed Tool Registry & Safety Authorization Interface (Phase 6 Bridge)
Preserves backwards compatibility with Phase 1-5 callers by exposing
the canonical ToolRegistry from backend.core.tools.
"""

from backend.core.tools.contracts import (
    SafetyCategory,
    RiskLevel,
    ToolParameter,
    ToolDefinition,
    VerificationStatus,
    ToolErrorCode,
)
from backend.core.tools.registry import (
    ToolRegistry,
    get_tool_registry,
)

__all__ = [
    "SafetyCategory",
    "RiskLevel",
    "ToolParameter",
    "ToolDefinition",
    "VerificationStatus",
    "ToolErrorCode",
    "ToolRegistry",
    "get_tool_registry",
]
