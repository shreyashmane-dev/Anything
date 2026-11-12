"""
FUSION-AI — Device Intelligence, Application Discovery & Launch Subsystem
"""

from backend.core.device.app_discovery import (
    AppDiscoveryService,
    DiscoveredApp,
    get_discovery_service,
)
from backend.core.device.app_launcher import AppLauncher, get_app_launcher
from backend.core.device.winget_manager import WingetManager, get_winget_manager

__all__ = [
    "AppDiscoveryService",
    "DiscoveredApp",
    "get_discovery_service",
    "AppLauncher",
    "get_app_launcher",
    "WingetManager",
    "get_winget_manager",
]

