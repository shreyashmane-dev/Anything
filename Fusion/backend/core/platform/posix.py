"""
FUSION-AI — POSIX / Linux / macOS Platform Adapter (Phase 8)
Decouples the shared core from Windows Win32 dependencies, enabling
native operation in Linux and macOS server and desktop environments.
"""

from datetime import datetime
import os
import platform
import psutil
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional

from backend.core.platform.base import BasePlatformAdapter
from backend.core.platform.contracts import (
    DeviceCapability,
    DeviceType,
    PlatformInfo,
    PlatformTelemetry,
    PlatformType,
)


class POSIXPlatformAdapter(BasePlatformAdapter):
    """Platform adapter for Linux and macOS Unix-like systems."""

    @property
    def platform_type(self) -> PlatformType:
        sys_name = platform.system().lower()
        if sys_name == "darwin":
            return PlatformType.MACOS
        return PlatformType.LINUX

    def is_available(self) -> bool:
        return platform.system().lower() in ("linux", "darwin")

    def get_platform_info(self) -> PlatformInfo:
        uname = platform.uname()
        is_mac = uname.system.lower() == "darwin"

        capabilities = [
            DeviceCapability.CAN_LAUNCH_APPS,
            DeviceCapability.CAN_TERMINATE_APPS,
            DeviceCapability.HAS_NOTIFICATIONS,
            DeviceCapability.HAS_AUDIO_INPUT,
            DeviceCapability.HAS_AUDIO_OUTPUT,
            DeviceCapability.HAS_FILESYSTEM,
            DeviceCapability.HAS_TERMINAL,
            DeviceCapability.HAS_CLIPBOARD,
            DeviceCapability.CAN_EXECUTE_CODE,
        ]

        if is_mac or shutil.which("apt") or shutil.which("yum") or shutil.which("pacman") or shutil.which("brew"):
            capabilities.append(DeviceCapability.HAS_PACKAGE_MANAGER)

        try:
            battery = psutil.sensors_battery()
            if battery is not None:
                capabilities.append(DeviceCapability.HAS_BATTERY)
        except Exception:
            pass

        return PlatformInfo(
            platform_type=PlatformType.MACOS if is_mac else PlatformType.LINUX,
            device_type=DeviceType.DESKTOP,
            os_name=f"{uname.system} {uname.release}",
            os_version=uname.version,
            architecture=uname.machine,
            hostname=uname.node,
            client_version="4.0.0",
            capabilities=capabilities,
            is_desktop=True,
            is_mobile=False,
            is_browser=False,
        )

    def get_telemetry(self) -> PlatformTelemetry:
        try:
            cpu_percent = psutil.cpu_percent(interval=None)
            cpu_cores = psutil.cpu_count(logical=True) or 1
        except Exception:
            cpu_percent = 0.0
            cpu_cores = 1

        try:
            mem = psutil.virtual_memory()
            mem_percent = mem.percent
            mem_used_gb = round(mem.used / (1024 ** 3), 2)
            mem_total_gb = round(mem.total / (1024 ** 3), 2)
        except Exception:
            mem_percent = 0.0
            mem_used_gb = 0.0
            mem_total_gb = 0.0

        try:
            disk = psutil.disk_usage("/")
            disk_percent = disk.percent
            disk_free_gb = round(disk.free / (1024 ** 3), 2)
            disk_total_gb = round(disk.total / (1024 ** 3), 2)
        except Exception:
            disk_percent = 0.0
            disk_free_gb = 0.0
            disk_total_gb = 0.0

        battery_percent = None
        is_charging = None
        try:
            battery = psutil.sensors_battery()
            if battery is not None:
                battery_percent = round(battery.percent, 1)
                is_charging = battery.power_plugged
        except Exception:
            pass

        try:
            boot_time = psutil.boot_time()
            uptime_seconds = int(time.time() - boot_time)
        except Exception:
            uptime_seconds = 0

        return PlatformTelemetry(
            cpu_percent=cpu_percent,
            cpu_cores=cpu_cores,
            memory_percent=mem_percent,
            memory_used_gb=mem_used_gb,
            memory_total_gb=mem_total_gb,
            disk_percent=disk_percent,
            disk_free_gb=disk_free_gb,
            disk_total_gb=disk_total_gb,
            battery_percent=battery_percent,
            is_charging=is_charging,
            uptime_seconds=uptime_seconds,
            timestamp=datetime.utcnow().isoformat(),
        )

    def list_applications(self, search: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
        # Common standard POSIX utility applications
        apps = [
            {"id": "terminal", "name": "Terminal", "executable": "bash", "category": "system"},
            {"id": "python", "name": "Python 3", "executable": "python3", "category": "development"},
            {"id": "editor", "name": "Nano Editor", "executable": "nano", "category": "productivity"},
        ]
        if search:
            s_low = search.lower()
            apps = [a for a in apps if s_low in a["name"].lower() or s_low in a["executable"].lower()]
        return apps

    def launch_application(self, target: str, args: Optional[List[str]] = None) -> Dict[str, Any]:
        if not self.is_available():
            return {"success": False, "error": "POSIX platform adapter is unavailable on this host operating system."}

        # Reject shell injection attempts and metacharacters
        if any(char in target for char in [";", "&", "|", "`", "$", "(", ")", "\n", "\r", "<", ">", "\\"]):
            return {"success": False, "error": "Invalid executable target: shell metacharacters are prohibited."}

        resolved = shutil.which(target)
        if not resolved:
            return {"success": False, "error": f"Executable '{target}' not found in system PATH."}
        cmd = [resolved] + (args or [])
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"success": True, "target": target, "pid": proc.pid}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def terminate_application(self, target: str) -> Dict[str, Any]:
        if not self.is_available():
            return {"success": False, "error": "POSIX platform adapter is unavailable on this host operating system."}

        target_lower = os.path.basename(target.lower().strip())
        protected = {
            "init", "systemd", "launchd", "kernel_task", "bash", "sh", "zsh",
            "python", "python3", "node", "dockerd", "containerd", "sshd", "systemd-journald"
        }
        if target_lower in protected:
            return {
                "success": False,
                "error": f"Process '{target}' is a protected system or runtime process and cannot be terminated.",
            }

        my_pids = {os.getpid()}
        try:
            my_pids.add(os.getppid())
        except Exception:
            pass

        terminated = []
        for p in psutil.process_iter(["pid", "name"]):
            try:
                pid = p.info["pid"]
                if pid in my_pids:
                    continue
                if p.info["name"] and p.info["name"].lower() == target_lower:
                    p.terminate()
                    terminated.append(pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return {"success": len(terminated) > 0, "target": target, "terminated_pids": terminated}

    def show_notification(self, title: str, body: str, urgency: str = "normal") -> bool:
        if not self.is_available():
            return False
        if shutil.which("notify-send"):
            try:
                subprocess.run(["notify-send", title, body], timeout=2.0, check=False)
                return True
            except Exception:
                return False
        return False
