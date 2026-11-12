"""
FUSION-AI — Device Applications & Host Intelligence API Router
Provides endpoints for:
- Discovered Windows applications inventory (GET /api/device/apps)
- Triggering background or immediate rescans (POST /api/device/apps/scan)
- Fast fuzzy search & alias resolution (GET /api/device/apps/search)
- Application inspection (GET /api/device/apps/{app_id})
- Safe application launching (POST /api/device/apps/launch)
- Scan status telemetry (GET /api/device/apps/scan/status)
- Winget package search & installation (GET /api/device/apps/winget/search, POST /api/device/apps/install)
"""

from typing import Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    AppLaunchRequest,
    InstallPackageRequest,
    ScanRequest,
)
from backend.core.device.app_discovery import get_discovery_service
from backend.core.device.app_launcher import get_app_launcher
from backend.core.device.winget_manager import get_winget_manager

router = APIRouter(prefix="/api/device/apps", tags=["device_apps"])

# Alias for backward compatibility
LaunchRequest = AppLaunchRequest


@router.get("")
@router.get("/")
async def list_apps(
    category: Optional[str] = None,
    limit: int = Query(default=150, ge=1, le=1000),
    user: dict[str, Any] = Depends(get_current_user),
):
    """Returns the deduplicated Windows application inventory with metadata."""
    svc = get_discovery_service()
    all_apps = svc.get_all_apps()

    if category and category.lower() != "all":
        all_apps = [a for a in all_apps if a.category.lower() == category.lower()]

    status = svc.get_status()
    return {
        "status": status["status"],
        "total_count": len(all_apps),
        "last_scan_time": status["last_scan_time"],
        "apps": [a.to_dict() for a in all_apps[:limit]],
    }


@router.get("&limit={raw_limit}", include_in_schema=False)
async def list_apps_lenient(
    raw_limit: int = 250,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lenient fallback route for legacy clients that concatenated query parameters using & without a preceding ?."""
    return await list_apps(limit=raw_limit, user=user)


@router.get("/scan/status")
async def get_scan_status(user: dict[str, Any] = Depends(get_current_user)):
    """Returns the current state and metrics of the application discovery scanner."""
    svc = get_discovery_service()
    return svc.get_status()


@router.post("/scan")
async def trigger_scan(
    request: Request,
    body: Optional[ScanRequest] = None,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Triggers an immediate or background rescan of the Windows host."""
    validate_origin(request)
    svc = get_discovery_service()
    is_bg = body.background if body else False

    if is_bg:
        svc.scan_background()
        return {"status": "scanning", "mode": "background", "message": "Background scan initiated."}

    result = svc.scan(force=True)
    return result


@router.get("/search")
async def search_apps(
    q: str = Query("", description="Application name, alias or keyword"),
    limit: int = 25,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Fast fuzzy search and alias matching against discovered applications."""
    svc = get_discovery_service()
    matches = svc.search(q, limit=limit)
    return {
        "query": q,
        "count": len(matches),
        "results": [m.to_dict() for m in matches],
    }


@router.post("/launch")
async def launch_application(
    request: Request,
    body: LaunchRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Safely launches a discovered Windows application (.exe, .lnk, or UWP AUMID)."""
    validate_origin(request)
    target = body.app_id or body.name or body.application
    if not target:
        raise HTTPException(status_code=400, detail="Missing application identifier or name.")

    launcher = get_app_launcher()
    res = launcher.launch(target, user_id=user["id"])

    if not res.success:
        if res.error == "NOT_INSTALLED" or res.status == "NOT_INSTALLED":
            # Check winget availability and propose installation
            wm = get_winget_manager()
            proposal = wm.propose_installation(target)
            return {
                "success": False,
                "status": "NOT_INSTALLED",
                "error": "NOT_INSTALLED",
                "message": res.message,
                "proposal": proposal,
            }
        elif res.error in ("EMERGENCY_STOP_ACTIVE", "SECURITY_VIOLATION"):
            raise HTTPException(status_code=403, detail=res.message)
        else:
            return res.to_dict()

    return res.to_dict()


@router.get("/winget/search")
async def winget_search(
    q: str = Query(..., description="Software name to query in winget repository"),
    limit: int = 5,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Queries Windows Package Manager repository for packages."""
    wm = get_winget_manager()
    return wm.search_packages(q, limit=limit)


@router.post("/install")
async def install_package(
    request: Request,
    body: InstallPackageRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Installs a software package via winget with explicit confirmation gate."""
    validate_origin(request)
    wm = get_winget_manager()
    res = wm.install_package(body.package_id, confirmed=body.confirmed, user_id=user["id"])
    return res


@router.get("/{app_id}")
async def get_app_details(
    app_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieves deep metadata for a specific discovered application."""
    svc = get_discovery_service()
    app = svc.get_app(app_id)
    if not app:
        raise HTTPException(status_code=404, detail=f"Application '{app_id}' not found.")
    return app.to_dict()

