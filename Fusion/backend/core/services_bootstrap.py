"""
FUSION-AI — Unified Subsystem & Automation Bootstrap Service
Activates, warms up, and reports live operational status across all FUSION-AI engines:
- DurableScheduler (Reminders, Scheduled Automations, Crash Recovery)
- Multi-Agent Commander & ToolRegistry
- Workflow Supervisor DAG Coordinator
- Approved MCP Integrations (including blender-mcp)
- Voice Engine (Neural TTS & STT warmup)
- Device & Companion Platform Bridges
"""

import logging
import os
import threading
from typing import Any, Dict, List

logger = logging.getLogger("fusion.services_bootstrap")


def _trigger_voice_warmup(voice_manager: Any) -> bool:
    """Starts non-blocking background warmup for local TTS/STT models when available."""
    if os.environ.get("FUSION_ENV") == "testing" or os.environ.get("PYTEST_CURRENT_TEST"):
        return False

    def _warmup() -> None:
        try:
            kokoro = voice_manager._tts_providers.get("kokoro")
            if kokoro and hasattr(kokoro, "warmup"):
                kokoro.warmup()
            whisper = voice_manager._stt_providers.get("whisper_local")
            if whisper and hasattr(whisper, "is_available") and whisper.is_available() and hasattr(whisper, "warmup"):
                whisper.warmup()
        except Exception as exc:
            logger.debug(f"Voice background warmup skipped: {exc}")

    threading.Thread(target=_warmup, name="fusion-voice-warmup", daemon=True).start()
    return True


def get_all_services_status(user_id: str = "usr_local") -> Dict[str, Any]:
    """Collects non-mutating runtime readiness telemetry across all FUSION-AI subsystems."""
    from backend.core.scheduling import get_durable_scheduler
    from backend.core.commander import get_commander
    from backend.core.commander.tools import get_tool_registry
    from backend.core.supervisor import get_workflow_supervisor
    from backend.core.mcp.manager import get_mcp_manager
    from backend.core.voice import get_voice_manager
    from backend.core.companion.adb_manager import ADBManager

    scheduler = get_durable_scheduler()
    sched_telemetry = scheduler.get_telemetry(user_id).model_dump()

    commander = get_commander()
    specialists = commander.list_specialists()
    registry = get_tool_registry()
    all_tools = registry.list_all() if hasattr(registry, "list_all") else []

    supervisor = get_workflow_supervisor()
    sup_specialists = supervisor.registry.list_all()

    mcp_mgr = get_mcp_manager()
    mcp_servers = mcp_mgr.list_servers()
    connected_mcp = [s["id"] for s in mcp_servers if s.get("is_connected")]

    vm = get_voice_manager()
    vcfg = vm.get_config() if hasattr(vm, "get_config") else {}

    adb_ready = False
    try:
        adb_ready = ADBManager().is_adb_available()
    except Exception:
        adb_ready = False

    services = {
        "scheduler": {
            "active": bool(sched_telemetry.get("is_running")),
            "active_reminders": sched_telemetry.get("active_reminders", 0),
            "active_automations": sched_telemetry.get("active_automations", 0),
            "total_executions": sched_telemetry.get("total_executions", 0),
            "uptime_seconds": sched_telemetry.get("uptime_seconds", 0),
        },
        "commander": {
            "active": len(specialists) > 0,
            "specialists": len(specialists),
            "tools": len(all_tools),
        },
        "supervisor": {
            "active": len(sup_specialists) > 0,
            "registered_specialists": len(sup_specialists),
        },
        "mcp": {
            "active": len(connected_mcp) > 0,
            "configured": len(mcp_servers),
            "connected": len(connected_mcp),
            "connected_ids": connected_mcp,
        },
        "voice": {
            "active": True,
            "tts_providers": list((vcfg.get("tts_providers") or {}).keys()) if isinstance(vcfg.get("tts_providers"), dict) else vcfg.get("tts_providers", []),
            "stt_providers": list((vcfg.get("stt_providers") or {}).keys()) if isinstance(vcfg.get("stt_providers"), dict) else vcfg.get("stt_providers", []),
        },
        "companion": {
            "active": True,
            "windows_desktop": os.name == "nt",
            "android_adb": adb_ready,
        },
    }

    ready_count = sum(1 for item in services.values() if item.get("active"))
    return {
        "success": True,
        "all_operational": bool(services["scheduler"]["active"] and services["commander"]["active"] and services["supervisor"]["active"]),
        "active_subsystems": ready_count,
        "total_subsystems": len(services),
        "services": services,
    }


async def start_all_functions(
    user_id: str = "usr_local",
    resume_paused: bool = True,
    connect_mcp: bool = True,
    warmup_voice: bool = True,
) -> Dict[str, Any]:
    """
    Starts/resumes the DurableScheduler, initializes Commander/Tools/WorkflowSupervisor,
    connects approved MCP integrations, and warms up voice + platform companion engines.
    """
    from backend.core.scheduling import get_durable_scheduler
    from backend.core.commander import get_commander
    from backend.core.commander.tools import get_tool_registry
    from backend.core.supervisor import get_workflow_supervisor
    from backend.core.platform.manager import get_platform_manager
    from backend.core.voice import get_voice_manager

    activated: List[str] = []
    warnings: List[str] = []
    resumed_automations = 0

    # 1. Start Durable Automation & Reminder Scheduler
    scheduler = get_durable_scheduler()
    if not scheduler._is_running:
        scheduler.start()
    activated.append("DurableScheduler")

    if resume_paused:
        try:
            paused_items = scheduler.list_automations(user_id, status="PAUSED", limit=100)
            for item in paused_items:
                if scheduler.resume_automation(item.id, user_id):
                    resumed_automations += 1
        except Exception as exc:
            warnings.append(f"Paused automation resume note: {exc}")

    # 2. Initialize Commander, ToolRegistry, Workflow Supervisor, Platform Manager
    get_commander()
    get_tool_registry()
    activated.append("Commander & ToolRegistry")

    get_workflow_supervisor()
    activated.append("WorkflowSupervisor")

    try:
        get_platform_manager()
        activated.append("PlatformManager")
    except Exception as exc:
        warnings.append(f"PlatformManager note: {exc}")

    # 3. Connect all enabled & approved MCP servers (including blender-mcp)
    if connect_mcp and os.environ.get("FUSION_ENV") != "testing" and not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            from backend.core.mcp.blender_service import ensure_blender_mcp_registered
            from backend.core.mcp.manager import get_mcp_manager

            ensure_blender_mcp_registered()
            mcp_mgr = get_mcp_manager()
            for srv in mcp_mgr.list_servers():
                if srv.get("is_enabled") and srv.get("trust_status") == "APPROVED" and not srv.get("is_connected"):
                    try:
                        await mcp_mgr.connect_server(srv["id"], timeout=10.0)
                    except Exception as srv_exc:
                        warnings.append(f"MCP '{srv['id']}' connect deferred: {srv_exc}")
            activated.append("MCP Integrations")
        except Exception as exc:
            warnings.append(f"MCP init note: {exc}")

    # 4. Warm up Voice TTS/STT subsystem
    vm = get_voice_manager()
    if warmup_voice:
        _trigger_voice_warmup(vm)
    activated.append("Voice Engine")

    status_payload = get_all_services_status(user_id=user_id)
    status_payload["activated"] = activated
    status_payload["resumed_automations"] = resumed_automations
    status_payload["warnings"] = warnings
    status_payload["message"] = (
        f"Started {len(activated)} FUSION-AI subsystems"
        + (f" and resumed {resumed_automations} paused automation(s)." if resumed_automations else ".")
    )
    return status_payload
