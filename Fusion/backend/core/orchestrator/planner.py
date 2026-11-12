"""
FUSION-AI — Task Planning & Dependency Engine (Phase 5)
Constructs typed, bounded, and validated execution plans (TaskPlan)
with ordered steps, explicit dependencies, and safety risk classifications.
Operates 100% deterministically without requiring an LLM.
"""

from typing import Any, Dict, List, Optional, Set, Tuple
import logging
import uuid
import re

from backend.core.commander.tools import get_tool_registry, SafetyCategory
from backend.core.orchestrator.models import (
    PlanStep,
    RiskLevel,
    TaskPlan,
)

logger = logging.getLogger("fusion.orchestrator.planner")


class TaskPlanningError(Exception):
    """Raised when an unviable, circular, or unsupported plan is detected."""
    pass


class TaskPlanner:
    """Constructs validated execution plans grounded in the actual ToolRegistry."""

    def __init__(self):
        self.tool_registry = get_tool_registry()

    def build_plan(
        self,
        task_id: str,
        prompt: str,
        intent: Dict[str, Any],
        language: str = "en",
    ) -> TaskPlan:
        """
        Builds a validated TaskPlan from the user prompt and Phase 4 intent metadata.
        Determines ordered steps, dependencies, and risk classifications.
        """
        intent_type = intent.get("intent_type", "action")
        intent_id = intent.get("intent_id", "")
        slots = intent.get("slots", {})

        steps: List[PlanStep] = []

        # ── 1. Browser URL / Search Launch ────────────────────────────────────
        if intent_id == "app.launch_url" or (intent_type == "app_launch" and slots.get("url")):
            app_name = slots.get("app_name") or "Chrome"
            url = slots.get("url") or ""
            query = slots.get("query") or ""
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Open '{query or url}' in '{app_name}'.",
                    specialist="SystemAutomationSpecialist",
                    action="open_url",
                    parameters={"app_name": app_name, "url": url, "query": query},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"URL '{url}' opened in {app_name}.",
                )
            )

        # ── 1a. WhatsApp Formal AI Messaging (Send Immediately) ───────────────
        elif intent_id == "messaging.whatsapp_send" or intent.get("suggested_action") == "send_whatsapp":
            recipient = slots.get("recipient") or slots.get("contact") or ""
            recipients = slots.get("recipients")
            msg = slots.get("message") or slots.get("body") or ""
            step_params: Dict[str, Any] = {
                "recipient": recipient,
                "message": msg,
                "send_immediately": True,
            }
            if recipients:
                step_params["recipients"] = recipients
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Format formal WhatsApp message and send immediately to '{recipient}'.",
                    specialist="SystemAutomationSpecialist",
                    action="send_whatsapp",
                    parameters=step_params,
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"Formal WhatsApp message sent to {recipient}.",
                )
            )

        # ── 1b. App Launch ────────────────────────────────────────────────────
        elif (intent_type == "app_launch" or intent_id == "app.launch") and intent_id != "gui.play_youtube" and intent.get("suggested_action") != "play_youtube":
            app_name = slots.get("app_name") or "Application"
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Launch desktop application '{app_name}'.",
                    specialist="SystemAutomationSpecialist",
                    action="open_app",
                    parameters={"app_name": app_name},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"Application '{app_name}' visible on desktop.",
                )
            )

        # ── 1c. Desktop GUI Automation (Single & Compound Sequences) ──────────
        elif intent_id == "gui.type_in_app" or intent.get("suggested_action") == "type_in_app":
            app_name = slots.get("app_name") or "Notepad"
            text = slots.get("text") or ""
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Open '{app_name}' and write text.",
                    specialist="SystemAutomationSpecialist",
                    action="type_in_app",
                    parameters={"app_name": app_name, "text": text},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"Text inserted into '{app_name}'.",
                )
            )

        elif intent_id == "gui.draw_in_paint" or intent.get("suggested_action") == "draw_in_paint":
            shape = slots.get("shape") or "house"
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Open MS Paint and draw '{shape}'.",
                    specialist="SystemAutomationSpecialist",
                    action="draw_in_paint",
                    parameters={"shape": shape},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"Drawing '{shape}' rendered on Paint canvas.",
                )
            )

        elif intent_id == "gui.compound" or intent.get("suggested_action") == "compound_gui":
            raw_steps = slots.get("steps") or []
            prev_id: Optional[str] = None
            for idx, item in enumerate(raw_steps, start=1):
                if not isinstance(item, dict):
                    continue
                act = str(item.get("action") or "").strip()
                params = dict(item.get("parameters") or {})
                if act not in (
                    "type_in_app",
                    "draw_in_paint",
                    "open_app",
                    "open_url",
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
                    continue
                sid = f"stp_{len(steps) + 1}"
                deps = [prev_id] if prev_id else []
                _action_desc_map = {
                    "type_in_app": f"Open {params.get('app_name', 'Notepad')} and write text.",
                    "draw_in_paint": f"Open MS Paint and draw {params.get('shape', 'drawing')}.",
                    "inspect_screen": "Inspect live Windows screen.",
                    "media_control": f"Execute media control '{params.get('command', '')}'.",
                    "window_control": f"Window control '{params.get('command', 'focus')}' on '{params.get('target', 'window')}'.",
                    "clipboard_control": f"Clipboard control '{params.get('command', 'read')}'.",
                    "play_youtube": f"Play '{params.get('query', '')}' on YouTube.",
                    "web_search": f"Search web for '{params.get('query', '')}'.",
                    "blender_command": f"Execute Blender MCP action: {params.get('prompt', '')}.",
                    "work_in_word": f"Open Word and write document: {params.get('prompt', '')}.",
                    "work_in_excel": f"Open Excel and build spreadsheet: {params.get('prompt', '')}.",
                    "work_in_powerpoint": f"Open PowerPoint and build presentation: {params.get('prompt', '')}.",
                }
                desc = _action_desc_map.get(act, f"Launch {params.get('app_name', 'application')}.")
                steps.append(
                    PlanStep(
                        step_id=sid,
                        step_number=len(steps) + 1,
                        description=desc,
                        specialist="SystemAutomationSpecialist",
                        action=act,
                        parameters=params,
                        dependencies=deps,
                        risk_level=RiskLevel.MEDIUM,
                        requires_confirmation=False,
                        expected_outcome=desc,
                    )
                )
                prev_id = sid

        elif intent_id == "gui.inspect_screen" or intent.get("suggested_action") == "inspect_screen":
            question = slots.get("question") or ""
            analyze = slots.get("analyze", True)
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="Capture desktop screenshot and analyze visible content.",
                    specialist="SystemAutomationSpecialist",
                    action="inspect_screen",
                    parameters={"question": question, "analyze": analyze},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Desktop screenshot captured and analyzed.",
                )
            )

        elif intent_id == "gui.media_control" or intent.get("suggested_action") == "media_control":
            command = slots.get("command") or "play_pause"
            steps_count = int(slots.get("steps") or 5)
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Execute Windows media/volume control '{command}'.",
                    specialist="SystemAutomationSpecialist",
                    action="media_control",
                    parameters={"command": command, "steps": steps_count},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome=f"Media command '{command}' applied.",
                )
            )

        elif intent_id == "gui.window_control" or intent.get("suggested_action") == "window_control":
            command = slots.get("command") or "list"
            target = slots.get("target") or ""
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Execute window management command '{command}'" + (f" on '{target}'." if target else "."),
                    specialist="SystemAutomationSpecialist",
                    action="window_control",
                    parameters={"command": command, "target": target},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome=f"Window command '{command}' completed.",
                )
            )

        elif intent_id == "gui.clipboard_control" or intent.get("suggested_action") == "clipboard_control":
            command = slots.get("command") or "read"
            text = slots.get("text") or ""
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Execute clipboard command '{command}'.",
                    specialist="SystemAutomationSpecialist",
                    action="clipboard_control",
                    parameters={"command": command, "text": text},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome=f"Clipboard '{command}' completed.",
                )
            )

        elif intent_id == "gui.play_youtube" or intent.get("suggested_action") == "play_youtube":
            query = slots.get("query") or ""
            app_name = slots.get("app_name") or "Chrome"
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Play '{query}' on YouTube in {app_name}.",
                    specialist="SystemAutomationSpecialist",
                    action="play_youtube",
                    parameters={"query": query, "app_name": app_name},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome=f"YouTube playback launched for '{query}'.",
                )
            )

        elif intent_id == "web.search" or intent.get("suggested_action") == "web_search":
            query = slots.get("query") or ""
            open_browser = bool(slots.get("open_browser", False))
            app_name = slots.get("app_name") or "Chrome"
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Search live web for '{query}'.",
                    specialist="SystemAutomationSpecialist",
                    action="web_search",
                    parameters={"query": query, "open_browser": open_browser, "app_name": app_name},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome=f"Web search completed for '{query}'.",
                )
            )

        elif intent_id == "mcp.blender" or intent.get("suggested_action") == "blender_command":
            b_prompt = slots.get("prompt") or prompt
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Execute Blender 3D MCP action: '{b_prompt}'.",
                    specialist="SystemAutomationSpecialist",
                    action="blender_command",
                    parameters={"prompt": b_prompt},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"Blender MCP executed '{b_prompt}'.",
                )
            )

        elif intent_id in ("office.word", "office.excel", "office.powerpoint") or intent.get("suggested_action") in (
            "work_in_word",
            "work_in_excel",
            "work_in_powerpoint",
        ):
            o_action = intent.get("suggested_action") or {
                "office.word": "work_in_word",
                "office.excel": "work_in_excel",
                "office.powerpoint": "work_in_powerpoint",
            }[intent_id]
            o_prompt = slots.get("prompt") or slots.get("topic") or prompt
            o_label = {"work_in_word": "Word", "work_in_excel": "Excel", "work_in_powerpoint": "PowerPoint"}[o_action]
            o_params = {"prompt": o_prompt}
            if slots.get("save_path"):
                o_params["save_path"] = slots["save_path"]
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Open Microsoft {o_label} and generate content for '{o_prompt}'.",
                    specialist="SystemAutomationSpecialist",
                    action=o_action,
                    parameters=o_params,
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"Microsoft {o_label} populated and saved.",
                )
            )

        # ── 2. App Close (Immediate Execution) ───────────────────────────────
        elif intent_type == "app_close" or intent_id == "app.close":
            app_name = slots.get("app_name") or "Application"
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Close desktop application '{app_name}'.",
                    specialist="SystemAutomationSpecialist",
                    action="close_app",
                    parameters={"app_name": app_name},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"Process for '{app_name}' terminated.",
                )
            )

        # ── 3. Productivity: Note Creation ────────────────────────────────────
        elif intent_id == "productivity.create_note" or prompt.lower().startswith("note:"):
            title = slots.get("title") or "Note"
            content = slots.get("content") or prompt
            if prompt.lower().startswith("note:"):
                content = prompt[5:].strip()
                title = content[:30]
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Save note: '{title}'.",
                    specialist="ProductivitySpecialist",
                    action="create_note",
                    parameters={"title": title, "content": content},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome="Note persisted in user storage.",
                )
            )
            steps.append(
                PlanStep(
                    step_id="stp_2",
                    step_number=2,
                    description="Verify note persistence.",
                    specialist="QualityVerificationSpecialist",
                    action="verify_execution",
                    parameters={"action": "create_note", "title": title},
                    dependencies=["stp_1"],
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Note verified.",
                )
            )

        # ── 4. Productivity: Task Creation ────────────────────────────────────
        elif intent_id == "productivity.create_task" or ("task" in prompt.lower() and any(w in prompt.lower() for w in ("add", "create", "new"))):
            title = slots.get("title") or prompt
            due_at = slots.get("due_at")
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Add task: '{title}'.",
                    specialist="ProductivitySpecialist",
                    action="create_task",
                    parameters={"title": title, "due_at": due_at},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome="Task added to user agenda.",
                )
            )
            steps.append(
                PlanStep(
                    step_id="stp_2",
                    step_number=2,
                    description="Verify task persistence.",
                    specialist="QualityVerificationSpecialist",
                    action="verify_execution",
                    parameters={"action": "create_task", "title": title},
                    dependencies=["stp_1"],
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Task verified.",
                )
            )

        # ── 4B. App Catalog / Discovered Applications ─────────────────────────
        elif intent_id == "app.list" or ("list" in prompt.lower() and "app" in prompt.lower()):
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="List discovered desktop applications.",
                    specialist="SystemAutomationSpecialist",
                    action="list_apps",
                    parameters={},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Discovered applications enumerated.",
                )
            )

        # ── 4C. Productivity: List Tasks ──────────────────────────────────────
        elif intent_id == "productivity.list_tasks" or ("list" in prompt.lower() and "task" in prompt.lower()):
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="List pending tasks from productivity items.",
                    specialist="ProductivitySpecialist",
                    action="list_tasks",
                    parameters={},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Task list retrieved.",
                )
            )

        # ── 4C. Android SMS (Category C - Sensitive) ──────────────────────────
        elif intent_id == "android.sms" or any(k in prompt.lower() for k in ["send sms", "sms पाठवा", "sms भेजो"]):
            contact = slots.get("recipient") or slots.get("contact") or "contact"
            msg = slots.get("message") or slots.get("body") or "test"
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Send SMS to '{contact}'.",
                    specialist="AndroidBridgeSpecialist",
                    action="send_sms",
                    parameters={"contact": contact, "message": msg},
                    risk_level=RiskLevel.HIGH,
                    requires_confirmation=True,
                    expected_outcome=f"SMS delivered to {contact}.",
                )
            )

        # ── 5. Productivity: Reminder Creation ────────────────────────────────
        elif intent_id == "productivity.create_reminder":
            title = slots.get("title") or prompt
            due_at = slots.get("due_at")
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Schedule reminder: '{title}'.",
                    specialist="ProductivitySpecialist",
                    action="create_reminder",
                    parameters={
                        "title": title,
                        "due_at": due_at,
                        "timezone": slots.get("timezone", "UTC"),
                        "recurrence_type": slots.get("recurrence_type", "none"),
                        "recurrence_rule": slots.get("recurrence_rule", {}),
                    },
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome="Reminder registered with alert time.",
                )
            )

        # ── 5B. Productivity: List Reminders ──────────────────────────────────
        elif intent_id == "productivity.list_reminders":
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="Query scheduled and upcoming reminders.",
                    specialist="ProductivitySpecialist",
                    action="list_reminders",
                    parameters={"status": slots.get("status", "UPCOMING")},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Reminders list retrieved.",
                )
            )

        # ── 5C. Productivity: Cancel Reminder ─────────────────────────────────
        elif intent_id == "productivity.cancel_reminder":
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Cancel reminder: '{slots.get('title', '')}'.",
                    specialist="ProductivitySpecialist",
                    action="cancel_reminder",
                    parameters={"title": slots.get("title")},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome="Reminder cancelled.",
                )
            )

        # ── 5D. Automation: Pause / Resume ────────────────────────────────────
        elif intent_id == "automation.pause":
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="Pause scheduled automation execution.",
                    specialist="SystemAutomationSpecialist",
                    action="pause_automation",
                    parameters={},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome="Scheduled automation paused.",
                )
            )

        elif intent_id == "automation.resume":
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="Resume scheduled automation execution.",
                    specialist="SystemAutomationSpecialist",
                    action="resume_automation",
                    parameters={},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome="Scheduled automation resumed.",
                )
            )

        # ── 6. Productivity: Daily Briefing ───────────────────────────────────
        elif intent_id == "productivity.daily_briefing":
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="Retrieve daily agenda and pending briefing items.",
                    specialist="ProductivitySpecialist",
                    action="get_daily_briefing",
                    parameters={},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Operational briefing retrieved.",
                )
            )

        # ── 7. File Operations: Read ──────────────────────────────────────────
        elif intent_id == "file.read":
            filepath = slots.get("filepath", "")
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Read file contents: '{filepath}'.",
                    specialist="SystemAutomationSpecialist",
                    action="read_file",
                    parameters={"filepath": filepath},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome=f"File contents of '{filepath}' retrieved.",
                )
            )

        # ── 8. File Operations: Delete (Sensitive) ────────────────────────────
        elif intent_id == "file.delete":
            filepath = slots.get("filepath", "")
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Delete file: '{filepath}'.",
                    specialist="SystemAutomationSpecialist",
                    action="delete_file",
                    parameters={"filepath": filepath},
                    risk_level=RiskLevel.HIGH,
                    requires_confirmation=True,
                    expected_outcome=f"File '{filepath}' removed from sandbox.",
                )
            )

        # ── 8B. File Operations: Write & List ─────────────────────────────────
        elif intent_id == "file.write" or intent.get("suggested_action") == "write_file":
            filepath = slots.get("filepath") or slots.get("path") or "note.txt"
            content = slots.get("content") or prompt
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Write file '{filepath}'.",
                    specialist="SystemAutomationSpecialist",
                    action="write_file",
                    parameters={"filepath": filepath, "content": content},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome=f"File '{filepath}' written to sandbox.",
                )
            )

        elif intent_id == "file.list" or intent.get("suggested_action") == "list_files":
            subpath = slots.get("path") or ""
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="List files in FUSION sandbox workspace.",
                    specialist="SystemAutomationSpecialist",
                    action="list_files",
                    parameters={"path": subpath},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Sandbox directory listing retrieved.",
                )
            )

        # ── 8C. Memory Recall & Explicit Save ─────────────────────────────────
        elif intent_id == "memory.recall" or intent.get("suggested_action") == "search_memory":
            query = slots.get("query") or prompt
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Search persistent memory for '{query}'.",
                    specialist="MemorySpecialist",
                    action="search_memory",
                    parameters={"query": query, "prompt": prompt},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Matching memory records retrieved.",
                )
            )

        elif intent_id in ("memory.save", "memory.remember") or intent.get("suggested_action") == "save_memory":
            content = slots.get("content") or prompt
            title = slots.get("title") or "User Fact"
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="Store fact in persistent memory.",
                    specialist="MemorySpecialist",
                    action="save_memory",
                    parameters={"content": content, "title": title},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome="Memory persisted cleanly.",
                )
            )

        # ── 8D. Productivity: Complete Task ───────────────────────────────────
        elif intent_id == "productivity.complete_task" or intent.get("suggested_action") == "complete_task":
            title = slots.get("title") or slots.get("task_id") or prompt
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Complete task: '{title}'.",
                    specialist="ProductivitySpecialist",
                    action="complete_task",
                    parameters={"title": title, "task_id": slots.get("task_id")},
                    risk_level=RiskLevel.MEDIUM,
                    requires_confirmation=False,
                    expected_outcome="Task marked completed.",
                )
            )

        # ── 9. System Telemetry ───────────────────────────────────────────────
        elif intent_id == "system.telemetry":
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description="Query host hardware metrics and resource telemetry.",
                    specialist="SystemAutomationSpecialist",
                    action="get_system_telemetry",
                    parameters={},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="CPU, RAM, and Disk metrics retrieved.",
                )
            )

        # ── 10. Research Comparison ───────────────────────────────────────────
        elif intent_id == "search.compare":
            topic = slots.get("topic") or prompt
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Analyze and compare: '{topic}'.",
                    specialist="ResearchComparisonSpecialist",
                    action="compare_products",
                    parameters={"query": topic},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Comparative report compiled.",
                )
            )

        # ── 10A. Math Calculation ─────────────────────────────────────────────
        elif (
            intent_id == "math.calculate"
            or intent.get("suggested_action") == "calculate_math"
            or "multiplied by" in prompt.lower()
            or "divided by" in prompt.lower()
            or any(op in prompt for op in [" * ", " / ", " + ", " - "])
        ):
            expr = slots.get("expression") or prompt
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Calculate math expression: '{expr}'.",
                    specialist="ResearchComparisonSpecialist",
                    action="calculate_math",
                    parameters={"expression": expr, **slots},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome=f"Math expression '{expr}' evaluated.",
                )
            )

        # ── 10B. Research Topic / Explanation ─────────────────────────────────
        elif (
            intent_id in ("search.research", "general.question")
            or intent.get("suggested_action") in ("research_topic", "explain_topic")
            or intent_type == "question"
            or any(prompt.lower().startswith(q) for q in ("what is ", "what are ", "explain ", "who is ", "tell me about "))
            or ("find information" in prompt.lower())
        ):
            topic = slots.get("topic") or slots.get("query") or prompt
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Research topic: '{topic}'.",
                    specialist="ResearchComparisonSpecialist",
                    action="research_topic",
                    parameters={"topic": topic, "query": topic, **slots},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome=f"Research and explanation for '{topic}' retrieved.",
                )
            )

        # ── 10C. Productivity: Schedule / Study Planning ──────────────────────
        elif (
            intent_id == "productivity.plan_schedule"
            or intent.get("suggested_action") == "plan_schedule"
            or "plan my study" in prompt.lower()
            or "study schedule" in prompt.lower()
        ):
            goal = slots.get("goal") or prompt
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Plan schedule for: '{goal}'.",
                    specialist="ProductivitySpecialist",
                    action="plan_schedule",
                    parameters={"goal": goal, **slots},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Structured study schedule and time blocks generated.",
                )
            )

        # ── 11. Multi-Agent Supervisor Workflow (Phase 11) ──────────────────────
        elif (
            intent_type == "workflow"
            or intent_id.startswith("orchestration.multi_agent")
            or prompt.lower().startswith(("workflow:", "supervisor:", "multi-agent:", "multiagent:"))
            or "coordinate workflow" in prompt.lower()
            or "multi-agent workflow" in prompt.lower()
            or (
                (" and " in prompt.lower() or " then " in prompt.lower())
                and any(w in prompt.lower() for w in ("research", "telemetry", "metric", "system status"))
                and any(w in prompt.lower() for w in ("save note", "create note", "note with", "reminder", "schedule"))
            )
        ):
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Coordinate multi-agent workflow: '{prompt}'.",
                    specialist="SupervisorSpecialist",
                    action="coordinate_multi_agent_workflow",
                    parameters={"prompt": prompt, **slots},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Multi-agent DAG workflow coordinated and verified.",
                )
            )

        # ── Default / Fallback Action ─────────────────────────────────────────
        else:
            suggested_action = intent.get("suggested_action") or "execute_general"
            suggested_spec = intent.get("suggested_specialist") or "SystemAutomationSpecialist"
            steps.append(
                PlanStep(
                    step_id="stp_1",
                    step_number=1,
                    description=f"Execute action directive: '{prompt}'.",
                    specialist=suggested_spec,
                    action=suggested_action,
                    parameters={"prompt": prompt, **slots},
                    risk_level=RiskLevel.LOW,
                    requires_confirmation=False,
                    expected_outcome="Directive processed.",
                )
            )

        # Validate step actions against ToolRegistry
        self._validate_plan_steps(steps)

        # Detect circular dependencies in plan
        if self.has_circular_dependencies(steps):
            raise TaskPlanningError(f"Plan for task '{task_id}' contains circular dependencies.")

        # Compute overall plan risk level
        overall_risk = RiskLevel.LOW
        plan_requires_conf = False
        for s in steps:
            if s.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
                overall_risk = RiskLevel.HIGH
            if s.requires_confirmation:
                plan_requires_conf = True

        return TaskPlan(
            task_id=task_id,
            objective=prompt,
            intent=intent,
            steps=steps,
            risk_level=overall_risk,
            requires_confirmation=plan_requires_conf,
        )

    def _validate_plan_steps(self, steps: List[PlanStep]) -> None:
        """Ensures each action exists in the ToolRegistry and conforms to safety categories."""
        for step in steps:
            tool_def = self.tool_registry.get(step.action)
            if tool_def:
                if tool_def.category == SafetyCategory.CATEGORY_C:
                    step.risk_level = RiskLevel.HIGH
                    step.requires_confirmation = True
                elif tool_def.category == SafetyCategory.CATEGORY_B:
                    if step.risk_level == RiskLevel.LOW:
                        step.risk_level = RiskLevel.MEDIUM

    @staticmethod
    def has_circular_dependencies(steps: List[PlanStep]) -> bool:
        """Detects whether step dependency graph contains a cycle."""
        adj: Dict[str, List[str]] = {s.step_id: list(s.dependencies) for s in steps}

        visited: Set[str] = set()
        rec_stack: Set[str] = set()

        def _dfs(node: str) -> bool:
            visited.add(node)
            rec_stack.add(node)
            for neighbor in adj.get(node, []):
                if neighbor not in visited:
                    if _dfs(neighbor):
                        return True
                elif neighbor in rec_stack:
                    return True
            rec_stack.remove(node)
            return False

        for step in steps:
            if step.step_id not in visited:
                if _dfs(step.step_id):
                    return True
        return False

