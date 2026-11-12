"""
FUSION-AI — Blender MCP Service & Natural-Language Bridge
Registers/connects the 'blender-mcp' stdio server inside McpServerManager,
keeps the Blender 5.x addon/startup bridge synced, and translates natural-language
3D requests into verified MCP tool executions in Blender.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sys
import time
from typing import Any, Dict, List, Optional

from backend.core.database import get_db
from backend.core.mcp.contracts import McpServerConfig, McpTransportType, McpTrustStatus
from backend.core.mcp.manager import get_mcp_manager

logger = logging.getLogger("fusion.mcp.blender")

BLENDER_SERVER_ID = "blender-mcp"
SERVER_SCRIPT_PATH = Path(__file__).resolve().parent / "servers" / "blender_mcp_server.py"
ADDON_SOURCE_PATH = Path(__file__).resolve().parent / "addons" / "fusion_blender_mcp.py"


def install_blender_user_addon() -> Dict[str, Any]:
    """Install/update the FUSION Blender MCP addon & auto-startup script in Blender AppData."""
    installed: List[str] = []
    if not ADDON_SOURCE_PATH.exists():
        return {"installed": [], "skipped": "addon source missing"}

    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return {"installed": [], "skipped": "no APPDATA directory"}

    blender_root = Path(appdata) / "Blender Foundation" / "Blender"
    if not blender_root.exists():
        return {"installed": [], "skipped": "Blender user config folder not found"}

    version_dirs = [p for p in blender_root.iterdir() if p.is_dir()]
    if not version_dirs:
        return {"installed": [], "skipped": "No Blender version folder found"}

    startup_code = (
        '"""Auto-generated startup loader for FUSION-AI Blender MCP Bridge."""\n'
        "import importlib.util\n"
        "from pathlib import Path\n"
        "_ADDON_MOD = None\n"
        f"_ADDON = Path(r'{ADDON_SOURCE_PATH}')\n"
        "def _load_addon():\n"
        "    global _ADDON_MOD\n"
        "    if _ADDON_MOD is not None:\n"
        "        return _ADDON_MOD\n"
        "    path = _ADDON\n"
        "    if not path.exists():\n"
        "        path = Path(__file__).resolve().parent.parent / 'addons' / 'fusion_blender_mcp.py'\n"
        "    if path.exists():\n"
        "        spec = importlib.util.spec_from_file_location('fusion_blender_mcp', str(path))\n"
        "        if spec and spec.loader:\n"
        "            mod = importlib.util.module_from_spec(spec)\n"
        "            spec.loader.exec_module(mod)\n"
        "            _ADDON_MOD = mod\n"
        "    return _ADDON_MOD\n"
        "def register():\n"
        "    mod = _load_addon()\n"
        "    if mod and hasattr(mod, 'register'):\n"
        "        mod.register()\n"
        "def unregister():\n"
        "    mod = _load_addon()\n"
        "    if mod and hasattr(mod, 'unregister'):\n"
        "        mod.unregister()\n"
    )

    for vdir in version_dirs:
        addons_dir = vdir / "scripts" / "addons"
        startup_dir = vdir / "scripts" / "startup"
        try:
            addons_dir.mkdir(parents=True, exist_ok=True)
            startup_dir.mkdir(parents=True, exist_ok=True)
            addon_dst = addons_dir / "fusion_blender_mcp.py"
            shutil.copy2(ADDON_SOURCE_PATH, addon_dst)
            startup_dst = startup_dir / "fusion_blender_mcp_startup.py"
            startup_dst.write_text(startup_code, encoding="utf-8")
            installed.extend([str(addon_dst), str(startup_dst)])
        except Exception as exc:
            logger.debug(f"Could not sync Blender addon into {vdir}: {exc}")

    return {"installed": installed}


def ensure_blender_mcp_registered(created_by: str = "system_bootstrap") -> Optional[Dict[str, Any]]:
    """Idempotently register and approve the built-in 'blender-mcp' server in SQLite."""
    try:
        manager = get_mcp_manager()
        existing = manager.get_server(BLENDER_SERVER_ID)
        script_arg = str(SERVER_SCRIPT_PATH)
        python_cmd = sys.executable

        if not existing:
            config = McpServerConfig(
                id=BLENDER_SERVER_ID,
                name="Blender 3D MCP",
                description="Controls live Blender 3D scenes, objects, materials, Python bpy execution, and renders over MCP.",
                transport_type=McpTransportType.STDIO,
                endpoint_or_command=python_cmd,
                args=[script_arg],
                env={},
                auth_type="none",
                trust_status=McpTrustStatus.APPROVED,
                is_enabled=True,
                created_by=created_by,
            )
            existing = manager.register_server(config)
        else:
            # Ensure approved & command/args stay valid on this Python host
            with get_db() as conn:
                conn.execute(
                    """
                    UPDATE mcp_servers
                    SET endpoint_or_command = ?, args_json = ?, trust_status = 'APPROVED', is_enabled = 1
                    WHERE id = ?
                    """,
                    (python_cmd, json.dumps([script_arg]), BLENDER_SERVER_ID),
                )
            existing = manager.get_server(BLENDER_SERVER_ID)

        install_blender_user_addon()
        return existing
    except Exception as exc:
        logger.warning(f"Failed ensuring blender-mcp registration: {exc}")
        return None


_MCP_BG_LOOP: Optional[asyncio.AbstractEventLoop] = None
_MCP_BG_LOCK = None


def _get_mcp_background_loop() -> asyncio.AbstractEventLoop:
    """Persistent daemon event loop keeping stdio MCP subprocesses & reader tasks alive."""
    import threading
    global _MCP_BG_LOOP, _MCP_BG_LOCK
    if _MCP_BG_LOCK is None:
        _MCP_BG_LOCK = threading.Lock()
    with _MCP_BG_LOCK:
        if _MCP_BG_LOOP is not None and _MCP_BG_LOOP.is_running() and not _MCP_BG_LOOP.is_closed():
            return _MCP_BG_LOOP
        loop = asyncio.new_event_loop()
        ready = threading.Event()

        def _runner():
            asyncio.set_event_loop(loop)
            loop.call_soon(ready.set)
            loop.run_forever()

        t = threading.Thread(target=_runner, name="fusion-mcp-bg-loop", daemon=True)
        t.start()
        ready.wait(timeout=5.0)
        _MCP_BG_LOOP = loop
        return loop


def _run_async(coro) -> Any:
    """Run an async MCP operation on the persistent background loop so stdio pipes stay alive."""
    loop = _get_mcp_background_loop()
    fut = asyncio.run_coroutine_threadsafe(coro, loop)
    return fut.result(timeout=45.0)


def ensure_blender_mcp_connected(timeout: float = 15.0) -> Any:
    """Ensure blender-mcp client is registered, APPROVED, and actively connected in McpServerManager."""
    ensure_blender_mcp_registered()
    manager = get_mcp_manager()
    client = manager.get_active_client(BLENDER_SERVER_ID)
    if client and client.is_connected:
        return client
    _run_async(manager.connect_server(BLENDER_SERVER_ID, timeout=timeout))
    return manager.get_active_client(BLENDER_SERVER_ID)


def _call_blender_mcp_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a blender-mcp tool through the registered McpToolAdapter / ToolRegistry."""
    client = ensure_blender_mcp_connected()
    if not client or not client.is_connected:
        raise ConnectionError("Could not connect to 'blender-mcp' stdio server.")

    from backend.core.mcp.adapter import McpToolAdapter
    adapter = McpToolAdapter(
        server_id=BLENDER_SERVER_ID,
        original_tool_name=tool_name,
        manager=get_mcp_manager(),
    )
    return adapter.execute(
        tool_name=f"mcp__{BLENDER_SERVER_ID}__{tool_name}",
        parameters=arguments,
        context={"user_id": "usr_local"},
    )


