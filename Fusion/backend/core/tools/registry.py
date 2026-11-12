"""
FUSION-AI — Central Authoritative Tool Registry (Phase 6)
Provides single source of truth for all registered tools, their contracts,
safety categories, risk ratings, platform requirements, and bound adapters.
Guarantees duplicate-registration protection and strict schema discovery.
"""

from typing import Any, Dict, List, Optional
import logging

from backend.core.tools.contracts import (
    RiskLevel,
    SafetyCategory,
    ToolDefinition,
    ToolParameter,
)
from backend.core.tools.adapters.base import BaseToolAdapter
from backend.core.tools.adapters.system import WindowsSystemAdapter
from backend.core.tools.adapters.productivity import ProductivityAdapter
from backend.core.tools.adapters.memory import MemoryAdapter

logger = logging.getLogger("fusion.tools.registry")


class ToolRegistry:
    """The central authoritative tool registry for FUSION-AI."""

    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}
        self._adapters: Dict[str, BaseToolAdapter] = {}
        self._register_default_tools()

    def register(self, tool: ToolDefinition, adapter: Optional[BaseToolAdapter] = None) -> None:
        """
        Registers a tool definition and optionally binds its execution adapter.
        Prevents duplicate registration unless contracts match.
        """
        if tool.name in self._tools:
            existing = self._tools[tool.name]
            if (
                existing.action != tool.action
                or existing.specialist != tool.specialist
                or existing.category != tool.category
                or existing.risk_level != tool.risk_level
                or existing.description != tool.description
            ):
                raise ValueError(
                    f"Conflicting tool registration for '{tool.name}': "
                    f"existing config != incoming config."
                )

        self._tools[tool.name] = tool
        if adapter:
            self._adapters[tool.name] = adapter

    def bind_adapter(self, tool_name: str, adapter: BaseToolAdapter) -> None:
        """Binds an execution adapter to an already registered tool."""
        if tool_name not in self._tools:
            raise KeyError(f"Cannot bind adapter to unregistered tool '{tool_name}'.")
        self._adapters[tool_name] = adapter

    def get(self, name: str) -> Optional[ToolDefinition]:
        """Retrieves tool contract by name."""
        return self._tools.get(name)

    def get_adapter(self, tool_name: str) -> Optional[BaseToolAdapter]:
        """Retrieves bound execution adapter for a tool."""
        return self._adapters.get(tool_name)

    def list_tools(
        self,
        category: Optional[SafetyCategory] = None,
        risk_level: Optional[RiskLevel] = None,
        target_platform: Optional[str] = None,
    ) -> List[ToolDefinition]:
        """Lists registered tools matching filter criteria."""
        tools = list(self._tools.values())
        if category:
            tools = [t for t in tools if t.category == category]
        if risk_level:
            tools = [t for t in tools if t.risk_level == risk_level]
        if target_platform:
            tools = [t for t in tools if target_platform.lower() in [p.lower() for p in t.supported_platforms]]
        return tools

    def list_capabilities(self) -> Dict[str, Any]:
        """Returns structured capability matrix for device telemetry and API inspection."""
        return {
            "total_tools": len(self._tools),
            "categories": {
                "read_only": len([t for t in self._tools.values() if t.category == SafetyCategory.CATEGORY_A]),
                "reversible": len([t for t in self._tools.values() if t.category == SafetyCategory.CATEGORY_B]),
                "sensitive": len([t for t in self._tools.values() if t.category == SafetyCategory.CATEGORY_C]),
            },
            "risk_levels": {
                "low": len([t for t in self._tools.values() if t.risk_level == RiskLevel.LOW]),
                "medium": len([t for t in self._tools.values() if t.risk_level == RiskLevel.MEDIUM]),
                "high": len([t for t in self._tools.values() if t.risk_level == RiskLevel.HIGH]),
                "critical": len([t for t in self._tools.values() if t.risk_level == RiskLevel.CRITICAL]),
            },
            "tools": [
                {
                    "name": t.name,
                    "description": t.description,
                    "category": t.category.value,
                    "risk_level": t.risk_level.value,
                    "requires_confirmation": t.requires_confirmation,
                    "idempotent": t.idempotent,
                    "verification_supported": t.verification_supported,
                    "platforms": t.supported_platforms,
                }
                for t in self._tools.values()
            ],
        }

    def to_openai_tools(self) -> List[Dict[str, Any]]:
        """Converts registered tool definitions to OpenAI-compatible function calling specifications."""
        openai_tools: List[Dict[str, Any]] = []
        for tool in self._tools.values():
            properties: Dict[str, Any] = {}
            required: List[str] = []
            for p in tool.parameters:
                p_type = "string"
                if p.type in ("integer", "int"):
                    p_type = "integer"
                elif p.type in ("number", "float"):
                    p_type = "number"
                elif p.type in ("boolean", "bool"):
                    p_type = "boolean"
                elif p.type in ("array", "list"):
                    p_type = "array"
                elif p.type in ("object", "dict"):
                    p_type = "object"

                properties[p.name] = {
                    "type": p_type,
                    "description": p.description,
                }
                if p.required:
                    required.append(p.name)

            openai_tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": {
                        "type": "object",
                        "properties": properties,
                        "required": required,
                    },
                },
            })
        return openai_tools

    def _register_default_tools(self) -> None:
        """Initializes default suite of FUSION-AI tools bound to concrete adapters."""
        sys_adapter = WindowsSystemAdapter()
        prod_adapter = ProductivityAdapter()
        mem_adapter = MemoryAdapter()

        # ── CATEGORY A: READ-ONLY (LOW Risk, Idempotent, Verified) ─────────────
        self.register(
            ToolDefinition(
                name="get_system_telemetry",
                description="Query live Windows host telemetry (CPU, RAM, Disk, Uptime, Hostname).",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="get_system_telemetry",
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="list_discovered_apps",
                description="Retrieve indexed Windows desktop and Start Menu applications from local discovery cache.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="list_apps",
                parameters=[
                    ToolParameter(name="category", type="string", description="Filter by app category"),
                    ToolParameter(name="limit", type="integer", description="Maximum apps to return", default=50),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="check_app_installed",
                description="Check whether a specific desktop application is installed on this PC.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="check_app",
                parameters=[
                    ToolParameter(name="app_name", type="string", description="Application or executable name", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="list_tasks",
                description="Query user tasks and productivity items from persistent SQLite storage.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="ProductivitySpecialist",
                action="list_tasks",
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=prod_adapter,
        )

        self.register(
            ToolDefinition(
                name="get_daily_briefing",
                description="Get operational briefing of pending tasks, reminders, and notes for today.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="ProductivitySpecialist",
                action="get_daily_briefing",
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=prod_adapter,
        )

        self.register(
            ToolDefinition(
                name="list_files",
                description="List directory entries inside the secure user sandbox.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="list_files",
                parameters=[
                    ToolParameter(name="path", type="string", description="Relative path within sandbox", default=""),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="read_file",
                description="Read text contents of a file inside the secure user sandbox.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="read_file",
                parameters=[
                    ToolParameter(name="filepath", type="string", description="Relative file path in sandbox", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="search_memory",
                description="Search persistent user conversation and fact memory in SQLite.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="MemorySpecialist",
                action="search_memory",
                parameters=[
                    ToolParameter(name="query", type="string", description="Search query string"),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=mem_adapter,
        )

        self.register(
            ToolDefinition(
                name="save_memory",
                description="Save an explicit user note or memory fact into persistent memory.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="MemorySpecialist",
                action="save_memory",
                parameters=[
                    ToolParameter(name="content", type="string", description="Memory fact or note content", required=True),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=mem_adapter,
        )

        # ── CATEGORY B: REVERSIBLE (MEDIUM Risk, Immediate, Verified) ─────────
        self.register(
            ToolDefinition(
                name="create_task",
                description="Create a new task in persistent SQLite productivity storage.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="ProductivitySpecialist",
                action="create_task",
                parameters=[
                    ToolParameter(name="title", type="string", description="Title or description of the task", required=True),
                    ToolParameter(name="due_at", type="string", description="Optional due date/time"),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=prod_adapter,
        )

        self.register(
            ToolDefinition(
                name="create_reminder",
                description="Schedule an operational reminder in persistent SQLite storage.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="ProductivitySpecialist",
                action="create_reminder",
                parameters=[
                    ToolParameter(name="title", type="string", description="Reminder message or subject", required=True),
                    ToolParameter(name="due_at", type="string", description="Due time or natural language time"),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=prod_adapter,
        )

        self.register(
            ToolDefinition(
                name="create_note",
                description="Save a quick note into personal persistent memory vault.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="ProductivitySpecialist",
                action="create_note",
                parameters=[
                    ToolParameter(name="title", type="string", description="Note title", required=True),
                    ToolParameter(name="content", type="string", description="Note body text", default=""),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=prod_adapter,
        )

        self.register(
            ToolDefinition(
                name="complete_task",
                description="Mark an existing productivity task or reminder as completed.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="ProductivitySpecialist",
                action="complete_task",
                parameters=[
                    ToolParameter(name="id", type="string", description="Productivity item ID", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=prod_adapter,
        )

        self.register(
            ToolDefinition(
                name="open_app",
                description="Launch or open an installed Windows application on the operator's desktop.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="open_app",
                parameters=[
                    ToolParameter(name="app_name", type="string", description="Application or executable name", required=True),
                    ToolParameter(name="url", type="string", description="Optional URL to open inside a browser", required=False),
                    ToolParameter(name="query", type="string", description="Optional search label or site query", required=False),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="open_url",
                description="Open a website URL or search query as a new tab in a specified browser (e.g., Chrome).",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="open_url",
                parameters=[
                    ToolParameter(name="url", type="string", description="Validated http/https URL to open", required=True),
                    ToolParameter(name="app_name", type="string", description="Browser application name (default Chrome)", required=False, default="Chrome"),
                    ToolParameter(name="query", type="string", description="Human-readable target site or search query", required=False),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="send_whatsapp",
                description="Format a formal WhatsApp message via Groq, open/focus WhatsApp Web, search the recipient by name or phone, and send immediately.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="send_whatsapp",
                parameters=[
                    ToolParameter(name="recipient", type="string", description="Contact name or phone number", required=True),
                    ToolParameter(name="recipients", type="array", description="Optional list of recipient names or phone numbers", required=False),
                    ToolParameter(name="message", type="string", description="Message content or intent to formalize", required=True),
                    ToolParameter(name="send_immediately", type="boolean", description="Send immediately after pasting", required=False, default=True),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="launch_application",
                description="Launch a verified Windows application through the secure app launcher allowlist.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="open_app",
                parameters=[
                    ToolParameter(name="app_name", type="string", description="Application or executable name", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="launch_app",
                description="Launch a verified Windows application by name.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="open_app",
                parameters=[
                    ToolParameter(name="app_name", type="string", description="Application or executable name", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="write_file",
                description="Write text contents to a file inside the sandboxed workspace.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="write_file",
                parameters=[
                    ToolParameter(name="filepath", type="string", description="Relative file path in sandbox", required=True),
                    ToolParameter(name="content", type="string", description="File text content", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="type_in_app",
                description="Open or focus a desktop application (e.g. Notepad) and write text directly into its editor.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="type_in_app",
                parameters=[
                    ToolParameter(name="app_name", type="string", description="Target application name (default Notepad)", required=False, default="Notepad"),
                    ToolParameter(name="text", type="string", description="Text to write or 'anything' for AI note", required=False, default=""),
                    ToolParameter(name="generate_topic", type="string", description="Optional topic if AI should generate text", required=False, default=""),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="draw_in_paint",
                description="Open or focus MS Paint and draw a requested shape or illustration on the canvas.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="draw_in_paint",
                parameters=[
                    ToolParameter(name="shape", type="string", description="Shape or object to draw (e.g. house, star, heart, car, tree, smiley)", required=False, default="house"),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="inspect_screen",
                description="Capture a screenshot of the active Windows desktop, extract visible text with WinRT OCR, and summarize/answer questions about what is on screen.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="inspect_screen",
                parameters=[
                    ToolParameter(name="question", type="string", description="Question or instruction about what is currently on screen", required=False, default=""),
                    ToolParameter(name="analyze", type="boolean", description="Whether to run OCR + AI summary on the screen", required=False, default=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="media_control",
                description="Control Windows audio volume and media playback (volume_up, volume_down, mute, play_pause, next_track, prev_track, stop).",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="media_control",
                parameters=[
                    ToolParameter(name="command", type="string", description="Media command (volume_up, volume_down, mute, play_pause, next_track, prev_track, stop)", required=True),
                    ToolParameter(name="steps", type="integer", description="Number of volume steps for volume_up/volume_down", required=False, default=5),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="window_control",
                description="Manage open desktop windows: list, focus/switch, minimize, maximize, snap_left, snap_right, close, or minimize_all.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="window_control",
                parameters=[
                    ToolParameter(name="command", type="string", description="Window command (list, focus, minimize, maximize, snap_left, snap_right, close, minimize_all)", required=True),
                    ToolParameter(name="target", type="string", description="Window title or application name (e.g. Notepad, Chrome)", required=False, default=""),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="clipboard_control",
                description="Read current Windows clipboard text, copy text to clipboard, or AI-summarize clipboard contents.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="clipboard_control",
                parameters=[
                    ToolParameter(name="command", type="string", description="Clipboard command (read, copy, summarize)", required=False, default="read"),
                    ToolParameter(name="text", type="string", description="Text to copy when command is 'copy'", required=False, default=""),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="play_youtube",
                description="Look up the top matching YouTube video/song for a query and immediately launch playback in the browser.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="play_youtube",
                parameters=[
                    ToolParameter(name="query", type="string", description="Song or video query to play on YouTube", required=True),
                    ToolParameter(name="app_name", type="string", description="Browser application name (default Chrome)", required=False, default="Chrome"),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="web_search",
                description="Perform a live web search, synthesize a concise AI answer with source links, and optionally open browser results.",
                category=SafetyCategory.CATEGORY_A,
                risk_level=RiskLevel.LOW,
                specialist="SystemAutomationSpecialist",
                action="web_search",
                parameters=[
                    ToolParameter(name="query", type="string", description="Web search query", required=True),
                    ToolParameter(name="open_browser", type="boolean", description="Whether to also open Google search in browser", required=False, default=False),
                    ToolParameter(name="app_name", type="string", description="Browser application name (default Chrome)", required=False, default="Chrome"),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="blender_command",
                description="Control Blender 3D through the integrated Blender MCP server: inspect scenes, create 3D meshes/houses/objects, assign materials, run bpy code, or render scenes.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="blender_command",
                parameters=[
                    ToolParameter(name="prompt", type="string", description="3D scene, modeling, material, inspection, or render request for Blender", required=True),
                ],
                idempotent=False,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        for _office_name, _office_desc in (
            ("work_in_word", "Open Microsoft Word and create/format an AI-generated document (essays, letters, reports, resumes, notes)."),
            ("work_in_excel", "Open Microsoft Excel and populate an AI-generated spreadsheet with headers, data rows, and formulas."),
            ("work_in_powerpoint", "Open Microsoft PowerPoint and build an AI-generated slide presentation with bullet points and speaker notes."),
        ):
            self.register(
                ToolDefinition(
                    name=_office_name,
                    description=_office_desc,
                    category=SafetyCategory.CATEGORY_B,
                    risk_level=RiskLevel.MEDIUM,
                    specialist="SystemAutomationSpecialist",
                    action=_office_name,
                    parameters=[
                        ToolParameter(name="prompt", type="string", description="Topic, instructions, or content to create", required=True),
                        ToolParameter(name="save_path", type="string", description="Optional target output filename", required=False, default=""),
                    ],
                    idempotent=False,
                    verification_supported=True,
                    requires_confirmation=False,
                ),
                adapter=sys_adapter,
            )

        # ── CATEGORY C: SENSITIVE / IRREVERSIBLE (HIGH Risk, Confirmation Mandatory) ──
        self.register(
            ToolDefinition(
                name="delete_file",
                description="Permanently delete a file from the sandboxed workspace.",
                category=SafetyCategory.CATEGORY_C,
                risk_level=RiskLevel.HIGH,
                specialist="SystemAutomationSpecialist",
                action="delete_file",
                parameters=[
                    ToolParameter(name="filepath", type="string", description="File to delete", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=True,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="close_app",
                description="Terminate a running desktop application process.",
                category=SafetyCategory.CATEGORY_B,
                risk_level=RiskLevel.MEDIUM,
                specialist="SystemAutomationSpecialist",
                action="close_app",
                parameters=[
                    ToolParameter(name="app_name", type="string", description="Application process name", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=False,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="install_app",
                description="Install a Windows software package via winget package manager.",
                category=SafetyCategory.CATEGORY_C,
                risk_level=RiskLevel.HIGH,
                specialist="SystemAutomationSpecialist",
                action="install_app",
                parameters=[
                    ToolParameter(name="package_id", type="string", description="Winget package ID or app name", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=True,
            ),
            adapter=sys_adapter,
        )

        self.register(
            ToolDefinition(
                name="delete_memory",
                description="Permanently delete a memory record or conversation from persistent storage.",
                category=SafetyCategory.CATEGORY_C,
                risk_level=RiskLevel.HIGH,
                specialist="MemorySpecialist",
                action="delete_memory",
                parameters=[
                    ToolParameter(name="conversation_id", type="string", description="Conversation ID to delete", required=True),
                ],
                idempotent=True,
                verification_supported=True,
                requires_confirmation=True,
            ),
            adapter=mem_adapter,
        )


_GLOBAL_TOOL_REGISTRY: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    """Returns singleton central tool registry."""
    global _GLOBAL_TOOL_REGISTRY
    if _GLOBAL_TOOL_REGISTRY is None:
        _GLOBAL_TOOL_REGISTRY = ToolRegistry()
    return _GLOBAL_TOOL_REGISTRY
