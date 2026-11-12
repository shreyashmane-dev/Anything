"""
FUSION-AI — Windows Package Manager (winget) Integration
Provides missing application detection, package repository searching,
human-in-the-loop installation proposals, and automated post-install rescanning.
Honest failure reporting when winget is unavailable or disabled.
"""

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional
import logging
import re
import subprocess
import time

from backend.core.security.audit import log_security_event
from backend.core.security.guardrails import requires_confirmation

logger = logging.getLogger("fusion.device.winget")


@dataclass
class WingetPackage:
    name: str
    id: str
    version: str
    source: str = "winget"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class WingetManager:
    """Manages Windows Package Manager searches and confirmed installations."""

    def __init__(self):
        self._is_available: Optional[bool] = None
        self._last_check_time: float = 0.0

    def is_available(self) -> bool:
        """Checks if winget.exe is genuinely functional on this host."""
        now = time.time()
        if self._is_available is not None and (now - self._last_check_time) < 60:
            return self._is_available

        self._last_check_time = now
        try:
            # Test executing winget with short timeout
            res = subprocess.run(
                ["winget", "--version"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            # Output should look like "v1.7..." or contain version numbers
            if res.returncode == 0 and res.stdout.strip():
                self._is_available = True
            else:
                self._is_available = False
        except Exception:
            self._is_available = False

        return self._is_available

    def search_packages(self, query: str, limit: int = 5) -> Dict[str, Any]:
        """Searches Windows Package Manager repository for matching software."""
        clean_query = query.strip()
        if not clean_query:
            return {"available": self.is_available(), "results": [], "query": query}

        if not self.is_available():
            return {
                "available": False,
                "results": [],
                "query": clean_query,
                "error": "Windows Package Manager (winget) is not functional or configured on this desktop.",
                "message": f"Cannot search winget for '{clean_query}': winget runtime is unavailable on this host.",
            }

        try:
            cmd = ["winget", "search", clean_query, "--accept-source-agreements"]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if res.returncode != 0 and not res.stdout:
                return {
                    "available": True,
                    "results": [],
                    "query": clean_query,
                    "message": f"No winget packages found for '{clean_query}'.",
                }

            packages = self._parse_winget_table(res.stdout, limit=limit)
            return {
                "available": True,
                "results": [pkg.to_dict() for pkg in packages],
                "query": clean_query,
                "count": len(packages),
            }
        except subprocess.TimeoutExpired:
            return {
                "available": True,
                "results": [],
                "query": clean_query,
                "error": "Winget search timed out.",
            }
        except Exception as e:
            return {
                "available": True,
                "results": [],
                "query": clean_query,
                "error": str(e),
            }

    def propose_installation(self, query: str) -> Dict[str, Any]:
        """
        Creates an actionable, human-in-the-loop installation proposal
        for an application not yet installed.
        """
        search_res = self.search_packages(query, limit=3)
        if not search_res.get("available"):
            return {
                "success": False,
                "installed": False,
                "app_name": query,
                "can_install": False,
                "requires_confirmation": False,
                "message": (
                    f"'{query}' is not currently installed on this system. "
                    "Automatic installation via winget is unavailable because the Windows Package Manager "
                    "is not configured or accessible on this computer."
                ),
                "error": "WINGET_UNAVAILABLE",
            }

        results = search_res.get("results", [])
        if not results:
            return {
                "success": False,
                "installed": False,
                "app_name": query,
                "can_install": False,
                "requires_confirmation": False,
                "message": (
                    f"'{query}' is not currently installed, and no matching package was found "
                    "in the Windows Package Manager (winget) repository."
                ),
                "error": "PACKAGE_NOT_FOUND",
            }

        top_match = results[0]
        pkg_id = top_match["id"]
        pkg_name = top_match["name"]
        pkg_version = top_match.get("version", "Latest")

        prompt = (
            f"'{query}' is not installed on this computer. "
            f"Found '{pkg_name}' ({pkg_id}, v{pkg_version}) in Windows Package Manager. "
            f"Do you want FUSION-AI to install it?"
        )

        return {
            "success": True,
            "installed": False,
            "can_install": True,
            "app_name": query,
            "package_id": pkg_id,
            "package_name": pkg_name,
            "version": pkg_version,
            "requires_confirmation": True,
            "confirmation_prompt": prompt,
            "message": prompt,
            "alternatives": results[1:],
        }

    def install_package(
        self,
        package_id: str,
        confirmed: bool = False,
        user_id: str = "usr_local",
    ) -> Dict[str, Any]:
        """Installs a verified package using winget with mandatory confirmation gating."""
        if not self.is_available():
            return {
                "success": False,
                "error": "WINGET_UNAVAILABLE",
                "message": "Cannot proceed with installation: winget is not functional on this host.",
            }

        if not confirmed:
            return {
                "success": False,
                "requires_confirmation": True,
                "confirmation_prompt": f"Please confirm installation of package '{package_id}' via winget.",
                "package_id": package_id,
            }

        # Security check: package_id must look like Publisher.Package
        if not re.match(r"^[a-zA-Z0-9_\-\.\+]+$", package_id):
            log_security_event("PACKAGE_INSTALL_BLOCKED", package_id, "denied", user_id=user_id)
            return {
                "success": False,
                "error": "INVALID_PACKAGE_ID",
                "message": f"Package ID '{package_id}' contains invalid characters.",
            }

        try:
            log_security_event("PACKAGE_INSTALL_STARTED", package_id, "pending", user_id=user_id)
            cmd = [
                "winget",
                "install",
                "--id",
                package_id,
                "-e",
                "--accept-package-agreements",
                "--accept-source-agreements",
                "--disable-interactivity",
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if res.returncode == 0:
                log_security_event("PACKAGE_INSTALL_COMPLETED", package_id, "allowed", user_id=user_id)
                # Rescan applications inventory in background
                from backend.core.device.app_discovery import get_discovery_service
                get_discovery_service().scan_background()

                return {
                    "success": True,
                    "package_id": package_id,
                    "message": f"Successfully installed '{package_id}'. Inventory rescan triggered.",
                    "output": res.stdout[:500],
                }
            else:
                log_security_event("PACKAGE_INSTALL_FAILED", f"{package_id}:{res.stderr[:200]}", "failed", user_id=user_id)
                return {
                    "success": False,
                    "package_id": package_id,
                    "error": "INSTALL_ERROR",
                    "message": f"Failed to install '{package_id}'. Exit code: {res.returncode}",
                    "details": (res.stderr or res.stdout)[:500],
                }
        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "package_id": package_id,
                "error": "TIMEOUT",
                "message": f"Installation of '{package_id}' timed out after 180 seconds.",
            }
        except Exception as e:
            return {
                "success": False,
                "package_id": package_id,
                "error": str(e),
                "message": f"Installation error: {e}",
            }

    def _parse_winget_table(self, stdout: str, limit: int = 5) -> List[WingetPackage]:
        packages: List[WingetPackage] = []
        lines = stdout.splitlines()

        # Find header separator line (e.g. "-------------------")
        sep_idx = -1
        for i, line in enumerate(lines):
            if set(line.strip()) in ({'-'}, {'-', ' '}) and len(line.strip()) > 10:
                sep_idx = i
                break

        if sep_idx == -1 or sep_idx == 0:
            return packages

        header_line = lines[sep_idx - 1]
        # Identify column positions
        id_start = header_line.find("Id")
        version_start = header_line.find("Version")
        match_start = header_line.find("Match")
        source_start = header_line.find("Source")

        for line in lines[sep_idx + 1:]:
            if not line.strip():
                continue
            try:
                name_part = line[:id_start].strip() if id_start > 0 else line.split()[0]
                if version_start > id_start:
                    id_part = line[id_start:version_start].strip()
                    ver_part = line[version_start:source_start].strip() if source_start > version_start else line[version_start:].strip()
                else:
                    parts = line.split()
                    name_part = parts[0]
                    id_part = parts[1] if len(parts) > 1 else ""
                    ver_part = parts[2] if len(parts) > 2 else ""

                if id_part:
                    packages.append(WingetPackage(name=name_part or id_part, id=id_part, version=ver_part))
                    if len(packages) >= limit:
                        break
            except Exception:
                continue

        return packages


_winget_instance: Optional[WingetManager] = None


def get_winget_manager() -> WingetManager:
    global _winget_instance
    if _winget_instance is None:
        _winget_instance = WingetManager()
    return _winget_instance

