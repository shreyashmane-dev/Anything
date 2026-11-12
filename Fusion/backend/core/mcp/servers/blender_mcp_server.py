"""
FUSION-AI — Blender MCP Server (stdio JSON-RPC 2.0)
Bridges Model Context Protocol (MCP) tool calls from FUSION-AI over stdio
to a live Blender instance running the FUSION Blender MCP Bridge on 127.0.0.1:9876.
Auto-launches Blender with the bridge addon on Windows if Blender is closed.
"""

import contextlib
import glob
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional


BLENDER_HOST = os.environ.get("BLENDER_MCP_HOST", "127.0.0.1")
BLENDER_PORT = int(os.environ.get("BLENDER_MCP_PORT", "9876"))
PROTOCOL_VERSION = "2024-11-05"

TOOLS_SPEC: List[Dict[str, Any]] = [
    {
        "name": "get_scene_info",
        "description": "Inspect objects, camera, lights, materials, and render engine in the current Blender scene.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_object_info",
        "description": "Inspect detailed transform, bounds, materials, and mesh geometry info for a named Blender object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Exact Blender object name"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "create_object",
        "description": "Create a 3D mesh primitive, light, camera, or text object in the active Blender scene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "description": "CUBE, SPHERE, ICO_SPHERE, CYLINDER, CONE, TORUS, PLANE, MONKEY, CAMERA, LIGHT, TEXT"},
                "name": {"type": "string", "description": "Optional object name"},
                "location": {"type": "array", "description": "[x, y, z] world coordinates"},
                "rotation": {"type": "array", "description": "[x, y, z] rotation in radians or degrees"},
                "scale": {"type": "array", "description": "[sx, sy, sz] scale"},
                "size": {"type": "number", "description": "Base primitive size (default 2.0)"},
                "color": {"type": "string", "description": "Color name (red, blue, gold) or hex #RRGGBB"},
                "metallic": {"type": "number", "description": "Metallic factor 0.0-1.0"},
                "roughness": {"type": "number", "description": "Roughness factor 0.0-1.0"},
                "smooth": {"type": "boolean", "description": "Enable smooth shading on polygons"},
                "text_body": {"type": "string", "description": "Text string when type=TEXT"},
            },
            "required": ["type"],
        },
    },
    {
        "name": "modify_object",
        "description": "Update transform, name, shading, or subdivision modifier of an existing Blender object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Target object name"},
                "new_name": {"type": "string", "description": "Optional new name"},
                "location": {"type": "array", "description": "[x, y, z] location"},
                "rotation": {"type": "array", "description": "[x, y, z] rotation"},
                "scale": {"type": "array", "description": "[sx, sy, sz] scale"},
                "smooth": {"type": "boolean", "description": "Smooth shading flag"},
                "subdivision_levels": {"type": "integer", "description": "Subdivision surface levels 1-4"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "set_material",
        "description": "Create or assign a Principled BSDF PBR material on a Blender object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "object_name": {"type": "string", "description": "Target Blender object name"},
                "material_name": {"type": "string", "description": "Material name"},
                "base_color": {"type": "string", "description": "Color name (e.g. red, gold) or hex #RRGGBB"},
                "metallic": {"type": "number", "description": "Metallic value 0.0-1.0"},
                "roughness": {"type": "number", "description": "Roughness value 0.0-1.0"},
                "emission_color": {"type": "string", "description": "Optional emission glow color"},
                "emission_strength": {"type": "number", "description": "Emission strength"},
                "alpha": {"type": "number", "description": "Opacity alpha 0.0-1.0"},
            },
            "required": ["object_name"],
        },
    },
    {
        "name": "render_scene",
        "description": "Render the active Blender scene to a PNG file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string", "description": "Output PNG file path"},
                "resolution_x": {"type": "integer", "description": "Horizontal render width"},
                "resolution_y": {"type": "integer", "description": "Vertical render height"},
                "samples": {"type": "integer", "description": "Render sample count"},
            },
            "required": [],
        },
    },
    {
        "name": "execute_blender_code",
        "description": "Execute Blender Python (bpy) script inside the running Blender session to build scenes, geometry, materials, lights, or animations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Valid Blender Python script using bpy/math/mathutils"},
            },
            "required": ["code"],
        },
    },
]


def _find_blender_executable() -> Optional[str]:
    env_exe = os.environ.get("BLENDER_EXECUTABLE", "").strip()
    if env_exe and os.path.exists(env_exe):
        return env_exe

    for cand_name in ("blender", "blender.exe"):
        found = shutil.which(cand_name)
        if found:
            return found

    if platform.system() == "Windows":
        patterns = [
            r"C:\Program Files\Blender Foundation\Blender *\blender.exe",
            r"C:\Program Files (x86)\Blender Foundation\Blender *\blender.exe",
        ]
        matches: List[str] = []
        for pat in patterns:
            matches.extend(glob.glob(pat))
        if matches:
            matches.sort(reverse=True)
            return matches[0]
    return None


def _addon_script_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.abspath(os.path.join(here, "..", "addons", "fusion_blender_mcp.py"))


