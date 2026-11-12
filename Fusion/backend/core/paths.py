"""
FUSION-AI — Centralized Path Resolution Service (Phase 1D)
Provides portable, platform-appropriate directory resolution for application data,
databases, user files, logs, workflows, voice models, and backups.
Eliminates hardcoded machine-specific drive letters and developer home directories.
"""

from pathlib import Path
from typing import Dict, Optional, Union
import json
import os
import platform


def get_default_platform_data_dir() -> Path:
    """
    Returns the standard platform-specific data directory for FUSION-AI:
    - Windows: %LOCALAPPDATA%\\Fusion (or %APPDATA%\\Fusion or ~/.fusion)
    - macOS: ~/Library/Application Support/Fusion
    - Linux / Other: $XDG_DATA_HOME/fusion or ~/.local/share/fusion
    """
    system = platform.system().lower()
    if system == "windows":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "Fusion"
        app_data = os.environ.get("APPDATA")
        if app_data:
            return Path(app_data) / "Fusion"
        return Path.home() / ".fusion"
    elif system == "darwin":
        return Path.home() / "Library" / "Application Support" / "Fusion"
    else:
        xdg_data = os.environ.get("XDG_DATA_HOME")
        if xdg_data:
            return Path(xdg_data) / "fusion"
        return Path.home() / ".local" / "share" / "fusion"


class PathService:
    """Central authority for resolving all FUSION-AI runtime and data paths."""

    def __init__(self, override_root: Optional[Union[str, Path]] = None):
        self._override_root = Path(override_root).resolve() if override_root else None
        self._project_root = Path(__file__).resolve().parent.parent.parent
        self._backend_dir = Path(__file__).resolve().parent.parent
        self._root = self._resolve_root()
        self._ensure_layout()

    @property
    def project_root(self) -> Path:
        """Top-level repository or installation root."""
        return self._project_root

    @property
    def backend_dir(self) -> Path:
        """Backend source package directory."""
        return self._backend_dir

    @property
    def root(self) -> Path:
        """Active storage root directory."""
        return self._root

    @property
    def data_dir(self) -> Path:
        """Alias for active storage root directory."""
        return self._root

    @property
    def database_dir(self) -> Path:
        return self._root / "database"

    @property
    def database_path(self) -> Path:
        return self.database_dir / "fusion.sqlite3"

    @property
    def user_files_dir(self) -> Path:
        return self._root / "user_files"

    @property
    def workflows_dir(self) -> Path:
        return self._root / "workflows"

    @property
    def voice_dir(self) -> Path:
        return self._root / "voice"

    @property
    def logs_dir(self) -> Path:
        return self._root / "logs"

    @property
    def backups_dir(self) -> Path:
        return self._root / "backups"

    @property
    def cache_dir(self) -> Path:
        return self._root / "cache"

    @property
    def secret_file(self) -> Path:
        return self._root / ".fusion_secret"

    def _resolve_root(self) -> Path:
        """
        Resolves the authoritative data directory in precedence order:
        1. Explicit override passed to PathService
        2. FUSION_DATA_DIR or FUSION_STORAGE_DIR environment variable
        3. Existing workspace data directory (preserves existing database & user data)
        4. Validated bootstrap pointer (.fusion_bootstrap.json)
        5. Default platform-specific data directory
        """
        # 1. Explicit override
        if self._override_root:
            return self._override_root

        # 2. Environment variable overrides
        env_dir = os.environ.get("FUSION_DATA_DIR") or os.environ.get("FUSION_STORAGE_DIR")
        if env_dir and env_dir.strip():
            return Path(env_dir.strip()).resolve()

        # 3. Existing workspace data directory (ensures backward compatibility for existing repo)
        workspace_backend_data = self._backend_dir / "data"
        if (workspace_backend_data / "database" / "fusion.sqlite3").exists():
            return workspace_backend_data.resolve()

        workspace_data = self._project_root / "data"
        if (workspace_data / "database" / "fusion.sqlite3").exists():
            return workspace_data.resolve()

        # 4. Bootstrap file pointer
        bootstrap_candidates = [
            self._backend_dir / ".fusion_bootstrap.json",
            self._project_root / ".fusion_bootstrap.json",
            Path.home() / ".fusion" / "bootstrap.json",
        ]
        for bpath in bootstrap_candidates:
            if bpath.exists():
                try:
                    data = json.loads(bpath.read_text(encoding="utf-8"))
                    configured_root = data.get("storage_root")
                    if configured_root:
                        cand = Path(configured_root).resolve()
                        if cand.exists():
                            return cand
                except Exception:
                    pass

        # 5. Default fallback: workspace backend/data if workspace is writable, else platform dir
        if workspace_backend_data.exists():
            return workspace_backend_data.resolve()

        # For fresh installation outside git repo, use standard platform directory
        platform_dir = get_default_platform_data_dir()
        return platform_dir.resolve()

    def _ensure_layout(self) -> None:
        """Creates the required standard directory structure."""
        subdirs = [
            self.database_dir,
            self.user_files_dir,
            self.workflows_dir,
            self.voice_dir,
            self.logs_dir,
            self.backups_dir,
            self.cache_dir,
        ]
        for sd in subdirs:
            try:
                sd.mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

    def get_status(self) -> Dict[str, Union[str, bool]]:
        """Returns diagnostic metadata about active path resolution."""
        exists = self._root.exists()
        is_writable = os.access(self._root, os.W_OK) if exists else False
        return {
            "root": str(self._root),
            "exists": exists,
            "writable": is_writable,
            "database_exists": self.database_path.exists(),
            "is_override": self._override_root is not None,
            "database_path": str(self.database_path),
        }


# Global singleton instance
_path_service: Optional[PathService] = None


def get_path_service(override_root: Optional[Union[str, Path]] = None) -> PathService:
    """Returns or initializes the global PathService singleton."""
    global _path_service
    if override_root is not None:
        return PathService(override_root)
    if _path_service is None:
        _path_service = PathService()
    return _path_service


def reset_path_service() -> None:
    """Resets the global PathService singleton (used for testing overrides)."""
    global _path_service
    _path_service = None
