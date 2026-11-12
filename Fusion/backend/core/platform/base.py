"""
FUSION-AI — Base Platform Adapter Interface (Phase 8)
Defines the standard contract implemented by platform-specific execution adapters,
decoupling the sovereign application core from operating system specifics.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from backend.core.platform.contracts import (
    PlatformInfo,
    PlatformTelemetry,
    PlatformType,
)


class BasePlatformAdapter(ABC):
    """Abstract platform adapter ensuring hardware-independent execution."""

    @property
    @abstractmethod
    def platform_type(self) -> PlatformType:
        """Returns the platform enum type for this adapter."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Verifies whether the host environment supports this platform adapter."""
        pass

    @abstractmethod
    def get_platform_info(self) -> PlatformInfo:
        """Returns verified system metadata and hardware capabilities."""
        pass

    @abstractmethod
    def get_telemetry(self) -> PlatformTelemetry:
        """Returns real-time hardware telemetry (CPU, RAM, Disk, Battery)."""
        pass

    @abstractmethod
    def list_applications(self, search: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """Lists discoverable applications on this platform."""
        pass

    @abstractmethod
    def launch_application(self, target: str, args: Optional[List[str]] = None) -> Dict[str, Any]:
        """Launches a desktop, mobile, or system target."""
        pass

    @abstractmethod
    def terminate_application(self, target: str) -> Dict[str, Any]:
        """Terminates an application process or task."""
        pass

    @abstractmethod
    def show_notification(self, title: str, body: str, urgency: str = "normal") -> bool:
        """Dispatches an operating system level notification."""
        pass
