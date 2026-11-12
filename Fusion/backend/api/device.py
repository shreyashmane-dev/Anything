"""
FUSION-AI — Cross-Device & Platform Architecture API Router (Phase 8)
Provides REST endpoints for host platform metadata, hardware telemetry,
device registration, capability negotiation, and cross-device notifications.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    RegisterDeviceRequest,
    DeviceHeartbeatRequest,
    CrossDeviceNotifyRequest,
)
from backend.core.platform.manager import get_platform_manager

router = APIRouter(prefix="/api/device", tags=["device_platform"])


@router.get("/info")
async def get_device_info(user: dict[str, Any] = Depends(get_current_user)):
    """Returns verified host hardware metadata, operating system info, and capabilities."""
    mgr = get_platform_manager()
    info = mgr.get_host_info()
    return {
        "success": True,
        "platform_info": info.model_dump(),
    }


@router.get("/telemetry")
async def get_device_telemetry(user: dict[str, Any] = Depends(get_current_user)):
    """Returns real-time hardware telemetry (CPU, RAM, Disk, Battery, Uptime)."""
    mgr = get_platform_manager()
    telemetry = mgr.get_host_telemetry()
    return {
        "success": True,
        "telemetry": telemetry.model_dump(),
    }


@router.get("/capabilities")
async def get_capabilities_matrix(user: dict[str, Any] = Depends(get_current_user)):
    """Returns the comparative cross-device capability matrix."""
    mgr = get_platform_manager()
    return {
        "success": True,
        "matrix": mgr.get_capabilities_matrix(),
    }


@router.get("/devices")
async def list_registered_devices(user: dict[str, Any] = Depends(get_current_user)):
    """Lists all registered companion and client devices belonging to the user."""
    mgr = get_platform_manager()
    devices = mgr.list_devices(user["id"])
    return {
        "success": True,
        "total": len(devices),
        "devices": [d.model_dump() for d in devices],
    }


@router.post("/register")
async def register_device(
    request: Request,
    body: RegisterDeviceRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Registers or updates a client device (web browser, companion app) in persistent storage."""
    validate_origin(request)
    mgr = get_platform_manager()

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent") or body.user_agent

    device = mgr.register_device(
        user_id=user["id"],
        device_name=body.device_name,
        device_type=body.device_type,
        platform_name=body.platform_name,
        capabilities=body.capabilities,
        device_id=body.device_id,
        ip_address=body.ip_address or client_ip,
        user_agent=user_agent,
        client_version=body.client_version or "4.0.0",
    )

    return {
        "success": True,
        "device": device.model_dump(),
        "message": f"Device '{device.device_name}' successfully registered.",
    }


@router.post("/heartbeat")
async def device_heartbeat(
    request: Request,
    body: DeviceHeartbeatRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Updates device presence timestamp and telemetry cache."""
    validate_origin(request)
    mgr = get_platform_manager()
    ok = mgr.update_heartbeat(body.device_id, user["id"], body.telemetry)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Device '{body.device_id}' not found for user.")
    return {"success": True, "device_id": body.device_id}


@router.delete("/devices/{device_id}")
async def unregister_device(
    device_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Removes a registered device."""
    validate_origin(request)
    mgr = get_platform_manager()
    deleted = mgr.remove_device(device_id, user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Device not found.")
    return {"success": True, "message": f"Device '{device_id}' removed."}


@router.post("/notify")
async def dispatch_device_notification(
    request: Request,
    body: CrossDeviceNotifyRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """
    Dispatches a system notification to host or cross-device target.
    Enforces truthful delivery semantics: queued target messages return delivered=False and status='PENDING'.
    """
    validate_origin(request)
    mgr = get_platform_manager()
    result = mgr.dispatch_notification(
        title=body.title,
        body=body.body,
        user_id=user["id"],
        urgency=body.urgency or "normal",
        target_device_id=body.target_device_id,
        idempotency_key=body.idempotency_key,
    )
    if not result.get("success") and result.get("error"):
        if "not found" in result["error"].lower() or "not exist" in result["error"].lower():
            raise HTTPException(status_code=404, detail=result["error"])
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.get("/messages")
async def get_cross_device_messages(
    target_device_id: Optional[str] = None,
    status: Optional[str] = None,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieves cross-device messages strictly scoped to the authenticated user."""
    mgr = get_platform_manager()
    messages = mgr.get_device_messages(user_id=user["id"], target_device_id=target_device_id, status=status)
    return {
        "success": True,
        "total": len(messages),
        "messages": messages,
    }


@router.post("/messages/{message_id}/ack")
async def acknowledge_cross_device_message(
    message_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Acknowledges delivery and receipt of a queued cross-device message."""
    validate_origin(request)
    mgr = get_platform_manager()
    acknowledged = mgr.acknowledge_message(message_id, user["id"])
    if not acknowledged:
        raise HTTPException(status_code=404, detail=f"Pending message '{message_id}' not found for user.")
    return {
        "success": True,
        "message_id": message_id,
        "status": "DELIVERED",
    }
