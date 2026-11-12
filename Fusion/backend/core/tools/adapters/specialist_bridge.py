"""
FUSION-AI — Specialist Bridge Adapter (Phase 6)
Allows executing tools through registered specialists with unified error handling.
"""

from typing import Any, Dict, Optional, Tuple
from backend.core.specialists.base import BaseSpecialist
from backend.core.tools.adapters.base import BaseToolAdapter


class SpecialistBridgeAdapter(BaseToolAdapter):
    """Adapter bridging tool execution to a concrete BaseSpecialist."""

    def __init__(self, specialist: BaseSpecialist):
        self.specialist = specialist

    def check_availability(self, tool_name: str) -> Tuple[bool, Optional[str]]:
        supported = self.specialist.get_supported_tools()
        if tool_name not in supported:
            return False, f"Tool '{tool_name}' not supported by {self.specialist.name}."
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
