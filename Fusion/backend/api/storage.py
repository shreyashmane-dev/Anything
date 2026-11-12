"""
FUSION-AI — Storage Settings & Migration API Router
Provides endpoints to inspect storage metrics, validate prospective storage directories,
execute transactional data migration, and trigger backups / restores.
"""

from pathlib import Path
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    ValidatePathRequest,
    MigrateStorageRequest,
    RestoreBackupRequest,
)
from backend.core.config import STORAGE_MANAGER
from backend.core.security.audit import log_security_event

router = APIRouter(prefix="/api/settings/storage", tags=["storage"])


@router.get("")
async def get_storage_info(user: dict[str, Any] = Depends(get_current_user)):
    """Returns active storage root, disk usage breakdown, and database integrity."""
    stats = STORAGE_MANAGER.get_storage_stats()
    return stats


@router.post("/validate")
async def validate_path(request: Request, body: ValidatePathRequest, user: dict[str, Any] = Depends(get_current_user)):
    """Tests if a candidate directory is valid, safe, writable, and has sufficient disk space."""
    validate_origin(request)
    valid, message = STORAGE_MANAGER.validate_destination(Path(body.path))
    return {"valid": valid, "message": message, "target_path": str(Path(body.path).resolve())}


@router.post("/migrate")
async def migrate_storage(request: Request, body: MigrateStorageRequest, user: dict[str, Any] = Depends(get_current_user)):
    """Executes safe, verified migration of all user and system data to a new location."""
    validate_origin(request)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can migrate the storage directory.")

    dest = Path(body.destination_path)
    result = STORAGE_MANAGER.migrate_storage(dest)

    if not result.success:
        log_security_event(
            "STORAGE_MIGRATION_FAILED",
            str(dest),
            "failed",
            user_id=user["id"],
            details={"error": result.error, "rolled_back": result.rolled_back},
        )
        raise HTTPException(status_code=400, detail=result.error)

    log_security_event(
        "STORAGE_MIGRATION_SUCCESS",
        str(dest),
        "confirmed",
        user_id=user["id"],
        details={"files": result.files_migrated, "bytes": result.bytes_migrated},
    )

    return {
        "success": True,
        "source": result.source,
        "destination": result.destination,
        "files_migrated": result.files_migrated,
        "bytes_migrated": result.bytes_migrated,
    }


@router.get("/backups")
async def list_backups(user: dict[str, Any] = Depends(get_current_user)):
    """Lists all available compressed backup archives."""
    backups_dir = STORAGE_MANAGER.backups_dir
    backups = []
    if backups_dir.exists():
        for f in sorted(backups_dir.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True):
            stat = f.stat()
            backups.append({
                "filename": f.name,
                "path": str(f.resolve()),
                "size_bytes": stat.st_size,
                "created_at": stat.st_mtime,
            })
    return {"backups": backups}


@router.post("/backup")
async def create_backup(request: Request, user: dict[str, Any] = Depends(get_current_user)):
    """Creates an instant compressed snapshot of all databases, files, and workflows."""
    validate_origin(request)
    archive = STORAGE_MANAGER.create_backup()
    log_security_event("BACKUP_CREATED", str(archive), "confirmed", user_id=user["id"])
    return {
        "success": True,
        "archive_path": str(archive),
        "archive_size": archive.stat().st_size,
        "filename": archive.name,
    }


@router.post("/restore")
async def restore_backup(request: Request, body: RestoreBackupRequest, user: dict[str, Any] = Depends(get_current_user)):
    """Restores storage from a backup archive with safety rollback snapshot."""
    validate_origin(request)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can restore backups.")

    archive = Path(body.archive_path)
    ok, message = STORAGE_MANAGER.restore_backup(archive)

    if not ok:
        log_security_event("RESTORE_FAILED", str(archive), "failed", user_id=user["id"], details={"error": message})
        raise HTTPException(status_code=400, detail=message)

    log_security_event("RESTORE_SUCCESS", str(archive), "confirmed", user_id=user["id"])
    return {"success": True, "message": message}

