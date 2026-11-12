"""
FUSION-AI — Mock Platform Adapter (Phase 8)
Hardware-independent mock platform adapter for automated tests and CI environments.
Provides fully deterministic metadata, telemetry, application launching, and notifications.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from backend.core.platform.base import BasePlatformAdapter
from backend.core.platform.contracts import (
    DeviceCapability,
    DeviceType,
    PlatformInfo,
    PlatformTelemetry,
    PlatformType,
)


class MockPlatformAdapter(BasePlatformAdapter):
    """Deterministic in-memory platform adapter for cross-device tests."""

    def __init__(
        self,
        simulated_platform: PlatformType = PlatformType.WINDOWS,
        simulated_device: DeviceType = DeviceType.DESKTOP,
    ):
        self._simulated_platform = simulated_platform
        self._simulated_device = simulated_device
        self.launched_targets: List[str] = []
        self.terminated_targets: List[str] = []
        self.dispatched_notifications: List[Dict[str, str]] = []

    @property
    def platform_type(self) -> PlatformType:
        return self._simulated_platform

    def is_available(self) -> bool:
        return True

    def get_platform_info(self) -> PlatformInfo:
        capabilities = [
            DeviceCapability.CAN_LAUNCH_APPS,
            DeviceCapability.CAN_TERMINATE_APPS,
            DeviceCapability.HAS_NOTIFICATIONS,
            DeviceCapability.HAS_AUDIO_INPUT,
            DeviceCapability.HAS_AUDIO_OUTPUT,
            DeviceCapability.HAS_FILESYSTEM,
            DeviceCapability.HAS_TERMINAL,
            DeviceCapability.HAS_PACKAGE_MANAGER,
            DeviceCapability.HAS_CLIPBOARD,
            DeviceCapability.CAN_EXECUTE_CODE,
        ]

        if self._simulated_device in (DeviceType.MOBILE, DeviceType.TABLET, DeviceType.LAPTOP):
            capabilities.append(DeviceCapability.HAS_BATTERY)
            capabilities.append(DeviceCapability.HAS_TOUCH)

        return PlatformInfo(
            platform_type=self._simulated_platform,
            device_type=self._simulated_device,
            os_name=f"Mock {self._simulated_platform.value.capitalize()} OS",
            os_version="1.0.0-test",
            architecture="x86_64",
            hostname="mock-cross-device-host",
            client_version="4.0.0",
            capabilities=capabilities,
            is_desktop=self._simulated_device in (DeviceType.DESKTOP, DeviceType.LAPTOP),
            is_mobile=self._simulated_device in (DeviceType.MOBILE, DeviceType.TABLET),
            is_browser=self._simulated_device == DeviceType.BROWSER,
            is_mock=True,
        )

    def get_telemetry(self) -> PlatformTelemetry:
        return PlatformTelemetry(
            cpu_percent=15.0,
            cpu_cores=8,
            memory_percent=35.0,
            memory_used_gb=5.6,
            memory_total_gb=16.0,
            disk_percent=40.0,
            disk_free_gb=120.0,
            disk_total_gb=200.0,
            battery_percent=85.0 if self._simulated_device in (DeviceType.MOBILE, DeviceType.LAPTOP) else None,
            is_charging=True if self._simulated_device in (DeviceType.MOBILE, DeviceType.LAPTOP) else None,
            uptime_seconds=7200,
            timestamp=datetime.utcnow().isoformat(),
        )

    def list_applications(self, search: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
        apps = [
            {"id": "mock_calc", "name": "Calculator", "executable": "calc.exe", "category": "utility"},
            {"id": "mock_notes", "name": "Notepad", "executable": "notepad.exe", "category": "productivity"},
            {"id": "mock_terminal", "name": "Terminal", "executable": "cmd.exe", "category": "system"},
        ]
        if search:
            s_low = search.lower()
            apps = [a for a in apps if s_low in a["name"].lower()]
        return apps

    def launch_application(self, target: str, args: Optional[List[str]] = None) -> Dict[str, Any]:
        self.launched_targets.append(target)
        return {"success": True, "target": target, "mock_pid": 9999}

    def terminate_application(self, target: str) -> Dict[str, Any]:
        self.terminated_targets.append(target)
        return {"success": True, "target": target, "terminated_pids": [9999]}

    def show_notification(self, title: str, body: str, urgency: str = "normal") -> bool:
        self.dispatched_notifications.append({"title": title, "body": body, "urgency": urgency})
        return True
