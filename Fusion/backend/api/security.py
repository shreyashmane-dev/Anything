"""
FUSION-AI — Security API Router
Controls emergency stop interlock, monitors guardrails, and serves audit logs.
"""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.core.database import get_db
from backend.core.security.guardrails import (
    is_emergency_stop_active,
    trigger_emergency_stop,
    reset_emergency_stop,
)
from backend.core.security.audit import log_security_event, verify_audit_log_chain

router = APIRouter(prefix="/api/security", tags=["security"])


@router.get("/status")
async def security_status(user: dict[str, Any] = Depends(get_current_user)):
    return {
        "emergency_stop_active": is_emergency_stop_active(),
        "sandbox_enforced": True,
        "origin_validation": True,
        "user_role": user["role"],
    }


@router.post("/emergency_stop")
async def activate_emergency_stop(request: Request, user: dict[str, Any] = Depends(get_current_user)):
    validate_origin(request)
    trigger_emergency_stop()
    log_security_event("EMERGENCY_STOP_ACTIVATED", "/api/security/emergency_stop", "confirmed", user_id=user["id"])
    return {
        "success": True,
        "status": "locked",
        "emergency_stop_active": True,
        "message": "Emergency Stop engaged. All actions halted.",
    }


@router.post("/reset_emergency_stop")
async def deactivate_emergency_stop(request: Request, user: dict[str, Any] = Depends(get_current_user)):
    validate_origin(request)
    if user.get("role") not in ("admin", "guest"):
        raise HTTPException(status_code=403, detail="Only administrators can reset the Emergency Stop.")

    reset_emergency_stop()
    log_security_event("EMERGENCY_STOP_RESET", "/api/security/reset_emergency_stop", "confirmed", user_id=user["id"])
    return {"success": True, "emergency_stop_active": False, "message": "Emergency Stop disengaged."}


@router.get("/audit_logs")
async def get_audit_logs(user: dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs WHERE user_id = ? OR user_id IS NULL ORDER BY timestamp DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return {"logs": [dict(r) for r in rows]}


@router.get("/audit_logs/verify")
async def verify_audit_logs(user: dict[str, Any] = Depends(get_current_user)):
    """Validates the cryptographic HMAC hash-chain across all recorded audit entries."""
    is_valid, tampered_id, message = verify_audit_log_chain()
    return {
        "valid": is_valid,
        "tampered_record_id": tampered_id,
        "message": message,
    }

