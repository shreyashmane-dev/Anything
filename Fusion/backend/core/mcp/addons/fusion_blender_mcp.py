"""
FUSION-AI — Blender MCP Bridge Addon (Blender 3.x / 4.x / 5.x compatible)
Exposes a local TCP JSON bridge on 127.0.0.1:9876 inside Blender so FUSION-AI
(via the stdio Blender MCP server) can inspect scenes, build 3D geometry, assign
PBR materials, run bpy scripts, and render frames safely on Blender's main thread.
"""

bl_info = {
    "name": "FUSION Blender MCP Bridge",
    "author": "FUSION-AI",
    "version": (1, 0, 0),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar > FusionMCP",
    "description": "Connects Blender to FUSION-AI via the Model Context Protocol (MCP) TCP bridge",
    "category": "Interface",
}

import contextlib
import io
import json
import math
import os
import socket
import threading
import traceback
from typing import Any, Dict, List, Optional, Tuple

import bpy
import mathutils

try:
    import bmesh
except ImportError:
    bmesh = None


DEFAULT_HOST = os.environ.get("BLENDER_MCP_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("BLENDER_MCP_PORT", "9876"))

NAMED_COLORS: Dict[str, Tuple[float, float, float, float]] = {
    "red": (0.85, 0.08, 0.08, 1.0),
    "green": (0.08, 0.72, 0.18, 1.0),
    "blue": (0.08, 0.28, 0.90, 1.0),
    "yellow": (0.95, 0.80, 0.06, 1.0),
    "orange": (0.95, 0.36, 0.05, 1.0),
    "purple": (0.55, 0.12, 0.82, 1.0),
    "pink": (0.95, 0.35, 0.65, 1.0),
    "cyan": (0.05, 0.82, 0.90, 1.0),
    "white": (0.95, 0.95, 0.95, 1.0),
    "black": (0.03, 0.03, 0.03, 1.0),
    "gray": (0.45, 0.45, 0.48, 1.0),
    "grey": (0.45, 0.45, 0.48, 1.0),
    "gold": (0.95, 0.72, 0.18, 1.0),
    "silver": (0.82, 0.84, 0.88, 1.0),
    "brown": (0.42, 0.22, 0.09, 1.0),
    "wood": (0.48, 0.27, 0.11, 1.0),
}


def _parse_rgba(color: Any) -> Optional[Tuple[float, float, float, float]]:
    if color is None:
        return None
    if isinstance(color, str):
        c = color.strip().lower()
        if c in NAMED_COLORS:
            return NAMED_COLORS[c]
        if c.startswith("#") and len(c) in (7, 9):
            try:
                r = int(c[1:3], 16) / 255.0
                g = int(c[3:5], 16) / 255.0
                b = int(c[5:7], 16) / 255.0
                a = int(c[7:9], 16) / 255.0 if len(c) == 9 else 1.0
                return (r, g, b, a)
            except Exception:
                return None
        return None
    if isinstance(color, (list, tuple)) and len(color) >= 3:
        vals = [float(x) for x in color[:4]]
        if max(vals[:3]) > 1.0:
            vals = [v / 255.0 for v in vals]
        if len(vals) == 3:
            vals.append(1.0)
        return (vals[0], vals[1], vals[2], vals[3])
    return None


def _ensure_principled_material(
    mat_name: str,
    base_color: Any = None,
    metallic: Optional[float] = None,
    roughness: Optional[float] = None,
    emission_color: Any = None,
    emission_strength: Optional[float] = None,
    alpha: Optional[float] = None,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bsdf:
        nt.nodes.clear()
        bsdf = nt.nodes.new(type="ShaderNodeBsdfPrincipled")
        out = nt.nodes.new(type="ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    rgba = _parse_rgba(base_color)
    if rgba and "Base Color" in bsdf.inputs:
        bsdf.inputs["Base Color"].default_value = rgba
    if metallic is not None and "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = max(0.0, min(1.0, float(metallic)))
    if roughness is not None and "Roughness" in bsdf.inputs:
        bsdf.inputs["Roughness"].default_value = max(0.0, min(1.0, float(roughness)))
    if alpha is not None and "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = max(0.0, min(1.0, float(alpha)))

    em_rgba = _parse_rgba(emission_color)
    if em_rgba:
        for sock_name in ("Emission Color", "Emission"):
            if sock_name in bsdf.inputs:
                bsdf.inputs[sock_name].default_value = em_rgba
                break
    if emission_strength is not None and "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = float(emission_strength)
    return mat


def _to_vec3(val: Any, default: Tuple[float, float, float]) -> Tuple[float, float, float]:
    if isinstance(val, (list, tuple)) and len(val) >= 3:
        return (float(val[0]), float(val[1]), float(val[2]))
    if isinstance(val, (int, float)):
        f = float(val)
        return (f, f, f)
    return default


def _to_euler_rad(val: Any) -> Optional[Tuple[float, float, float]]:
    if not isinstance(val, (list, tuple)) or len(val) < 3:
        return None
    vals = [float(val[0]), float(val[1]), float(val[2])]
    # Treat values with magnitude > 6.3 as degrees automatically
    if max(abs(v) for v in vals) > 6.3:
        vals = [math.radians(v) for v in vals]
    return (vals[0], vals[1], vals[2])


def _apply_smooth(obj: bpy.types.Object, smooth: bool = True) -> None:
    if obj.type != "MESH" or not obj.data:
        return
    for poly in obj.data.polygons:
        poly.use_smooth = smooth


def _get_active_object():
    act = getattr(bpy.context, "active_object", None)
    if act is not None:
        return act
    vl = getattr(bpy.context, "view_layer", None)
    return getattr(vl.objects, "active", None) if vl and getattr(vl, "objects", None) else None


class FusionBlenderBridgeServer:
    """Lightweight JSON-over-TCP server executed inside Blender."""

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT):
        self.host = host
        self.port = port
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> Tuple[bool, str]:
        if self._running:
            return True, f"FUSION Blender MCP already listening on {self.host}:{self.port}"
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((self.host, self.port))
            sock.listen(8)
            sock.settimeout(0.5)
            self._sock = sock
            self._running = True
            self._thread = threading.Thread(target=self._accept_loop, name="FusionBlenderMcpThread", daemon=True)
            self._thread.start()
            return True, f"Listening on {self.host}:{self.port}"
        except Exception as exc:
            self._running = False
            if self._sock:
                with contextlib.suppress(Exception):
                    self._sock.close()
                self._sock = None
            return False, f"Failed to start bridge on {self.host}:{self.port}: {exc}"

    def stop(self) -> None:
        self._running = False
        if self._sock:
            with contextlib.suppress(Exception):
                self._sock.close()
            self._sock = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _accept_loop(self) -> None:
        while self._running and self._sock:
            try:
                client, _addr = self._sock.accept()
                threading.Thread(
                    target=self._handle_client,
                    args=(client,),
                    name="FusionBlenderClient",
                    daemon=True,
                ).start()
            except socket.timeout:
                continue
            except OSError:
                break
            except Exception as exc:
                print(f"[FusionBlenderMCP] Accept error: {exc}")

    def _handle_client(self, client: socket.socket) -> None:
        client.settimeout(30.0)
        try:
            chunks: List[bytes] = []
            while True:
                data = client.recv(65536)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
                try:
                    json.loads(b"".join(chunks).decode("utf-8"))
                    break
                except Exception:
                    continue

            raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
            if not raw:
                return
            req = json.loads(raw)
            res = self._run_on_main_thread(req, timeout=30.0)
            payload = (json.dumps(res) + "\n").encode("utf-8")
            client.sendall(payload)
        except Exception as exc:
            err = {"status": "error", "message": str(exc)}
            with contextlib.suppress(Exception):
                client.sendall((json.dumps(err) + "\n").encode("utf-8"))
        finally:
            with contextlib.suppress(Exception):
                client.close()

    def _run_on_main_thread(self, req: Dict[str, Any], timeout: float = 30.0) -> Dict[str, Any]:
        # Support direct synchronous execution when running in headless background tests
        if bpy.app.background:
            return self._dispatch(req)

        done = threading.Event()
        box: Dict[str, Any] = {}

        def _timer_cb():
            try:
                box["result"] = self._dispatch(req)
            except Exception as exc:
                box["result"] = {
                    "status": "error",
                    "message": str(exc),
                    "traceback": traceback.format_exc(limit=4),
                }
            finally:
                done.set()
            return None

        bpy.app.timers.register(_timer_cb, first_interval=0.0)
        if not done.wait(timeout=timeout):
            return {"status": "error", "message": f"Blender main-thread execution timed out after {timeout}s."}
        return box.get("result", {"status": "error", "message": "Empty execution result."})

    def _dispatch(self, req: Dict[str, Any]) -> Dict[str, Any]:
        cmd = str(req.get("command") or req.get("type") or "").strip().lower()
        params = req.get("params") if isinstance(req.get("params"), dict) else {}

        # Prefer VIEW_3D window/area context override when Blender UI is open
        wm = getattr(bpy.context, "window_manager", None)
        win = wm.windows[0] if wm and len(wm.windows) > 0 else None
        area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), None) if win and getattr(win, "screen", None) else None
        ctx_mgr = bpy.context.temp_override(window=win, area=area) if (win and area and hasattr(bpy.context, "temp_override")) else contextlib.nullcontext()

        with ctx_mgr:
            if cmd == "ping":
                return {
                    "status": "success",
                    "result": {
                        "pong": True,
                        "blender_version": bpy.app.version_string,
                        "scene": bpy.context.scene.name,
                        "object_count": len(bpy.context.scene.objects),
                    },
                }

            if cmd == "get_scene_info":
                return {"status": "success", "result": self._cmd_get_scene_info()}
            if cmd == "get_object_info":
                return {"status": "success", "result": self._cmd_get_object_info(params)}
            if cmd == "create_object":
                return {"status": "success", "result": self._cmd_create_object(params)}
            if cmd == "modify_object":
                return {"status": "success", "result": self._cmd_modify_object(params)}
            if cmd == "set_material":
                return {"status": "success", "result": self._cmd_set_material(params)}
            if cmd == "render_scene":
                return {"status": "success", "result": self._cmd_render_scene(params)}
            if cmd == "execute_code":
                return {"status": "success", "result": self._cmd_execute_code(params)}

            raise ValueError(f"Unsupported Blender MCP command '{cmd}'.")

    def _cmd_get_scene_info(self) -> Dict[str, Any]:
        scene = bpy.context.scene
        objs = []
        for obj in scene.objects:
            objs.append({
                "name": obj.name,
                "type": obj.type,
                "location": [round(float(v), 4) for v in obj.location],
                "rotation_euler": [round(float(v), 4) for v in obj.rotation_euler],
                "scale": [round(float(v), 4) for v in obj.scale],
                "dimensions": [round(float(v), 4) for v in obj.dimensions],
                "materials": [m.name for m in obj.data.materials if m] if hasattr(obj.data, "materials") else [],
            })
        act_obj = _get_active_object()
        return {
            "status": "success",
            "scene_name": scene.name,
            "blender_version": bpy.app.version_string,
            "render_engine": scene.render.engine,
            "frame_current": scene.frame_current,
            "active_object": act_obj.name if act_obj else None,
            "object_count": len(objs),
            "objects": objs,
            "materials_count": len(bpy.data.materials),
        }

    def _cmd_get_object_info(self, params: Dict[str, Any]) -> Dict[str, Any]:
        name = str(params.get("name") or params.get("object_name") or "").strip()
        if not name:
            raise ValueError("Missing required parameter 'name'.")
        obj = bpy.data.objects.get(name)
        if not obj:
            raise ValueError(f"Object '{name}' not found in scene.")
        info: Dict[str, Any] = {
            "status": "success",
            "name": obj.name,
            "type": obj.type,
            "location": [round(float(v), 4) for v in obj.location],
            "rotation_euler": [round(float(v), 4) for v in obj.rotation_euler],
            "scale": [round(float(v), 4) for v in obj.scale],
            "dimensions": [round(float(v), 4) for v in obj.dimensions],
            "modifiers": [m.name for m in obj.modifiers],
            "materials": [m.name for m in obj.data.materials if m] if hasattr(obj.data, "materials") else [],
        }
        if obj.type == "MESH" and obj.data:
            info["mesh"] = {
                "vertices": len(obj.data.vertices),
                "edges": len(obj.data.edges),
                "polygons": len(obj.data.polygons),
            }
        return info

    def _cmd_create_object(self, params: Dict[str, Any]) -> Dict[str, Any]:
        obj_type = str(params.get("type") or params.get("object_type") or "CUBE").strip().upper()
        loc = _to_vec3(params.get("location"), (0.0, 0.0, 0.0))
        rot = _to_euler_rad(params.get("rotation")) or (0.0, 0.0, 0.0)
        scale = _to_vec3(params.get("scale"), (1.0, 1.0, 1.0))
        size = float(params.get("size") or 2.0)

        with contextlib.suppress(Exception):
            cur_act = _get_active_object()
            if cur_act and cur_act.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")

        if obj_type in ("CUBE", "BOX"):
            bpy.ops.mesh.primitive_cube_add(size=size, location=loc, rotation=rot)
        elif obj_type in ("SPHERE", "UV_SPHERE", "BALL"):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=size * 0.5, location=loc, rotation=rot)
        elif obj_type in ("ICO_SPHERE", "ICOSPHERE"):
            bpy.ops.mesh.primitive_ico_sphere_add(radius=size * 0.5, location=loc, rotation=rot)
        elif obj_type in ("CYLINDER", "PILLAR"):
            bpy.ops.mesh.primitive_cylinder_add(radius=size * 0.5, depth=size, location=loc, rotation=rot)
        elif obj_type in ("CONE", "PYRAMID", "ROOF"):
            bpy.ops.mesh.primitive_cone_add(radius1=size * 0.5, depth=size, location=loc, rotation=rot)
        elif obj_type in ("TORUS", "DONUT", "RING"):
            bpy.ops.mesh.primitive_torus_add(location=loc, rotation=rot)
        elif obj_type in ("PLANE", "GROUND", "FLOOR"):
            bpy.ops.mesh.primitive_plane_add(size=size, location=loc, rotation=rot)
        elif obj_type in ("MONKEY", "SUZANNE"):
            bpy.ops.mesh.primitive_monkey_add(size=size, location=loc, rotation=rot)
        elif obj_type == "CAMERA":
            bpy.ops.object.camera_add(location=loc, rotation=rot)
        elif obj_type in ("LIGHT", "POINT", "SUN", "AREA", "SPOT"):
            ltype = "POINT" if obj_type == "LIGHT" else obj_type
            bpy.ops.object.light_add(type=ltype, location=loc, rotation=rot)
        elif obj_type == "TEXT":
            bpy.ops.object.text_add(location=loc, rotation=rot)
            text_obj = _get_active_object()
            if params.get("text_body") and text_obj:
                text_obj.data.body = str(params["text_body"])
        else:
            bpy.ops.mesh.primitive_cube_add(size=size, location=loc, rotation=rot)

        obj = _get_active_object()
        if not obj:
            raise RuntimeError("Failed to create object in Blender.")

        obj.scale = scale
        if params.get("name"):
            obj.name = str(params["name"])
        if params.get("smooth"):
            _apply_smooth(obj, True)
        if params.get("color") or params.get("metallic") is not None or params.get("roughness") is not None:
            mat = _ensure_principled_material(
                mat_name=f"{obj.name}_Mat",
                base_color=params.get("color"),
                metallic=params.get("metallic"),
                roughness=params.get("roughness"),
            )
            if hasattr(obj.data, "materials"):
                obj.data.materials.clear()
                obj.data.materials.append(mat)

        bpy.context.view_layer.update()
        return {
            "status": "created",
            "object_name": obj.name,
            "type": obj.type,
            "location": [round(float(v), 4) for v in obj.location],
            "scale": [round(float(v), 4) for v in obj.scale],
        }

    def _cmd_modify_object(self, params: Dict[str, Any]) -> Dict[str, Any]:
        name = str(params.get("name") or params.get("object_name") or "").strip()
        if not name:
            raise ValueError("Missing required parameter 'name'.")
        obj = bpy.data.objects.get(name)
        if not obj:
            raise ValueError(f"Object '{name}' not found.")

        if params.get("new_name"):
            obj.name = str(params["new_name"])
        if params.get("location") is not None:
            obj.location = _to_vec3(params["location"], tuple(obj.location))
        if params.get("rotation") is not None:
            rot = _to_euler_rad(params["rotation"])
            if rot:
                obj.rotation_euler = rot
        if params.get("scale") is not None:
            obj.scale = _to_vec3(params["scale"], tuple(obj.scale))
        if params.get("smooth") is not None:
            _apply_smooth(obj, bool(params["smooth"]))
        if params.get("subdivision_levels") is not None and obj.type == "MESH":
            levels = max(1, min(4, int(params["subdivision_levels"])))
            mod = obj.modifiers.get("Subdivision") or obj.modifiers.new(name="Subdivision", type="SUBSURF")
            mod.levels = levels
            mod.render_levels = levels

        bpy.context.view_layer.update()
        return {
            "status": "updated",
            "object_name": obj.name,
            "location": [round(float(v), 4) for v in obj.location],
            "scale": [round(float(v), 4) for v in obj.scale],
        }

    def _cmd_set_material(self, params: Dict[str, Any]) -> Dict[str, Any]:
        obj_name = str(params.get("object_name") or params.get("name") or "").strip()
        if not obj_name:
            raise ValueError("Missing required parameter 'object_name'.")
        obj = bpy.data.objects.get(obj_name)
        if not obj:
            raise ValueError(f"Object '{obj_name}' not found.")
        if not hasattr(obj.data, "materials"):
            raise ValueError(f"Object '{obj_name}' does not support materials.")

        mat_name = str(params.get("material_name") or f"{obj.name}_Material")
        mat = _ensure_principled_material(
            mat_name=mat_name,
            base_color=params.get("color") or params.get("base_color"),
            metallic=params.get("metallic"),
            roughness=params.get("roughness"),
            emission_color=params.get("emission_color"),
            emission_strength=params.get("emission_strength"),
            alpha=params.get("alpha"),
        )
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat)
        else:
            obj.data.materials[0] = mat
        bpy.context.view_layer.update()
        return {
            "status": "updated",
            "object_name": obj.name,
            "material_name": mat.name,
        }

    def _cmd_render_scene(self, params: Dict[str, Any]) -> Dict[str, Any]:
        scene = bpy.context.scene
        output_path = str(params.get("output_path") or "").strip()
        if not output_path:
            output_path = os.path.join(bpy.app.tempdir or os.getcwd(), "fusion_blender_render.png")
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        if not scene.camera:
            bpy.ops.object.camera_add(location=(7.0, -7.0, 5.0), rotation=(math.radians(63.0), 0.0, math.radians(45.0)))
            scene.camera = _get_active_object()

        scene.render.filepath = os.path.abspath(output_path)
        scene.render.image_settings.file_format = "PNG"
        if params.get("resolution_x"):
            scene.render.resolution_x = max(64, int(params["resolution_x"]))
        if params.get("resolution_y"):
            scene.render.resolution_y = max(64, int(params["resolution_y"]))
        if params.get("samples") and hasattr(scene, "cycles"):
            scene.cycles.samples = max(1, int(params["samples"]))
        if params.get("samples") and hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = max(1, int(params["samples"]))

        bpy.ops.render.render(write_still=True)
        return {
            "status": "success",
            "output_path": scene.render.filepath,
            "resolution": [scene.render.resolution_x, scene.render.resolution_y],
            "render_engine": scene.render.engine,
        }

    def _cmd_execute_code(self, params: Dict[str, Any]) -> Dict[str, Any]:
        code = str(params.get("code") or "")
        if not code.strip():
            raise ValueError("Missing required parameter 'code'.")

        if not hasattr(bpy.context, "active_object") and "bpy.context.active_object" in code:
            code = code.replace("bpy.context.active_object", "bpy.context.view_layer.objects.active")

        buf = io.StringIO()
        ns: Dict[str, Any] = {
            "bpy": bpy,
            "math": math,
            "mathutils": mathutils,
            "bmesh": bmesh,
            "__builtins__": __builtins__,
        }
        with contextlib.redirect_stdout(buf):
            exec(compile(code, "<fusion_blender_mcp>", "exec"), ns, ns)

        bpy.context.view_layer.update()
        return {
            "status": "success",
            "executed": True,
            "stdout": buf.getvalue()[:4000],
            "objects": [o.name for o in bpy.context.scene.objects],
            "object_count": len(bpy.context.scene.objects),
        }


