"""
FUSION-AI — Windows Application Discovery Service
Multi-source, comprehensive discovery of installed Windows applications across:
1. Standard built-in Windows system tools & protocols
2. Windows App Paths registry (HKLM & HKCU)
3. Start Menu shortcuts (.lnk) with real target & argument resolution via WScript.Shell
4. Windows Registry Uninstall keys (HKCU & HKLM 32/64-bit views)
5. Genuine UWP / Windows Store packaged applications (verified AUMIDs containing '!')
Provides persistent caching, fuzzy matching, alias disambiguation, and verified launch targets.
"""

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
import difflib
import json
import logging
import os
import platform
import re
import subprocess
import threading
import time

from backend.core.config import STORAGE_MANAGER
from backend.core.database import get_db

logger = logging.getLogger("fusion.device.discovery")


@dataclass
class DiscoveredApp:
    id: str
    name: str
    executable: str
    launch_method: str  # "exe", "lnk", "uwp", "system", "protocol"
    publisher: str = "Unknown"
    version: str = ""
    source: str = "system"  # "system", "app_paths", "start_menu", "registry", "uwp", "winget"
    category: str = "General"
    aliases: List[str] = field(default_factory=list)
    arguments: str = ""
    working_dir: str = ""
    icon: str = "app"
    is_available: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# Category inference keywords
CATEGORY_KEYWORDS = {
    "Development": ["code", "studio", "visual studio", "python", "git", "terminal", "powershell", "cmd", "node", "ide", "compiler", "arduino", "android studio", "antigravity", "postman", "docker"],
    "Browsers": ["chrome", "edge", "firefox", "brave", "opera", "browser", "safari", "vivaldi"],
    "Productivity": ["office", "word", "excel", "powerpoint", "onenote", "access", "outlook", "notepad", "notes", "reader", "acrobat", "pdf", "slack", "teams", "notion"],
    "Media": ["spotify", "vlc", "player", "music", "video", "photos", "camera", "voice recorder", "sound", "blender", "paint", "mspaint", "photoshop", "gimp", "obs"],
    "Utilities": ["calculator", "calc", "clock", "weather", "settings", "task manager", "taskmgr", "explorer", "file explorer", "zip", "7-zip", "winrar"],
    "Gaming": ["steam", "game", "asphalt", "xbox", "epic", "play", "roblox", "minecraft", "riot", "discord"],
    "System": ["control panel", "device manager", "disk", "services", "system", "registry", "cleanup", "settings"],
}

# Standard built-in applications
BUILTIN_APPS = [
    {
        "id": "app_notepad",
        "name": "Notepad",
        "executable": "notepad.exe",
        "launch_method": "exe",
        "publisher": "Microsoft Corporation",
        "category": "Productivity",
        "aliases": ["notepad", "note", "editor", "text editor", "नोंदवही", "नोटपैड"],
        "icon": "note",
    },
    {
        "id": "app_calculator",
        "name": "Calculator",
        "executable": "calc.exe",
        "launch_method": "exe",
        "publisher": "Microsoft Corporation",
        "category": "Utilities",
        "aliases": ["calc", "calculator", "कॅल्क्युलेटर", "कैलकुलेटर", "math"],
        "icon": "calc",
    },
    {
        "id": "app_paint",
        "name": "Paint",
        "executable": "mspaint.exe",
        "launch_method": "exe",
        "publisher": "Microsoft Corporation",
        "category": "Media",
        "aliases": ["paint", "mspaint", "draw", "drawing", "पेंट"],
        "icon": "image",
    },
    {
        "id": "app_explorer",
        "name": "File Explorer",
        "executable": "explorer.exe",
        "launch_method": "exe",
        "publisher": "Microsoft Corporation",
        "category": "System",
        "aliases": ["explorer", "file explorer", "files", "my computer", "folders", "windows explorer"],
        "icon": "folder",
    },
    {
        "id": "app_cmd",
        "name": "Command Prompt",
        "executable": "cmd.exe",
        "launch_method": "exe",
        "publisher": "Microsoft Corporation",
        "category": "Development",
        "aliases": ["cmd", "command prompt", "terminal", "command line"],
        "icon": "terminal",
    },
    {
        "id": "app_powershell",
        "name": "PowerShell",
        "executable": "powershell.exe",
        "launch_method": "exe",
        "publisher": "Microsoft Corporation",
        "category": "Development",
        "aliases": ["powershell", "ps", "posh", "powershell terminal"],
        "icon": "terminal",
    },
    {
        "id": "app_taskmgr",
        "name": "Task Manager",
        "executable": "taskmgr.exe",
        "launch_method": "exe",
        "publisher": "Microsoft Corporation",
        "category": "System",
        "aliases": ["task manager", "taskmgr", "processes", "task list"],
        "icon": "system",
    },
    {
        "id": "app_settings",
        "name": "Windows Settings",
        "executable": "ms-settings:",
        "launch_method": "protocol",
        "publisher": "Microsoft Corporation",
        "category": "System",
        "aliases": ["settings", "windows settings", "pc settings", "system settings", "control settings"],
        "icon": "settings",
    },
    {
        "id": "app_devmgmt",
        "name": "Device Manager",
        "executable": "devmgmt.msc",
        "launch_method": "system",
        "publisher": "Microsoft Corporation",
        "category": "System",
        "aliases": ["device manager", "devmgmt", "hardware manager"],
        "icon": "system",
    },
    {
        "id": "app_control",
        "name": "Control Panel",
        "executable": "control.exe",
        "launch_method": "exe",
        "publisher": "Microsoft Corporation",
        "category": "System",
        "aliases": ["control panel", "control", "controlpanel"],
        "icon": "system",
    },
]

