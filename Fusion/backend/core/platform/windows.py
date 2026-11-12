"""
FUSION-AI — Windows Platform Adapter (Phase 8)
Concrete platform adapter for Windows 10/11 desktop environments.
Decouples Win32/PowerShell/psutil/winget execution behind the BasePlatformAdapter interface.
"""

from datetime import datetime
import os
import platform
import psutil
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
from backend.core.device.app_discovery import get_discovery_service
from backend.core.device.app_launcher import get_app_launcher


class WindowsPlatformAdapter(BasePlatformAdapter):
    """Windows-specific platform adapter utilizing native host capabilities."""

    @property
    def platform_type(self) -> PlatformType:
        return PlatformType.WINDOWS

    def is_available(self) -> bool:
        return platform.system().lower() == "windows"

    def get_platform_info(self) -> PlatformInfo:
        uname = platform.uname()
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

        # Battery detection
        try:
            battery = psutil.sensors_battery()
            if battery is not None:
                capabilities.append(DeviceCapability.HAS_BATTERY)
        except Exception:
            pass

        return PlatformInfo(
            platform_type=PlatformType.WINDOWS,
            device_type=DeviceType.DESKTOP,
            os_name=f"Windows {uname.release}",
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
            disk_target = os.path.abspath(os.sep)
            disk = psutil.disk_usage(disk_target)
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
        service = get_discovery_service()
        apps = service.search(search) if search else service.get_all_apps()
        if category:
            cat_lower = category.lower().strip()
            apps = [a for a in apps if (a.category or "").lower() == cat_lower]
        return [
            {
                "id": a.id,
                "name": a.name,
                "executable": a.executable,
                "category": a.category,
                "source": a.source,
            }
            for a in apps
        ]

    def launch_application(self, target: str, args: Optional[List[str]] = None) -> Dict[str, Any]:
        if not self.is_available():
            return {"success": False, "error": "Windows platform adapter is unavailable on this host operating system."}
        launcher = get_app_launcher()
        return launcher.launch(target).to_dict()

    def terminate_application(self, target: str) -> Dict[str, Any]:
        if not self.is_available():
            return {"success": False, "error": "Windows platform adapter is unavailable on this host operating system."}

        target_lower = target.lower().strip()
        base_name = os.path.basename(target_lower)
        if not base_name.endswith(".exe"):
            target_exe = base_name + ".exe"
            raw_name = base_name
        else:
            target_exe = base_name
            raw_name = base_name[:-4]

        # Security barrier: protect critical OS and running runtime processes from termination
        protected = {
            "system", "system idle process", "csrss.exe", "smss.exe", "wininit.exe",
            "services.exe", "lsass.exe", "svchost.exe", "explorer.exe", "python.exe",
            "python", "node.exe", "node", "cmd.exe", "powershell.exe", "bash", "sh",
            "registry", "idle"
        }
        if target_exe in protected or raw_name in protected:
            return {
                "success": False,
                "error": f"Process '{target}' is a protected system or runtime process and cannot be terminated.",
            }

        my_pids = {os.getpid()}
        try:
            my_pids.add(os.getppid())
        except Exception:
            pass

        terminated_pids = []
        for p in psutil.process_iter(["pid", "name"]):
            try:
                pid = p.info["pid"]
                if pid in my_pids:
                    continue
                if p.info["name"] and p.info["name"].lower() == target_exe:
                    p.terminate()
                    terminated_pids.append(pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        return {
            "success": len(terminated_pids) > 0,
            "target": target,
            "terminated_pids": terminated_pids,
            "count": len(terminated_pids),
        }

    def show_notification(self, title: str, body: str, urgency: str = "normal") -> bool:
        """Dispatches a Windows 10/11 Toast notification using registered PowerShell AppUserModelID."""
        if not self.is_available():
            return False
        try:
            # Escape strings safely for single-quoted PowerShell literals
            safe_title = str(title).replace("'", "''")
            safe_body = str(body).replace("'", "''")
            ps_script = f"""
            [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
            $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
            $textNodes = $template.GetElementsByTagName('text')
            $textNodes.Item(0).AppendChild($template.CreateTextNode('{safe_title}')) | Out-Null
            $textNodes.Item(1).AppendChild($template.CreateTextNode('{safe_body}')) | Out-Null
            $toast = [Windows.UI.Notifications.ToastNotification]::new($template)
            $appId = '{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe'
            $notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId)
            $notifier.Show($toast)
            """
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps_script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
            )
            return True
        except Exception:
            return False
