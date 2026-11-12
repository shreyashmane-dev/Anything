"""
FUSION-AI — Centralized Natural Response Generation & Context Resolution
Produces short, natural, accurate, and human-friendly assistant responses
across all FUSION-AI specialists, tools, and multi-step workflows.

Design Philosophy:
- Natural assistant responses ("Notepad launched.", "Chrome opened.", "Chrome closed.")
- Eliminates technical jargon (HWNDs, PIDs, DAG step numbers, diagnostic reports).
- Strictly truthful: accurately differentiates success, already-open, not found, failed,
  unconfirmed window, and partial multi-step task completion.
- Context resolution: resolves pronouns ("close it", "open that app", "delete the file")
  from recent conversation context.
- Multilingual: Native support for English, Marathi, and Hindi.
"""

from typing import Any, Dict, List, Optional
import os
import re

LANG_EN = "en"
LANG_MR = "mr"
LANG_HI = "hi"

# Canonical app display names
APP_DISPLAY_NAMES = {
    "chrome": "Chrome",
    "google chrome": "Chrome",
    "notepad": "Notepad",
    "calculator": "Calculator",
    "calc": "Calculator",
    "file explorer": "File Explorer",
    "explorer": "File Explorer",
    "code": "Visual Studio Code",
    "vs code": "Visual Studio Code",
    "visual studio code": "Visual Studio Code",
    "task manager": "Task Manager",
    "taskmgr": "Task Manager",
    "settings": "Settings",
    "windows settings": "Settings",
    "paint": "Paint",
}


def clean_app_name(raw_name: str) -> str:
    """Returns a natural, clean user-friendly application name."""
    if not raw_name:
        return "Application"
    clean = raw_name.strip()
    clean_lower = clean.lower().replace(".exe", "")
    if clean_lower in APP_DISPLAY_NAMES:
        return APP_DISPLAY_NAMES[clean_lower]
    if clean.lower().endswith(".exe"):
        clean = clean[:-4]
    return clean.capitalize()