def _is_port_open(host: str = BLENDER_HOST, port: int = BLENDER_PORT, timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def ensure_blender_running(timeout: float = 25.0) -> bool:
    """Ensure Blender is running and the TCP bridge port is accepting connections."""
    if _is_port_open():
        return True
    if os.environ.get("BLENDER_MCP_NO_AUTOSTART") == "1":
        return False

    blender_exe = _find_blender_executable()
    if not blender_exe:
        return False

    addon_path = _addon_script_path()
    cmd = [blender_exe]
    if os.path.exists(addon_path):
        cmd.extend(["--python", addon_path])

    kwargs: Dict[str, Any] = {"shell": False, "close_fds": True}
    if platform.system() == "Windows":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 1
        si.lpDesktop = r"WinSta0\Default"
        kwargs["startupinfo"] = si
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

    try:
        subprocess.Popen(cmd, **kwargs)
    except Exception:
        return False

    deadline = time.time() + timeout
    while time.time() < deadline:
        if _is_port_open(timeout=0.5):
            time.sleep(0.25)
            return True
        time.sleep(0.35)
    return _is_port_open()


def send_blender_command(command: str, params: Optional[Dict[str, Any]] = None, timeout: float = 30.0) -> Dict[str, Any]:
    """Send a JSON command to the Blender TCP bridge and return its parsed response."""
    if not _is_port_open():
        if not ensure_blender_running():
            raise ConnectionError(
                f"Cannot connect to Blender MCP bridge at {BLENDER_HOST}:{BLENDER_PORT}. Open Blender with FUSION Blender MCP addon active."
            )

    payload = (json.dumps({"command": command, "params": params or {}}) + "\n").encode("utf-8")
    with socket.create_connection((BLENDER_HOST, BLENDER_PORT), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(payload)
        chunks: List[bytes] = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\n" in chunk:
                break

    raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
    if not raw:
        raise RuntimeError("Empty response from Blender TCP bridge.")
    res = json.loads(raw)
    if res.get("status") == "error":
        raise RuntimeError(res.get("message") or "Blender bridge reported an error.")
    return res.get("result", res)


class BlenderMcpServer:
    """Stateless JSON-RPC 2.0 MCP server delegating tool/resource calls to Blender."""

    def handle_message(self, line: str) -> Optional[str]:
        if not line.strip():
            return None
        try:
            req = json.loads(line)
        except Exception:
            return json.dumps({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            })

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        # Notifications require no response
        if req_id is None:
            return None

        res = self.dispatch(method, params)
        if "error" in res:
            return json.dumps({"jsonrpc": "2.0", "id": req_id, "error": res["error"]})
        return json.dumps({"jsonrpc": "2.0", "id": req_id, "result": res.get("result", {})})

    def dispatch(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if method == "initialize":
            return {
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": {"name": "blender-mcp", "version": "1.0.0"},
                }
            }

        if method == "ping":
            return {"result": {}}

        if method == "tools/list":
            return {"result": {"tools": TOOLS_SPEC}}

        if method == "tools/call":
            tool_name = str(params.get("name") or "").strip()
            args = params.get("arguments") or {}
            cmd_map = {
                "get_scene_info": "get_scene_info",
                "get_object_info": "get_object_info",
                "create_object": "create_object",
                "modify_object": "modify_object",
                "set_material": "set_material",
                "render_scene": "render_scene",
                "execute_blender_code": "execute_code",
            }
            if tool_name not in cmd_map:
                return {"error": {"code": -32601, "message": f"Unknown Blender MCP tool '{tool_name}'"}}
            try:
                out = send_blender_command(cmd_map[tool_name], args)
                return {
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(out)}],
                        "isError": False,
                    }
                }
            except Exception as exc:
                return {
                    "result": {
                        "content": [{"type": "text", "text": str(exc)}],
                        "isError": True,
                    }
                }

        if method == "resources/list":
            return {
                "result": {
                    "resources": [
                        {
                            "uri": "blender://scene/current",
                            "name": "Current Blender Scene",
                            "description": "Live object graph, render settings, and materials from active Blender session",
                            "mimeType": "application/json",
                        }
                    ]
                }
            }

        if method == "resources/read":
            uri = str(params.get("uri") or "")
            if uri == "blender://scene/current":
                try:
                    info = send_blender_command("get_scene_info", {})
                    txt = json.dumps(info, indent=2)
                except Exception as exc:
                    txt = json.dumps({"status": "offline", "error": str(exc)})
                return {
                    "result": {
                        "contents": [{"uri": uri, "mimeType": "application/json", "text": txt}]
                    }
                }
            return {"error": {"code": -32602, "message": f"Resource '{uri}' not found"}}

        if method == "prompts/list":
            return {
                "result": {
                    "prompts": [
                        {
                            "name": "blender_scene_builder",
                            "description": "Generate clean Blender Python (bpy) code to build a 3D scene or asset",
                            "arguments": [{"name": "description", "description": "What to create in Blender", "required": True}],
                        }
                    ]
                }
            }

        if method == "prompts/get":
            desc = (params.get("arguments") or {}).get("description", "a 3D scene")
            return {
                "result": {
                    "messages": [
                        {
                            "role": "user",
                            "content": {
                                "type": "text",
                                "text": f"Write Blender Python (bpy) code using create_object/execute_blender_code to build: {desc}.",
                            },
                        }
                    ]
                }
            }

        return {"error": {"code": -32601, "message": f"Method '{method}' not found"}}


def main() -> None:
    server = BlenderMcpServer()
    for raw_line in sys.stdin:
        resp = server.handle_message(raw_line)
        if resp is not None:
            sys.stdout.write(resp + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
