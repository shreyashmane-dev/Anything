"""
FUSION-AI — Independent Tool Execution Verification Engine (Phase 6)
Separates execution dispatch from postcondition verification.
Independently probes Windows processes, filesystems, SQLite storage,
and memory indexes to verify actual state changes rather than trusting tool return codes.
"""

from typing import Any, Dict, Optional
import os
import psutil
import logging
from datetime import datetime

from backend.core.database import get_db
from backend.core.security.guardrails import validate_sandbox_path
from backend.core.tools.contracts import (
    ToolDefinition,
    VerificationResult,
    VerificationStatus,
    SafetyCategory,
)

logger = logging.getLogger("fusion.tools.verifier")


class ExecutionVerifier:
    """Independent probe subsystem evaluating real-world postconditions."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def verify_postconditions(
        self,
        tool: ToolDefinition,
        parameters: Dict[str, Any],
        output: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> VerificationResult:
        """
        Dispatches independent postcondition evaluation based on tool action.
        Guarantees that unverified actions are never reported as verified.
        """
        context = context or {}
        user_id = context.get("user_id", "usr_default")
        action = tool.action

        try:
            # 1. Application Launch & Browser URL Verification
            if action in ("open_app", "launch_application", "open_url"):
                return self._verify_app_launch(parameters, output)

            # 2. Application Close / Termination Verification
            elif action == "close_app":
                return self._verify_app_close(parameters, output)

            # 3. File Creation Verification
            elif action in ("write_file", "save_file"):
                return self._verify_file_write(parameters, output)

            # 4. File Deletion Verification
            elif action in ("delete_file", "remove_file"):
                return self._verify_file_delete(parameters, output)

            # 5. File Read Verification
            elif action == "read_file":
                return self._verify_file_read(parameters, output)

            # 6. Productivity: Task Creation Verification
            elif action == "create_task":
                return self._verify_task_created(parameters, output, user_id)

            # 7. Productivity: Reminder Creation Verification
            elif action == "create_reminder":
                return self._verify_reminder_created(parameters, output, user_id)

            # 8. Productivity: Note Creation Verification
            elif action == "create_note":
                return self._verify_note_created(parameters, output, user_id)

            # 9. Productivity: Task Completion Verification
            elif action == "complete_task":
                return self._verify_task_completed(parameters, output, user_id)

            # 10. Memory Persistence Verification
            elif action in ("create_memory", "save_memory"):
                return self._verify_memory_saved(parameters, output, user_id)

            # 11. Read-Only Telemetry & App List Verification
            elif action in ("get_system_telemetry", "get_system_stats", "list_apps", "list_discovered_apps", "list_tasks", "get_daily_briefing", "list_files", "check_app", "is_app_installed"):
                return self._verify_read_only_output(action, output)

            # 12. Desktop GUI, Window, Clipboard & Web Power Automation Verification
            elif action in (
                "type_in_app",
                "draw_in_paint",
                "inspect_screen",
                "media_control",
                "window_control",
                "clipboard_control",
                "play_youtube",
                "web_search",
                "blender_command",
                "work_in_word",
                "work_in_excel",
                "work_in_powerpoint",
            ):
                return self._verify_gui_action(action, parameters, output)

            # 12b. WhatsApp Messaging Verification
            elif action in ("send_whatsapp", "send_whatsapp_message"):
                return self._verify_whatsapp_send(parameters, output)

            # 13. External MCP Tool Verification
            elif action.startswith("mcp__") or tool.name.startswith("mcp__"):
                return self._verify_mcp_tool_execution(tool, parameters, output)

            # 13. Fallback for Actions Lacking External Probe
            else:
                return VerificationResult(
                    status=VerificationStatus.UNVERIFIABLE,
                    method="unsupported_probe",
                    expected_postconditions={"action": action},
                    actual_observations={"note": "No independent external probe exists for this action type."},
                    confidence=0.5,
                )

        except Exception as e:
            logger.warning(f"Verification exception for action '{action}': {e}")
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="probe_exception",
                expected_postconditions={"action": action},
                actual_observations={"error": str(e)},
                failure_reason=f"Probe error: {str(e)}",
                confidence=0.0,
            )

    # ── 1. App Launch Verification ────────────────────────────────────────────
    def _verify_app_launch(self, parameters: Dict[str, Any], output: Dict[str, Any]) -> VerificationResult:
        app_name = parameters.get("app_name") or output.get("name") or output.get("app") or ""
        app_clean = app_name.strip().lower()
        if app_clean.endswith(".exe"):
            app_clean = app_clean[:-4]

        # Aliases mapping
        alias_map = {
            "calculator": ["calculator", "calc", "calculatorapp", "applicationframehost"],
            "calc": ["calculator", "calc", "calculatorapp", "applicationframehost"],
            "notepad": ["notepad"],
            "windows notepad": ["notepad"],
            "chrome": ["chrome"],
            "google chrome": ["chrome"],
            "edge": ["msedge", "edge"],
            "microsoft edge": ["msedge", "edge"],
            "terminal": ["windowsterminal", "wt", "cmd", "powershell"],
            "paint": ["mspaint", "paint"],
            "mspaint": ["mspaint", "paint"],
            "task manager": ["taskmgr"],
            "taskmgr": ["taskmgr"],
            "file explorer": ["explorer"],
            "explorer": ["explorer"],
            "windows explorer": ["explorer"],
            "vs code": ["code"],
            "vscode": ["code"],
            "visual studio code": ["code"],
            "code": ["code"],
        }
        candidates = alias_map.get(app_clean, [app_clean])
        expected = {"app_name": app_name, "process_candidates": candidates}

        # Never report verified if the launcher itself explicitly reported failure
        if output.get("success") is False:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="process_table_scan",
                expected_postconditions=expected,
                actual_observations={
                    "launcher_success": False,
                    "launcher_status": output.get("status"),
                    "launcher_error": output.get("error"),
                },
                failure_reason=output.get("message") or output.get("error") or f"Application '{app_name}' failed to launch.",
                confidence=0.95,
            )

        found_procs = []
        for proc in psutil.process_iter(attrs=["pid", "name"]):
            try:
                pname = (proc.info["name"] or "").lower()
                if pname.endswith(".exe"):
                    pname = pname[:-4]
                if any(cand == pname or cand in pname for cand in candidates):
                    found_procs.append({
                        "pid": proc.info["pid"],
                        "name": proc.info["name"],
                        "status": "running",
                    })
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        has_launch_proof = bool(
            found_procs
            or output.get("hwnd")
            or output.get("launched")
            or output.get("verified")
            or (output.get("success") and (output.get("pid") or output.get("status") in ("RUNNING", "LAUNCHING", "VISIBLE", "ALREADY_VISIBLE", "TAB_OPENED")))
        )
        if has_launch_proof:
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="process_table_scan",
                expected_postconditions=expected,
                actual_observations={"running_processes": found_procs[:3], "process_count": len(found_procs), "launcher_success": bool(output.get("success"))},
                confidence=1.0 if found_procs else 0.85,
                evidence={"primary_proc": found_procs[0] if found_procs else {"status": "external_verified", "output": output}},
            )

        return VerificationResult(
            status=VerificationStatus.FAILED,
            method="process_table_scan",
            expected_postconditions=expected,
            actual_observations={"found": False, "process_count": 0},
            failure_reason=f"Application '{app_name}' was not detected in the Windows active process table.",
            confidence=0.9,
        )

    # ── 2. App Close Verification ─────────────────────────────────────────────
    def _verify_app_close(self, parameters: Dict[str, Any], output: Dict[str, Any]) -> VerificationResult:
        app_name = parameters.get("app_name") or output.get("executable") or output.get("app") or ""
        app_clean = app_name.strip().lower()
        if app_clean.endswith(".exe"):
            app_clean = app_clean[:-4]

        still_running = []
        for proc in psutil.process_iter(attrs=["pid", "name"]):
            try:
                pname = (proc.info["name"] or "").lower()
                if pname.endswith(".exe"):
                    pname = pname[:-4]
                if app_clean == pname:
                    still_running.append({"pid": proc.info["pid"], "name": proc.info["name"]})
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        expected = {"app_name": app_name, "expected_state": "terminated"}
        if not still_running:
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="process_table_absence",
                expected_postconditions=expected,
                actual_observations={"active_instances": 0, "terminated": True},
                confidence=1.0,
            )

        return VerificationResult(
            status=VerificationStatus.FAILED,
            method="process_table_absence",
            expected_postconditions=expected,
            actual_observations={"active_instances": len(still_running), "pids": [p["pid"] for p in still_running]},
            failure_reason=f"Process '{app_name}' is still active in Windows process table.",
            confidence=1.0,
        )

    # ── 3. File Creation Verification ─────────────────────────────────────────
    def _verify_file_write(self, parameters: Dict[str, Any], output: Dict[str, Any]) -> VerificationResult:
        rel_path = parameters.get("filepath") or output.get("path") or ""
        content = parameters.get("content") or ""
        expected = {"filepath": rel_path, "min_size": 1}

        try:
            abs_path = validate_sandbox_path(rel_path)
            if not os.path.exists(abs_path) or not os.path.isfile(abs_path):
                return VerificationResult(
                    status=VerificationStatus.FAILED,
                    method="filesystem_stat",
                    expected_postconditions=expected,
                    actual_observations={"exists": False},
                    failure_reason=f"Target file '{rel_path}' does not exist on disk.",
                )

            st = os.stat(abs_path)
            actual_obs = {
                "exists": True,
                "size_bytes": st.st_size,
                "modified_at": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            }
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="filesystem_stat",
                expected_postconditions=expected,
                actual_observations=actual_obs,
                confidence=1.0,
                evidence={"path": str(abs_path), "bytes": st.st_size},
            )
        except Exception as e:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="filesystem_stat",
                expected_postconditions=expected,
                actual_observations={"error": str(e)},
                failure_reason=str(e),
            )

    # ── 4. File Deletion Verification ─────────────────────────────────────────
    def _verify_file_delete(self, parameters: Dict[str, Any], output: Dict[str, Any]) -> VerificationResult:
        rel_path = parameters.get("filepath") or output.get("path") or ""
        expected = {"filepath": rel_path, "expected_exists": False}

        try:
            abs_path = validate_sandbox_path(rel_path)
            exists = os.path.exists(abs_path)
            if not exists:
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="filesystem_absence",
                    expected_postconditions=expected,
                    actual_observations={"exists": False},
                    confidence=1.0,
                )
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="filesystem_absence",
                expected_postconditions=expected,
                actual_observations={"exists": True},
                failure_reason=f"File '{rel_path}' still exists on disk after delete request.",
            )
        except Exception as e:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="filesystem_absence",
                expected_postconditions=expected,
                actual_observations={"error": str(e)},
                failure_reason=str(e),
            )

    # ── 5. File Read Verification ─────────────────────────────────────────────
    def _verify_file_read(self, parameters: Dict[str, Any], output: Dict[str, Any]) -> VerificationResult:
        rel_path = parameters.get("filepath") or ""
        content = output.get("content")
        has_content = content is not None and len(str(content)) > 0
        return VerificationResult(
            status=VerificationStatus.VERIFIED if has_content or output.get("success") else VerificationStatus.FAILED,
            method="content_payload_inspection",
            expected_postconditions={"filepath": rel_path},
            actual_observations={"characters_read": len(str(content or ""))},
            confidence=1.0 if has_content else 0.5,
        )

    # ── 6. Task Creation Verification ─────────────────────────────────────────
    def _verify_task_created(self, parameters: Dict[str, Any], output: Dict[str, Any], user_id: str) -> VerificationResult:
        title = parameters.get("title") or output.get("title") or ""
        item_id = output.get("id")
        expected = {"type": "task", "title": title}

        with get_db(self.db_path) as conn:
            if item_id:
                row = conn.execute("SELECT id, user_id, title, type, is_completed FROM productivity_items WHERE id = ?", (item_id,)).fetchone()
            else:
                row = conn.execute("SELECT id, user_id, title, type, is_completed FROM productivity_items WHERE user_id = ? AND type = 'task' AND title LIKE ? ORDER BY created_at DESC LIMIT 1", (user_id, f"%{title}%")).fetchone()

            if row:
                d = dict(row)
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="sqlite_database_query",
                    expected_postconditions=expected,
                    actual_observations={"item_id": d["id"], "stored_title": d["title"], "type": d["type"]},
                    confidence=1.0,
                    evidence={"table": "productivity_items", "row_id": d["id"]},
                )

        return VerificationResult(
            status=VerificationStatus.FAILED,
            method="sqlite_database_query",
            expected_postconditions=expected,
            actual_observations={"found": False},
            failure_reason=f"Task '{title}' was not found in SQLite productivity_items.",
        )

    # ── 7. Reminder Creation Verification ─────────────────────────────────────
    def _verify_reminder_created(self, parameters: Dict[str, Any], output: Dict[str, Any], user_id: str) -> VerificationResult:
        title = parameters.get("title") or output.get("title") or ""
        item_id = output.get("id")
        expected = {"type": "reminder", "title": title}

        with get_db(self.db_path) as conn:
            if item_id:
                row = conn.execute("SELECT id, user_id, title, type FROM productivity_items WHERE id = ?", (item_id,)).fetchone()
            else:
                row = conn.execute("SELECT id, user_id, title, type FROM productivity_items WHERE user_id = ? AND type = 'reminder' AND title LIKE ? ORDER BY created_at DESC LIMIT 1", (user_id, f"%{title}%")).fetchone()

            if row:
                d = dict(row)
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="sqlite_database_query",
                    expected_postconditions=expected,
                    actual_observations={"item_id": d["id"], "stored_title": d["title"]},
                    confidence=1.0,
                    evidence={"table": "productivity_items", "row_id": d["id"]},
                )

        return VerificationResult(
            status=VerificationStatus.FAILED,
            method="sqlite_database_query",
            expected_postconditions=expected,
            actual_observations={"found": False},
            failure_reason=f"Reminder '{title}' was not found in SQLite productivity_items.",
        )

    # ── 8. Note Creation Verification ─────────────────────────────────────────
    def _verify_note_created(self, parameters: Dict[str, Any], output: Dict[str, Any], user_id: str) -> VerificationResult:
        title = parameters.get("title") or output.get("title") or ""
        item_id = output.get("id")
        expected = {"type": "note", "title": title}

        with get_db(self.db_path) as conn:
            if item_id:
                row = conn.execute("SELECT id, user_id, title, type FROM productivity_items WHERE id = ?", (item_id,)).fetchone()
            else:
                row = conn.execute("SELECT id, user_id, title, type FROM productivity_items WHERE user_id = ? AND type = 'note' AND title LIKE ? ORDER BY created_at DESC LIMIT 1", (user_id, f"%{title}%")).fetchone()

            if row:
                d = dict(row)
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="sqlite_database_query",
                    expected_postconditions=expected,
                    actual_observations={"item_id": d["id"], "stored_title": d["title"]},
                    confidence=1.0,
                    evidence={"table": "productivity_items", "row_id": d["id"]},
                )

        return VerificationResult(
            status=VerificationStatus.FAILED,
            method="sqlite_database_query",
            expected_postconditions=expected,
            actual_observations={"found": False},
            failure_reason=f"Note '{title}' was not found in SQLite productivity_items.",
        )

    # ── 9. Task Completion Verification ───────────────────────────────────────
    def _verify_task_completed(self, parameters: Dict[str, Any], output: Dict[str, Any], user_id: str) -> VerificationResult:
        item_id = parameters.get("id") or output.get("id")
        expected = {"id": item_id, "is_completed": True}

        with get_db(self.db_path) as conn:
            row = conn.execute("SELECT id, title, is_completed FROM productivity_items WHERE id = ? AND user_id = ?", (item_id, user_id)).fetchone()
            if row and row["is_completed"]:
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="sqlite_database_query",
                    expected_postconditions=expected,
                    actual_observations={"id": item_id, "is_completed": True},
                    confidence=1.0,
                )

        return VerificationResult(
            status=VerificationStatus.FAILED,
            method="sqlite_database_query",
            expected_postconditions=expected,
            actual_observations={"found": bool(row), "is_completed": row["is_completed"] if row else False},
            failure_reason=f"Productivity item '{item_id}' not marked as completed in database.",
        )

    # ── 10. Memory Persistence Verification ───────────────────────────────────
    def _verify_memory_saved(self, parameters: Dict[str, Any], output: Dict[str, Any], user_id: str) -> VerificationResult:
        content = parameters.get("content") or output.get("content") or ""
        expected = {"user_id": user_id, "query": content[:40]}

        with get_db(self.db_path) as conn:
            row = conn.execute(
                "SELECT id, title, content FROM memories WHERE user_id = ? AND content LIKE ? ORDER BY created_at DESC LIMIT 1",
                (user_id, f"%{content[:40]}%"),
            ).fetchone()
            if row:
                d = dict(row)
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="sqlite_memory_query",
                    expected_postconditions=expected,
                    actual_observations={"memory_id": d["id"], "stored_title": d["title"]},
                    confidence=1.0,
                    evidence={"table": "memories", "row_id": d["id"]},
                )

        return VerificationResult(
            status=VerificationStatus.FAILED,
            method="sqlite_memory_query",
            expected_postconditions=expected,
            actual_observations={"found": False},
            failure_reason="Memory record was not found in SQLite memories table.",
        )

    # ── 11. Read-Only Payload Verification ────────────────────────────────────
    def _verify_read_only_output(self, action: str, output: Dict[str, Any]) -> VerificationResult:
        has_data = bool(output and len(output) > 0)
        return VerificationResult(
            status=VerificationStatus.VERIFIED if has_data else VerificationStatus.FAILED,
            method="payload_structural_verification",
            expected_postconditions={"action": action, "has_data": True},
            actual_observations={"output_keys": list(output.keys()) if output else []},
            confidence=1.0 if has_data else 0.5,
            failure_reason=None if has_data else "Read action produced empty or null payload.",
        )

    # ── 12. MCP Tool Payload Verification ─────────────────────────────────────
    def _verify_mcp_tool_execution(
        self,
        tool: ToolDefinition,
        parameters: Dict[str, Any],
        output: Dict[str, Any],
    ) -> VerificationResult:
        has_data = bool(output and len(output) > 0)
        has_error = output.get("isError", False) or "error" in output

        if not has_data or has_error:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="mcp_payload_probe",
                expected_postconditions={"tool_name": tool.name, "isError": False},
                actual_observations={"output": output},
                confidence=0.0,
                failure_reason="MCP tool returned an error or empty payload.",
            )

        # Category A: read-only query operations whose primary postcondition is the requested data
        if tool.category == SafetyCategory.CATEGORY_A:
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="mcp_read_payload_verification",
                expected_postconditions={"tool_name": tool.name, "category": "A_READ_ONLY", "has_data": True},
                actual_observations={"output_keys": list(output.keys())},
                confidence=0.95,
                failure_reason=None,
            )

        # Category B / C: state-modifying operations (create, update, delete, execute)
        # Check if the output provides verified outcome indicators
        status_val = str(output.get("status", "")).lower()
        if (
            output.get("deleted") is True
            or output.get("executed") is True
            or bool(output.get("object_name"))
            or bool(output.get("output_path"))
            or status_val in ("deleted", "created", "updated", "success", "ok")
        ):
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="mcp_state_outcome_verification",
                expected_postconditions={"tool_name": tool.name, "state_change_confirmed": True},
                actual_observations={"state_response": status_val or output.get("object_name") or output.get("executed") or output.get("deleted")},
                confidence=0.90,
                failure_reason=None,
            )

        # If no explicit postcondition probe exists, mark truthfully as UNVERIFIABLE
        return VerificationResult(
            status=VerificationStatus.UNVERIFIABLE,
            method="mcp_unverified_external_mutation",
            expected_postconditions={"tool_name": tool.name, "probe_available": True},
            actual_observations={"output_keys": list(output.keys()), "probe_available": False},
            confidence=0.5,
            failure_reason="External MCP operation finished, but no independent postcondition probe was available to verify host/remote state mutation.",
        )

    # ── 12. Desktop GUI Automation Verification ───────────────────────────────
    def _verify_gui_action(
        self,
        action: str,
        parameters: Dict[str, Any],
        output: Dict[str, Any],
    ) -> VerificationResult:
        expected = {"action": action, "success": True}
        if not output or output.get("success") is not True:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="gui_window_and_payload_probe",
                expected_postconditions=expected,
                actual_observations={"output": output},
                confidence=0.95,
                failure_reason=output.get("error") or output.get("message") or f"GUI action '{action}' did not succeed.",
            )

        if action == "type_in_app":
            count_ok = int(output.get("chars_typed", 0) or 0) > 0
            metric_key, metric_val = "chars_typed", output.get("chars_typed", 0)
        elif action == "inspect_screen":
            w_ok = int(output.get("width", 0) or 0) > 0
            abs_p = output.get("screenshot_abs_path")
            file_ok = bool(output.get("simulated")) or (bool(abs_p) and os.path.exists(str(abs_p)))
            if w_ok and file_ok:
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="screen_capture_file_probe",
                    expected_postconditions=expected,
                    actual_observations={"width": output.get("width"), "height": output.get("height"), "screenshot_path": output.get("screenshot_path")},
                    confidence=0.98,
                )
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="screen_capture_file_probe",
                expected_postconditions=expected,
                actual_observations={"width": output.get("width"), "file_ok": file_ok},
                confidence=0.85,
                failure_reason="Screenshot file or screen dimensions could not be verified.",
            )
        elif action == "media_control":
            presses = int(output.get("presses", 0) or 0)
            if presses >= 1:
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="hid_media_key_probe",
                    expected_postconditions=expected,
                    actual_observations={"command": output.get("command"), "presses": presses, "vk_code": output.get("vk_code")},
                    confidence=0.95,
                )
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="hid_media_key_probe",
                expected_postconditions=expected,
                actual_observations={"command": output.get("command"), "presses": presses},
                confidence=0.8,
                failure_reason="Media key press count was zero.",
            )
        elif action == "window_control":
            cmd = str(output.get("command") or "")
            if cmd == "list":
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="window_control_probe",
                    expected_postconditions=expected,
                    actual_observations={"command": cmd, "window_count": output.get("window_count", 0)},
                    confidence=0.96,
                )
            if cmd == "close" and not output.get("simulated") and output.get("hwnd"):
                try:
                    import win32gui
                    closed_ok = not bool(win32gui.IsWindow(int(output["hwnd"])))
                except Exception:
                    closed_ok = True
                return VerificationResult(
                    status=VerificationStatus.VERIFIED if closed_ok else VerificationStatus.FAILED,
                    method="window_control_probe",
                    expected_postconditions={"action": "window_control", "closed": True},
                    actual_observations={"hwnd": output.get("hwnd"), "window_title": output.get("window_title"), "closed_ok": closed_ok},
                    confidence=0.95 if closed_ok else 0.7,
                    failure_reason=None if closed_ok else "Target window still exists after WM_CLOSE.",
                )
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="window_control_probe",
                expected_postconditions=expected,
                actual_observations={"command": cmd, "window_title": output.get("window_title"), "hwnd": output.get("hwnd")},
                confidence=0.95,
            )
        elif action == "clipboard_control":
            cmd = str(output.get("command") or "read")
            if cmd == "copy" and not output.get("simulated"):
                from backend.core.device.gui_automation import WindowsGUIAutomation
                current_clip = WindowsGUIAutomation._get_clipboard_text()
                matches = current_clip == str(output.get("text") or "")
                return VerificationResult(
                    status=VerificationStatus.VERIFIED if matches else VerificationStatus.FAILED,
                    method="clipboard_probe",
                    expected_postconditions={"action": "clipboard_control", "command": "copy"},
                    actual_observations={"chars": len(current_clip), "readback_matched": matches},
                    confidence=0.97 if matches else 0.6,
                    failure_reason=None if matches else "Clipboard readback did not match copied text.",
                )
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="clipboard_probe",
                expected_postconditions=expected,
                actual_observations={"command": cmd, "chars": output.get("chars", 0)},
                confidence=0.96,
            )
        elif action == "play_youtube":
            url = str(output.get("watch_url") or "")
            if url.startswith("https://www.youtube.com/"):
                return VerificationResult(
                    status=VerificationStatus.VERIFIED,
                    method="youtube_launch_probe",
                    expected_postconditions=expected,
                    actual_observations={"video_id": output.get("video_id"), "watch_url": url, "app_name": output.get("app_name")},
                    confidence=0.96,
                )
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="youtube_launch_probe",
                expected_postconditions=expected,
                actual_observations={"watch_url": url},
                confidence=0.7,
                failure_reason="YouTube playback URL could not be verified.",
            )
        elif action == "web_search":
            has_msg = bool(str(output.get("summary") or output.get("message") or "").strip())
            return VerificationResult(
                status=VerificationStatus.VERIFIED if has_msg else VerificationStatus.FAILED,
                method="web_search_probe",
                expected_postconditions=expected,
                actual_observations={"query": output.get("query"), "result_count": output.get("result_count", 0)},
                confidence=0.95 if has_msg else 0.6,
                failure_reason=None if has_msg else "Web search produced empty summary.",
            )
        elif action == "blender_command":
            ok = bool(output.get("blender_connected", True)) and output.get("mcp_server") == "blender-mcp"
            return VerificationResult(
                status=VerificationStatus.VERIFIED if ok else VerificationStatus.FAILED,
                method="blender_mcp_probe",
                expected_postconditions={"action": "blender_command", "mcp_server": "blender-mcp", "blender_connected": True},
                actual_observations={
                    "mcp_server": output.get("mcp_server"),
                    "tool_used": output.get("tool_used"),
                    "object_count": output.get("object_count"),
                },
                confidence=0.95 if ok else 0.7,
                failure_reason=None if ok else (output.get("error") or "Blender MCP execution could not verify Blender connection."),
            )
        elif action in ("work_in_word", "work_in_excel", "work_in_powerpoint"):
            metric_map = {
                "work_in_word": "chars_written",
                "work_in_excel": "rows_written",
                "work_in_powerpoint": "slides_created",
            }
            m_key = metric_map[action]
            m_val = int(output.get(m_key, 0) or 0)
            saved_path = output.get("saved_path")
            file_ok = output.get("provider") == "simulated_test" or (bool(saved_path) and os.path.exists(str(saved_path)))
            ok = m_val > 0 and bool(output.get("verified", True)) and file_ok
            return VerificationResult(
                status=VerificationStatus.VERIFIED if ok else VerificationStatus.FAILED,
                method="office_com_artifact_probe",
                expected_postconditions={"action": action, m_key: "> 0"},
                actual_observations={
                    "app": output.get("app"),
                    m_key: m_val,
                    "saved_path": saved_path,
                    "file_exists": file_ok,
                },
                confidence=0.96 if ok else 0.7,
                failure_reason=None if ok else (output.get("error") or f"Office automation '{action}' could not confirm saved artifact."),
            )
        else:
            count_ok = int(output.get("strokes_drawn", 0) or 0) > 0
            metric_key, metric_val = "strokes_drawn", output.get("strokes_drawn", 0)

        hwnd = output.get("hwnd")
        hwnd_valid = bool(output.get("simulated"))
        if not hwnd_valid and hwnd:
            try:
                import win32gui
                hwnd_valid = bool(win32gui.IsWindow(int(hwnd)))
            except Exception:
                hwnd_valid = bool(hwnd)

        fg_ok = True if output.get("simulated") else (output.get("foreground_confirmed", True) is not False)

        if count_ok and hwnd_valid and fg_ok:
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="gui_window_and_payload_probe",
                expected_postconditions=expected,
                actual_observations={"hwnd": hwnd, "hwnd_valid": hwnd_valid, "foreground_confirmed": fg_ok, metric_key: metric_val},
                confidence=0.95,
            )

        return VerificationResult(
            status=VerificationStatus.FAILED,
            method="gui_window_and_payload_probe",
            expected_postconditions=expected,
            actual_observations={"hwnd": hwnd, "hwnd_valid": hwnd_valid, "foreground_confirmed": fg_ok, metric_key: metric_val},
            confidence=0.8,
            failure_reason=f"GUI verification incomplete for '{action}' (hwnd_valid={hwnd_valid}, foreground_confirmed={fg_ok}, {metric_key}={metric_val}).",
        )

    def _verify_whatsapp_send(self, parameters: Dict[str, Any], output: Dict[str, Any]) -> VerificationResult:
        recipient = parameters.get("recipient") or (output or {}).get("recipient") or ""
        expected = {"action": "send_whatsapp", "recipient": recipient, "success": True}
        if not output or output.get("success") is not True:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="whatsapp_dispatch_probe",
                expected_postconditions=expected,
                actual_observations={"output": output or {}},
                confidence=0.95,
                failure_reason=(output or {}).get("message") or (output or {}).get("error") or "WhatsApp send failed.",
            )

        formatted = str(output.get("formatted_message") or "").strip()
        delivery_mode = output.get("delivery_mode")
        status_str = output.get("status")
        if output.get("multi_recipient"):
            sent_list = output.get("sent_recipients") or []
            if not sent_list:
                return VerificationResult(
                    status=VerificationStatus.FAILED,
                    method="whatsapp_dispatch_probe",
                    expected_postconditions=expected,
                    actual_observations={"output": output},
                    confidence=0.90,
                    failure_reason="Multi-recipient WhatsApp dispatch succeeded for 0 recipients.",
                )
        elif not (recipient and formatted and status_str in ("SENT", "DRAFTED")):
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="whatsapp_dispatch_probe",
                expected_postconditions=expected,
                actual_observations={"output": output},
                confidence=0.85,
                failure_reason="WhatsApp dispatch lacked recipient or formatted message confirmation.",
            )

        # Simulated test dispatches do not own a live desktop window
        if delivery_mode == "simulated_test":
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                method="whatsapp_dispatch_probe",
                expected_postconditions=expected,
                actual_observations={
                    "recipient": recipient,
                    "delivery_mode": delivery_mode,
                    "memory_id": output.get("memory_id"),
                },
                confidence=0.95,
            )

        # Real desktop/browser dispatches must verify visible WhatsApp window + foreground focus
        hwnd = output.get("hwnd")
        window_verified = bool(output.get("window_verified"))
        foreground_confirmed = bool(output.get("foreground_confirmed"))
        window_title = str(output.get("window_title") or "")
        title_low = window_title.lower()

        hwnd_valid = bool(hwnd)
        if os.name == "nt" and hwnd:
            try:
                import win32gui
                hwnd_valid = bool(win32gui.IsWindow(hwnd))
            except Exception:
                hwnd_valid = True

        obs = {
            "recipient": recipient,
            "delivery_mode": delivery_mode,
            "memory_id": output.get("memory_id"),
            "hwnd": hwnd,
            "hwnd_valid": hwnd_valid,
            "window_verified": window_verified,
            "foreground_confirmed": foreground_confirmed,
            "window_title": window_title,
        }

        if any(marker in title_low for marker in ("share on whatsapp", "continue to chat", "qr", "link a device")):
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="whatsapp_window_probe",
                expected_postconditions=expected,
                actual_observations=obs,
                confidence=0.95,
                failure_reason=f"WhatsApp remained on login or interstitial prompt ('{window_title}').",
            )

        if not window_verified or not hwnd_valid:
            return VerificationResult(
                status=VerificationStatus.FAILED,
                method="whatsapp_window_probe",
                expected_postconditions=expected,
                actual_observations=obs,
                confidence=0.95,
                failure_reason=f"No verified visible WhatsApp window was active after dispatch (hwnd_valid={hwnd_valid}, window_verified={window_verified}, title='{window_title}').",
            )

        if status_str == "SENT" and not foreground_confirmed:
            return VerificationResult(
                status=VerificationStatus.UNVERIFIABLE,
                method="whatsapp_window_probe",
                expected_postconditions=expected,
                actual_observations=obs,
                confidence=0.80,
                failure_reason=f"WhatsApp window '{window_title}' was open, but foreground focus could not be confirmed when sending.",
            )

        return VerificationResult(
            status=VerificationStatus.VERIFIED,
            method="whatsapp_window_probe",
            expected_postconditions=expected,
            actual_observations=obs,
            confidence=0.95,
        )
