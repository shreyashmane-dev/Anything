"""
WebSocket Manager for Smart Classroom Attendance System.
Handles real-time client connections and broadcasts live RFID events.
"""

import json
from typing import List
from fastapi import WebSocket


class WebSocketManager:
    """Manages active WebSocket client connections."""

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        """Broadcasts a JSON dictionary payload to all connected browser clients."""
        payload = json.dumps(message)
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_text(payload)
            except Exception:
                disconnected.append(connection)

        for dead in disconnected:
            self.disconnect(dead)


ws_manager = WebSocketManager()
