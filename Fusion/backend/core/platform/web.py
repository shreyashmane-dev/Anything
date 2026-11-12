"""
FUSION-AI — Web / Browser Platform Adapter (Phase 8)
Platform adapter for browser clients connected via Next.js Web Cockpit.
Provides capability modeling for HTML5 Web Audio, Push Notifications, and Responsive UI.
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


class WebPlatformAdapter(BasePlatformAdapter):
    """Platform adapter representing browser web clients."""

    def __init__(self, user_agent: Optional[str] = None):
        self.user_agent = user_agent or "WebClient"

    @property
    def platform_type(self) -> PlatformType:
        return PlatformType.WEB

    def is_available(self) -> bool:
        return True

    def get_platform_info(self) -> PlatformInfo:
        capabilities = [
            DeviceCapability.HAS_NOTIFICATIONS,
            DeviceCapability.HAS_AUDIO_INPUT,
            DeviceCapability.HAS_AUDIO_OUTPUT,
            DeviceCapability.HAS_CLIPBOARD,
            DeviceCapability.HAS_TOUCH,
        ]

        return PlatformInfo(
            platform_type=PlatformType.WEB,
            device_type=DeviceType.BROWSER,
            os_name="Web Browser",
            os_version="HTML5 / ECMAScript 2024",
            architecture="wasm / webkit",
            hostname="web-client",
            client_version="4.0.0",
            capabilities=capabilities,
            is_mobile=False,
            is_desktop=False,
            is_browser=True,
        )

    def get_telemetry(self) -> PlatformTelemetry:
        return PlatformTelemetry(
            cpu_percent=5.0,
            cpu_cores=4,
            memory_percent=25.0,
            memory_used_gb=1.0,
            memory_total_gb=4.0,
            disk_percent=10.0,
            disk_free_gb=10.0,
            disk_total_gb=20.0,
            uptime_seconds=3600,
            timestamp=datetime.utcnow().isoformat(),
        )

    def list_applications(self, search: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
        # Web clients access web tools and cockpit panels
        panels = [
            {"id": "chat", "name": "Cockpit Transceiver", "category": "communication"},
            {"id": "tasks", "name": "Task Lifecycle Monitor", "category": "orchestration"},
            {"id": "mcp", "name": "MCP Server Management", "category": "integrations"},
            {"id": "memory", "name": "Vector Memory Vault", "category": "knowledge"},
            {"id": "productivity", "name": "Reminders & Notes", "category": "productivity"},
        ]
        if search:
            s_low = search.lower()
            panels = [p for p in panels if s_low in p["name"].lower()]
        return panels

    def launch_application(self, target: str, args: Optional[List[str]] = None) -> Dict[str, Any]:
        return {"success": True, "target": target, "action": "open_cockpit_panel"}

    def terminate_application(self, target: str) -> Dict[str, Any]:
        return {"success": True, "target": target, "action": "close_cockpit_panel"}

    def show_notification(self, title: str, body: str, urgency: str = "normal") -> bool:
        # Relayed to frontend via WebSocket or Web Notification API
        return True
