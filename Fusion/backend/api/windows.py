"""
FUSION-AI — Windows Companion API Router
Provides Windows host telemetry (CPU, RAM, Disk, Uptime),
application launch control through strict allowlist, and system companion status.
"""

from typing import Any, List, Optional
import os
import platform
import psutil
import subprocess
import time
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import LaunchAppRequest
from backend.core.security.audit import log_security_event
from backend.core.security.guardrails import validate_executable_name, SecurityViolation, ALLOWED_EXECUTABLES
from backend.core.device.app_launcher import get_app_launcher

router = APIRouter(prefix="/api/windows", tags=["windows"])


@router.get("/status")
async def get_windows_status(user: dict[str, Any] = Depends(get_current_user)):
    """Returns real-time Windows host system resource metrics and companion state."""
    try:
        cpu_percent = psutil.cpu_percent(interval=None)
        cpu_cores = psutil.cpu_count(logical=True) or 1
    except Exception:
        cpu_percent = 0.0
        cpu_cores = 1

    try:
        mem = psutil.virtual_memory()
        mem_percent = mem.percent
        mem_used = round(mem.used / (1024 ** 3), 2)
        mem_total = round(mem.total / (1024 ** 3), 2)
    except Exception:
        mem_percent = 0.0
        mem_used = 0.0
        mem_total = 0.0

    try:
        disk_target = os.path.abspath(os.sep)
        disk = psutil.disk_usage(disk_target)
        disk_percent = disk.percent
        disk_free = round(disk.free / (1024 ** 3), 2)
        disk_total = round(disk.total / (1024 ** 3), 2)
    except Exception:
        disk_percent = 0.0
        disk_free = 0.0
        disk_total = 0.0

    try:
        boot_time = psutil.boot_time()
        uptime_seconds = int(time.time() - boot_time)
        days, remainder = divmod(uptime_seconds, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, _ = divmod(remainder, 60)
        uptime_str = f"{days}d {hours}h {minutes}m" if days > 0 else f"{hours}h {minutes}m"
    except Exception:
        uptime_seconds = 0
        uptime_str = "0m"

    try:
        bat = psutil.sensors_battery()
        battery_info = (
            {
                "percent": round(float(bat.percent), 1),
                "power_plugged": bool(bat.power_plugged),
                "secsleft": int(bat.secsleft) if bat.secsleft not in (None, psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) else None,
            }
            if bat is not None
            else None
        )
    except Exception:
        battery_info = None

    try:
        from backend.core.device.gui_automation import WindowsGUIAutomation
        active_window, _ = WindowsGUIAutomation._collect_visible_windows()
    except Exception:
        active_window = ""

    return {
        "os_name": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "architecture": platform.machine(),
        "hostname": platform.node(),
        "uptime": uptime_str,
        "uptime_seconds": uptime_seconds,
        "cpu": {
            "percent": cpu_percent,
            "cores": cpu_cores,
        },
        "memory": {
            "percent": mem_percent,
            "used_gb": mem_used,
            "total_gb": mem_total,
        },
        "disk": {
            "percent": disk_percent,
            "free_gb": disk_free,
            "total_gb": disk_total,
        },
        "battery": battery_info,
        "active_window": active_window,
        "companion_daemon": "active",
        "system_tray_active": True,
    }


@router.get("/apps")
async def list_allowed_apps(user: dict[str, Any] = Depends(get_current_user)):
    """Returns the allowlisted executable applications available for launching."""
    friendly_names = {
        "calc.exe": {"label": "Calculator", "category": "Utilities", "icon": "calc"},
        "notepad.exe": {"label": "Notepad", "category": "Productivity", "icon": "note"},
        "explorer.exe": {"label": "File Explorer", "category": "System", "icon": "folder"},
        "cmd.exe": {"label": "Command Prompt", "category": "Development", "icon": "terminal"},
        "powershell.exe": {"label": "PowerShell", "category": "Development", "icon": "terminal"},
        "taskmgr.exe": {"label": "Task Manager", "category": "System", "icon": "chart"},
        "mspaint.exe": {"label": "Paint", "category": "Creative", "icon": "image"},
    }

    apps = []
    for exe in ALLOWED_EXECUTABLES:
        meta = friendly_names.get(exe, {"label": exe, "category": "General", "icon": "app"})
        apps.append({
            "executable": exe,
            "name": meta["label"],
            "category": meta["category"],
            "icon": meta["icon"],
        })

    return {"allowed_apps": apps}


@router.post("/launch")
async def launch_app(
    request: Request,
    body: LaunchAppRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Launches an authorized Windows application through verified desktop window launcher."""
    validate_origin(request)
    try:
        launcher = get_app_launcher()
        res = launcher.launch(body.application, user_id=user["id"])
        if not res.success:
            if res.error in ("EMERGENCY_STOP_ACTIVE", "SECURITY_VIOLATION"):
                raise HTTPException(status_code=403, detail=res.message)
            return res.to_dict()
        return res.to_dict()
    except HTTPException:
        raise
    except SecurityViolation as sec:
        log_security_event("APP_LAUNCH_BLOCKED", body.application, "denied", user_id=user["id"])
        raise HTTPException(status_code=403, detail=str(sec))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to launch process: {exc}")

