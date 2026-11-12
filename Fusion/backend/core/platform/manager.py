"""
FUSION-AI — Platform Manager & Cross-Device Hub (Phase 8)
Central authority managing the active host platform adapter, registered client devices,
cross-device capability negotiation, and persistent multi-device state.
"""

from datetime import datetime
import json
import logging
import platform
import sys
import uuid
from typing import Any, Dict, List, Optional

from backend.core.database import get_db
from backend.core.platform.base import BasePlatformAdapter
from backend.core.platform.contracts import (
    DeviceCapability,
    DeviceType,
    PlatformInfo,
    PlatformTelemetry,
    PlatformType,
    RegisteredDevice,
)
from backend.core.platform.windows import WindowsPlatformAdapter
from backend.core.platform.posix import POSIXPlatformAdapter
from backend.core.platform.android import AndroidPlatformAdapter
from backend.core.platform.web import WebPlatformAdapter

logger = logging.getLogger("fusion.platform.manager")

_global_platform_manager: Optional["PlatformManager"] = None


class PlatformManager:
    """Orchestrates platform adapters and cross-device synchronization."""

    def __init__(self, override_host_adapter: Optional[BasePlatformAdapter] = None):
        if override_host_adapter:
            self._host_adapter = override_host_adapter
        else:
            sys_name = platform.system().lower()
            if sys_name == "windows":
                self._host_adapter = WindowsPlatformAdapter()
            elif sys_name in ("linux", "darwin"):
                self._host_adapter = POSIXPlatformAdapter()
            else:
                self._host_adapter = POSIXPlatformAdapter()

        self._android_adapter = AndroidPlatformAdapter()
        self._web_adapter = WebPlatformAdapter()
        logger.info(f"Initialized PlatformManager with host adapter: {self._host_adapter.platform_type.value}")

    @property
    def host_adapter(self) -> BasePlatformAdapter:
        return self._host_adapter

    def set_host_adapter(self, adapter: BasePlatformAdapter) -> None:
        """Allows injecting mock or alternative adapters during testing."""
        self._host_adapter = adapter

    def get_host_info(self) -> PlatformInfo:
        """Returns the verified system and hardware capabilities of the host."""
        return self._host_adapter.get_platform_info()

    def get_host_telemetry(self) -> PlatformTelemetry:
        """Returns real-time performance telemetry for the host machine."""
        return self._host_adapter.get_telemetry()

    def get_capabilities_matrix(self) -> Dict[str, Any]:
        """
        Returns a comparative capability matrix across supported platforms
        and currently registered client devices.
        Uses real adapter capabilities rather than assumed compatibility.
        """
        host_info = self.get_host_info()

        is_win_host = self._host_adapter.platform_type == PlatformType.WINDOWS or platform.system().lower() == "windows"
        is_posix_host = platform.system().lower() in ("linux", "darwin")

        win_caps = [c.value for c in host_info.capabilities] if is_win_host else []
        android_avail = self._android_adapter.is_available()
        android_caps = [c.value for c in self._android_adapter.get_platform_info().capabilities] if android_avail else []
        web_caps = [c.value for c in self._web_adapter.get_platform_info().capabilities]
        linux_caps = [c.value for c in host_info.capabilities] if (self._host_adapter.platform_type == PlatformType.LINUX or platform.system().lower() == "linux") else []
        macos_caps = [c.value for c in host_info.capabilities] if (self._host_adapter.platform_type == PlatformType.MACOS or platform.system().lower() == "darwin") else []

        supported_platforms = {
            "windows": {
                "label": "Windows Desktop (Primary Host)",
                "available": is_win_host,
                "capabilities": win_caps,
            },
            "android": {
                "label": "Android Mobile Companion",
                "available": android_avail,
                "capabilities": android_caps,
            },
            "web": {
                "label": "Web Cockpit (Browser Client)",
                "available": True,
                "capabilities": web_caps,
            },
            "linux": {
                "label": "Linux / POSIX (Server & Desktop)",
                "available": platform.system().lower() == "linux" or self._host_adapter.platform_type == PlatformType.LINUX,
                "capabilities": linux_caps,
            },
            "macos": {
                "label": "macOS Desktop (Darwin)",
                "available": platform.system().lower() == "darwin" or self._host_adapter.platform_type == PlatformType.MACOS,
                "capabilities": macos_caps,
            },
        }

        return {
            "host_platform": host_info.platform_type.value,
            "host_device_type": host_info.device_type.value,
            "host_capabilities": [c.value for c in host_info.capabilities],
            "supported_platforms": supported_platforms,
        }

    # ── Persistent Cross-Device Registry ──────────────────────────────

    def register_device(
        self,
        user_id: str,
        device_name: str,
        device_type: str = "browser",
        platform_name: str = "web",
        capabilities: Optional[List[str]] = None,
        device_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        client_version: str = "4.0.0",
    ) -> RegisteredDevice:
        """Registers a client device preserving exact device form factor and OS identity."""
        dev_id = device_id or f"dev_{uuid.uuid4().hex[:12]}"
        caps_list = capabilities or []
        now_iso = datetime.utcnow().isoformat()

        # Preserve true device_type and platform_name identity without misleading normalization
        clean_device_type = (device_type or "unknown").lower().strip()
        clean_platform_name = (platform_name or "unknown").lower().strip()

        with get_db() as conn:
            # Check if device exists
            row = conn.execute("SELECT id FROM devices WHERE id = ?", (dev_id,)).fetchone()
            if row:
                conn.execute(
                    """
                    UPDATE devices
                    SET device_name = ?, device_type = ?, platform_name = ?, capabilities_json = ?,
                        last_seen = ?, is_active = 1, ip_address = ?, user_agent = ?, client_version = ?
                    WHERE id = ?
                    """,
                    (
                        device_name,
                        clean_device_type,
                        clean_platform_name,
                        json.dumps(caps_list),
                        now_iso,
                        ip_address,
                        user_agent,
                        client_version,
                        dev_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO devices (
                        id, user_id, device_name, device_type, platform_name,
                        capabilities_json, paired_at, last_seen, is_active,
                        ip_address, user_agent, client_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                    """,
                    (
                        dev_id,
                        user_id,
                        device_name,
                        clean_device_type,
                        clean_platform_name,
                        json.dumps(caps_list),
                        now_iso,
                        now_iso,
                        ip_address,
                        user_agent,
                        client_version,
                    ),
                )

        return RegisteredDevice(
            id=dev_id,
            user_id=user_id,
            device_name=device_name,
            device_type=clean_device_type,
            platform_name=clean_platform_name,
            client_version=client_version,
            capabilities=caps_list,
            paired_at=now_iso,
            last_seen=now_iso,
            is_active=True,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    def update_heartbeat(
        self,
        device_id: str,
        user_id: str,
        telemetry: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Updates last_seen timestamp and caches device telemetry."""
        now_iso = datetime.utcnow().isoformat()
        with get_db() as conn:
            res = conn.execute(
                "UPDATE devices SET last_seen = ?, is_active = 1 WHERE id = ? AND user_id = ?",
                (now_iso, device_id, user_id),
            )
            if res.rowcount == 0:
                return False

            if telemetry:
                conn.execute(
                    """
                    INSERT INTO device_telemetry_cache (device_id, telemetry_json, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(device_id) DO UPDATE SET telemetry_json = excluded.telemetry_json, updated_at = excluded.updated_at
                    """,
                    (device_id, json.dumps(telemetry), now_iso),
                )
            return True

    def list_devices(self, user_id: str) -> List[RegisteredDevice]:
        """Returns all registered devices for an authenticated user."""
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, device_name, device_type, platform_name,
                       capabilities_json, paired_at, last_seen, is_active,
                       ip_address, user_agent, client_version
                FROM devices
                WHERE user_id = ?
                ORDER BY last_seen DESC
                """,
                (user_id,),
            ).fetchall()

            devices = []
            for r in rows:
                caps = []
                try:
                    caps = json.loads(r["capabilities_json"] or "[]")
                except Exception:
                    pass

                devices.append(
                    RegisteredDevice(
                        id=r["id"],
                        user_id=r["user_id"],
                        device_name=r["device_name"],
                        device_type=r["device_type"] or "desktop",
                        platform_name=r["platform_name"] or "windows",
                        client_version=r["client_version"] or "4.0.0",
                        capabilities=caps,
                        paired_at=r["paired_at"] or "",
                        last_seen=r["last_seen"] or "",
                        is_active=bool(r["is_active"]),
                        ip_address=r["ip_address"],
                        user_agent=r["user_agent"],
                    )
                )
            return devices

    def remove_device(self, device_id: str, user_id: str) -> bool:
        """Removes a registered device."""
        with get_db() as conn:
            res = conn.execute(
                "DELETE FROM devices WHERE id = ? AND user_id = ?",
                (device_id, user_id),
            )
            conn.execute("DELETE FROM device_telemetry_cache WHERE device_id = ?", (device_id,))
            return res.rowcount > 0

    def dispatch_notification(
        self,
        title: str,
        body: str,
        user_id: str,
        urgency: str = "normal",
        target_device_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Dispatches notification to host or enqueues for target device with truthful delivery semantics.
        Queued messages are reported as PENDING (delivered=False) until acknowledged by target.
        """
        now_iso = datetime.utcnow().isoformat()
        payload = {"title": title, "body": body, "urgency": urgency}

        # Check idempotency deduplication to avoid duplicate side effects on retries
        if idempotency_key:
            with get_db() as conn:
                existing = conn.execute(
                    """
                    SELECT id, status, delivered_at, target_device_id
                    FROM cross_device_messages
                    WHERE id = ? AND user_id = ?
                    """,
                    (idempotency_key, user_id),
                ).fetchone()
                if existing:
                    is_delivered = existing["status"] == "DELIVERED"
                    return {
                        "success": True,
                        "delivered": is_delivered,
                        "status": existing["status"],
                        "message_id": existing["id"],
                        "target": existing["target_device_id"] or "host",
                        "deduplicated": True,
                    }

        msg_id = idempotency_key or f"msg_{uuid.uuid4().hex[:12]}"

        # Host notification (immediate delivery attempt)
        if not target_device_id or target_device_id.lower() == "host":
            delivered = self._host_adapter.show_notification(title, body, urgency)
            status_val = "DELIVERED" if delivered else "FAILED"
            with get_db() as conn:
                conn.execute(
                    """
                    INSERT INTO cross_device_messages (
                        id, user_id, source_device_id, target_device_id,
                        event_type, payload_json, status, created_at, delivered_at
                    ) VALUES (?, ?, 'host', 'host', 'NOTIFICATION', ?, ?, ?, ?)
                    """,
                    (msg_id, user_id, json.dumps(payload), status_val, now_iso, now_iso if delivered else None),
                )
            return {
                "success": delivered,
                "delivered": delivered,
                "status": status_val,
                "message_id": msg_id,
                "target": "host",
            }

        # Cross-device notification: verify device ownership and presence
        with get_db() as conn:
            dev = conn.execute(
                "SELECT id, is_active FROM devices WHERE id = ? AND user_id = ?",
                (target_device_id, user_id),
            ).fetchone()
            if not dev:
                return {
                    "success": False,
                    "delivered": False,
                    "status": "FAILED",
                    "error": f"Target device '{target_device_id}' does not exist or does not belong to user.",
                    "message_id": None,
                    "target": target_device_id,
                }

            # Enqueue with PENDING status (not yet delivered!)
            conn.execute(
                """
                INSERT INTO cross_device_messages (
                    id, user_id, source_device_id, target_device_id,
                    event_type, payload_json, status, created_at
                ) VALUES (?, ?, 'host', ?, 'NOTIFICATION', ?, 'PENDING', ?)
                """,
                (msg_id, user_id, target_device_id, json.dumps(payload), now_iso),
            )

        return {
            "success": True,
            "delivered": False,
            "status": "PENDING",
            "message_id": msg_id,
            "target": target_device_id,
        }

    def acknowledge_message(self, message_id: str, user_id: str) -> bool:
        """Transitions queued message to DELIVERED status upon client receipt acknowledgement."""
        now_iso = datetime.utcnow().isoformat()
        with get_db() as conn:
            res = conn.execute(
                """
                UPDATE cross_device_messages
                SET status = 'DELIVERED', delivered_at = ?
                WHERE id = ? AND user_id = ? AND status = 'PENDING'
                """,
                (now_iso, message_id, user_id),
            )
            return res.rowcount > 0

    def get_device_messages(
        self,
        user_id: str,
        target_device_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Queries cross-device messages strictly isolated to the authenticated user."""
        query = "SELECT * FROM cross_device_messages WHERE user_id = ?"
        params: List[Any] = [user_id]
        if target_device_id:
            query += " AND target_device_id = ?"
            params.append(target_device_id)
        if status:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY created_at DESC LIMIT 50"

        with get_db() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
            messages = []
            for r in rows:
                p = {}
                try:
                    p = json.loads(r["payload_json"] or "{}")
                except Exception:
                    pass
                messages.append({
                    "id": r["id"],
                    "source_device_id": r["source_device_id"],
                    "target_device_id": r["target_device_id"],
                    "event_type": r["event_type"],
                    "payload": p,
                    "status": r["status"],
                    "created_at": r["created_at"],
                    "delivered_at": r["delivered_at"],
                })
            return messages


def get_platform_manager() -> PlatformManager:
    """Returns the process-wide authoritative PlatformManager singleton."""
    global _global_platform_manager
    if _global_platform_manager is None:
        _global_platform_manager = PlatformManager()
    return _global_platform_manager