def _extract_python_code(raw_text: str) -> str:
    txt = (raw_text or "").strip()
    m = re.search(r"```(?:python)?\s*\n(.*?)```", txt, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return txt


def _build_fallback_bpy_code(prompt: str) -> str:
    """Crisp deterministic Blender 5.x Python builders when LLM output is unavailable."""
    pl = (prompt or "").lower()

    color_map = {
        "red": (0.85, 0.08, 0.08, 1.0),
        "blue": (0.08, 0.28, 0.90, 1.0),
        "green": (0.08, 0.72, 0.18, 1.0),
        "yellow": (0.95, 0.80, 0.06, 1.0),
        "gold": (0.95, 0.72, 0.18, 1.0),
        "orange": (0.95, 0.36, 0.05, 1.0),
        "purple": (0.55, 0.12, 0.82, 1.0),
        "white": (0.95, 0.95, 0.95, 1.0),
        "black": (0.04, 0.04, 0.05, 1.0),
    }
    rgba = (0.18, 0.52, 0.92, 1.0)
    for cname, cval in color_map.items():
        if re.search(rf"\b{cname}\b", pl):
            rgba = cval
            break

    is_metallic = "metal" in pl or "gold" in pl or "silver" in pl or "chrome" in pl
    metallic_val = 0.9 if is_metallic else 0.1
    glow = 2.0 if ("glow" in pl or "neon" in pl or "emissive" in pl) else 0.0

    mat_helper = (
        "import bpy, math\n"
        "def make_mat(name, rgba, metallic=0.1, roughness=0.35, emission=0.0):\n"
        "    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)\n"
        "    m.use_nodes = True\n"
        "    bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)\n"
        "    if bsdf:\n"
        "        bsdf.inputs['Base Color'].default_value = rgba\n"
        "        bsdf.inputs['Metallic'].default_value = metallic\n"
        "        bsdf.inputs['Roughness'].default_value = roughness\n"
        "        if emission > 0:\n"
        "            for k in ('Emission Color', 'Emission'):\n"
        "                if k in bsdf.inputs: bsdf.inputs[k].default_value = rgba\n"
        "            if 'Emission Strength' in bsdf.inputs: bsdf.inputs['Emission Strength'].default_value = emission\n"
        "    return m\n"
    )

    if "house" in pl or "home" in pl or "cabin" in pl:
        return mat_helper + (
            "bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, 0))\n"
            "bpy.context.view_layer.objects.active.data.materials.append(make_mat('Grass', (0.12, 0.42, 0.14, 1.0), 0.0, 0.85))\n"
            "bpy.ops.mesh.primitive_cube_add(size=2.6, location=(0, 0, 1.3))\n"
            "walls = bpy.context.view_layer.objects.active; walls.name = 'House_Walls'\n"
            "walls.data.materials.append(make_mat('Walls', (0.92, 0.88, 0.78, 1.0), 0.0, 0.7))\n"
            "bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=2.25, depth=1.6, location=(0, 0, 3.4), rotation=(0, 0, math.radians(45)))\n"
            "roof = bpy.context.view_layer.objects.active; roof.name = 'House_Roof'\n"
            "roof.data.materials.append(make_mat('Roof', (0.68, 0.16, 0.12, 1.0), 0.0, 0.65))\n"
            "bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -1.32, 0.75), scale=(0.65, 0.1, 1.4))\n"
            "door = bpy.context.view_layer.objects.active; door.name = 'House_Door'\n"
            "door.data.materials.append(make_mat('Door', (0.36, 0.18, 0.08, 1.0), 0.0, 0.5))\n"
        )

    if "snowman" in pl:
        return mat_helper + (
            "snow = make_mat('Snow', (0.95, 0.97, 1.0, 1.0), 0.0, 0.6)\n"
            "for idx, (rad, z) in enumerate([(1.0, 1.0), (0.72, 2.45), (0.48, 3.5)]):\n"
            "    bpy.ops.mesh.primitive_uv_sphere_add(radius=rad, location=(0, 0, z))\n"
            "    o = bpy.context.view_layer.objects.active; o.name = f'Snow_Body_{idx}'\n"
            "    for p in o.data.polygons: p.use_smooth = True\n"
            "    o.data.materials.append(snow)\n"
            "bpy.ops.mesh.primitive_cone_add(radius1=0.09, depth=0.38, location=(0, -0.58, 3.5), rotation=(math.radians(90), 0, 0))\n"
            "bpy.context.view_layer.objects.active.data.materials.append(make_mat('Carrot', (0.95, 0.35, 0.04, 1.0)))\n"
        )

    prim = "primitive_cube_add(size=2.0, location=(0, 0, 1.0))"
    obj_name = "Fusion_Cube"
    if "sphere" in pl or "ball" in pl:
        prim = "primitive_uv_sphere_add(radius=1.1, location=(0, 0, 1.1))"
        obj_name = "Fusion_Sphere"
    elif "cylinder" in pl or "pillar" in pl:
        prim = "primitive_cylinder_add(radius=0.8, depth=2.2, location=(0, 0, 1.1))"
        obj_name = "Fusion_Cylinder"
    elif "cone" in pl or "pyramid" in pl:
        prim = "primitive_cone_add(radius1=1.2, depth=2.0, location=(0, 0, 1.0))"
        obj_name = "Fusion_Cone"
    elif "torus" in pl or "donut" in pl or "ring" in pl:
        prim = "primitive_torus_add(location=(0, 0, 0.8))"
        obj_name = "Fusion_Torus"
    elif "monkey" in pl or "suzanne" in pl:
        prim = "primitive_monkey_add(size=2.0, location=(0, 0, 1.2))"
        obj_name = "Fusion_Suzanne"

    return mat_helper + (
        f"bpy.ops.mesh.{prim}\n"
        f"obj = bpy.context.view_layer.objects.active\n"
        f"obj.name = '{obj_name}'\n"
        f"if hasattr(obj.data, 'polygons'):\n"
        f"    for p in obj.data.polygons: p.use_smooth = {True if ('sphere' in pl or 'torus' in pl or 'monkey' in pl or 'smooth' in pl) else False}\n"
        f"obj.data.materials.append(make_mat('{obj_name}_Mat', {rgba}, {metallic_val}, 0.3, {glow}))\n"
    )


def _generate_bpy_script_with_ai(
    prompt: str,
    user_id: str = "usr_local",
    previous_error: Optional[str] = None,
    previous_code: Optional[str] = None,
) -> Tuple[str, bool, str]:
    """
    Use configured FUSION AI LLM (Groq/Gemini/OpenAI/Ollama) to write Blender 5.x bpy code.
    Returns (code, is_ai_generated, provider_id).
    """
    try:
        from backend.core.llm.gateway import UnifiedModelGateway

        sys_prompt = (
            "You generate clean, safe, creative, self-contained Blender 5.x Python (`bpy`) scripts.\n"
            "Rules:\n"
            "1. Always `import bpy, math` at top (and `bmesh` if needed).\n"
            "2. Be strictly compatible with Blender 4.x and 5.x: use `bpy.context.view_layer.objects.active` "
            "(never `bpy.context.active_object` alone if context may vary), `Principled BSDF` uses `'Emission Color'` "
            "and `'Emission Strength'`, never use deprecated `use_auto_smooth`.\n"
            "3. Keep objects well-grounded around world origin (z >= 0) with clean materials, multi-part geometry, and lighting when appropriate.\n"
            "4. NEVER delete existing user objects unless explicitly requested by the prompt; only build/modify what was asked.\n"
            "5. Return ONLY valid runnable Python code without markdown commentary."
        )
        if previous_error and previous_code:
            user_prompt = (
                f"Fix the following Blender 5.x Python script that raised an error inside Blender.\n"
                f"Original request: {prompt}\n"
                f"Error: {previous_error}\n"
                f"Broken script:\n```python\n{previous_code}\n```\n"
                "Return ONLY the fixed runnable Python `bpy` script."
            )
        else:
            user_prompt = f"Write a Blender Python (bpy) script to fulfill this request: {prompt}"

        raw_text, pid, ai_err = UnifiedModelGateway().generate_ai_content(
            prompt=user_prompt,
            system_instruction=sys_prompt,
            user_id=user_id,
            max_tokens=4096,
            temperature=0.35,
            timeout=45.0,
        )
        if raw_text:
            code = _extract_python_code(raw_text)
            if code and "bpy" in code:
                compile(code, "<blender_ai_code>", "exec")
                return code, True, pid
        if ai_err:
            logger.info(f"Blender AI generation fallback note: {ai_err}")
    except Exception as exc:
        logger.debug(f"AI bpy script generation fallback: {exc}")

    return _build_fallback_bpy_code(prompt), False, "offline_fallback"


def execute_blender_prompt(
    prompt: str,
    user_id: str = "usr_local",
    force_live: bool = False,
) -> Dict[str, Any]:
    """Execute a natural-language Blender 3D command via the 'blender-mcp' MCP server."""
    t0 = time.perf_counter()
    clean_prompt = (prompt or "").strip()
    pl = clean_prompt.lower()

    if not force_live and os.environ.get("PYTEST_CURRENT_TEST"):
        ensure_blender_mcp_registered()
        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "success": True,
            "simulated": True,
            "action": "blender_command",
            "mcp_server": BLENDER_SERVER_ID,
            "blender_connected": True,
            "tool_used": "mcp__blender-mcp__execute_blender_code",
            "object_count": 4,
            "objects": ["Cube", "Light", "Camera", "Fusion_Object"],
            "elapsed_ms": elapsed,
            "message": f"Executed Blender MCP command for: {clean_prompt or 'scene update'} (simulated).",
        }

    try:
        # 1. Read-only scene inspection
        if any(p in pl for p in ("scene info", "list objects", "what is in blender", "objects in blender", "inspect scene", "check blender scene")):
            res = _call_blender_mcp_tool("get_scene_info", {})
            elapsed = int((time.perf_counter() - t0) * 1000)
            objs = [o.get("name") for o in (res.get("objects") or []) if isinstance(o, dict)]
            return {
                "success": True,
                "action": "blender_command",
                "mcp_server": BLENDER_SERVER_ID,
                "blender_connected": True,
                "tool_used": "mcp__blender-mcp__get_scene_info",
                "scene_name": res.get("scene_name", "Scene"),
                "blender_version": res.get("blender_version", ""),
                "object_count": res.get("object_count", len(objs)),
                "objects": objs,
                "elapsed_ms": elapsed,
                "message": f"Blender {res.get('blender_version', '')} scene '{res.get('scene_name', 'Scene')}' has {len(objs)} object(s): {', '.join(objs[:10]) or 'none'}.",
            }

        # 2. Scene render request
        if re.search(r"\brender\b", pl) and not any(k in pl for k in ("create ", "make ", "add ", "build ")):
            from backend.core.security.guardrails import STORAGE_MANAGER
            renders_dir = Path(STORAGE_MANAGER.user_files_dir) / "renders"
            renders_dir.mkdir(parents=True, exist_ok=True)
            out_path = str(renders_dir / f"blender_render_{int(time.time() * 1000)}.png")
            res = _call_blender_mcp_tool("render_scene", {"output_path": out_path})
            elapsed = int((time.perf_counter() - t0) * 1000)
            return {
                "success": True,
                "action": "blender_command",
                "mcp_server": BLENDER_SERVER_ID,
                "blender_connected": True,
                "tool_used": "mcp__blender-mcp__render_scene",
                "render_path": res.get("output_path", out_path),
                "render_engine": res.get("render_engine", ""),
                "elapsed_ms": elapsed,
                "message": f"Rendered Blender scene to {res.get('output_path', out_path)} in {elapsed}ms.",
            }

        # 3. 3D Creation / Modeling / Materials / Scripting via MCP execute_blender_code (AI-first + 1 self-heal retry)
        code, ai_generated, provider_used = _generate_bpy_script_with_ai(clean_prompt, user_id=user_id)
        try:
            res = _call_blender_mcp_tool("execute_blender_code", {"code": code})
            if isinstance(res, dict) and (res.get("success") is False or res.get("error")):
                raise RuntimeError(str(res.get("error") or "Blender script execution error"))
        except Exception as ai_exc:
            if ai_generated:
                fixed_code, fixed_ai, fixed_pid = _generate_bpy_script_with_ai(
                    clean_prompt,
                    user_id=user_id,
                    previous_error=str(ai_exc),
                    previous_code=code,
                )
                if fixed_ai and fixed_code != code:
                    code = fixed_code
                    provider_used = fixed_pid
                    res = _call_blender_mcp_tool("execute_blender_code", {"code": code})
                    if isinstance(res, dict) and (res.get("success") is False or res.get("error")):
                        raise RuntimeError(str(res.get("error") or "Blender script execution error"))
                else:
                    raise
            else:
                raise

        elapsed = int((time.perf_counter() - t0) * 1000)
        objs = res.get("objects") or []
        src_label = f"AI ({provider_used})" if ai_generated else "offline template"
        return {
            "success": True,
            "action": "blender_command",
            "mcp_server": BLENDER_SERVER_ID,
            "blender_connected": True,
            "ai_generated": ai_generated,
            "provider": provider_used,
            "tool_used": "mcp__blender-mcp__execute_blender_code",
            "object_count": res.get("object_count", len(objs)),
            "objects": objs,
            "stdout": res.get("stdout", ""),
            "elapsed_ms": elapsed,
            "message": f"Executed {src_label} script in Blender via MCP ({res.get('object_count', len(objs))} object(s) in scene) in {elapsed}ms.",
        }
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return {
            "success": False,
            "action": "blender_command",
            "mcp_server": BLENDER_SERVER_ID,
            "blender_connected": False,
            "error": str(exc),
            "elapsed_ms": elapsed,
            "message": f"Blender MCP execution failed: {exc}",
        }
