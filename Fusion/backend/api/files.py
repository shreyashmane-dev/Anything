"""
FUSION-AI — Local File Manager API Router
Provides safe, sandboxed file browsing, file upload, download, previews,
folder creation, renaming, deletion, and local application launching.
"""

from pathlib import Path
from typing import Any, List, Optional
import os
import shutil
import time
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    CreateFolderRequest,
    RenameRequest,
    DeleteRequest,
    OpenFileRequest,
)
from backend.core.config import STORAGE_MANAGER
from backend.core.security.audit import log_security_event
from backend.core.security.guardrails import SecurityViolation

router = APIRouter(prefix="/api/files", tags=["files"])


def _resolve_safe_path(rel_path: str) -> Path:
    """Enforces strict path containment within the user's active storage directory."""
    root = STORAGE_MANAGER.root.resolve()
    target = (root / rel_path.lstrip("/\\")).resolve()
    if not str(target).startswith(str(root)):
        raise HTTPException(status_code=403, detail="Access denied: Path traversal outside permitted storage root.")
    return target


@router.get("/list")
async def list_files(
    path: Optional[str] = "",
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists files and folders within the specified storage directory."""
    target_dir = _resolve_safe_path(path or "")
    if not target_dir.exists():
        target_dir.mkdir(parents=True, exist_ok=True)

    items = []
    root = STORAGE_MANAGER.root.resolve()

    try:
        for entry in os.scandir(target_dir):
            stat = entry.stat()
            rel = str(Path(entry.path).relative_to(root)).replace("\\", "/")
            items.append({
                "name": entry.name,
                "path": rel,
                "is_dir": entry.is_dir(),
                "size": stat.st_size if entry.is_file() else 0,
                "modified": stat.st_mtime,
                "extension": Path(entry.name).suffix.lower() if entry.is_file() else "",
            })
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied to inspect directory.")

    # Sort directories first, then alphabetically
    items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))

    curr_rel = str(target_dir.relative_to(root)).replace("\\", "/")
    if curr_rel == ".":
        curr_rel = ""

    return {
        "current_path": curr_rel,
        "root_name": root.name,
        "items": items,
    }


@router.post("/folder")
async def create_folder(
    request: Request,
    body: CreateFolderRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Creates a new folder within permitted storage."""
    validate_origin(request)
    parent = _resolve_safe_path(body.path)
    clean_name = body.folder_name.strip().replace("/", "_").replace("\\", "_")
    if not clean_name:
        raise HTTPException(status_code=400, detail="Folder name cannot be empty.")

    new_dir = parent / clean_name
    if new_dir.exists():
        raise HTTPException(status_code=400, detail="A file or folder with that name already exists.")

    new_dir.mkdir(parents=True, exist_ok=True)
    log_security_event("FOLDER_CREATED", str(new_dir), "allowed", user_id=user["id"])
    return {"success": True, "created": clean_name}


@router.post("/upload")
async def upload_file(
    request: Request,
    path: str = "",
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(get_current_user),
):
    """Uploads a local user file into the target directory."""
    validate_origin(request)
    dest_dir = _resolve_safe_path(path)
    dest_dir.mkdir(parents=True, exist_ok=True)

    clean_filename = Path(file.filename or "upload.bin").name
    dest_file = dest_dir / clean_filename

    with open(dest_file, "wb") as f:
        shutil.copyfileobj(file.file, f)

    log_security_event("FILE_UPLOADED", str(dest_file), "allowed", user_id=user["id"])
    return {
        "success": True,
        "filename": clean_filename,
        "size": dest_file.stat().st_size,
    }


@router.get("/download")
async def download_file(
    path: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Downloads a file from permitted storage."""
    target_file = _resolve_safe_path(path)
    if not target_file.exists() or not target_file.is_file():
        raise HTTPException(status_code=404, detail="File not found.")

    return FileResponse(
        path=str(target_file),
        filename=target_file.name,
        media_type="application/octet-stream",
    )


@router.get("/preview")
async def preview_file(
    path: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Returns file content preview for text, markdown, json, or images."""
    target_file = _resolve_safe_path(path)
    if not target_file.exists() or not target_file.is_file():
        raise HTTPException(status_code=404, detail="File not found.")

    suffix = target_file.suffix.lower()
    text_exts = {".txt", ".md", ".json", ".py", ".ts", ".tsx", ".js", ".html", ".css", ".log", ".yaml", ".yml"}

    if suffix in text_exts:
        try:
            with open(target_file, "r", encoding="utf-8", errors="replace") as f:
                content = f.read(50000)  # max 50KB preview
            return {
                "type": "text",
                "filename": target_file.name,
                "content": content,
                "size": target_file.stat().st_size,
            }
        except Exception as e:
            return {"type": "error", "message": f"Could not decode text file: {e}"}

    img_exts = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
    if suffix in img_exts:
        return FileResponse(
            path=str(target_file),
            filename=target_file.name,
        )

    return {
        "type": "binary",
        "filename": target_file.name,
        "size": target_file.stat().st_size,
        "message": f"Binary file ({suffix}) — download to view full content.",
    }


@router.post("/rename")
async def rename_item(
    request: Request,
    body: RenameRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Renames a file or directory within permitted storage."""
    validate_origin(request)
    old_target = _resolve_safe_path(body.old_path)
    if not old_target.exists():
        raise HTTPException(status_code=404, detail="Target not found.")

    clean_new_name = body.new_name.strip().replace("/", "_").replace("\\", "_")
    if not clean_new_name:
        raise HTTPException(status_code=400, detail="New name cannot be empty.")

    new_target = old_target.parent / clean_new_name
    if new_target.exists():
        raise HTTPException(status_code=400, detail="A file or folder with that name already exists.")

    old_target.rename(new_target)
    log_security_event("FILE_RENAMED", f"{old_target} -> {new_target}", "allowed", user_id=user["id"])
    return {"success": True, "new_name": clean_new_name}


@router.post("/delete")
async def delete_item(
    request: Request,
    body: DeleteRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Deletes a file or directory with explicit confirmation."""
    validate_origin(request)
    target = _resolve_safe_path(body.path)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Target not found.")

    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()

    log_security_event("FILE_DELETED", str(target), "allowed", user_id=user["id"])
    return {"success": True, "deleted": target.name}


@router.post("/open")
async def open_file_in_os(
    request: Request,
    body: OpenFileRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Safely opens a file with default Windows associated application."""
    validate_origin(request)
    target = _resolve_safe_path(body.path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found.")

    # Guard against opening dangerous executable files directly
    dangerous_exts = {".exe", ".bat", ".cmd", ".vbs", ".ps1", ".msi", ".scr"}
    if target.suffix.lower() in dangerous_exts:
        raise HTTPException(status_code=403, detail="Security Violation: Direct execution of executables blocked.")

    try:
        os.startfile(str(target))
        log_security_event("FILE_OPENED_OS", str(target), "allowed", user_id=user["id"])
        return {"success": True, "opened": target.name}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to open file: {exc}")
