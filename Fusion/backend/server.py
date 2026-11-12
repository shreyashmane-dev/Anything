"""
FUSION-AI — Single Authoritative Application Server
Unified FastAPI Gateway providing REST and WebSocket APIs for all 10 feature categories.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.core.config import ALLOWED_ORIGINS
from backend.core.database import init_db
from backend.core.settings import get_settings
from backend.api.auth import router as auth_router
from backend.api.agents import router as agents_router
from backend.api.voice import router as voice_router
from backend.api.automation import router as automation_router
from backend.api.companion import router as companion_router
from backend.api.productivity import router as productivity_router
from backend.api.security import router as security_router
from backend.api.memory import router as memory_router
from backend.api.storage import router as storage_router
from backend.api.websocket import router as ws_router
from backend.api.conversations import router as conversations_router
from backend.api.files import router as files_router
from backend.api.research import router as research_router
from backend.api.tasks import router as tasks_router
from backend.api.notifications import router as notifications_router
from backend.api.windows import router as windows_router
from backend.api.settings import router as settings_router
from backend.api.device_apps import router as device_apps_router
from backend.api.tools import router as tools_router
from backend.api.mcp import router as mcp_router
from backend.api.device import router as device_router
from backend.api.reminders import router as reminders_router
from backend.api.supervisor import router as supervisor_router
from backend.core.scheduling import get_durable_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize persistent SQLite schema
    init_db()
    # Startup: Validate configuration
    settings = get_settings()
    errors = settings.validate_for_startup()
    if errors and settings.environment == "production":
        raise RuntimeError("Startup configuration validation failed: " + "; ".join(errors))
    # Startup: Initialize all subsystems (MCP, Scheduler, Commander, Supervisor, Voice, WS loop)
    import os
    if os.environ.get("FUSION_ENV") != "testing" and not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            import asyncio
            from backend.api.websocket import set_main_loop
            set_main_loop(asyncio.get_running_loop())
        except Exception:
            pass
        try:
            from backend.core.services_bootstrap import start_all_functions
            await start_all_functions(resume_paused=False, connect_mcp=True, warmup_voice=True)
        except Exception as _boot_err:
            import logging
            logging.getLogger("fusion.server").warning(f"Subsystem bootstrap note: {_boot_err}")
    yield
    # Shutdown: Clean cleanup
    if os.environ.get("FUSION_ENV") != "testing" and not os.environ.get("PYTEST_CURRENT_TEST"):
        scheduler = get_durable_scheduler()
        scheduler.stop()


app = FastAPI(
    title="FUSION-AI API",
    version="4.0.0",
    description="Personal AI Assistant & Multi-Agent Holographic Cockpit",
    lifespan=lifespan,
)

# ── CORS & Private Network Access Middleware ────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "Accept",
        "Origin",
        "X-Requested-With",
        "x-requested-with",
        "content-type",
    ],
)


@app.middleware("http")
async def add_cors_headers(request, call_next):
    if request.method == "OPTIONS":
        from fastapi.responses import Response
        res = Response(status_code=200)
        origin = request.headers.get("origin", "http://localhost:3000")
        req_headers = request.headers.get("access-control-request-headers", "content-type, authorization, accept, origin, x-requested-with")
        res.headers["Access-Control-Allow-Origin"] = origin
        res.headers["Access-Control-Allow-Credentials"] = "true"
        res.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        res.headers["Access-Control-Allow-Headers"] = req_headers
        res.headers["Access-Control-Allow-Private-Network"] = "true"
        return res
    response = await call_next(request)
    origin = request.headers.get("origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
    response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response

# ── Health Check ────────────────────────────────────────────────────
@app.get("/health")
@app.get("/api/health")
async def health_check():
    return {
        "status": "online",
        "application": "FUSION-AI",
        "version": "4.0.0",
        "mode": "local_first",
    }


# ── Mount Modular Routers ───────────────────────────────────────────
app.include_router(auth_router)
app.include_router(agents_router)
app.include_router(voice_router)
app.include_router(automation_router)
app.include_router(companion_router)
app.include_router(productivity_router)
app.include_router(security_router)
app.include_router(memory_router)
app.include_router(storage_router)
app.include_router(ws_router)
app.include_router(conversations_router)
app.include_router(files_router)
app.include_router(research_router)
app.include_router(tasks_router)
app.include_router(notifications_router)
app.include_router(windows_router)
app.include_router(settings_router)
app.include_router(device_apps_router)
app.include_router(tools_router)
app.include_router(mcp_router)
app.include_router(device_router)
app.include_router(reminders_router)
app.include_router(supervisor_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.server:app", host="127.0.0.1", port=8000, reload=False)

