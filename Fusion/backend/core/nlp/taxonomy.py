"""
FUSION-AI — Intent Taxonomy & Capability Grounding (Phase 4)
Defines supported capabilities grounded in the actual ToolRegistry and specialists.
Accurately identifies supported vs. unsupported requests without false claims.
"""

from typing import Any, Dict, List, Optional, Set, Tuple


# Actual capabilities supported by FUSION-AI specialists & tools
SUPPORTED_CAPABILITIES: Dict[str, Dict[str, str]] = {
    "app_launch": {
        "specialist": "SystemAutomationSpecialist",
        "action": "open_app",
        "description": "Launch verified desktop applications through secure allowlist",
    },
    "app_close": {
        "specialist": "SystemAutomationSpecialist",
        "action": "close_app",
        "description": "Terminate running desktop application processes",
    },
    "app_check": {
        "specialist": "SystemAutomationSpecialist",
        "action": "check_app",
        "description": "Check if an application is installed on the host system",
    },
    "system_telemetry": {
        "specialist": "SystemAutomationSpecialist",
        "action": "get_system_telemetry",
        "description": "Query host CPU, RAM, disk, and operating metrics",
    },
    "list_files": {
        "specialist": "SystemAutomationSpecialist",
        "action": "list_files",
        "description": "List directory contents in the sandboxed workspace",
    },
    "read_file": {
        "specialist": "SystemAutomationSpecialist",
        "action": "read_file",
        "description": "Read contents of files inside the sandbox",
    },
    "write_file": {
        "specialist": "SystemAutomationSpecialist",
        "action": "write_file",
        "description": "Write or update files inside the sandbox",
    },
    "delete_file": {
        "specialist": "SystemAutomationSpecialist",
        "action": "delete_file",
        "description": "Permanently delete files from the sandbox",
    },
    "create_task": {
        "specialist": "ProductivitySpecialist",
        "action": "create_task",
        "description": "Add productivity tasks to persistent SQLite storage",
    },
    "list_tasks": {
        "specialist": "ProductivitySpecialist",
        "action": "list_tasks",
        "description": "Query pending tasks and agenda items",
    },
    "create_reminder": {
        "specialist": "ProductivitySpecialist",
        "action": "create_reminder",
        "description": "Schedule operational reminders with due dates",
    },
    "create_note": {
        "specialist": "ProductivitySpecialist",
        "action": "create_note",
        "description": "Save quick notes in personal memory vault",
    },
    "daily_briefing": {
        "specialist": "ProductivitySpecialist",
        "action": "get_daily_briefing",
        "description": "Get daily agenda, reminders, and pending items",
    },
    "memory_remember": {
        "specialist": "MemorySpecialist",
        "action": "create_memory",
        "description": "Persist facts and user preferences across sessions",
    },
    "memory_recall": {
        "specialist": "MemorySpecialist",
        "action": "search_memory",
        "description": "Retrieve stored user memories and past context",
    },
    "search_compare": {
        "specialist": "ResearchComparisonSpecialist",
        "action": "compare_products",
        "description": "Analyze and compare research topics or product specs",
    },
}

# Domains explicitly not supported by local FUSION-AI desktop architecture
UNSUPPORTED_DOMAINS: Dict[str, str] = {
    "food_ordering": "FUSION-AI is a local assistant and does not support food or grocery delivery services.",
    "flight_booking": "Flight, train, or travel booking is not supported by FUSION-AI.",
    "ride_hailing": "Ride hailing services (Uber, Lyft, Ola) are not integrated into FUSION-AI.",
    "financial_trading": "Financial stock trading, cryptocurrency buying, or wire transfers are not supported.",
    "drone_control": "Hardware drone piloting and external robotics control are not supported by FUSION-AI.",
    "email_send": "Direct outbound email dispatch is currently not supported in this local desktop build.",
    "ecommerce_purchase": "Purchasing commercial goods or retail shopping is not supported by FUSION-AI.",
}

# Known applications with canonical names, common aliases, typos, and multilingual names
KNOWN_APPLICATIONS: Dict[str, Dict[str, Any]] = {
    "notepad": {
        "canonical": "Notepad",
        "aliases": ["notepad", "notepd", "notpad", "text editor", "नोटपॅड", "नोटपैड", "नोंदवही"],
        "category": "Productivity",
    },
    "calculator": {
        "canonical": "Calculator",
        "aliases": ["calculator", "calc", "calculater", "कालकुलेटर", "कॅल्क्युलेटर", "कैलकुलेटर", "गणकयंत्र", "hisaab"],
        "category": "Utilities",
    },
    "chrome": {
        "canonical": "Chrome",
        "aliases": ["chrome", "google chrome", "क्रोम", "गूगल क्रोम", "gchrome", "browser"],
        "category": "Browsers",
    },
    "explorer": {
        "canonical": "File Explorer",
        "aliases": ["explorer", "file explorer", "files", "फाइल एक्सप्लोरर", "एक्सप्लोरर", "माय कॉम्प्युटर"],
        "category": "System",
    },
    "paint": {
        "canonical": "Paint",
        "aliases": ["paint", "mspaint", "पेंट", "चित्र"],
        "category": "Creativity",
    },
    "settings": {
        "canonical": "Settings",
        "aliases": ["settings", "windows settings", "सेटिंग्ज", "सेटिंग्स"],
        "category": "System",
    },
    "taskmgr": {
        "canonical": "Task Manager",
        "aliases": ["task manager", "taskmgr", "टास्क मॅनेजर", "टास्क मैनेजर"],
        "category": "System",
    },
    "vscode": {
        "canonical": "Visual Studio Code",
        "aliases": ["code", "vscode", "vs code", "visual studio code"],
        "category": "Development",
    },
    "spotify": {
        "canonical": "Spotify",
        "aliases": ["spotify", "स्पॉटिफाय"],
        "category": "Media",
    },
    "edge": {
        "canonical": "Microsoft Edge",
        "aliases": ["edge", "microsoft edge", "मायक्रोसॉफ्ट एज"],
        "category": "Browsers",
    },
}


import re

def lookup_canonical_app(query: str) -> Optional[Tuple[str, str, float]]:
    """
    Matches an application query against known aliases and returns (canonical_name, raw_matched, confidence).
    """
    clean = query.strip().lower()
    clean_no_ext = clean.replace(".exe", "")

    # 1. Exact canonical or alias match
    for app_id, data in KNOWN_APPLICATIONS.items():
        if clean_no_ext == data["canonical"].lower():
            return data["canonical"], clean, 1.0
        for alias in data["aliases"]:
            if clean_no_ext == alias.lower():
                return data["canonical"], clean, 1.0

    # 2. Whole-word match (using regex word boundaries, avoiding substring collisions on generic words like 'file')
    for app_id, data in KNOWN_APPLICATIONS.items():
        for alias in data["aliases"]:
            alias_lower = alias.lower()
            if alias_lower in ("files", "browser", "code", "text editor"):
                # Generic terms must match as complete token
                if clean_no_ext == alias_lower:
                    return data["canonical"], clean, 1.0
                continue
            pattern = rf"\b{re.escape(alias_lower)}\b"
            if re.search(pattern, clean_no_ext):
                return data["canonical"], clean, 0.90

    return None