# Common aliases dictionary for natural language mapping
NATURAL_ALIASES = {
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "google chrome browser": "Google Chrome",
    "edge": "Microsoft Edge",
    "ms edge": "Microsoft Edge",
    "microsoft edge": "Microsoft Edge",
    "brave": "Brave Browser",
    "brave browser": "Brave Browser",
    "vs code": "Visual Studio Code",
    "vscode": "Visual Studio Code",
    "code": "Visual Studio Code",
    "visual studio code": "Visual Studio Code",
    "word": "Microsoft Word",
    "ms word": "Microsoft Word",
    "microsoft word": "Microsoft Word",
    "excel": "Microsoft Excel",
    "ms excel": "Microsoft Excel",
    "microsoft excel": "Microsoft Excel",
    "powerpoint": "Microsoft PowerPoint",
    "ppt": "Microsoft PowerPoint",
    "ms powerpoint": "Microsoft PowerPoint",
    "microsoft powerpoint": "Microsoft PowerPoint",
    "outlook": "Microsoft Outlook",
    "ms outlook": "Microsoft Outlook",
    "onenote": "Microsoft OneNote",
    "ms onenote": "Microsoft OneNote",
    "access": "Microsoft Access",
    "ms access": "Microsoft Access",
    "spotify": "Spotify",
    "spotify music": "Spotify",
    "discord": "Discord",
    "whatsapp": "WhatsApp",
    "telegram": "Telegram",
    "vlc": "VLC media player",
    "vlc player": "VLC media player",
    "steam": "Steam",
    "adobe reader": "Adobe Acrobat Reader",
    "acrobat reader": "Adobe Acrobat Reader",
    "pdf reader": "Adobe Acrobat Reader",
    "android studio": "Android Studio",
    "settings": "Windows Settings",
    "windows settings": "Windows Settings",
    "explorer": "File Explorer",
    "file explorer": "File Explorer",
    "task manager": "Task Manager",
    "taskmgr": "Task Manager",
    "device manager": "Device Manager",
    "notepad": "Notepad",
    "calculator": "Calculator",
    "calc": "Calculator",
    "paint": "Paint",
}


def _slugify(text: str) -> str:
    clean = re.sub(r"[^\w\s-]", "", text.strip().lower())
    return re.sub(r"[\s_-]+", "_", clean).strip("_")


def _infer_category(name: str, path: str = "", publisher: str = "") -> str:
    combined = f"{name} {path} {publisher}".lower()
    for cat, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in combined for kw in keywords):
            return cat
    return "General"


