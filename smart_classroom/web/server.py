"""
FastAPI Server for Smart Classroom Live Dashboard.
Hosts real-time WebSocket attendance stream and REST monitoring endpoints on http://127.0.0.1:8000.
"""

import asyncio
import threading
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from web.routes import router
from web.websocket_manager import ws_manager

app = FastAPI(title="Smart Classroom Live Dashboard", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

_server_thread = None
_loop = None


def _run_uvicorn(host: str, port: int):
    global _loop
    _loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_loop)
    config = uvicorn.Config(app, host=host, port=port, log_level="warning", loop="asyncio")
    server = uvicorn.Server(config)
    _loop.run_until_complete(server.serve())


def start_web_server(host: str = "127.0.0.1", port: int = 8000):
    """Starts the FastAPI web server in a daemon background thread."""
    global _server_thread
    if _server_thread is not None and _server_thread.is_alive():
        return

    _server_thread = threading.Thread(target=_run_uvicorn, args=(host, port), daemon=True)
    _server_thread.start()


def notify_web_clients_event(event_data: dict, metrics_data: dict = None):
    """Thread-safe trigger to broadcast live events to all connected browser clients."""
    global _loop
    if _loop and _loop.is_running():
        payload = {"type": "EVENT", "data": event_data, "metrics": metrics_data or {}}
        asyncio.run_coroutine_threadsafe(ws_manager.broadcast(payload), _loop)


def notify_web_clients_session(session_data: dict = None, metrics_data: dict = None):
    """Thread-safe trigger to update session status on connected web clients."""
    global _loop
    if _loop and _loop.is_running():
        payload = {"type": "SESSION", "session": session_data or {}, "metrics": metrics_data or {}}
        asyncio.run_coroutine_threadsafe(ws_manager.broadcast(payload), _loop)
