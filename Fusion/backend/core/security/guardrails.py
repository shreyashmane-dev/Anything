"""
FUSION-AI — Execution Guardrails & Security Policies
Enforces sandbox path constraints, binary allowlists, sensitive-action
confirmation gates, and atomic emergency stop interlocks.
"""

from pathlib import Path
from typing import Any, Optional, Set
import os
import re

from backend.core.config import STORAGE_MANAGER

# ── Allowlisted Windows Executables for Desktop Automation ──────────
ALLOWED_EXECUTABLES: Set[str] = {
    "notepad.exe",
    "calc.exe",
    "mspaint.exe",
    "explorer.exe",
    "cmd.exe",
    "powershell.exe",
    "code.exe",
    "chrome.exe",
    "msedge.exe",
    "taskmgr.exe",
}

APP_ALIASES = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "files": "explorer.exe",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "msedge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "brave": "brave.exe",
    "brave browser": "brave.exe",
    "cmd": "cmd.exe",
    "terminal": "cmd.exe",
    "command prompt": "cmd.exe",
    "powershell": "powershell.exe",
    "task manager": "taskmgr.exe",
    "taskmgr": "taskmgr.exe",
    "code": "code.exe",
    "vscode": "code.exe",
    "vs code": "code.exe",
    "visual studio code": "code.exe",
    "settings": "ms-settings:",
    "windows settings": "ms-settings:",
    "device manager": "devmgmt.msc",
    "control panel": "control.exe",
    "excel": "excel.exe",
    "word": "winword.exe",
    "powerpoint": "powerpnt.exe",
    "spotify": "spotify.exe",
    "discord": "discord.exe",
    "slack": "slack.exe",
}

# ── Prohibited Dangerous Commands & Patterns ─────────────────────────
DANGEROUS_PATTERNS = [
    re.compile(r"format\s+[a-z]:", re.IGNORECASE),
    re.compile(r"rmdir\s+/[sq]\s+", re.IGNORECASE),
    re.compile(r"del\s+/[fqs]\s+", re.IGNORECASE),
    re.compile(r"reg\s+delete", re.IGNORECASE),
    re.compile(r"bcdedit", re.IGNORECASE),
    re.compile(r"diskpart", re.IGNORECASE),
    re.compile(r"powershell.*-enc(odedcommand)?", re.IGNORECASE),
    re.compile(r"curl.*\|\s*(bash|sh|cmd|powershell)", re.IGNORECASE),
    re.compile(r"wget.*\|\s*(bash|sh|cmd|powershell)", re.IGNORECASE),
]

# ── Dangerous Tools Requiring Explicit User Confirmation ─────────────
CONFIRMATION_REQUIRED_TOOLS: Set[str] = {
    "delete_user_file",
    "kill_process",
    "run_system_script",
    "device_wipe",
    "send_mobile_sms",
    "make_mobile_call",
    "restart_device",
}

# ── Atomic Global Emergency Stop Flag & Persistent Interlock ─────────
_EMERGENCY_STOP_ACTIVE: bool = False


def _get_estop_file() -> Path:
    try:
        return STORAGE_MANAGER.root / ".emergency_stop"
    except Exception:
        return Path(".emergency_stop")


def trigger_emergency_stop() -> None:
    """Activates the global emergency stop interlock across all processes."""
    global _EMERGENCY_STOP_ACTIVE
    _EMERGENCY_STOP_ACTIVE = True
    try:
        _get_estop_file().write_text("ACTIVE", encoding="utf-8")
    except Exception:
        pass


def reset_emergency_stop() -> None:
    """Resets the emergency stop interlock across all processes."""
    global _EMERGENCY_STOP_ACTIVE
    _EMERGENCY_STOP_ACTIVE = False
    try:
        f = _get_estop_file()
        if f.exists():
            f.unlink()
    except Exception:
        pass


def is_emergency_stop_active() -> bool:
    """Returns True if emergency stop is currently engaged in-memory or on disk."""
    if _EMERGENCY_STOP_ACTIVE:
        return True
    try:
        return _get_estop_file().exists()
    except Exception:
        return False


class SecurityViolation(Exception):
    """Raised when an operation breaches security guardrails."""
    pass


def validate_sandbox_path(user_path: str | Path, allow_create: bool = False) -> Path:
    """
    Resolves and validates that a path is strictly inside the sandboxed USER_FILES_DIR.
    Rejects path traversal attacks (e.g. '../', absolute paths, symlink escapes).
    """
    sandbox_root = STORAGE_MANAGER.user_files_dir.resolve()
    target_path = (sandbox_root / user_path).resolve()

    # Verify that the target is a strict descendant of the sandbox root
    try:
        target_path.relative_to(sandbox_root)
    except ValueError:
        raise SecurityViolation(f"Path traversal or symlink escape detected: '{user_path}' resolves outside allowed sandbox.")

    return target_path


def validate_executable_name(app_name: str) -> str:
    """Validates an executable name or alias against authorized applications and discovered inventory."""
    clean = app_name.strip().lower()
    if clean in APP_ALIASES:
        return APP_ALIASES[clean]

    clean_name = os.path.basename(app_name).lower()
    if not clean_name.endswith(".exe"):
        clean_name += ".exe"

    if clean_name in ALLOWED_EXECUTABLES:
        return clean_name

    # Check against verified discovered applications inventory
    try:
        from backend.core.device.app_discovery import get_discovery_service
        discovered = get_discovery_service().resolve_app(app_name)
        if discovered:
            return discovered.executable or clean_name
    except Exception:
        pass

    raise SecurityViolation(f"Application '{app_name}' is not in the authorized executable allowlist.")


def validate_command_string(command: str) -> None:
    """Scans command strings for destructive or evasion patterns."""
    for pattern in DANGEROUS_PATTERNS:
        if pattern.search(command):
            raise SecurityViolation(f"Dangerous command pattern blocked: '{command}'")


def requires_confirmation(tool_name: str) -> bool:
    """Checks whether a given tool requires explicit human-in-the-loop authorization."""
    return tool_name.lower() in CONFIRMATION_REQUIRED_TOOLS

