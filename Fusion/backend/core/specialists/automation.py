"""
FUSION-AI — System Automation Specialist
Handles discovered Windows application launching, missing-app intelligence,
process termination, sandboxed file operations, and host telemetry.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional
import os
import re
import subprocess
import sys
import time

from backend.core.device.app_discovery import get_discovery_service
from backend.core.device.app_launcher import get_app_launcher
from backend.core.device.gui_automation import get_gui_automation
from backend.core.device.winget_manager import get_winget_manager
from backend.core.security.guardrails import (
    validate_sandbox_path,
    requires_confirmation,
    SecurityViolation,
)
from backend.core.specialists.base import BaseSpecialist, SpecialistResult


class SystemAutomationSpecialist(BaseSpecialist):
    def __init__(self):
        super().__init__(
            name="SystemAutomationSpecialist",
            description="Executes verified Windows desktop application actions, package intelligence, and sandboxed file operations.",
            category="automation",
        )
        self.launcher = get_app_launcher()
        self.discovery = get_discovery_service()
        self.winget = get_winget_manager()

        self.supported_actions = {
            "open_app": self._open_app,
            "launch_application": self._open_app,
            "open_url": self._open_url,
            "send_whatsapp": self._send_whatsapp,
            "send_whatsapp_message": self._send_whatsapp,
            "type_in_app": self._type_in_app,
            "draw_in_paint": self._draw_in_paint,
            "inspect_screen": self._inspect_screen,
            "media_control": self._media_control,
            "window_control": self._window_control,
            "clipboard_control": self._clipboard_control,
            "play_youtube": self._play_youtube,
            "web_search": self._web_search,
            "blender_command": self._blender_command,
            "work_in_word": self._work_in_word,
            "work_in_excel": self._work_in_excel,
            "work_in_powerpoint": self._work_in_powerpoint,
            "check_app": self._check_app,
            "is_app_installed": self._check_app,
            "install_app": self._install_app,
            "scan_apps": self._scan_apps,
            "close_app": self._close_app,
            "get_system_stats": self._get_system_telemetry,
            "get_system_status": self._get_system_telemetry,
            "get_system_telemetry": self._get_system_telemetry,
            "list_apps": self._list_apps,
            "list_discovered_apps": self._list_apps,
            "list_files": self._list_files,
            "read_file": self._read_file,
            "write_file": self._write_file,
            "delete_file": self._delete_file,
            "pause_automation": self._pause_automation,
            "resume_automation": self._resume_automation,
            "execute_general": self._execute_general,
        }

    def _send_whatsapp(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        from backend.core.device.whatsapp_messenger import get_whatsapp_messenger

        res = get_whatsapp_messenger().dispatch_from_params(params, context)
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "WhatsApp message sent."), data=res)
        return SpecialistResult(
            success=False,
            message=res.get("message", "Failed to send WhatsApp message."),
            error=res.get("error") or "WHATSAPP_SEND_FAILED",
            data=res,
        )

    def _open_url(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        url = (params.get("url") or "").strip()
        if not url:
            return SpecialistResult(success=False, message="Target URL was not specified.", error="MISSING_PARAM")

        browser_name = params.get("app_name") or params.get("browser") or "Chrome"
        query = params.get("query")
        user_id = context.get("user_id", "usr_local")
        res = self.launcher.launch_url(url=url, browser_name=browser_name, query=query, user_id=user_id)
        if res.success:
            return SpecialistResult(success=True, message=res.message, data=res.to_dict())
        return SpecialistResult(
            success=False,
            message=res.message,
            error=res.error or "URL_LAUNCH_FAILED",
            data=res.to_dict(),
        )

    def _open_app(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        if params.get("url"):
            return self._open_url(params, context)
        app_name = params.get("app_name") or params.get("application", "")
        if not app_name:
            return SpecialistResult(success=False, message="Application name was not specified.", error="MISSING_PARAM")

        user_id = context.get("user_id", "usr_local")
        res = self.launcher.launch(app_name, user_id=user_id)

        if res.success:
            return SpecialistResult(
                success=True,
                message=res.message,
                data=res.to_dict(),
            )

        # Ambiguous match across multiple applications
        if res.status == "AMBIGUOUS":
            return SpecialistResult(
                success=False,
                message=res.message,
                error="AMBIGUOUS_MATCH",
                data=res.to_dict(),
            )

        # Handle application not installed: check winget repository
        if res.status == "NOT_INSTALLED" or res.error == "NOT_INSTALLED":
            proposal = self.winget.propose_installation(app_name)
            if proposal.get("can_install") and proposal.get("requires_confirmation"):
                return SpecialistResult(
                    success=False,
                    message=f"{res.message} {proposal['message']}",
                    requires_confirmation=True,
                    confirmation_prompt=proposal["confirmation_prompt"],
                    data={"action": "install_app", "package_id": proposal.get("package_id"), "app_name": app_name},
                )
            else:
                return SpecialistResult(
                    success=False,
                    message=res.message,
                    error="NOT_INSTALLED",
                    data=res.to_dict(),
                )

        return SpecialistResult(
            success=False,
            message=res.message,
            error=res.error or "LAUNCH_FAILED",
            data=res.to_dict(),
        )

    def _check_app(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        app_name = params.get("app_name") or params.get("application", "")
        if not app_name:
            return SpecialistResult(success=False, message="Please specify which application to check.", error="MISSING_PARAM")

        app = self.discovery.resolve_app(app_name)
        if app:
            return SpecialistResult(
                success=True,
                message=f"Yes, '{app.name}' is installed on your computer ({app.category}, launched via {app.launch_method.upper()}).",
                data={"installed": True, "app": app.to_dict()},
            )

        # Check winget availability
        proposal = self.winget.propose_installation(app_name)
        if proposal.get("can_install"):
            return SpecialistResult(
                success=True,
                message=f"'{app_name}' is NOT currently installed, but is available to install via Windows Package Manager ({proposal.get('package_id')}).",
                data={"installed": False, "winget_available": True, "package_id": proposal.get("package_id")},
            )

        return SpecialistResult(
            success=True,
            message=f"No, '{app_name}' is not installed on this system.",
            data={"installed": False, "winget_available": False},
        )

    def _install_app(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        package_id = params.get("package_id") or params.get("app_name", "")
        confirmed = params.get("confirmed", False)
        user_id = context.get("user_id", "usr_local")

        if not confirmed and requires_confirmation("run_system_script"):
            return SpecialistResult(
                success=False,
                message="Confirmation required for software installation.",
                requires_confirmation=True,
                confirmation_prompt=f"Do you authorize installing '{package_id}' onto this computer?",
            )

        res = self.winget.install_package(package_id, confirmed=confirmed, user_id=user_id)
        return SpecialistResult(
            success=res["success"],
            message=res["message"],
            error=res.get("error"),
            data=res,
        )

    def _scan_apps(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        res = self.discovery.scan(force=True)
        return SpecialistResult(
            success=res.get("status") == "completed",
            message=f"Discovery scan complete: {res.get('apps_count', 0)} applications indexed.",
            data=res,
        )

    def _close_app(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        app_name = params.get("app_name") or params.get("application", "")
        if not app_name:
            return SpecialistResult(success=False, message="Application name was not specified.", error="MISSING_PARAM")

        user_id = context.get("user_id", "usr_local")
        from backend.core.security.guardrails import validate_executable_name, SecurityViolation
        try:
            exe_target = validate_executable_name(app_name)
        except SecurityViolation as sec:
            return SpecialistResult(success=False, message=str(sec), error="SECURITY_VIOLATION")

        res = self.launcher.close_app(exe_target, user_id=user_id)
        return SpecialistResult(
            success=res["success"],
            message=res["message"],
            error=res.get("error"),
            data=res,
        )

    def _get_system_telemetry(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        import platform
        import psutil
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
            mem_percent, mem_used, mem_total = 0.0, 0.0, 0.0

        try:
            disk_target = os.path.abspath(os.sep)
            disk = psutil.disk_usage(disk_target)
            disk_percent = disk.percent
            disk_free = round(disk.free / (1024 ** 3), 2)
            disk_total = round(disk.total / (1024 ** 3), 2)
        except Exception:
            disk_percent, disk_free, disk_total = 0.0, 0.0, 0.0

        try:
            boot_time = psutil.boot_time()
            uptime_seconds = int(time.time() - boot_time)
            days, remainder = divmod(uptime_seconds, 86400)
            hours, remainder = divmod(remainder, 3600)
            minutes, _ = divmod(remainder, 60)
            uptime_str = f"{days}d {hours}h {minutes}m" if days > 0 else f"{hours}h {minutes}m"
        except Exception:
            uptime_str = "0m"

        apps_count = len(self.discovery.get_all_apps())
        telemetry_data = {
            "os": f"{platform.system()} {platform.release()}",
            "hostname": platform.node(),
            "cpu_architecture": platform.machine(),
            "cpu_percent": cpu_percent,
            "cpu_cores": cpu_cores,
            "ram_used_gb": mem_used,
            "ram_total_gb": mem_total,
            "ram_percent": mem_percent,
            "disk_free_gb": disk_free,
            "disk_total_gb": disk_total,
            "disk_percent": disk_percent,
            "uptime": uptime_str,
            "apps_indexed": apps_count,
            "status": "online",
        }
        msg = (
            f"System Telemetry: CPU: {cpu_percent}% ({cpu_cores} cores) | "
            f"RAM: {mem_used}GB / {mem_total}GB ({mem_percent}%) | "
            f"Disk: {disk_free}GB free / {disk_total}GB ({disk_percent}% used) | "
            f"Uptime: {uptime_str} | {apps_count} apps indexed."
        )
        return SpecialistResult(success=True, message=msg, data=telemetry_data)

    def _list_apps(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        category_filter = params.get("category")
        limit = params.get("limit", 50)
        all_apps = self.discovery.get_all_apps()
        if category_filter:
            cat_lower = category_filter.lower().strip()
            all_apps = [a for a in all_apps if a.category.lower() == cat_lower]

        category_counts: Dict[str, int] = {}
        for app in all_apps:
            category_counts[app.category] = category_counts.get(app.category, 0) + 1

        top_cats = sorted(category_counts.items(), key=lambda x: x[1], reverse=True)[:4]
        cats_summary = ", ".join([f"{c}: {n}" for c, n in top_cats])

        display_apps = [a.to_dict() for a in all_apps[:limit]]
        sample_names = ", ".join([a.name for a in all_apps[:5]])
        msg = f"Retrieved {len(all_apps)} discovered applications ({cats_summary}). Examples: {sample_names}."
        return SpecialistResult(
            success=True,
            message=msg,
            data={"total_count": len(all_apps), "categories": category_counts, "apps": display_apps},
        )

    def _list_files(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        subpath = params.get("path", "")
        try:
            target_dir = validate_sandbox_path(subpath)
            if not target_dir.exists():
                return SpecialistResult(success=False, message="Directory does not exist.", error="NOT_FOUND")
            entries = [
                {"name": item.name, "is_dir": item.is_dir(), "size": item.stat().st_size if item.is_file() else 0}
                for item in target_dir.iterdir()
            ]
            return SpecialistResult(success=True, message=f"Found {len(entries)} items.", data={"items": entries})
        except SecurityViolation as sec:
            return SpecialistResult(success=False, message=str(sec), error="SECURITY_VIOLATION")

    def _read_file(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        filepath = params.get("filepath", "")
        try:
            target = validate_sandbox_path(filepath)
            if not target.exists() or not target.is_file():
                return SpecialistResult(success=False, message="File does not exist.", error="FILE_NOT_FOUND")
            content = target.read_text(encoding="utf-8", errors="replace")
            return SpecialistResult(success=True, message="File read successfully.", data={"content": content})
        except SecurityViolation as sec:
            return SpecialistResult(success=False, message=str(sec), error="SECURITY_VIOLATION")

    def _write_file(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        filepath = params.get("filepath", "")
        content = params.get("content", "")
        try:
            target = validate_sandbox_path(filepath)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return SpecialistResult(
                success=True,
                message=f"File '{target.name}' written successfully.",
                data={"bytes_written": len(content.encode("utf-8"))},
            )
        except SecurityViolation as sec:
            return SpecialistResult(success=False, message=str(sec), error="SECURITY_VIOLATION")

    def _delete_file(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        filepath = params.get("filepath", "")
        confirmed = params.get("confirmed", False)
        if not confirmed and requires_confirmation("delete_user_file"):
            return SpecialistResult(
                success=False,
                message="Confirmation required to delete file.",
                requires_confirmation=True,
                confirmation_prompt=f"Are you sure you want to permanently delete '{filepath}'?",
            )
        try:
            target = validate_sandbox_path(filepath)
            if target.exists() and target.is_file():
                target.unlink()
                return SpecialistResult(success=True, message=f"File '{target.name}' deleted.")
            return SpecialistResult(success=False, message="File not found.", error="NOT_FOUND")
        except SecurityViolation as sec:
            return SpecialistResult(success=False, message=str(sec), error="SECURITY_VIOLATION")

    def _execute_general(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        prompt = params.get("prompt", "")
        return SpecialistResult(
            success=False,
            message=f"I couldn't identify an actionable tool or specialist for: '{prompt}'. You can ask me to open desktop applications, manage reminders, take notes, search information, or perform calculations.",
            error="UNRECOGNIZED_DIRECTIVE",
            data=params,
        )

    def _pause_automation(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        auto_id = params.get("automation_id") or params.get("id")
        from backend.core.scheduling import get_durable_scheduler
        s = get_durable_scheduler()
        if not auto_id:
            autos = s.list_automations(user_id, status="ACTIVE")
            if autos:
                auto_id = autos[0].id
        if not auto_id:
            return SpecialistResult(success=False, message="No active scheduled automation found to pause.", error="NOT_FOUND")
        res = s.pause_automation(auto_id, user_id)
        if res:
            return SpecialistResult(success=True, message=f"Scheduled automation '{res.name}' has been paused.", data=res.model_dump())
        return SpecialistResult(success=False, message="Failed to pause automation.", error="FAILED")

    def _resume_automation(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        auto_id = params.get("automation_id") or params.get("id")
        from backend.core.scheduling import get_durable_scheduler
        s = get_durable_scheduler()
        if not auto_id:
            autos = s.list_automations(user_id, status="PAUSED")
            if autos:
                auto_id = autos[0].id
        if not auto_id:
            return SpecialistResult(success=False, message="No paused scheduled automation found to resume.", error="NOT_FOUND")
        res = s.resume_automation(auto_id, user_id)
        if res:
            return SpecialistResult(success=True, message=f"Scheduled automation '{res.name}' has been resumed (next run: {res.next_run_at}).", data=res.model_dump())
        return SpecialistResult(success=False, message="Failed to resume automation.", error="FAILED")

    def _type_in_app(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        gui = get_gui_automation()
        res = gui.type_in_app(
            app_name=params.get("app_name") or "Notepad",
            text=params.get("text") or "",
            generate_topic=params.get("generate_topic") or "",
            user_id=context.get("user_id", "usr_local"),
            force_gui=bool(params.get("force_gui", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "Text written."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "Failed to write text.", error="GUI_TYPE_FAILED", data=res)

    def _draw_in_paint(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        gui = get_gui_automation()
        res = gui.draw_in_paint(
            shape=params.get("shape") or "house",
            user_id=context.get("user_id", "usr_local"),
            force_gui=bool(params.get("force_gui", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "Drawing completed."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "Failed to draw in Paint.", error="GUI_DRAW_FAILED", data=res)

    def _inspect_screen(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        gui = get_gui_automation()
        res = gui.capture_and_analyze_screen(
            question=params.get("question") or "",
            analyze=bool(params.get("analyze", True)),
            user_id=context.get("user_id", "usr_local"),
            force_gui=bool(params.get("force_gui", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "Screen inspected."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "Screen inspection failed.", error="SCREEN_VISION_FAILED", data=res)

    def _media_control(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        gui = get_gui_automation()
        res = gui.media_control(
            command=params.get("command") or "",
            steps=int(params.get("steps") or 5),
            force_gui=bool(params.get("force_gui", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "Media control executed."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "Media control failed.", error="MEDIA_CONTROL_FAILED", data=res)

    def _window_control(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        gui = get_gui_automation()
        res = gui.window_control(
            command=params.get("command") or "list",
            target=params.get("target") or "",
            force_gui=bool(params.get("force_gui", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "Window control executed."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "Window control failed.", error="WINDOW_CONTROL_FAILED", data=res)

    def _clipboard_control(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        gui = get_gui_automation()
        res = gui.clipboard_control(
            command=params.get("command") or "read",
            text=params.get("text") or "",
            user_id=context.get("user_id", "usr_local"),
            force_gui=bool(params.get("force_gui", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "Clipboard operation complete."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "Clipboard operation failed.", error="CLIPBOARD_FAILED", data=res)

    def _play_youtube(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        from backend.core.device.web_actions import play_youtube
        res = play_youtube(
            query=params.get("query") or "",
            app_name=params.get("app_name") or "Chrome",
            user_id=context.get("user_id", "usr_local"),
            force_gui=bool(params.get("force_gui", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "YouTube video launched."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "YouTube launch failed.", error="YOUTUBE_FAILED", data=res)

    def _web_search(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        from backend.core.device.web_actions import web_search
        open_b = params.get("open_browser", False)
        if isinstance(open_b, str):
            open_b = open_b.lower() in ("true", "1", "yes")
        res = web_search(
            query=params.get("query") or "",
            open_browser=bool(open_b),
            app_name=params.get("app_name") or "Chrome",
            user_id=context.get("user_id", "usr_local"),
            force_gui=bool(params.get("force_gui", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "Web search complete."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "Web search failed.", error="WEB_SEARCH_FAILED", data=res)

    def _blender_command(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        from backend.core.mcp.blender_service import execute_blender_prompt
        res = execute_blender_prompt(
            prompt=params.get("prompt") or "",
            user_id=context.get("user_id", "usr_local"),
            force_live=bool(params.get("force_live", False)),
        )
        if res.get("success"):
            return SpecialistResult(success=True, message=res.get("message", "Blender MCP execution complete."), data=res)
        return SpecialistResult(success=False, message=res.get("error") or "Blender MCP execution failed.", error="BLENDER_MCP_FAILED", data=res)

    def _run_office_action(self, action_name: str, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        from backend.core.device.office_automation import get_office_automation

        office = get_office_automation()
        fn = getattr(office, action_name)
        res = fn(
            topic_or_prompt=params.get("prompt") or params.get("topic") or "",
            user_id=context.get("user_id", "usr_local"),
            save_path=params.get("save_path") or None,
            force_live=bool(params.get("force_live", False)),
        )
        if res.get("status") == "success":
            app_label = res.get("app") or "Office"
            saved = res.get("saved_path") or ""
            return SpecialistResult(
                success=True,
                message=f"I opened Microsoft {app_label} and completed your work" + (f" (saved to {saved})." if saved else "."),
                data=res,
            )
        return SpecialistResult(
            success=False,
            message=res.get("error") or f"Failed to run {action_name}.",
            error="OFFICE_AUTOMATION_FAILED",
            data=res,
        )

    def _work_in_word(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        return self._run_office_action("work_in_word", params, context)

    def _work_in_excel(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        return self._run_office_action("work_in_excel", params, context)

    def _work_in_powerpoint(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        return self._run_office_action("work_in_powerpoint", params, context)