class NaturalResponseFormatter:
    """Centralized response generator producing concise, natural, and truthful messages."""

    @staticmethod
    def format_app_launch(
        app_name: str,
        status: str,
        error: Optional[str] = None,
        candidates: Optional[List[str]] = None,
        language: str = LANG_EN,
    ) -> str:
        """Formats an application launch result into a concise natural response."""
        name = clean_app_name(app_name)
        status_upper = (status or "").upper()

        # 1. English
        if language == LANG_EN:
            if status_upper in ("VISIBLE", "LAUNCHING", "RUNNING"):
                if name.lower() in ("notepad", "script", "terminal"):
                    return f"{name} launched."
                return f"{name} opened."

            elif status_upper == "ALREADY_VISIBLE":
                return f"{name} is already open."

            elif status_upper == "NOT_INSTALLED":
                return f"I couldn't find {name}."

            elif status_upper == "AMBIGUOUS":
                if candidates:
                    cand_str = ", ".join(f"'{c}'" for c in candidates[:3])
                    return f"Which application did you mean ({cand_str})?"
                return f"I found multiple applications matching '{name}'. Which one would you like to open?"

            elif status_upper == "WINDOW_NOT_FOUND":
                return f"{name} started, but I couldn't confirm that it opened."

            elif status_upper == "ACTIVATION_BLOCKED":
                return f"{name} is running, but Windows blocked bringing it to the foreground."

            elif status_upper == "FAILED":
                err_clean = (error or "").replace("EXIT_CODE_", "exit code ")
                if err_clean and err_clean != "None":
                    return f"I couldn't open {name}. ({err_clean})"
                return f"I couldn't open {name}."

            return f"{name} opened."

        # 2. Marathi
        elif language == LANG_MR:
            mr_name = "नोटपॅड" if name.lower() in ("notepad", "नोंदवही") else ("कॅल्क्युलेटर" if name.lower() in ("calculator", "calc") else name)
            if status_upper in ("VISIBLE", "LAUNCHING", "RUNNING"):
                if mr_name == "कॅल्क्युलेटर":
                    return "कॅल्क्युलेटर उघडत आहे."
                return f"{mr_name} उघडले."
            elif status_upper == "ALREADY_VISIBLE":
                return f"{mr_name} आधीच उघडलेले आहे."
            elif status_upper == "NOT_INSTALLED":
                return f"मला {mr_name} सापडले नाही."
            elif status_upper == "AMBIGUOUS":
                return f"मला अनेक ॲप्स सापडले. तुम्हाला कोणते {mr_name} उघडायचे आहे?"
            elif status_upper == "WINDOW_NOT_FOUND":
                return f"{mr_name} सुरू झाले, पण विंडो दिसली नाही."
            elif status_upper == "FAILED":
                return f"मी {mr_name} उघडू शकलो नाही."
            return f"{mr_name} उघडले."

        # 3. Hindi
        else:
            if status_upper in ("VISIBLE", "LAUNCHING", "RUNNING"):
                if name.lower() in ("notepad", "script"):
                    return f"{name} शुरू किया।"
                return f"{name} खोला।"
            elif status_upper == "ALREADY_VISIBLE":
                return f"{name} पहले से खुला हुआ है।"
            elif status_upper == "NOT_INSTALLED":
                return f"मुझे {name} नहीं मिला।"
            elif status_upper == "AMBIGUOUS":
                return f"मुझे कई ऐप मिले। आप कौन सा {name} खोलना चाहते हैं?"
            elif status_upper == "WINDOW_NOT_FOUND":
                return f"{name} शुरू हुआ, लेकिन विंडो नहीं दिखाई दी।"
            elif status_upper == "FAILED":
                return f"मैं {name} नहीं खोल सका।"
            return f"{name} खोला।"

    @staticmethod
    def format_app_close(
        app_name: str,
        success: bool,
        error: Optional[str] = None,
        language: str = LANG_EN,
    ) -> str:
        name = clean_app_name(app_name)

        if language == LANG_EN:
            if success:
                return f"{name} closed."
            return f"{name} isn't currently open."

        elif language == LANG_MR:
            if success:
                return f"{name} बंद केले."
            return f"{name} सध्या उघडे नाही."

        else:
            if success:
                return f"{name} बंद कर दिया।"
            return f"{name} अभी खुला नहीं है।"

    @staticmethod
    def format_file_operation(
        action: str,
        filepath: str,
        success: bool,
        error: Optional[str] = None,
        content: Optional[str] = None,
        language: str = LANG_EN,
    ) -> str:
        filename = os.path.basename(filepath) if filepath else "file"

        if language == LANG_EN:
            if action in ("write_file", "save_file"):
                if success:
                    return f"Created {filename}."
                return f"I couldn't create {filename}: {error or 'access denied'}."

            elif action in ("read_file", "view_file"):
                if success:
                    if content and len(content.strip()) < 200:
                        return content.strip()
                    return f"Read {filename}."
                return f"I couldn't find {filename}."

            elif action in ("delete_file", "remove_file"):
                if success:
                    return f"Deleted {filename}."
                return f"I couldn't delete {filename}."

            return f"Processed {filename}."

        elif language == LANG_MR:
            if action in ("write_file", "save_file"):
                return f"{filename} तयार केली." if success else f"{filename} तयार करता आली नाही."
            elif action in ("read_file", "view_file"):
                return f"{filename} वाचली." if success else f"{filename} सापडली नाही."
            elif action in ("delete_file", "remove_file"):
                return f"{filename} हटवली." if success else f"{filename} हटवता आली नाही."
            return f"{filename} प्रक्रिया केली."

        else:
            if action in ("write_file", "save_file"):
                return f"{filename} बना दी।" if success else f"{filename} नहीं बनाई जा सकी।"
            elif action in ("read_file", "view_file"):
                return f"{filename} पढ़ी।" if success else f"{filename} नहीं मिली।"
            elif action in ("delete_file", "remove_file"):
                return f"{filename} हटा दी।" if success else f"{filename} नहीं हटाई जा सकी।"
            return f"{filename} प्रोसेस की।"

    @staticmethod
    def format_productivity(
        action: str,
        title: str,
        success: bool,
        extra: Optional[Dict[str, Any]] = None,
        language: str = LANG_EN,
    ) -> str:
        extra = extra or {}
        due_at = extra.get("due_at") or extra.get("due_time") or ""

        if language == LANG_EN:
            if action == "create_task":
                if success:
                    return f"Task created: {title}." if title else "Task added."
                return "I couldn't add that task."
            elif action == "create_reminder":
                if success:
                    readable_due = ""
                    if due_at:
                        readable_due = str(due_at)
                        try:
                            from datetime import datetime
                            from backend.core.scheduling.recurrence import get_zone_info, parse_iso_datetime
                            import os, time

                            tz_name = extra.get("timezone")
                            if not tz_name or tz_name == "UTC":
                                env_tz = os.environ.get("TZ") or os.environ.get("USER_TIMEZONE")
                                if env_tz:
                                    tz_name = env_tz
                                elif hasattr(time, "tzname") and time.tzname and time.tzname[0] in ("India Standard Time", "IST"):
                                    tz_name = "Asia/Kolkata"
                                else:
                                    tz_name = "UTC"
                            dt = parse_iso_datetime(str(due_at), tz_name).astimezone(get_zone_info(tz_name))
                            now_local = datetime.now(get_zone_info(tz_name))
                            time_str = dt.strftime("%I:%M %p").lstrip("0")
                            if dt.date() == now_local.date():
                                readable_due = f"{time_str} today"
                            else:
                                readable_due = f"{dt.strftime('%b %d')} at {time_str}"
                        except Exception:
                            pass
                    title_part = f" to '{title}'" if title and title != "Scheduled Reminder" else ""
                    if readable_due:
                        return f"Reminder set{title_part} for {readable_due}."
                    return f"Reminder set{title_part}."
                return "I couldn't set that reminder."
            elif action == "create_note":
                if success:
                    return f"Note saved: {title}." if title else "Note saved."
                return "I couldn't save that note."
            elif action == "complete_task":
                return "Task completed." if success else "I couldn't find that task to complete."
            return "Productivity item updated."

        elif language == LANG_MR:
            if action == "create_task":
                return f"कार्य जोडले: {title}." if success else "कार्य जोडता आले नाही."
            elif action == "create_reminder":
                return "स्मरणपत्र सेट केले." if success else "स्मरणपत्र सेट करता आले नाही."
            elif action == "create_note":
                return f"टीप जतन केली: {title}." if success else "टीप जतन करता आली नाही."
            return "अपडेट केले."

        else:
            if action == "create_task":
                return f"टास्क जोड़ दिया: {title}." if success else "टास्क नहीं जोड़ा जा सका।"
            elif action == "create_reminder":
                return "रिमाइंडर सेट कर दिया।" if success else "रिमाइंडर सेट नहीं हो सका।"
            elif action == "create_note":
                return f"नोट सहेज लिया: {title}." if success else "नोट नहीं सहेजा जा सका।"
            return "अपडेट किया।"

    @staticmethod
    def format_system_telemetry(data: Dict[str, Any], language: str = LANG_EN) -> str:
        cpu = data.get("cpu_percent") or data.get("cpu", 0)
        ram = data.get("memory_percent") or data.get("ram_percent") or data.get("ram", 0)
        disk = data.get("disk_percent") or data.get("disk")
        bat = data.get("battery_percent")
        plugged = data.get("power_plugged")
        active_win = data.get("active_window")

        cpu_str = f"{round(float(cpu))}%" if isinstance(cpu, (int, float)) else str(cpu)
        ram_str = f"{round(float(ram))}%" if isinstance(ram, (int, float)) else str(ram)
        disk_str = f", Disk: {round(float(disk))}%" if disk is not None else ""
        bat_str = ""
        if bat is not None:
            chg = " (Charging)" if plugged else ""
            bat_str = f", Battery: {round(float(bat))}%{chg}"
        win_str = f", Active Window: {active_win}" if active_win else ""

        if language == LANG_MR:
            return f"सिस्टम टेलीमेट्री: CPU: {cpu_str}, RAM: {ram_str}{disk_str}{bat_str}."
        elif language == LANG_HI:
            return f"सिस्टम टेलीमेट्री: CPU: {cpu_str}, RAM: {ram_str}{disk_str}{bat_str}."
        return f"System Telemetry: CPU: {cpu_str}, RAM: {ram_str}{disk_str}{bat_str}{win_str}."

    @staticmethod
    def format_multi_step_summary(
        step_results: List[Dict[str, Any]],
        language: str = LANG_EN,
    ) -> str:
        """Produces a concise summary sentence combining multiple completed actions."""
        if not step_results:
            return "Done."

        # Filter out verification steps
        action_steps = [
            s for s in step_results
            if s.get("specialist") != "QualityVerificationSpecialist"
        ]

        if not action_steps:
            return "Done."

        failures = [s for s in action_steps if not s.get("success")]
        successes = [s for s in action_steps if s.get("success")]

        if not failures:
            # All steps succeeded
            summaries = []
            for s in successes:
                action = s.get("action", "")
                data = s.get("data") or {}
                if action in ("open_app", "launch_application"):
                    app = data.get("name") or data.get("app_id") or "App"
                    verb = "launched" if clean_app_name(app).lower() in ("notepad", "script") else "opened"
                    summaries.append(f"{clean_app_name(app)} {verb}")
                elif action == "open_url":
                    app = clean_app_name(data.get("name") or "Chrome")
                    target = data.get("target") or "page"
                    summaries.append(f"opened {target} in {app}")
                elif action == "close_app":
                    app = data.get("executable") or "App"
                    summaries.append(f"{clean_app_name(app)} closed")
                elif action == "write_file":
                    fn = os.path.basename(data.get("path") or data.get("filepath") or "file")
                    summaries.append(f"{fn} created")
                elif action == "type_in_app":
                    app = clean_app_name(data.get("app_name") or "Notepad")
                    chars = data.get("chars_typed", 0)
                    summaries.append(f"wrote {chars} characters in {app}" if chars else f"typed in {app}")
                elif action == "draw_in_paint":
                    shape = data.get("shape") or "drawing"
                    summaries.append(f"drew a {shape} in Paint")
                elif action == "inspect_screen":
                    summaries.append("inspected your screen")
                elif action == "media_control":
                    cmd_lbl = str(data.get("command") or "media").replace("_", " ")
                    summaries.append(f"executed {cmd_lbl}")
                elif action == "window_control":
                    wcmd = str(data.get("command") or "updated")
                    wtgt = data.get("window_title") or data.get("target") or "window"
                    summaries.append("listed open windows" if wcmd == "list" else f"{wcmd.replace('_', ' ')} {wtgt}")
                elif action == "clipboard_control":
                    ccmd = str(data.get("command") or "read")
                    summaries.append(f"clipboard {ccmd} completed")
                elif action == "play_youtube":
                    summaries.append(f"played '{data.get('video_title') or data.get('query') or 'video'}' on YouTube")
                elif action == "web_search":
                    summaries.append(f"searched web for '{data.get('query') or 'query'}'")
                elif action == "blender_command":
                    cnt = data.get("object_count")
                    summaries.append(f"executed Blender MCP command ({cnt} objects in scene)" if cnt is not None else "executed Blender MCP command")
                elif action == "work_in_word":
                    chars = data.get("chars_written", 0)
                    summaries.append(f"opened Word and wrote {chars} characters" if chars else "opened Word and created document")
                elif action == "work_in_excel":
                    rows_w = data.get("rows_written", 0)
                    summaries.append(f"opened Excel and built {rows_w} rows" if rows_w else "opened Excel and created workbook")
                elif action == "work_in_powerpoint":
                    slides = data.get("slides_created", 0)
                    summaries.append(f"opened PowerPoint and created {slides} slides" if slides else "opened PowerPoint and created presentation")
                elif action in ("send_whatsapp", "send_whatsapp_message"):
                    recipient = data.get("recipient") or "contact"
                    summaries.append(f"sent WhatsApp message to {recipient}")
                elif action == "create_task":
                    summaries.append("task added")
                elif action == "create_reminder":
                    summaries.append("reminder set")
                elif action == "create_note":
                    summaries.append("note saved")

            if len(summaries) == 1:
                return f"{summaries[0].capitalize()}."
            elif len(summaries) == 2:
                return f"{summaries[0].capitalize()} and {summaries[1]}."
            elif len(summaries) > 2:
                return f"{', '.join(summaries[:-1]).capitalize()}, and {summaries[-1]}."
            return "Done."

        else:
            # Partial failure
            succeeded_verbs = []
            for s in successes:
                action = s.get("action", "")
                data = s.get("data") or {}
                if action in ("open_app", "launch_application"):
                    app = data.get("name") or "App"
                    succeeded_verbs.append(f"{clean_app_name(app)} opened")
                elif action == "write_file":
                    fn = os.path.basename(data.get("path") or data.get("filepath") or "file")
                    succeeded_verbs.append(f"{fn} created")
                elif action == "type_in_app":
                    app = clean_app_name(data.get("app_name") or "Notepad")
                    succeeded_verbs.append(f"wrote in {app}")
                elif action == "draw_in_paint":
                    shape = data.get("shape") or "drawing"
                    succeeded_verbs.append(f"drew {shape} in Paint")

            failed_item = failures[0]
            action = failed_item.get("action", "")
            err_msg = failed_item.get("message") or failed_item.get("error") or "error"
            err_clean = re.sub(r"^(?:Step \d+ failed:\s*|Application '|' exited immediately.*)", "", err_msg).strip()

            if succeeded_verbs:
                succ_str = " and ".join(succeeded_verbs)
                return f"{succ_str.capitalize()}, but {action.replace('_', ' ')} could not be completed: {err_clean}."
            return f"I couldn't complete {action.replace('_', ' ')}: {err_clean}."

    @staticmethod
    def format_task_response(
        goal: str,
        steps: List[Dict[str, Any]],
        step_results: List[Dict[str, Any]],
        task_status: str,
        language: str = LANG_EN,
        model_reply: Optional[str] = None,
        error: Optional[str] = None,
    ) -> str:
        """Central entry point formatting the entire task execution into a clean user response."""
        if task_status == "blocked":
            return "Operation halted: Emergency Stop Interlock is currently active."
        elif task_status == "cancelled":
            return "Task cancelled by Emergency Stop."
        elif task_status == "pending_confirmation":
            return model_reply or "This action requires confirmation."

        action_steps = [s for s in step_results if s.get("specialist") != "QualityVerificationSpecialist"]

        # Failure state
        if task_status == "failed":
            if action_steps:
                failed_step = next((s for s in action_steps if not s.get("success")), action_steps[-1])
                action = failed_step.get("action", "")
                params = failed_step.get("parameters", {})
                data = failed_step.get("data") or {}
                step_err = failed_step.get("error") or error

                if action in ("open_app", "launch_application"):
                    app = params.get("app_name") or data.get("name") or goal
                    status = data.get("status") or (step_err if step_err == "NOT_INSTALLED" else "FAILED")
                    candidates = data.get("candidates")
                    return NaturalResponseFormatter.format_app_launch(
                        app, status=status, error=step_err, candidates=candidates, language=language
                    )
                elif action == "open_url":
                    return step_err or failed_step.get("message") or "I couldn't open that link in the browser."
                elif action == "close_app":
                    app = params.get("app_name") or data.get("executable") or goal
                    return NaturalResponseFormatter.format_app_close(app, success=False, error=step_err, language=language)
                elif action in ("write_file", "save_file"):
                    filepath = params.get("filepath") or data.get("path") or ""
                    return NaturalResponseFormatter.format_file_operation(action, filepath, success=False, error=step_err, language=language)

                # If some steps succeeded before failure, format partial summary
                successes = [s for s in action_steps if s.get("success")]
                if successes:
                    return NaturalResponseFormatter.format_multi_step_summary(step_results, language=language)

            clean_err = error or "An error occurred during execution."
            clean_err = re.sub(r"^Step \d+ failed:\s*", "", clean_err).strip()
            return f"I couldn't complete that request: {clean_err}"

        # Completed state
        if not action_steps:
            # Pure conversational query without tool steps
            return model_reply or "Done."

        if len(action_steps) == 1:
            step = action_steps[0]
            action = step.get("action", "")
            params = step.get("parameters", {})
            data = step.get("data") or {}

            if action in ("open_app", "launch_application"):
                app = data.get("name") or params.get("app_name") or goal
                status = data.get("status") or "VISIBLE"
                candidates = data.get("candidates")
                return NaturalResponseFormatter.format_app_launch(
                    app, status=status, candidates=candidates, language=language
                )
            elif action == "open_url":
                app = clean_app_name(data.get("name") or params.get("app_name") or "Chrome")
                target_label = params.get("query") or data.get("target") or params.get("url") or "that page"
                if language == LANG_MR:
                    return f"{app} मध्ये {target_label} उघडले."
                elif language == LANG_HI:
                    return f"{app} में {target_label} खोला।"
                return f"Opened {target_label} in {app}."
            elif action in ("send_whatsapp", "send_whatsapp_message"):
                recipient = data.get("recipient") or params.get("recipient") or "recipient"
                formatted = data.get("formatted_message") or params.get("message") or ""
                if data.get("multi_recipient"):
                    sent_list = data.get("sent_recipients") or []
                    failed_list = data.get("failed_recipients") or []
                    if sent_list and failed_list:
                        return f"Sent WhatsApp message to {', '.join(sent_list)}; failed for {', '.join(failed_list)}."
                    if sent_list:
                        return f"Sent WhatsApp messages to {len(sent_list)} recipients ({', '.join(sent_list)})."
                if language == LANG_MR:
                    return f"WhatsApp वर {recipient} यांना संदेश पाठवला: \"{formatted}\""
                elif language == LANG_HI:
                    return f"WhatsApp पर {recipient} को संदेश भेज दिया गया है: \"{formatted}\""
                return f"Sent WhatsApp message to {recipient}: \"{formatted}\""
            elif action == "close_app":
                app = data.get("executable") or params.get("app_name") or goal
                return NaturalResponseFormatter.format_app_close(app, success=True, language=language)
            elif action == "type_in_app":
                app = clean_app_name(data.get("app_name") or params.get("app_name") or "Notepad")
                chars = data.get("chars_typed", 0)
                return f"Opened {app} and wrote {chars} characters."
            elif action == "draw_in_paint":
                shape = data.get("shape") or params.get("shape") or "house"
                strokes = data.get("strokes_drawn", 0)
                return f"Opened Paint and drew '{shape}' ({strokes} strokes)."
            elif action == "work_in_word":
                chars = data.get("chars_written", 0)
                saved = data.get("saved_path") or ""
                msg = f"I opened Microsoft Word and wrote {chars} characters." if chars else "I opened Microsoft Word and created your document."
                return f"{msg} Saved to {os.path.basename(saved)}." if saved else msg
            elif action == "work_in_excel":
                rows_w = data.get("rows_written", 0)
                cols_w = data.get("columns_written", 0)
                saved = data.get("saved_path") or ""
                msg = (
                    f"I opened Microsoft Excel and populated {rows_w} rows x {cols_w} columns."
                    if rows_w
                    else "I opened Microsoft Excel and created your spreadsheet."
                )
                return f"{msg} Saved to {os.path.basename(saved)}." if saved else msg
            elif action == "work_in_powerpoint":
                slides = data.get("slides_created", 0)
                saved = data.get("saved_path") or ""
                msg = (
                    f"I opened Microsoft PowerPoint and built a {slides}-slide presentation."
                    if slides
                    else "I opened Microsoft PowerPoint and created your presentation."
                )
                return f"{msg} Saved to {os.path.basename(saved)}." if saved else msg
            elif action == "blender_command":
                return step.get("message") or data.get("message") or "Executed Blender 3D command."
            elif action == "inspect_screen":
                return data.get("summary") or step.get("message") or "Screen inspection completed."
            elif action == "media_control":
                return step.get("message") or data.get("message") or "Media control executed."
            elif action == "window_control":
                return step.get("message") or data.get("message") or "Window control executed."
            elif action == "clipboard_control":
                return data.get("summary") or step.get("message") or data.get("message") or "Clipboard operation completed."
            elif action == "play_youtube":
                return step.get("message") or data.get("message") or "Launched YouTube playback."
            elif action == "web_search":
                return data.get("summary") or step.get("message") or data.get("message") or "Web search completed."
            elif action in ("write_file", "save_file"):
                filepath = data.get("path") or params.get("filepath") or ""
                return NaturalResponseFormatter.format_file_operation("write_file", filepath, success=True, language=language)
            elif action == "read_file":
                filepath = data.get("path") or params.get("filepath") or ""
                content = data.get("content")
                return NaturalResponseFormatter.format_file_operation("read_file", filepath, success=True, content=content, language=language)
            elif action == "delete_file":
                filepath = data.get("path") or params.get("filepath") or ""
                return NaturalResponseFormatter.format_file_operation("delete_file", filepath, success=True, language=language)
            elif action in ("create_task", "create_reminder", "create_note", "complete_task"):
                title = data.get("title") or params.get("title") or ""
                return NaturalResponseFormatter.format_productivity(action, title, success=True, extra=data, language=language)
            elif action in ("get_system_telemetry", "get_system_stats"):
                return NaturalResponseFormatter.format_system_telemetry(data, language=language)
            elif action == "list_apps":
                count = data.get("total_count") or data.get("count") or len(data.get("apps", []))
                return f"Retrieved {count} discovered applications."
            elif action == "list_tasks":
                items = data.get("items", [])
                if not items:
                    return "You have no tasks recorded yet."
                titles = ", ".join((i.get("title") or "Untitled") for i in items[:5])
                more = f" (+{len(items) - 5} more)" if len(items) > 5 else ""
                return f"You have {len(items)} task(s): {titles}{more}."
            elif action == "list_reminders":
                items = data.get("reminders") or data.get("items") or []
                if not items:
                    return "You have no active reminders."
                lines = [
                    f"{i.get('title', 'Reminder')}" + (f" ({i.get('due_at')})" if i.get("due_at") else "")
                    for i in items[:5]
                ]
                return f"Upcoming reminders ({len(items)}): " + "; ".join(lines) + "."
            elif action == "list_files":
                items = data.get("items", [])
                if not items:
                    return "Your sandbox files folder is currently empty."
                names = ", ".join(
                    (f"{i.get('name')}/" if i.get("is_dir") else str(i.get("name")))
                    for i in items[:10]
                )
                return f"Found {len(items)} item(s) in workspace: {names}."
            elif action == "search_memory":
                return data.get("summary") or step.get("message") or "Memory search completed."
            elif action == "save_memory":
                content = data.get("content") or params.get("content") or ""
                return f"I'll remember that: {content}" if content else "I'll remember that."
            elif action in ("compare_products", "generate_report"):
                verdict = data.get("verdict") or step.get("message")
                items = data.get("target_items") or []
                if items and verdict:
                    return f"Compared {' vs '.join(items)}: {verdict}"
                return data.get("summary") or verdict or step.get("message") or "Done."
            elif action in ("calculate_math", "math_calculate"):
                return data.get("formatted") or step.get("message") or str(data.get("result"))
            elif action in ("research_topic", "explain_topic"):
                findings = data.get("findings", {})
                return data.get("summary") or findings.get("summary") or findings.get("conclusion") or step.get("message")
            elif action in ("plan_schedule", "study_schedule"):
                return data.get("summary") or step.get("message")
            elif action == "get_daily_briefing":
                items = data.get("items", [])
                count = data.get("count", len(items))
                if count == 0:
                    return "Your agenda is clear for today. No pending tasks or reminders."
                return data.get("summary") or f"You have {count} active agenda item(s)."
            elif action == "coordinate_multi_agent_workflow":
                return data.get("summary") or step.get("message") or "Multi-agent workflow completed."
            else:
                return step.get("message") or model_reply or "Done."

        # Multiple action steps
        return NaturalResponseFormatter.format_multi_step_summary(step_results, language=language)


