"""
FUSION-AI — Cross-Device Platform Contracts & Capabilities (Phase 8)
Defines hardware-independent platform abstractions, capability matrices,
device profiles, and telemetry models.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PlatformType(str, Enum):
    """Supported cross-device platform targets."""
    WINDOWS = "windows"
    ANDROID = "android"
    WEB = "web"
    LINUX = "linux"
    MACOS = "macos"
    MOCK = "mock"


class DeviceType(str, Enum):
    """Physical or virtual client device form factors."""
    DESKTOP = "desktop"
    LAPTOP = "laptop"
    MOBILE = "mobile"
    TABLET = "tablet"
    BROWSER = "browser"
    SERVER = "server"
    UNKNOWN = "unknown"


class DeviceCapability(str, Enum):
    """Fine-grained device hardware & operating system capabilities."""
    CAN_LAUNCH_APPS = "can_launch_apps"
    CAN_TERMINATE_APPS = "can_terminate_apps"
    HAS_NOTIFICATIONS = "has_notifications"
    HAS_AUDIO_INPUT = "has_audio_input"
    HAS_AUDIO_OUTPUT = "has_audio_output"
    HAS_FILESYSTEM = "has_filesystem"
    HAS_TERMINAL = "has_terminal"
    HAS_BATTERY = "has_battery"
    HAS_PACKAGE_MANAGER = "has_package_manager"
    HAS_CLIPBOARD = "has_clipboard"
    HAS_TOUCH = "has_touch"
    HAS_CAMERA = "has_camera"
    CAN_EXECUTE_CODE = "can_execute_code"


class PlatformInfo(BaseModel):
    """Hardware and operating system metadata for a device."""
    platform_type: PlatformType = Field(..., description="Target platform type")
    device_type: DeviceType = Field(default=DeviceType.UNKNOWN, description="Hardware form factor")
    os_name: str = Field(..., description="OS name e.g. Windows, Android, Linux")
    os_version: str = Field(default="", description="Operating system version")
    architecture: str = Field(default="", description="CPU architecture e.g. x86_64, aarch64")
    hostname: str = Field(default="localhost", description="Network hostname")
    client_version: str = Field(default="4.0.0", description="FUSION-AI client version")
    capabilities: List[DeviceCapability] = Field(default_factory=list, description="Verified hardware capabilities")
    is_mobile: bool = Field(default=False)
    is_desktop: bool = Field(default=False)
    is_browser: bool = Field(default=False)
    is_mock: bool = Field(default=False, description="Whether this is a synthetic mock environment")


class PlatformTelemetry(BaseModel):
    """Real-time performance and battery telemetry."""
    cpu_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    cpu_cores: int = Field(default=1, ge=1)
    memory_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    memory_used_gb: float = Field(default=0.0)
    memory_total_gb: float = Field(default=0.0)
    disk_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    disk_free_gb: float = Field(default=0.0)
    disk_total_gb: float = Field(default=0.0)
    battery_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    is_charging: Optional[bool] = Field(default=None)
    uptime_seconds: int = Field(default=0, ge=0)
    timestamp: str = Field(default="")


class RegisteredDevice(BaseModel):
    """Device record tracked in persistent storage."""
    id: str = Field(..., description="Unique device ID")
    user_id: str = Field(..., description="Owner user ID")
    device_name: str = Field(..., description="Human-readable device label")
    device_type: str = Field(default="desktop", description="Form factor")
    platform_name: str = Field(default="windows", description="OS name")
    client_version: str = Field(default="4.0.0")
    capabilities: List[str] = Field(default_factory=list)
    paired_at: str = Field(default="")
    last_seen: str = Field(default="")
    is_active: bool = Field(default=True)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
