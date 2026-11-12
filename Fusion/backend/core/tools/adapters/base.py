"""
FUSION-AI — Base Tool Adapter Interface (Phase 6)
Defines the abstract execution and availability contract for platform adapters.
Core execution remains platform-independent; concrete adapters manage platform bindings.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Tuple


class BaseToolAdapter(ABC):
    """Abstract execution adapter for controlled tool execution."""

    @abstractmethod
    def execute(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Executes the concrete action and returns a structured output dictionary."""
        pass

    @abstractmethod
    def check_availability(self, tool_name: str) -> Tuple[bool, Optional[str]]:
        """Returns (is_available, unavailable_reason)."""
        pass
