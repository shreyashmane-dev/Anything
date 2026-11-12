"""
FUSION-AI — Base Specialist Contract & Execution Interface
Defines the typed execution contract, input validation, tool bindings, and verification hooks.
"""

from typing import Any, Dict, List, Optional
import time


class SpecialistResult:
    """Standardized result returned by any executable specialist."""

    def __init__(
        self,
        success: bool,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        requires_confirmation: bool = False,
        confirmation_prompt: Optional[str] = None,
        error: Optional[str] = None,
    ):
        self.success = success
        self.message = message
        self.data = data or {}
        self.requires_confirmation = requires_confirmation
        self.confirmation_prompt = confirmation_prompt
        self.error = error
        self.timestamp = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "message": self.message,
            "data": self.data,
            "requires_confirmation": self.requires_confirmation,
            "confirmation_prompt": self.confirmation_prompt,
            "error": self.error,
            "timestamp": self.timestamp,
        }


class BaseSpecialist:
    """Base class for all executable specialists in FUSION-AI."""

    def __init__(self, name: str, description: str, category: str):
        self.name = name
        self.description = description
        self.category = category
        self.supported_actions: Dict[str, Any] = {}

    def get_supported_tools(self) -> List[str]:
        return list(self.supported_actions.keys())

    def execute(self, action: str, parameters: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        """Dispatches action to the registered handler with error safety."""
        if action not in self.supported_actions:
            return SpecialistResult(
                success=False,
                message=f"Action '{action}' is not supported by {self.name}.",
                error="UNSUPPORTED_ACTION",
            )

        handler = self.supported_actions[action]
        try:
            return handler(parameters, context)
        except Exception as exc:
            return SpecialistResult(
                success=False,
                message=f"Execution error in {self.name}.{action}: {str(exc)}",
                error=str(exc),
            )

