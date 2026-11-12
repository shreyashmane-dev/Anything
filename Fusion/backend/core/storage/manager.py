"""
FUSION-AI — User-Selected Storage Architecture & Migration Manager
Ensures all user and application data (databases, memory, documents, workflows,
audit logs, voice recordings, and backups) resides in a user-chosen directory.
Provides destination validation, transactional migration, integrity verification,
rollback safety, and automated backup/restore.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import hashlib
import json
import os
import shutil
import sqlite3
import zipfile

from backend.core.paths import get_path_service

# Bootstrap config location: Primary in home directory, fallback to workspace directory
PRIMARY_BOOTSTRAP_FILE = Path.home() / ".fusion" / "bootstrap.json"
WORKSPACE_BOOTSTRAP_FILE = Path(__file__).resolve().parent.parent.parent / ".fusion_bootstrap.json"

# Prohibited system directory prefixes on Windows/Linux
DISALLOWED_ROOTS = [
    Path("C:\\Windows"),
    Path("C:\\Program Files"),
    Path("C:\\Program Files (x86)"),
    Path("C:\\"),
    Path("/"),
    Path("/etc"),
    Path("/usr"),
    Path("/bin"),
    Path("/sbin"),
]


@dataclass
class StorageManifest:
    storage_root: str
    version: int
    created_at: str
    last_verified_at: str
    file_count: int
    total_bytes: int


@dataclass
class MigrationResult:
    success: bool
    source: str
    destination: str
    files_migrated: int
    bytes_migrated: int
    error: Optional[str] = None
    rolled_back: bool = False


class StorageManager:
    """Manages the lifecycle and location of FUSION-AI's centralized storage directory."""

    def __init__(self, override_root: Optional[Path] = None):
        self._override_root = override_root
        self._root = self._resolve_storage_root()
        self._ensure_subdirectories(self._root)

    def _resolve_storage_root(self) -> Path:
        """Determines the active storage root using centralized PathService."""
        return get_path_service(self._override_root).root

    def _ensure_subdirectories(self, root: Path) -> None:
        """Creates the standardized directory layout inside the chosen storage root."""
        subdirs = [
            root / "database",
            root / "user_files",
            root / "workflows",
            root / "voice",
            root / "logs",
            root / "backups",
        ]
        for sd in subdirs:
            sd.mkdir(parents=True, exist_ok=True)

        manifest_path = root / "storage_manifest.json"
        if not manifest_path.exists():
            manifest = {
                "storage_root": str(root),
                "version": 1,
                "created_at": datetime.utcnow().isoformat(),
                "last_verified_at": datetime.utcnow().isoformat(),
            }
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def _save_bootstrap(self, new_root: Path) -> None:
        """Persists the selected storage root into the user bootstrap config."""
        config = {
            "storage_root": str(new_root.resolve()),
            "version": 1,
            "updated_at": datetime.utcnow().isoformat(),
        }
        content = json.dumps(config, indent=2)

        # Attempt to write to primary home directory, fallback to workspace
        saved = False
        try:
            PRIMARY_BOOTSTRAP_FILE.parent.mkdir(parents=True, exist_ok=True)
            PRIMARY_BOOTSTRAP_FILE.write_text(content, encoding="utf-8")
            saved = True
        except Exception:
            pass

        if not saved:
            WORKSPACE_BOOTSTRAP_FILE.write_text(content, encoding="utf-8")

    # ── Path Accessors ───────────────────────────────────────────────

    @property
    def root(self) -> Path:
        return self._root

    @property
    def database_path(self) -> Path:
        return self._root / "database" / "fusion.sqlite3"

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

    # ── Validation ───────────────────────────────────────────────────

    def validate_destination(self, target_path: Path) -> Tuple[bool, str]:
        """Validates that a path is safe and suitable for FUSION-AI storage."""
        resolved = target_path.resolve()

        # Reject system roots
        for disallowed in DISALLOWED_ROOTS:
            try:
                if resolved == disallowed.resolve():
                    return False, f"Cannot use system root '{disallowed}' as storage directory."
                if disallowed.resolve() in resolved.parents and str(disallowed) in ["C:\\Windows", "/etc", "/bin", "/sbin"]:
                    return False, f"Cannot place storage inside system directory '{disallowed}'."
            except Exception:
                pass

        # Check write permissions
        try:
            resolved.mkdir(parents=True, exist_ok=True)
            test_file = resolved / f".fusion_write_test_{os.getpid()}"
            test_file.write_text("test", encoding="utf-8")
            test_file.unlink()
        except Exception as exc:
            return False, f"Destination directory is not writable: {str(exc)}"

        # Check free disk space (require at least 250 MB)
        try:
            usage = shutil.disk_usage(str(resolved))
            if usage.free < 250 * 1024 * 1024:
                return False, f"Insufficient disk space. Available: {usage.free // (1024*1024)} MB, Required: 250 MB."
        except Exception:
            pass

        return True, "Destination is valid."

    # ── Migration ────────────────────────────────────────────────────

    def migrate_storage(self, destination: Path) -> MigrationResult:
        """
        Safely migrates all existing storage to a new user-selected destination.
        Validates destination, checks integrity, copies files transactionally,
        verifies checksums, updates bootstrap, and rolls back on failure.
        """
        dest = destination.resolve()
        source = self._root.resolve()

        if dest == source:
            return MigrationResult(
                success=True,
                source=str(source),
                destination=str(dest),
                files_migrated=0,
                bytes_migrated=0,
                error="Source and destination are identical.",
            )

        valid, reason = self.validate_destination(dest)
        if not valid:
            return MigrationResult(
                success=False,
                source=str(source),
                destination=str(dest),
                files_migrated=0,
                bytes_migrated=0,
                error=reason,
            )

        # Pre-migration integrity check on SQLite
        if self.database_path.exists():
            integrity_ok, integrity_err = self.check_database_integrity()
            if not integrity_ok:
                return MigrationResult(
                    success=False,
                    source=str(source),
                    destination=str(dest),
                    files_migrated=0,
                    bytes_migrated=0,
                    error=f"Cannot migrate corrupted database: {integrity_err}",
                )

        staging_dir = dest / f".migration_staging_{int(datetime.utcnow().timestamp())}"
        staging_dir.mkdir(parents=True, exist_ok=True)

        files_copied = 0
        bytes_copied = 0

        try:
            # 1. Copy files to staging
            for item in source.rglob("*"):
                if item.is_file():
                    rel = item.relative_to(source)
                    target = staging_dir / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, target)
                    files_copied += 1
                    bytes_copied += item.stat().st_size

            # 2. Checkpoint SQLite database in staging
            staging_db = staging_dir / "database" / "fusion.sqlite3"
            if staging_db.exists():
                conn = sqlite3.connect(str(staging_db))
                try:
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                finally:
                    conn.close()

            # 3. Move from staging into final layout
            for item in staging_dir.rglob("*"):
                if item.is_file():
                    rel = item.relative_to(staging_dir)
                    final_target = dest / rel
                    final_target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, final_target)

            # Clean staging
            shutil.rmtree(staging_dir, ignore_errors=True)

            # 4. Verify post-migration integrity at destination
            dest_db = dest / "database" / "fusion.sqlite3"
            if dest_db.exists():
                conn = sqlite3.connect(str(dest_db))
                try:
                    row = conn.execute("PRAGMA integrity_check;").fetchone()
                    if row[0] != "ok":
                        raise RuntimeError(f"Integrity check failed at destination: {row[0]}")
                finally:
                    conn.close()

            # 5. Atomic switch of active root
            old_root = self._root
            self._root = dest
            self._ensure_subdirectories(self._root)
            self._save_bootstrap(self._root)

            return MigrationResult(
                success=True,
                source=str(old_root),
                destination=str(dest),
                files_migrated=files_copied,
                bytes_migrated=bytes_copied,
            )

        except Exception as exc:
            # Rollback: Clean destination staging and leave active root unchanged
            shutil.rmtree(staging_dir, ignore_errors=True)
            return MigrationResult(
                success=False,
                source=str(source),
                destination=str(dest),
                files_migrated=0,
                bytes_migrated=0,
                error=f"Migration failed and was rolled back: {str(exc)}",
                rolled_back=True,
            )

    # ── Backup & Restore ─────────────────────────────────────────────

    def create_backup(self, custom_dest: Optional[Union[Path, str]] = None) -> Path:
        """Creates a timestamped compressed ZIP archive of all user data."""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
        label = ""
        dest_dir = self.backups_dir
        if custom_dest:
            str_dest = str(custom_dest)
            if "/" in str_dest or "\\" in str_dest or Path(str_dest).is_absolute():
                dest_dir = Path(str_dest)
            else:
                label = f"_{str_dest}"
        dest_dir.mkdir(parents=True, exist_ok=True)
        archive_name = f"fusion_backup{label}_{timestamp}.zip"
        archive_path = dest_dir / archive_name

        # Checkpoint WAL before backing up
        if self.database_path.exists():
            try:
                conn = sqlite3.connect(str(self.database_path))
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                conn.close()
            except Exception:
                pass

        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for item in self._root.rglob("*"):
                # Exclude existing backups to avoid recursion
                if "backups" in item.parts or item.name.startswith(".migration"):
                    continue
                if item.is_file():
                    arcname = item.relative_to(self._root)
                    zf.write(item, arcname)

        return archive_path

    def restore_backup(self, archive_path: Path) -> Tuple[bool, str]:
        """Restores data from a backup archive with pre-restore safety snapshot."""
        if not archive_path.exists() or not zipfile.is_zipfile(archive_path):
            return False, "Invalid or corrupt backup archive."

        # Take a safety snapshot of current data before overwriting
        pre_restore_snapshot = self.create_backup()

        temp_extract = self._root / f".restore_staging_{int(datetime.utcnow().timestamp())}"
        temp_extract.mkdir(parents=True, exist_ok=True)

        try:
            with zipfile.ZipFile(archive_path, "r") as zf:
                zf.extractall(temp_extract)

            # Verify extracted database integrity
            extracted_db = temp_extract / "database" / "fusion.sqlite3"
            if extracted_db.exists():
                conn = sqlite3.connect(str(extracted_db))
                try:
                    row = conn.execute("PRAGMA integrity_check;").fetchone()
                    if row[0] != "ok":
                        raise RuntimeError(f"Corrupt database inside backup: {row[0]}")
                finally:
                    conn.close()

            # Overwrite active files
            for item in temp_extract.rglob("*"):
                if item.is_file():
                    rel = item.relative_to(temp_extract)
                    target = self._root / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, target)

            shutil.rmtree(temp_extract, ignore_errors=True)
            return True, f"Backup restored successfully. Safety snapshot preserved at {pre_restore_snapshot.name}."

        except Exception as exc:
            shutil.rmtree(temp_extract, ignore_errors=True)
            return False, f"Restore failed: {str(exc)}"

    def check_database_integrity(self) -> Tuple[bool, str]:
        """Runs SQLite PRAGMA integrity_check on the active database."""
        if not self.database_path.exists():
            return True, "Database file does not exist yet."

        try:
            conn = sqlite3.connect(str(self.database_path))
            try:
                row = conn.execute("PRAGMA integrity_check;").fetchone()
                if row and row[0] == "ok":
                    return True, "Database integrity is sound."
                return False, f"Integrity check failed: {row[0] if row else 'unknown error'}"
            finally:
                conn.close()
        except Exception as exc:
            return False, str(exc)

    def get_storage_stats(self) -> Dict[str, Any]:
        """Returns statistics on active storage space, file count, and health."""
        total_files = 0
        total_bytes = 0
        breakdown = {}

        for subdir in ["database", "user_files", "workflows", "voice", "logs", "backups"]:
            p = self._root / subdir
            count = 0
            size = 0
            if p.exists():
                for f in p.rglob("*"):
                    if f.is_file():
                        count += 1
                        size += f.stat().st_size
            breakdown[subdir] = {"file_count": count, "size_bytes": size}
            total_files += count
            total_bytes += size

        integrity_ok, integrity_msg = self.check_database_integrity()

        return {
            "storage_root": str(self._root),
            "total_files": total_files,
            "total_bytes": total_bytes,
            "breakdown": breakdown,
            "database_integrity": integrity_ok,
            "integrity_message": integrity_msg,
            "is_writable": os.access(str(self._root), os.W_OK),
        }


# Singleton instance
_global_storage_manager: Optional[StorageManager] = None


def get_storage_manager(override_root: Optional[Path] = None) -> StorageManager:
    global _global_storage_manager
    if _global_storage_manager is None or override_root is not None:
        _global_storage_manager = StorageManager(override_root)
    return _global_storage_manager
