"""
FUSION-AI — Memory Tool Adapter (Phase 6)
Executes semantic and lexical memory lookups, fact storage, and forgetting.
"""

from typing import Any, Dict, Optional, Tuple
from backend.core.specialists.memory import MemorySpecialist
from backend.core.tools.adapters.base import BaseToolAdapter


class MemoryAdapter(BaseToolAdapter):
    """Executes long-term memory operations."""

    def __init__(self):
        self.specialist = MemorySpecialist()

    def check_availability(self, tool_name: str) -> Tuple[bool, Optional[str]]:
        return True, None

    def execute(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        context = context or {}
        res = self.specialist.execute(tool_name, parameters, context)
        if not res.success:
            raise RuntimeError(res.error or res.message)
        return res.data
