"""
FUSION-AI — MCP Server Manager (Phase 7)
Central orchestrator managing server registrations, active transport connections,
dynamic capability discovery, and integration with the central ToolRegistry.
"""

from datetime import datetime
import json
import logging
from typing import Any, Dict, List, Optional
import uuid

from backend.core.database import get_db
from backend.core.mcp.client import McpClient
from backend.core.mcp.contracts import (
    McpCapabilityType,
    McpServerConfig,
    McpTransportType,
    McpTrustStatus,
)
from backend.core.mcp.transports.stdio import StdioMcpTransport
from backend.core.mcp.transports.sse import SseMcpTransport
from backend.core.mcp.trust import McpSecuritySanitizer, McpTrustManager
from backend.core.mcp.adapter import McpToolAdapter
from backend.core.tools.contracts import RiskLevel, SafetyCategory, ToolDefinition, ToolParameter
from backend.core.tools.registry import get_tool_registry

logger = logging.getLogger("fusion.mcp.manager")

_MANAGER_INSTANCE: Optional["McpServerManager"] = None


class McpServerManager:
    """
    Central manager for external MCP connections and dynamic capability registration.
    """

    def __init__(self):
        self._active_clients: Dict[str, McpClient] = {}

    def get_active_client(self, server_id: str) -> Optional[McpClient]:
        """Retrieves an active connected client for the given server."""
        return self._active_clients.get(server_id)

    def register_server(self, config: McpServerConfig) -> Dict[str, Any]:
        """Persists a new MCP server configuration in SQLite."""
        now_iso = datetime.utcnow().isoformat()
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO mcp_servers (
                    id, name, description, transport_type, endpoint_or_command,
                    args_json, env_json, auth_type, auth_secret_ref, trust_status,
                    is_enabled, permission_policy_json, health_status, created_at, updated_at, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'disconnected', ?, ?, ?)
                """,
                (
                    config.id,
                    config.name,
                    config.description,
                    config.transport_type.value,
                    config.endpoint_or_command,
                    json.dumps(config.args),
                    json.dumps(config.env),
                    config.auth_type,
                    config.auth_secret_ref,
                    config.trust_status.value,
                    1 if config.is_enabled else 0,
                    json.dumps(config.permission_policy),
                    now_iso,
                    now_iso,
                    config.created_by,
                ),
            )

        McpTrustManager.record_audit_event(
            user_id=config.created_by,
            server_id=config.id,
            event_type="SERVER_REGISTERED",
            risk_level="LOW",
            details={"transport": config.transport_type.value, "target": config.endpoint_or_command},
        )
        logger.info(f"Registered MCP server '{config.id}' ({config.name})")
        return self.get_server(config.id)

    def get_server(self, server_id: str) -> Optional[Dict[str, Any]]:
        """Reads server configuration and status from SQLite."""
        with get_db() as conn:
            row = conn.execute("SELECT * FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
            if not row:
                return None
            data = dict(row)
            data["args"] = json.loads(data.pop("args_json") or "[]")
            data["env"] = json.loads(data.pop("env_json") or "{}")
            data["permission_policy"] = json.loads(data.pop("permission_policy_json") or "{}")
            data["is_connected"] = server_id in self._active_clients and self._active_clients[server_id].is_connected
            return data

    def list_servers(self) -> List[Dict[str, Any]]:
        """Lists all registered MCP servers with live connection flags."""
        with get_db() as conn:
            rows = conn.execute("SELECT * FROM mcp_servers ORDER BY created_at DESC").fetchall()
            servers = []
            for r in rows:
                data = dict(r)
                server_id = data["id"]
                data["args"] = json.loads(data.pop("args_json") or "[]")
                data["env"] = json.loads(data.pop("env_json") or "{}")
                data["permission_policy"] = json.loads(data.pop("permission_policy_json") or "{}")
                data["is_connected"] = server_id in self._active_clients and self._active_clients[server_id].is_connected
                servers.append(data)
            return servers

    def delete_server(self, server_id: str, user_id: str) -> bool:
        """Removes a server configuration and revokes registered tools."""
        if server_id in self._active_clients:
            import asyncio
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self.disconnect_server(server_id))
            except RuntimeError:
                pass

        self._unregister_server_tools(server_id)

        with get_db() as conn:
            res = conn.execute("DELETE FROM mcp_servers WHERE id = ?", (server_id,))
            McpTrustManager.record_audit_event(
                user_id=user_id,
                server_id=server_id,
                event_type="SERVER_DELETED",
                risk_level="MEDIUM",
            )
            return res.rowcount > 0

    async def connect_server(self, server_id: str, timeout: float = 20.0) -> Dict[str, Any]:
        """
        Establishes an active MCP connection, performs initialization,
        discovers capabilities, and syncs approved tools into ToolRegistry.
        """
        server = self.get_server(server_id)
        if not server:
            raise ValueError(f"MCP server '{server_id}' not found.")

        # Disconnect existing connection if any
        await self.disconnect_server(server_id)

        transport_type = McpTransportType(server["transport_type"])
        if transport_type == McpTransportType.STDIO:
            transport = StdioMcpTransport(
                command=server["endpoint_or_command"],
                args=server["args"],
                env=server["env"],
            )
        elif transport_type in (McpTransportType.SSE, McpTransportType.HTTP):
            transport = SseMcpTransport(endpoint_url=server["endpoint_or_command"])
        else:
            raise ValueError(f"Unsupported transport type '{transport_type}'")

        client = McpClient(server_id=server_id, transport=transport)
        try:
            init_res = await client.connect_and_initialize(timeout=timeout)
            self._active_clients[server_id] = client

            now_iso = datetime.utcnow().isoformat()
            with get_db() as conn:
                conn.execute(
                    "UPDATE mcp_servers SET health_status = 'online', last_connected_at = ?, error_message = NULL WHERE id = ?",
                    (now_iso, server_id),
                )

            # Discover capabilities
            discovery_res = await self.discover_capabilities(server_id)
            return {
                "success": True,
                "server_id": server_id,
                "server_info": client.server_info,
                "capabilities": discovery_res,
            }
        except Exception as exc:
            now_iso = datetime.utcnow().isoformat()
            with get_db() as conn:
                conn.execute(
                    "UPDATE mcp_servers SET health_status = 'error', error_message = ? WHERE id = ?",
                    (str(exc)[:500], server_id),
                )
            raise

    async def disconnect_server(self, server_id: str) -> None:
        """Terminates active transport connection."""
        client = self._active_clients.pop(server_id, None)
        if client:
            await client.disconnect()

        now_iso = datetime.utcnow().isoformat()
        with get_db() as conn:
            conn.execute(
                "UPDATE mcp_servers SET health_status = 'disconnected' WHERE id = ?",
                (server_id,),
            )
        logger.info(f"Disconnected MCP client for server '{server_id}'")

    async def discover_capabilities(self, server_id: str) -> Dict[str, Any]:
        """
        Polls connected server for tools, resources, and prompts.
        Persists capabilities and registers approved tools in ToolRegistry.
        """
        client = self._active_clients.get(server_id)
        if not client or not client.is_connected:
            raise ValueError(f"Server '{server_id}' is not connected.")

        server = self.get_server(server_id)
        is_approved = server and server.get("trust_status") == McpTrustStatus.APPROVED.value

        discovered_tools = []
        discovered_resources = []
        discovered_prompts = []

        # 1. Discover Tools
        try:
            tools_raw = await client.list_tools()
            for t in tools_raw:
                orig_name = t.get("name", "")
                if not orig_name:
                    continue
                internal_name = f"mcp__{server_id}__{orig_name}"
                desc = t.get("description", "")
                schema = McpSecuritySanitizer.validate_and_sanitize_schema(t.get("inputSchema", {}))
                risk_lvl, req_confirm = McpSecuritySanitizer.classify_tool_risk(orig_name, desc)

                discovered_tools.append({
                    "name": internal_name,
                    "original_name": orig_name,
                    "description": desc,
                    "schema": schema,
                    "risk_level": risk_lvl,
                    "requires_confirmation": req_confirm,
                })
        except Exception as e:
            logger.warning(f"Error listing tools from '{server_id}': {e}")

        # 2. Discover Resources
        try:
            res_raw = await client.list_resources()
            for r in res_raw:
                discovered_resources.append({
                    "uri": r.get("uri", ""),
                    "name": r.get("name", ""),
                    "description": r.get("description", ""),
                    "mime_type": r.get("mimeType", "text/plain"),
                })
        except Exception as e:
            logger.warning(f"Error listing resources from '{server_id}': {e}")

        # 3. Discover Prompts
        try:
            prompts_raw = await client.list_prompts()
            for p in prompts_raw:
                discovered_prompts.append({
                    "name": p.get("name", ""),
                    "description": p.get("description", ""),
                    "arguments": p.get("arguments", []),
                })
        except Exception as e:
            logger.warning(f"Error listing prompts from '{server_id}': {e}")

        # 4. Atomically persist capabilities in SQLite
        now_iso = datetime.utcnow().isoformat()
        with get_db() as conn:
            conn.execute("DELETE FROM mcp_capabilities WHERE server_id = ?", (server_id,))

            for tool in discovered_tools:
                cap_id = f"cap_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO mcp_capabilities (
                        id, server_id, capability_type, name, original_name, description,
                        schema_json, risk_level, requires_confirmation, is_enabled, discovered_at
                    ) VALUES (?, ?, 'tool', ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        cap_id,
                        server_id,
                        tool["name"],
                        tool["original_name"],
                        tool["description"],
                        json.dumps(tool["schema"]),
                        tool["risk_level"],
                        1 if tool["requires_confirmation"] else 0,
                        now_iso,
                    ),
                )

            for res in discovered_resources:
                cap_id = f"cap_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO mcp_capabilities (
                        id, server_id, capability_type, name, original_name, description,
                        schema_json, risk_level, requires_confirmation, is_enabled, discovered_at
                    ) VALUES (?, ?, 'resource', ?, ?, ?, ?, 'LOW', 0, 1, ?)
                    """,
                    (cap_id, server_id, res["name"], res["uri"], res["description"], json.dumps({"mime_type": res["mime_type"]}), now_iso),
                )

            for pr in discovered_prompts:
                cap_id = f"cap_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO mcp_capabilities (
                        id, server_id, capability_type, name, original_name, description,
                        schema_json, risk_level, requires_confirmation, is_enabled, discovered_at
                    ) VALUES (?, ?, 'prompt', ?, ?, ?, ?, 'LOW', 0, 1, ?)
                    """,
                    (cap_id, server_id, pr["name"], pr["name"], pr["description"], json.dumps({"arguments": pr["arguments"]}), now_iso),
                )

        # 5. If server is APPROVED, register tools in Phase 6 ToolRegistry
        if is_approved:
            self._register_server_tools(server_id, discovered_tools)
        else:
            self._unregister_server_tools(server_id)

        return {
            "tools_count": len(discovered_tools),
            "resources_count": len(discovered_resources),
            "prompts_count": len(discovered_prompts),
            "tools": discovered_tools,
            "resources": discovered_resources,
            "prompts": discovered_prompts,
        }

    def _register_server_tools(self, server_id: str, tools: List[Dict[str, Any]]) -> None:
        """Registers external MCP capabilities into the central Phase 6 ToolRegistry."""
        registry = get_tool_registry()

        for t in tools:
            internal_name = t["name"]
            orig_name = t["original_name"]
            desc = t["description"]
            risk_str = t["risk_level"]
            req_confirm = t["requires_confirmation"]
            schema = t["schema"]

            # Map risk level
            risk_lvl = RiskLevel.LOW
            if risk_str == "MEDIUM":
                risk_lvl = RiskLevel.MEDIUM
            elif risk_str in ("HIGH", "CRITICAL"):
                risk_lvl = RiskLevel.CRITICAL if risk_str == "CRITICAL" else RiskLevel.HIGH

            category = SafetyCategory.CATEGORY_C if req_confirm else (SafetyCategory.CATEGORY_B if risk_lvl == RiskLevel.MEDIUM else SafetyCategory.CATEGORY_A)

            # Map parameters
            parameters: List[ToolParameter] = []
            props = schema.get("properties", {})
            required_props = schema.get("required", [])
            for p_name, p_def in props.items():
                parameters.append(
                    ToolParameter(
                        name=p_name,
                        type=p_def.get("type", "string"),
                        description=p_def.get("description", ""),
                        required=p_name in required_props,
                    )
                )

            adapter = McpToolAdapter(
                server_id=server_id,
                original_tool_name=orig_name,
                manager=self,
            )

            tool_def = ToolDefinition(
                name=internal_name,
                description=f"[MCP: {server_id}] {desc}",
                category=category,
                risk_level=risk_lvl,
                requires_confirmation=req_confirm,
                parameters=parameters,
                adapter=adapter,
                platforms=["windows", "android", "linux", "darwin"],
            )

            registry.register(tool_def, adapter=adapter)
            logger.info(f"Registered approved MCP tool '{internal_name}' in central ToolRegistry")

    def _unregister_server_tools(self, server_id: str) -> None:
        """Removes all tools associated with a server from ToolRegistry."""
        registry = get_tool_registry()
        prefix = f"mcp__{server_id}__"
        to_remove = [k for k in registry._tools.keys() if k.startswith(prefix)]
        for k in to_remove:
            registry._tools.pop(k, None)
            registry._adapters.pop(k, None)
            logger.info(f"Unregistered MCP tool '{k}' from ToolRegistry")

    def update_server_trust(self, server_id: str, new_status: McpTrustStatus, user_id: str) -> Dict[str, Any]:
        """Updates trust status and synchronizes ToolRegistry access."""
        McpTrustManager.update_server_trust(server_id, new_status, user_id)

        if new_status == McpTrustStatus.APPROVED:
            # Re-read capabilities from DB and register
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT * FROM mcp_capabilities WHERE server_id = ? AND capability_type = 'tool'",
                    (server_id,),
                ).fetchall()
                tools = []
                for r in rows:
                    tools.append({
                        "name": r["name"],
                        "original_name": r["original_name"],
                        "description": r["description"],
                        "schema": json.loads(r["schema_json"] or "{}"),
                        "risk_level": r["risk_level"],
                        "requires_confirmation": bool(r["requires_confirmation"]),
                    })
                self._register_server_tools(server_id, tools)
        else:
            self._unregister_server_tools(server_id)

        return self.get_server(server_id)


def get_mcp_manager() -> McpServerManager:
    """Singleton factory for McpServerManager."""
    global _MANAGER_INSTANCE
    if _MANAGER_INSTANCE is None:
        _MANAGER_INSTANCE = McpServerManager()
    return _MANAGER_INSTANCE