_BRIDGE_SERVER: Optional[FusionBlenderBridgeServer] = None


def get_bridge_server() -> FusionBlenderBridgeServer:
    global _BRIDGE_SERVER
    if _BRIDGE_SERVER is None:
        _BRIDGE_SERVER = FusionBlenderBridgeServer()
    return _BRIDGE_SERVER


class FUSIONMCP_OT_StartServer(bpy.types.Operator):
    bl_idname = "fusion_mcp.start_server"
    bl_label = "Start FUSION MCP Bridge"
    bl_description = "Start the FUSION-AI Blender MCP TCP bridge server"

    def execute(self, context):
        ok, msg = get_bridge_server().start()
        self.report({"INFO" if ok else "ERROR"}, msg)
        return {"FINISHED"} if ok else {"CANCELLED"}


class FUSIONMCP_OT_StopServer(bpy.types.Operator):
    bl_idname = "fusion_mcp.stop_server"
    bl_label = "Stop FUSION MCP Bridge"
    bl_description = "Stop the FUSION-AI Blender MCP TCP bridge server"

    def execute(self, context):
        get_bridge_server().stop()
        self.report({"INFO"}, "FUSION Blender MCP bridge stopped")
        return {"FINISHED"}


class FUSIONMCP_PT_Panel(bpy.types.Panel):
    bl_label = "FUSION Blender MCP"
    bl_idname = "FUSIONMCP_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "FusionMCP"

    def draw(self, context):
        layout = self.layout
        srv = get_bridge_server()
        box = layout.box()
        if srv.is_running:
            box.label(text=f"Status: ONLINE ({srv.host}:{srv.port})", icon="CHECKMARK")
            layout.operator("fusion_mcp.stop_server", icon="PAUSE")
        else:
            box.label(text="Status: OFFLINE", icon="CANCEL")
            layout.operator("fusion_mcp.start_server", icon="PLAY")


_CLASSES = (
    FUSIONMCP_OT_StartServer,
    FUSIONMCP_OT_StopServer,
    FUSIONMCP_PT_Panel,
)


def register():
    for cls in _CLASSES:
        with contextlib.suppress(Exception):
            bpy.utils.register_class(cls)
    if not bpy.app.background or os.environ.get("BLENDER_MCP_BG") == "1":
        ok, msg = get_bridge_server().start()
        print(f"[FusionBlenderMCP] {msg} (ok={ok})")


def unregister():
    get_bridge_server().stop()
    for cls in reversed(_CLASSES):
        with contextlib.suppress(Exception):
            bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
