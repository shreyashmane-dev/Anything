"""
FUSION-AI — Productivity Tool Adapter (Phase 6)
Executes user tasks, reminders, notes, and daily briefings in persistent SQLite.
"""

from typing import Any, Dict, Optional, Tuple
from backend.core.specialists.productivity import ProductivitySpecialist
from backend.core.tools.adapters.base import BaseToolAdapter


class ProductivityAdapter(BaseToolAdapter):
    """Executes productivity operations with user ownership enforcement."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path
        self.specialist = ProductivitySpecialist(db_path=db_path)

    def check_availability(self, tool_name: str) -> Tuple[bool, Optional[str]]:
        return True, None

    def execute(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        context = dict(context or {})
        if self.db_path and "db_path" not in context:
            context["db_path"] = self.db_path
        # Forward directly to ProductivitySpecialist
        res = self.specialist.execute(tool_name, parameters, context)
        if not res.success:
            raise RuntimeError(res.error or res.message)
        return res.data
