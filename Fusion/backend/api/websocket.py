"""
FUSION-AI — Real-Time WebSocket Hub
Provides bi-directional event streaming for the 3D Holographic HUD,
telemetry, audio activity, companion sync, and execution feedback.
"""

from typing import Any, Dict, Set
import json
import time
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.api.auth import is_trusted_origin
from backend.api.contracts import WebSocketIncomingMessage
from backend.core.config import SESSION_COOKIE_NAME
from backend.core.security.auth import AuthStore
from backend.core.security.audit import log_security_event

router = APIRouter(tags=["websocket"])
auth_store = AuthStore()


class ConnectionManager:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> bool:
        # Validate WebSocket Origin
        origin = websocket.headers.get("origin")
        if origin and not is_trusted_origin(origin):
            log_security_event("WEBSOCKET_ORIGIN_REJECTED", "/ws", "denied", details={"origin": origin})
            await websocket.close(code=1008)  # Policy violation
            return False

        # Validate Session Token from Cookie or Query Parameter
        cookie_token = websocket.cookies.get(SESSION_COOKIE_NAME)
        query_token = websocket.query_params.get("token")
        token = cookie_token or query_token

        user = auth_store.authenticate_session(token)
        if not user:
            log_security_event("WEBSOCKET_UNAUTHENTICATED", "/ws", "denied")
            await websocket.close(code=1008)  # Unauthorized
            return False

        await websocket.accept()
        self.active_connections.add(websocket)
        return True

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)

    async def broadcast(self, message: Dict[str, Any]):
        msg_str = json.dumps(message)
        dead = []
        for connection in self.active_connections:
            try:
                await connection.send_text(msg_str)
            except Exception:
                dead.append(connection)
        for d in dead:
            self.active_connections.discard(d)


ws_manager = ConnectionManager()
_MAIN_EVENT_LOOP: Any = None


def set_main_loop(loop: Any) -> None:
    """Registers the main FastAPI asyncio event loop for cross-thread WS broadcasts."""
    global _MAIN_EVENT_LOOP
    _MAIN_EVENT_LOOP = loop


def broadcast_ws_notification(event_type: str, payload: Dict[str, Any]) -> None:
    """Thread-safe event broadcast to all active WebSocket clients."""
    try:
        import asyncio
        msg = {"type": event_type, "payload": payload, "timestamp": time.time()}
        loop = None
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = _MAIN_EVENT_LOOP

        if loop and loop.is_running():
            asyncio.run_coroutine_threadsafe(ws_manager.broadcast(msg), loop)
    except Exception:
        pass
        pass


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    connected = await ws_manager.connect(websocket)
    if not connected:
        return

    try:
        # Send initial connection handshake
        await websocket.send_text(json.dumps({
            "type": "connection_established",
            "timestamp": time.time(),
            "hologram_state": "standby",
        }))

        while True:
            data_text = await websocket.receive_text()
            try:
                raw_data = json.loads(data_text)
                if not isinstance(raw_data, dict):
                    continue

                try:
                    msg = WebSocketIncomingMessage.model_validate(raw_data)
                except Exception:
                    # Ignore malformed or invalid WebSocket messages safely without crashing
                    continue

                if msg.type == "ping":
                    await websocket.send_text(json.dumps({"type": "pong", "timestamp": time.time()}))
                elif msg.type == "hologram_query":
                    await websocket.send_text(json.dumps({
                        "type": "hologram_state",
                        "activity": "standby",
                    }))
                elif msg.type == "audio_level":
                    # Broadcast audio level to all connected HUD mirrors
                    await ws_manager.broadcast({
                        "type": "audio_level",
                        "level": msg.level or 0.0,
                    })
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)

