"""
FUSION-AI — Cross-Device Platform Architecture Subsystem (Phase 8)
Decouples the sovereign core from specific host hardware, enabling seamless execution
across Windows, Android, Web, and POSIX Linux/macOS environments.
"""

from backend.core.platform.contracts import (
    DeviceCapability,
    DeviceType,
    PlatformInfo,
    PlatformTelemetry,
    PlatformType,
    RegisteredDevice,
)
from backend.core.platform.base import BasePlatformAdapter
from backend.core.platform.windows import WindowsPlatformAdapter
from backend.core.platform.android import AndroidPlatformAdapter
from backend.core.platform.web import WebPlatformAdapter
from backend.core.platform.posix import POSIXPlatformAdapter
from backend.core.platform.mock import MockPlatformAdapter
from backend.core.platform.manager import PlatformManager, get_platform_manager

__all__ = [
    "DeviceCapability",
    "DeviceType",
    "PlatformInfo",
    "PlatformTelemetry",
    "PlatformType",
    "RegisteredDevice",
    "BasePlatformAdapter",
    "WindowsPlatformAdapter",
    "AndroidPlatformAdapter",
    "WebPlatformAdapter",
    "POSIXPlatformAdapter",
    "MockPlatformAdapter",
    "PlatformManager",
    "get_platform_manager",
]