def resolve_context_references(
    prompt: str,
    conversation_context: Optional[List[Dict[str, str]]] = None,
) -> str:
    """
    Resolves conversational pronouns ('it', 'that app', 'the file', 'that') using recent context.
    For example:
    Context: "Open Chrome" -> "Chrome opened."
    Prompt: "Close it." -> Resolves to "Close Chrome."
    """
    if not prompt or not conversation_context:
        return prompt

    p = prompt.strip()

    # Pattern: "close it", "close that", "close that app", "close the app", "close the application"
    close_it_pattern = re.compile(
        r"^(?:please\s+|can\s+you\s+)?close\s+(?:it|that|this|the\s+app|that\s+app|the\s+application|that\s+application)[\.\!\?]?$",
        re.IGNORECASE,
    )
    if close_it_pattern.match(p):
        target_app = _find_last_referenced_app(conversation_context)
        if target_app:
            return f"Close {target_app}."

    # Pattern: "open it", "open that", "open that app"
    open_it_pattern = re.compile(
        r"^(?:please\s+|can\s+you\s+)?open\s+(?:it|that|this|the\s+app|that\s+app|the\s+application|that\s+application)[\.\!\?]?$",
        re.IGNORECASE,
    )
    if open_it_pattern.match(p):
        target_app = _find_last_referenced_app(conversation_context)
        if target_app:
            return f"Open {target_app}."

    # Pattern: "delete it", "delete that file"
    delete_it_pattern = re.compile(
        r"^(?:please\s+|can\s+you\s+)?delete\s+(?:it|that|this|the\s+file|that\s+file)[\.\!\?]?$",
        re.IGNORECASE,
    )
    if delete_it_pattern.match(p):
        target_file = _find_last_referenced_file(conversation_context)
        if target_file:
            return f"Delete {target_file}."

    # Pattern: "read it", "read that file"
    read_it_pattern = re.compile(
        r"^(?:please\s+|can\s+you\s+)?read\s+(?:it|that|this|the\s+file|that\s+file)[\.\!\?]?$",
        re.IGNORECASE,
    )
    if read_it_pattern.match(p):
        target_file = _find_last_referenced_file(conversation_context)
        if target_file:
            return f"Read {target_file}."

    return prompt


def _find_last_referenced_app(conversation_context: List[Dict[str, str]]) -> Optional[str]:
    """Finds the most recently mentioned application in conversation turns."""
    known_apps = [
        "notepad",
        "chrome",
        "google chrome",
        "calculator",
        "calc",
        "file explorer",
        "explorer",
        "visual studio code",
        "vs code",
        "code",
        "settings",
        "paint",
        "task manager",
        "taskmgr",
        "spotify",
        "edge",
    ]

    for turn in reversed(conversation_context):
        content = (turn.get("content") or turn.get("message") or turn.get("response") or "").lower()
        for app in known_apps:
            if re.search(rf"\b{re.escape(app)}\b", content):
                return clean_app_name(app)
    return None


def _find_last_referenced_file(conversation_context: List[Dict[str, str]]) -> Optional[str]:
    """Finds the most recently mentioned file in conversation turns."""
    file_pattern = re.compile(r"\b([a-zA-Z0-9_\-]+\.[a-zA-Z0-9]{2,4})\b")
    for turn in reversed(conversation_context):
        content = turn.get("content") or turn.get("message") or turn.get("response") or ""
        m = file_pattern.search(content)
        if m:
            return m.group(1)
    return None
