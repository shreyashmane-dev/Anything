"""
FUSION-AI — Platform Adapters Package (Phase 6)
"""

from backend.core.tools.adapters.base import BaseToolAdapter
from backend.core.tools.adapters.system import WindowsSystemAdapter
from backend.core.tools.adapters.productivity import ProductivityAdapter
from backend.core.tools.adapters.memory import MemoryAdapter
from backend.core.tools.adapters.specialist_bridge import SpecialistBridgeAdapter

__all__ = [
    "BaseToolAdapter",
    "WindowsSystemAdapter",
    "ProductivityAdapter",
    "MemoryAdapter",
    "SpecialistBridgeAdapter",
]