class AppDiscoveryService:
    """Thread-safe Windows Application Discovery & Inventory Manager."""

    _instance: Optional["AppDiscoveryService"] = None
    _lock = threading.RLock()

    def __init__(self):
        self._apps: Dict[str, DiscoveredApp] = {}
        self._name_index: Dict[str, str] = {}  # alias/name lowercase -> app_id
        self._status: str = "idle"  # "idle", "scanning", "completed", "error"
        self._last_scan_time: float = 0.0
        self._last_error: Optional[str] = None
        self._cache_file = STORAGE_MANAGER.root / "apps_inventory.json"
        self._init_db_table()
        self._load_cache()

    @classmethod
    def get_instance(cls) -> "AppDiscoveryService":
        with cls._lock:
            if cls._instance is None:
                cls._instance = AppDiscoveryService()
            return cls._instance

    def _init_db_table(self) -> None:
        try:
            with get_db() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS discovered_apps (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        executable TEXT NOT NULL,
                        launch_method TEXT NOT NULL,
                        publisher TEXT,
                        version TEXT,
                        source TEXT,
                        category TEXT,
                        aliases TEXT,
                        arguments TEXT DEFAULT '',
                        working_dir TEXT DEFAULT '',
                        is_available INTEGER DEFAULT 1,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
        except Exception as e:
            logger.warning(f"Could not initialize discovered_apps table: {e}")

    def _load_cache(self) -> None:
        # 1. Seed built-ins
        for b in BUILTIN_APPS:
            app = DiscoveredApp(
                id=b["id"],
                name=b["name"],
                executable=b["executable"],
                launch_method=b["launch_method"],
                publisher=b["publisher"],
                source="system",
                category=b["category"],
                aliases=b["aliases"],
                icon=b["icon"],
            )
            self._apps[app.id] = app

        # 2. Load from disk cache if present
        needs_rescan = False
        current_profile = os.environ.get("USERPROFILE", "").lower()
        if self._cache_file.exists():
            try:
                data = json.loads(self._cache_file.read_text(encoding="utf-8"))
                cached_profile = (data.get("user_profile") or "").lower()
                if cached_profile and current_profile and cached_profile != current_profile:
                    logger.info(f"Apps cache profile mismatch ({cached_profile} != {current_profile}); scheduling rescan.")
                    needs_rescan = True

                stale_count = 0
                for item in data.get("apps", []):
                    exe_path = item.get("executable", "") or ""
                    launch_method = item.get("launch_method", "exe")
                    is_abs_file = (
                        launch_method in ("exe", "lnk")
                        and exe_path
                        and (os.path.isabs(exe_path) or ":\\" in exe_path or ":/" in exe_path)
                    )
                    if is_abs_file and platform.system() == "Windows" and not os.path.exists(exe_path):
                        stale_count += 1
                        # Detect cached paths from a different Windows user profile
                        if "\\users\\" in exe_path.lower() and current_profile and not exe_path.lower().startswith(current_profile):
                            needs_rescan = True
                        # Do not overwrite working built-ins with broken cached paths
                        if item["id"] in self._apps:
                            continue

                    if launch_method != "lnk" and os.path.basename(exe_path).lower() in (
                        "chrome_proxy.exe", "msedge_proxy.exe", "brave_proxy.exe"
                    ):
                        needs_rescan = True
                    app = DiscoveredApp(
                        id=item["id"],
                        name=item["name"],
                        executable=exe_path,
                        launch_method=launch_method,
                        publisher=item.get("publisher", "Unknown"),
                        version=item.get("version", ""),
                        source=item.get("source", "system"),
                        category=item.get("category", "General"),
                        aliases=item.get("aliases", []),
                        arguments=item.get("arguments", ""),
                        working_dir=item.get("working_dir", ""),
                        icon=item.get("icon", "app"),
                        is_available=bool(item.get("is_available", True)),
                    )
                    self._apps[app.id] = app
                self._last_scan_time = data.get("last_scan_time", 0.0)
                self._status = "completed"
                if stale_count >= 2:
                    needs_rescan = True
            except Exception as e:
                logger.warning(f"Failed to load apps cache from {self._cache_file}: {e}")
                needs_rescan = True

        # If cache was empty, stale, or has no verified third-party apps, run an immediate scan
        if needs_rescan or len(self._apps) <= len(BUILTIN_APPS):
            try:
                self.scan(force=True)
            except Exception:
                pass

        self._rebuild_index()

    def _save_cache(self) -> None:
        try:
            data = {
                "last_scan_time": self._last_scan_time,
                "user_profile": os.environ.get("USERPROFILE", ""),
                "count": len(self._apps),
                "apps": [app.to_dict() for app in self._apps.values()],
            }
            self._cache_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

            # Also persist to SQLite
            with get_db() as conn:
                for app in self._apps.values():
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO discovered_apps
                        (id, name, executable, launch_method, publisher, version, source, category, aliases, arguments, working_dir, is_available)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            app.id,
                            app.name,
                            app.executable,
                            app.launch_method,
                            app.publisher,
                            app.version,
                            app.source,
                            app.category,
                            json.dumps(app.aliases),
                            app.arguments,
                            app.working_dir,
                            1 if app.is_available else 0,
                        ),
                    )
        except Exception as e:
            logger.warning(f"Failed to save apps cache: {e}")

    def _rebuild_index(self) -> None:
        index: Dict[str, str] = {}

        for app in self._apps.values():
            name_clean = app.name.lower().strip()
            index[name_clean] = app.id
            slug = _slugify(name_clean)
            index[slug] = app.id
            index[f"{name_clean}.exe"] = app.id

            # Index by executable basename
            if app.executable:
                exe_lower = app.executable.lower().strip()
                base = os.path.basename(exe_lower)
                index[base] = app.id
                if base.endswith(".exe"):
                    index[base[:-4]] = app.id

            # Index by all declared aliases
            for alias in app.aliases:
                clean = alias.strip().lower()
                if clean:
                    index[clean] = app.id
                    clean_slug = _slugify(clean)
                    if clean_slug:
                        index[clean_slug] = app.id
                    if not clean.endswith(".exe"):
                        index[f"{clean}.exe"] = app.id

        # Map natural common aliases to discovered apps
        for nat_alias, target_name in NATURAL_ALIASES.items():
            target_slug = _slugify(target_name)
            # Find matching app id
            matched_id = None
            if target_name.lower() in index:
                matched_id = index[target_name.lower()]
            elif target_slug in index:
                matched_id = index[target_slug]
            else:
                for a in self._apps.values():
                    if a.name.lower() == target_name.lower():
                        matched_id = a.id
                        break

            if matched_id:
                index[nat_alias.lower()] = matched_id
                index[_slugify(nat_alias)] = matched_id
                if not nat_alias.endswith(".exe"):
                    index[f"{nat_alias.lower()}.exe"] = matched_id

        self._name_index = index

    def get_status(self) -> Dict[str, Any]:
        return {
            "status": self._status,
            "apps_count": len(self._apps),
            "last_scan_time": self._last_scan_time,
            "last_error": self._last_error,
            "os": platform.system(),
        }

    def get_all_apps(self) -> List[DiscoveredApp]:
        return sorted(list(self._apps.values()), key=lambda a: a.name.lower())

    def get_app(self, app_id: str) -> Optional[DiscoveredApp]:
        return self._apps.get(app_id)

    def search(self, query: str, limit: int = 25) -> List[DiscoveredApp]:
        q = query.strip().lower()
        if not q:
            return self.get_all_apps()[:limit]

        # Exact match in name index
        exact_id = self._name_index.get(q) or self._name_index.get(_slugify(q))
        if exact_id and exact_id in self._apps:
            matches = [self._apps[exact_id]]
        else:
            matches = []

        seen = {m.id for m in matches}
        for app in self._apps.values():
            if app.id in seen:
                continue
            name_lower = app.name.lower()
            if (
                q in name_lower
                or any(q in a.lower() for a in app.aliases)
                or (app.executable and q in os.path.basename(app.executable).lower())
            ):
                matches.append(app)
                seen.add(app.id)
                if len(matches) >= limit:
                    break

        return matches

    def find_matches(self, query: str, cutoff: float = 0.65) -> List[Tuple[DiscoveredApp, float]]:
        """Returns candidate apps sorted by match similarity score."""
        q = query.strip().lower()
        if not q:
            return []

        # Strip command verbs
        cleaned = re.sub(r"^(?:open|launch|start|run|show|check|खोलो|उघडा|सुरू करा)\s+", "", q).strip()
        cleaned_slug = _slugify(cleaned)

        # 1. Exact match gets score 1.0
        exact_id = self._name_index.get(cleaned) or self._name_index.get(cleaned_slug)
        if exact_id and exact_id in self._apps:
            return [(self._apps[exact_id], 1.0)]

        # Check known aliases mapping
        if cleaned in NATURAL_ALIASES:
            alias_target = NATURAL_ALIASES[cleaned].lower()
            target_id = self._name_index.get(alias_target) or self._name_index.get(_slugify(alias_target))
            if target_id and target_id in self._apps:
                return [(self._apps[target_id], 1.0)]
            for app in self._apps.values():
                if app.name.lower() == alias_target or alias_target in app.name.lower() or app.name.lower() in alias_target:
                    return [(app, 1.0)]

        scored: List[Tuple[DiscoveredApp, float]] = []
        for app in self._apps.values():
            name_lower = app.name.lower()
            name_slug = _slugify(name_lower)
            scores = [
                difflib.SequenceMatcher(None, cleaned, name_lower).ratio(),
                difflib.SequenceMatcher(None, cleaned_slug, name_slug).ratio(),
            ]
            for a in app.aliases:
                scores.append(difflib.SequenceMatcher(None, cleaned, a.lower()).ratio())
                scores.append(difflib.SequenceMatcher(None, cleaned_slug, _slugify(a)).ratio())

            # Substring bonus
            if cleaned in name_lower or any(cleaned in a.lower() for a in app.aliases):
                scores.append(0.85)
            if cleaned_slug and cleaned_slug in name_slug:
                scores.append(0.85)

            max_score = max(scores)
            if max_score >= cutoff:
                scored.append((app, max_score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored

    def resolve_app(self, query: str) -> Optional[DiscoveredApp]:
        """Resolves an application by exact name, alias, filename, or closest fuzzy match."""
        candidates = self.find_matches(query, cutoff=0.70)
        if not candidates:
            return None
        return candidates[0][0]

    def resolve_app_with_disambiguation(self, query: str) -> Dict[str, Any]:
        """
        Resolves an application while checking for ambiguity among multiple close matches.
        Returns:
            {"status": "resolved", "app": DiscoveredApp} or
            {"status": "ambiguous", "candidates": [DiscoveredApp, ...]} or
            {"status": "not_found"}
        """
        candidates = self.find_matches(query, cutoff=0.68)
        if not candidates:
            return {"status": "not_found", "app": None}

        top_app, top_score = candidates[0]
        if top_score >= 0.90 or len(candidates) == 1:
            return {"status": "resolved", "app": top_app}

        # Check if second candidate is close in similarity (within 0.06 of top score)
        second_app, second_score = candidates[1]
        if (top_score - second_score) <= 0.06 and top_app.name.lower() != second_app.name.lower():
            ambiguous_list = [c[0] for c in candidates[:4] if (top_score - c[1]) <= 0.12]
            return {"status": "ambiguous", "candidates": ambiguous_list, "app": None}

        return {"status": "resolved", "app": top_app}

    def scan(self, force: bool = False) -> Dict[str, Any]:
        """Scans the local Windows machine across all verified sources synchronously."""
        if platform.system() != "Windows":
            logger.info("Non-Windows OS detected; returning built-in apps inventory.")
            self._status = "completed"
            return self.get_status()

        self._status = "scanning"
        start_time = time.time()
        discovered: Dict[str, DiscoveredApp] = {}

        # 1. Seed built-ins
        for b in BUILTIN_APPS:
            app = DiscoveredApp(
                id=b["id"],
                name=b["name"],
                executable=b["executable"],
                launch_method=b["launch_method"],
                publisher=b["publisher"],
                source="system",
                category=b["category"],
                aliases=list(b["aliases"]),
                icon=b["icon"],
            )
            discovered[app.id] = app

        try:
            # 2. Windows App Paths Registry (direct verified executable paths)
            self._scan_app_paths(discovered)

            # 3. Start Menu Shortcuts with COM Target Resolution
            self._scan_start_menu_shortcuts(discovered)

            # 4. Windows Registry Uninstall Keys
            self._scan_registry_uninstall(discovered)

            # 5. UWP & Store Packaged Apps (verified AUMIDs containing '!')
            self._scan_uwp_start_apps(discovered)

            with self._lock:
                self._apps = discovered
                self._last_scan_time = time.time()
                self._status = "completed"
                self._last_error = None
                self._rebuild_index()
                self._save_cache()

            duration = round(time.time() - start_time, 2)
            logger.info(f"App discovery completed: found {len(discovered)} applications in {duration}s.")
            return {
                "status": "completed",
                "apps_count": len(discovered),
                "duration_seconds": duration,
                "last_scan_time": self._last_scan_time,
            }

        except Exception as err:
            self._status = "error"
            self._last_error = str(err)
            logger.error(f"Error during app discovery scan: {err}", exc_info=True)
            return {
                "status": "error",
                "error": str(err),
                "apps_count": len(self._apps),
            }

    def scan_background(self) -> None:
        """Triggers scan in an asynchronous background daemon thread."""
        thread = threading.Thread(target=self.scan, kwargs={"force": True}, daemon=True)
        thread.start()

    # ── Source Scanners ───────────────────────────────────────────────

    def _scan_app_paths(self, inventory: Dict[str, DiscoveredApp]) -> None:
        """Inspects HKLM and HKCU App Paths for registered executables."""
        try:
            import winreg
        except ImportError:
            return

        targets = [
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\App Paths", 0),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\App Paths", winreg.KEY_WOW64_32KEY),
        ]

        for root, subkey, flags in targets:
            try:
                with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ | flags) as key:
                    count = winreg.QueryInfoKey(key)[0]
                    for i in range(count):
                        try:
                            sub_name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, sub_name, 0, winreg.KEY_READ | flags) as app_key:
                                target_path = None
                                try:
                                    val, _ = winreg.QueryValueEx(app_key, "")
                                    if val:
                                        target_path = os.path.expandvars(val.strip().strip('"'))
                                except FileNotFoundError:
                                    continue

                                if not target_path or not os.path.exists(target_path) or not target_path.lower().endswith(".exe"):
                                    continue

                                # Deriving friendly name
                                base_exe = sub_name[:-4] if sub_name.lower().endswith(".exe") else sub_name
                                display_name = base_exe.replace("-", " ").replace("_", " ").title()

                                # Known mappings
                                b_low = base_exe.lower()
                                if "chrome" in b_low:
                                    display_name = "Google Chrome"
                                elif "msedge" in b_low:
                                    display_name = "Microsoft Edge"
                                elif "excel" in b_low:
                                    display_name = "Microsoft Excel"
                                elif "powerpnt" in b_low:
                                    display_name = "Microsoft PowerPoint"
                                elif "brave" in b_low:
                                    display_name = "Brave Browser"
                                elif "acrord" in b_low:
                                    display_name = "Adobe Acrobat Reader"
                                elif "copilotapp" in b_low:
                                    display_name = "Microsoft Copilot"
                                elif "outlook" in b_low:
                                    display_name = "Microsoft Outlook"
                                elif "onenote" in b_low:
                                    display_name = "Microsoft OneNote"

                                slug = f"app_{_slugify(display_name)}"
                                aliases = [display_name.lower(), base_exe.lower()]
                                if display_name == "Google Chrome":
                                    aliases.extend(["chrome", "google chrome"])
                                elif display_name == "Microsoft Edge":
                                    aliases.extend(["edge", "ms edge", "microsoft edge"])
                                elif display_name == "Microsoft Excel":
                                    aliases.extend(["excel", "ms excel", "spreadsheet"])
                                elif display_name == "Microsoft PowerPoint":
                                    aliases.extend(["powerpoint", "ppt", "power point"])
                                elif display_name == "Adobe Acrobat Reader":
                                    aliases.extend(["adobe reader", "acrobat reader", "pdf reader"])

                                working_dir = ""
                                try:
                                    p_val, _ = winreg.QueryValueEx(app_key, "Path")
                                    if p_val:
                                        working_dir = os.path.expandvars(p_val.strip().strip('"'))
                                except FileNotFoundError:
                                    working_dir = os.path.dirname(target_path)

                                category = _infer_category(display_name, target_path, "")
                                inventory[slug] = DiscoveredApp(
                                    id=slug,
                                    name=display_name,
                                    executable=target_path,
                                    launch_method="exe",
                                    publisher="Discovered",
                                    source="app_paths",
                                    category=category,
                                    aliases=list(set(aliases)),
                                    working_dir=working_dir,
                                )
                        except Exception:
                            continue
            except Exception:
                continue

    def _scan_start_menu_shortcuts(self, inventory: Dict[str, DiscoveredApp]) -> None:
        """Finds .lnk files across user & system Start Menus and resolves targets via COM."""
        paths_to_scan = []
        appdata = os.environ.get("APPDATA")
        programdata = os.environ.get("PROGRAMDATA")
        userprofile = os.environ.get("USERPROFILE")
        public = os.environ.get("PUBLIC")

        if appdata:
            paths_to_scan.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
        if programdata:
            paths_to_scan.append(Path(programdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
        if userprofile:
            paths_to_scan.append(Path(userprofile) / "Desktop")
        if public:
            paths_to_scan.append(Path(public) / "Desktop")

        # Initialize WScript.Shell COM object if available
        shell_obj = None
        try:
            import win32com.client
            shell_obj = win32com.client.Dispatch("WScript.Shell")
        except Exception:
            pass

        for base_path in paths_to_scan:
            try:
                if not base_path.exists():
                    continue

                for lnk_path in base_path.rglob("*.lnk"):
                    try:
                        name = lnk_path.stem.strip()
                        if not name:
                            continue

                        # Filter helper tools, uninstallers, system noise
                        if name.startswith("$") or name in ("Administrative Tools", "Startup", "Accessibility"):
                            continue
                        if re.search(r"\b(uninstall|remove|setup|manual|readme|license|website|url|documentation|help)\b", name, re.IGNORECASE):
                            continue

                        resolved_target = str(lnk_path)
                        launch_method = "lnk"
                        args = ""
                        working_dir = ""

                        if shell_obj:
                            try:
                                sc = shell_obj.CreateShortcut(str(lnk_path))
                                tp = os.path.expandvars((sc.TargetPath or "").strip().strip('"'))
                                sc_args = sc.Arguments or ""
                                tp_base = os.path.basename(tp).lower()
                                is_browser_pwa = tp_base in ("chrome_proxy.exe", "msedge_proxy.exe", "brave_proxy.exe") or (
                                    "--app-id=" in sc_args.lower() or "--app=" in sc_args.lower()
                                )
                                if tp and os.path.exists(tp) and tp.lower().endswith(".exe") and not is_browser_pwa:
                                    # Ignore uninstaller executables
                                    if not re.search(r"\b(unins|uninstall|setup|helper|crashpad)\b", tp_base, re.IGNORECASE):
                                        resolved_target = tp
                                        launch_method = "exe"
                                        args = sc_args
                                        working_dir = os.path.expandvars(sc.WorkingDirectory or "")
                            except Exception:
                                pass

                        # Clean display name & aliases
                        clean_name = name
                        slug = f"app_{_slugify(name)}"
                        aliases = [name.lower()]

                        n_low = name.lower()
                        if "visual studio code" in n_low or n_low == "code":
                            clean_name = "Visual Studio Code"
                            slug = "app_visual_studio_code"
                            aliases.extend(["vs code", "vscode", "code", "visual studio code", "vsc"])
                        elif "android studio" in n_low:
                            clean_name = "Android Studio"
                            aliases.extend(["android studio", "studio"])
                        elif "chrome" in n_low:
                            clean_name = "Google Chrome"
                            aliases.extend(["chrome", "google chrome"])
                        elif "edge" in n_low:
                            clean_name = "Microsoft Edge"
                            aliases.extend(["edge", "ms edge", "microsoft edge"])
                        elif "discord" in n_low:
                            clean_name = "Discord"
                            aliases.extend(["discord"])
                        elif "spotify" in n_low:
                            clean_name = "Spotify"
                            aliases.extend(["spotify"])

                        category = _infer_category(clean_name, resolved_target, "")

                        # Prefer direct executable targets over previous stubs
                        if slug not in inventory or launch_method == "exe":
                            inventory[slug] = DiscoveredApp(
                                id=slug,
                                name=clean_name,
                                executable=resolved_target,
                                launch_method=launch_method,
                                publisher="Discovered",
                                source="start_menu",
                                category=category,
                                aliases=list(set(aliases)),
                                arguments=args,
                                working_dir=working_dir,
                            )
                        else:
                            # Merge aliases
                            inventory[slug].aliases = list(set(inventory[slug].aliases + aliases))

                    except Exception:
                        continue
            except Exception:
                continue

    def _scan_registry_uninstall(self, inventory: Dict[str, DiscoveredApp]) -> None:
        """Inspects HKCU and HKLM uninstall registry branches for installed software."""
        try:
            import winreg
        except ImportError:
            return

        targets = [
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", 0),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", winreg.KEY_WOW64_64KEY),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", winreg.KEY_WOW64_32KEY),
        ]

        for root, subkey, flags in targets:
            try:
                with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ | flags) as key:
                    count = winreg.QueryInfoKey(key)[0]
                    for i in range(count):
                        try:
                            sub_name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, sub_name, 0, winreg.KEY_READ | flags) as app_key:
                                display_name = None
                                try:
                                    display_name, _ = winreg.QueryValueEx(app_key, "DisplayName")
                                except FileNotFoundError:
                                    continue

                                if not display_name or not isinstance(display_name, str):
                                    continue

                                display_name = display_name.strip()
                                if re.search(r"\b(update|service pack|redistributable|hotfix|security update|sdk|driver)\b", display_name, re.IGNORECASE):
                                    continue

                                publisher = "Unknown"
                                try:
                                    publisher, _ = winreg.QueryValueEx(app_key, "Publisher")
                                except FileNotFoundError:
                                    pass

                                version = ""
                                try:
                                    version, _ = winreg.QueryValueEx(app_key, "DisplayVersion")
                                except FileNotFoundError:
                                    pass

                                display_icon = ""
                                try:
                                    display_icon, _ = winreg.QueryValueEx(app_key, "DisplayIcon")
                                    if display_icon:
                                        display_icon = display_icon.split(",")[0].strip().strip('"')
                                except FileNotFoundError:
                                    pass

                                install_loc = ""
                                try:
                                    install_loc, _ = winreg.QueryValueEx(app_key, "InstallLocation")
                                except FileNotFoundError:
                                    pass

                                exe_target = ""
                                if display_icon and display_icon.lower().endswith(".exe") and os.path.exists(display_icon):
                                    if not re.search(r"\b(unins|uninstall|setup)\b", os.path.basename(display_icon), re.IGNORECASE):
                                        exe_target = display_icon
                                elif install_loc and os.path.isdir(install_loc):
                                    exes = [e for e in Path(install_loc).glob("*.exe") if not re.search(r"\b(unins|uninstall|setup|helper|crashpad)\b", e.name, re.IGNORECASE)]
                                    if exes:
                                        exe_target = str(exes[0])

                                slug = f"app_{_slugify(display_name)}"
                                category = _infer_category(display_name, exe_target, str(publisher))

                                if slug not in inventory and exe_target:
                                    inventory[slug] = DiscoveredApp(
                                        id=slug,
                                        name=display_name,
                                        executable=exe_target,
                                        launch_method="exe",
                                        publisher=str(publisher) if publisher else "Unknown",
                                        version=str(version) if version else "",
                                        source="registry",
                                        category=category,
                                        aliases=[display_name.lower(), _slugify(display_name).replace("_", " ")],
                                        is_available=True,
                                    )
                                elif slug in inventory:
                                    # Enrich existing metadata
                                    if publisher and inventory[slug].publisher in ("Unknown", "Discovered"):
                                        inventory[slug].publisher = str(publisher)
                                    if version and not inventory[slug].version:
                                        inventory[slug].version = str(version)
                                    if exe_target and inventory[slug].launch_method != "exe":
                                        inventory[slug].executable = exe_target
                                        inventory[slug].launch_method = "exe"

                        except Exception:
                            continue
            except Exception:
                continue

    def _scan_uwp_start_apps(self, inventory: Dict[str, DiscoveredApp]) -> None:
        """Retrieves genuine UWP packaged apps from PowerShell Get-StartApps."""
        try:
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
            if proc.returncode != 0 or not proc.stdout.strip():
                return

            raw = json.loads(proc.stdout.strip())
            items = raw if isinstance(raw, list) else [raw]

            for item in items:
                name = item.get("Name", "").strip()
                app_id = item.get("AppID", "").strip()
                if not name or not app_id:
                    continue

                if re.search(r"\b(uninstall|remove|documentation|manual|help|readme)\b", name, re.IGNORECASE):
                    continue

                slug = f"app_{_slugify(name)}"

                # A true UWP application has an AppUserModelId containing '!'
                # (e.g. SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify)
                is_genuine_uwp = "!" in app_id

                if is_genuine_uwp:
                    category = _infer_category(name, app_id, "Microsoft Store")
                    aliases = [name.lower(), _slugify(name).replace("_", " ")]
                    if "spotify" in name.lower():
                        aliases.extend(["spotify", "spotify music"])

                    # If this app already exists with a verified exe or shortcut, preserve the exe launch method
                    if slug not in inventory or inventory[slug].launch_method not in ("exe", "lnk"):
                        inventory[slug] = DiscoveredApp(
                            id=slug,
                            name=name,
                            executable=app_id,
                            launch_method="uwp",
                            publisher="Microsoft Store",
                            source="uwp",
                            category=category,
                            aliases=list(set(aliases)),
                        )
                elif "\\" in app_id and app_id.lower().endswith(".exe") and os.path.exists(app_id):
                    # Direct Win32 path returned by Get-StartApps
                    if slug not in inventory:
                        inventory[slug] = DiscoveredApp(
                            id=slug,
                            name=name,
                            executable=app_id,
                            launch_method="exe",
                            publisher="Discovered",
                            source="start_menu",
                            category=_infer_category(name, app_id, ""),
                            aliases=[name.lower(), _slugify(name).replace("_", " ")],
                        )

        except Exception as e:
            logger.warning(f"Get-StartApps discovery failed: {e}")


def get_discovery_service() -> AppDiscoveryService:
    return AppDiscoveryService.get_instance()
