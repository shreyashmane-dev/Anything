"""
FUSION-AI — Windows System Platform Adapter (Phase 6)
Executes Windows desktop application launching, process management,
sandboxed file operations, and host telemetry through controlled device services.
"""

import os
import platform
from typing import Any, Dict, Optional, Tuple

from backend.core.device.app_launcher import get_app_launcher
from backend.core.device.app_discovery import get_discovery_service
from backend.core.device.gui_automation import get_gui_automation
from backend.core.device.winget_manager import get_winget_manager
from backend.core.security.guardrails import validate_sandbox_path, SecurityViolation, STORAGE_MANAGER
from backend.core.tools.adapters.base import BaseToolAdapter


class WindowsSystemAdapter(BaseToolAdapter):
    """Executes Windows system-level operations and sandboxed file actions."""

    def __init__(self):
        self.launcher = get_app_launcher()
        self.discovery = get_discovery_service()
        self.winget = get_winget_manager()

    def check_availability(self, tool_name: str) -> Tuple[bool, Optional[str]]:
        """Validates that the host environment supports Windows system actions."""
        # Allow running on Windows, or when explicitly testing/mocking
        if platform.system() != "Windows" and os.getenv("FUSION_ALLOW_NON_WINDOWS_TESTS") != "1":
            return False, f"Tool '{tool_name}' requires Windows OS (host: {platform.system()})."
        return True, None

    def execute(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Dispatches system action to appropriate service."""
        context = context or {}

        # ── 1. App Launch / Browser URL / WhatsApp ────────────────────────────
        if tool_name == "open_url":
            url = parameters.get("url") or ""
            browser_name = parameters.get("app_name") or parameters.get("browser") or "Chrome"
            query = parameters.get("query")
            user_id = context.get("user_id", "usr_local")
            res = self.launcher.launch_url(url=url, browser_name=browser_name, query=query, user_id=user_id)
            return res.to_dict()

        if tool_name in ("send_whatsapp", "send_whatsapp_message"):
            from backend.core.device.whatsapp_messenger import get_whatsapp_messenger
            return get_whatsapp_messenger().dispatch_from_params(parameters, context)

        if tool_name in ("open_app", "launch_application"):
            app_name = parameters.get("app_name") or parameters.get("name") or ""
            url = parameters.get("url")
            user_id = context.get("user_id", "usr_local")
            res = self.launcher.launch(app_name, user_id=user_id, url=url)
            return res.to_dict()

        # ── 2. App Close ──────────────────────────────────────────────────────
        elif tool_name == "close_app":
            app_name = parameters.get("app_name") or ""
            user_id = context.get("user_id", "usr_local")
            return self.launcher.close_app(app_name, user_id=user_id)

        # ── 3. Check App Installed ────────────────────────────────────────────
        elif tool_name in ("check_app", "check_app_installed", "is_app_installed"):
            app_name = parameters.get("app_name") or ""
            app = self.discovery.resolve_app(app_name)
            return {
                "installed": bool(app),
                "app": app.to_dict() if app else None,
                "app_name": app_name,
            }

        # ── 4. App Discovery / Inventory ──────────────────────────────────────
        elif tool_name in ("list_apps", "list_discovered_apps"):
            category = parameters.get("category")
            limit = int(parameters.get("limit", 50) or 50)
            apps = self.discovery.get_all_apps()
            if category:
                cat_lower = category.lower().strip()
                apps = [a for a in apps if (a.category or "").lower() == cat_lower]
            apps = apps[:limit]
            return {
                "apps": [a.to_dict() for a in apps],
                "total_count": len(apps),
                "category": category,
            }

        # ── 5. System Telemetry ───────────────────────────────────────────────
        elif tool_name in ("get_system_telemetry", "get_system_stats"):
            import psutil
            cpu_pct = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage("/")
            bat = None
            try:
                bat = psutil.sensors_battery()
            except Exception:
                bat = None
            active_win = ""
            try:
                active_win, _ = get_gui_automation()._collect_visible_windows()
            except Exception:
                pass
            return {
                "success": True,
                "cpu_percent": cpu_pct,
                "ram_percent": mem.percent,
                "ram_used_gb": round((mem.total - mem.available) / (1024**3), 2),
                "ram_total_gb": round(mem.total / (1024**3), 2),
                "disk_percent": disk.percent,
                "disk_free_gb": round(disk.free / (1024**3), 2),
                "battery_percent": round(float(bat.percent), 1) if bat is not None else None,
                "power_plugged": bool(bat.power_plugged) if bat is not None else None,
                "active_window": active_win,
                "hostname": platform.node(),
                "os": platform.system(),
            }

        # ── 6. Sandboxed Filesystem Operations ─────────────────────────────────
        elif tool_name == "list_files":
            rel_path = parameters.get("path", "")
            abs_path = validate_sandbox_path(rel_path)
            if not os.path.exists(abs_path) or not os.path.isdir(abs_path):
                return {"items": [], "error": "Directory not found"}
            entries = []
            for item in os.listdir(abs_path):
                full = os.path.join(abs_path, item)
                entries.append({
                    "name": item,
                    "is_dir": os.path.isdir(full),
                    "size_bytes": os.path.getsize(full) if os.path.isfile(full) else 0,
                })
            return {"items": entries, "path": rel_path}

        elif tool_name in ("write_file", "save_file"):
            rel_path = parameters.get("filepath") or parameters.get("path") or ""
            content = parameters.get("content", "")
            abs_path = validate_sandbox_path(rel_path)
            if abs_path == STORAGE_MANAGER.user_files_dir.resolve():
                raise SecurityViolation("Targeting root sandbox directory as a file is prohibited.")
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            with open(abs_path, "w", encoding="utf-8") as f:
                f.write(content)
            return {"path": rel_path, "bytes_written": len(content), "success": True}

        elif tool_name == "read_file":
            rel_path = parameters.get("filepath") or parameters.get("path") or ""
            abs_path = validate_sandbox_path(rel_path)
            if not os.path.exists(abs_path):
                raise FileNotFoundError(f"File '{rel_path}' does not exist in sandbox.")
            with open(abs_path, "r", encoding="utf-8") as f:
                content = f.read()
            return {"path": rel_path, "content": content, "success": True}

        elif tool_name in ("delete_file", "remove_file"):
            rel_path = parameters.get("filepath") or parameters.get("path") or ""
            abs_path = validate_sandbox_path(rel_path)
            if abs_path == STORAGE_MANAGER.user_files_dir.resolve():
                raise SecurityViolation("Deleting root sandbox directory is prohibited.")
            if os.path.exists(abs_path):
                os.remove(abs_path)
            return {"path": rel_path, "deleted": True}

        # ── 7. Winget Package Installation ────────────────────────────────────
        elif tool_name == "install_app":
            pkg_id = parameters.get("package_id") or ""
            res = self.winget.install(pkg_id)
            return res.to_dict()

        # ── 8. Desktop GUI Automation (Notepad typing & Paint drawing) ────────
        elif tool_name == "type_in_app":
            gui = get_gui_automation()
            return gui.type_in_app(
                app_name=parameters.get("app_name") or "Notepad",
                text=parameters.get("text") or "",
                generate_topic=parameters.get("generate_topic") or "",
                user_id=context.get("user_id", "usr_local"),
                force_gui=bool(parameters.get("force_gui", False)),
            )

        elif tool_name == "draw_in_paint":
            gui = get_gui_automation()
            return gui.draw_in_paint(
                shape=parameters.get("shape") or "house",
                user_id=context.get("user_id", "usr_local"),
                force_gui=bool(parameters.get("force_gui", False)),
            )

        elif tool_name == "inspect_screen":
            gui = get_gui_automation()
            analyze_val = parameters.get("analyze", True)
            if isinstance(analyze_val, str):
                analyze_val = analyze_val.lower() not in ("false", "0", "no")
            return gui.capture_and_analyze_screen(
                question=parameters.get("question") or "",
                analyze=bool(analyze_val),
                user_id=context.get("user_id", "usr_local"),
                force_gui=bool(parameters.get("force_gui", False)),
            )

        elif tool_name == "media_control":
            gui = get_gui_automation()
            return gui.media_control(
                command=parameters.get("command") or "",
                steps=int(parameters.get("steps") or 5),
                force_gui=bool(parameters.get("force_gui", False)),
            )

        elif tool_name == "window_control":
            gui = get_gui_automation()
            return gui.window_control(
                command=parameters.get("command") or "list",
                target=parameters.get("target") or "",
                force_gui=bool(parameters.get("force_gui", False)),
            )

        elif tool_name == "clipboard_control":
            gui = get_gui_automation()
            return gui.clipboard_control(
                command=parameters.get("command") or "read",
                text=parameters.get("text") or "",
                user_id=context.get("user_id", "usr_local"),
                force_gui=bool(parameters.get("force_gui", False)),
            )

        elif tool_name == "play_youtube":
            from backend.core.device.web_actions import play_youtube
            return play_youtube(
                query=parameters.get("query") or "",
                app_name=parameters.get("app_name") or "Chrome",
                user_id=context.get("user_id", "usr_local"),
                force_gui=bool(parameters.get("force_gui", False)),
            )

        elif tool_name == "web_search":
            from backend.core.device.web_actions import web_search
            open_b = parameters.get("open_browser", False)
            if isinstance(open_b, str):
                open_b = open_b.lower() in ("true", "1", "yes")
            return web_search(
                query=parameters.get("query") or "",
                open_browser=bool(open_b),
                app_name=parameters.get("app_name") or "Chrome",
                user_id=context.get("user_id", "usr_local"),
                force_gui=bool(parameters.get("force_gui", False)),
            )

        elif tool_name == "blender_command":
            from backend.core.mcp.blender_service import execute_blender_prompt
            return execute_blender_prompt(
                prompt=parameters.get("prompt") or "",
                user_id=context.get("user_id", "usr_local"),
                force_live=bool(parameters.get("force_live", False)),
            )

        elif tool_name in ("work_in_word", "work_in_excel", "work_in_powerpoint"):
            from backend.core.device.office_automation import get_office_automation

            office = get_office_automation()
            office_fn = getattr(office, tool_name)
            return office_fn(
                topic_or_prompt=parameters.get("prompt") or parameters.get("topic") or "",
                user_id=context.get("user_id", "usr_local"),
                save_path=parameters.get("save_path") or None,
                force_live=bool(parameters.get("force_live", False)),
            )

        raise NotImplementedError(f"System action '{tool_name}' not implemented in WindowsSystemAdapter.")
