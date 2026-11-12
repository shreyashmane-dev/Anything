"""
FUSION-AI — Model Context Protocol (MCP) & Controlled Agent API Router (Phase 7)
Provides REST endpoints to manage external MCP servers, configure trust boundaries,
discover capabilities, inspect schemas, read resources, and run controlled agents.
"""

from typing import Any, Dict, List, Optional
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    RegisterMcpServerRequest,
    UpdateMcpTrustRequest,
    ReadMcpResourceRequest,
    GetMcpPromptRequest,
    ExecuteAgentTaskRequest,
)
from backend.core.database import get_db
from backend.core.mcp.contracts import (
    ControlledAgentContract,
    McpServerConfig,
    McpTransportType,
    McpTrustStatus,
)
from backend.core.mcp.agent import ControlledAgentRunner
from backend.core.mcp.manager import get_mcp_manager
from backend.core.mcp.trust import McpTrustError, McpTrustManager

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


@router.get("/servers")
async def list_servers(
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists all configured MCP servers with live status and trust levels."""
    manager = get_mcp_manager()
    servers = manager.list_servers()
    return {
        "success": True,
        "servers": servers,
        "total": len(servers),
    }


@router.post("/servers")
async def register_server(
    request: Request,
    body: RegisterMcpServerRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Registers a new external MCP server configuration in UNTRUSTED state."""
    validate_origin(request)

    manager = get_mcp_manager()
    existing = manager.get_server(body.id)
    if existing:
        raise HTTPException(status_code=409, detail=f"MCP server '{body.id}' already exists.")

    try:
        t_type = McpTransportType(body.transport_type.lower())
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid transport_type '{body.transport_type}'. Supported: {[t.value for t in McpTransportType]}",
        )

    config = McpServerConfig(
        id=body.id,
        name=body.name,
        description=body.description,
        transport_type=t_type,
        endpoint_or_command=body.endpoint_or_command,
        args=body.args,
        env=body.env,
        auth_type=body.auth_type,
        trust_status=McpTrustStatus.UNTRUSTED,
        created_by=user["id"],
    )

    registered = manager.register_server(config)
    return {
        "success": True,
        "server": registered,
        "message": f"Server '{body.id}' registered in UNTRUSTED state. Review and approve before execution.",
    }


@router.get("/servers/{server_id}")
async def get_server_detail(
    server_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Returns detailed configuration, trust status, and capability counts for a server."""
    manager = get_mcp_manager()
    server = manager.get_server(server_id)
    if not server:
        raise HTTPException(status_code=404, detail=f"MCP server '{server_id}' not found.")

    with get_db() as conn:
        caps = conn.execute(
            "SELECT capability_type, count(*) as count FROM mcp_capabilities WHERE server_id = ? GROUP BY capability_type",
            (server_id,),
        ).fetchall()
        cap_summary = {r["capability_type"]: r["count"] for r in caps}

    return {
        "success": True,
        "server": server,
        "capabilities_summary": cap_summary,
    }


@router.delete("/servers/{server_id}")
async def delete_server(
    server_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Unregisters an MCP server, closes active connections, and revokes its tools."""
    validate_origin(request)
    manager = get_mcp_manager()
    deleted = manager.delete_server(server_id, user_id=user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail=f"MCP server '{server_id}' not found.")

    return {
        "success": True,
        "message": f"Server '{server_id}' deleted and all registered capabilities revoked.",
    }


@router.post("/servers/{server_id}/trust")
@router.put("/servers/{server_id}/trust")
async def update_server_trust(
    server_id: str,
    request: Request,
    body: UpdateMcpTrustRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """
    Updates the trust status of an MCP server.
    Only APPROVED servers can execute tools or expose active capabilities.
    """
    validate_origin(request)
    manager = get_mcp_manager()

    try:
        target_status = McpTrustStatus(body.trust_status.upper())
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid trust_status '{body.trust_status}'. Must be one of {[s.value for s in McpTrustStatus]}",
        )

    try:
        updated = manager.update_server_trust(server_id, target_status, user_id=user["id"])
        return {
            "success": True,
            "server": updated,
            "message": f"Server '{server_id}' trust updated to {target_status.value}.",
        }
    except McpTrustError as te:
        raise HTTPException(status_code=403, detail=str(te))
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


@router.post("/servers/{server_id}/connect")
async def connect_server(
    server_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """
    Connects to the server, completes initialize handshake, and discovers capabilities.
    """
    validate_origin(request)
    manager = get_mcp_manager()
    try:
        res = await manager.connect_server(server_id)
        return res
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to connect to MCP server '{server_id}': {exc}")


@router.post("/servers/{server_id}/disconnect")
async def disconnect_server(
    server_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Gracefully terminates active connection to an MCP server."""
    validate_origin(request)
    manager = get_mcp_manager()
    await manager.disconnect_server(server_id)
    return {
        "success": True,
        "message": f"Server '{server_id}' disconnected.",
    }


@router.get("/servers/{server_id}/tools")
async def list_server_tools(
    server_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists discovered tools for a server including sanitized input schemas and risk ratings."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, name, original_name, description, schema_json, risk_level, requires_confirmation, is_enabled
            FROM mcp_capabilities
            WHERE server_id = ? AND capability_type = 'tool'
            """,
            (server_id,),
        ).fetchall()

        tools = []
        for r in rows:
            tools.append({
                "id": r["id"],
                "name": r["name"],
                "original_name": r["original_name"],
                "description": r["description"],
                "schema": json.loads(r["schema_json"] or "{}"),
                "risk_level": r["risk_level"],
                "requires_confirmation": bool(r["requires_confirmation"]),
                "is_enabled": bool(r["is_enabled"]),
            })

    return {
        "success": True,
        "server_id": server_id,
        "total": len(tools),
        "tools": tools,
    }


@router.get("/servers/{server_id}/resources")
async def list_server_resources(
    server_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists discovered resources exposed by the MCP server."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, name, original_name as uri, description, schema_json
            FROM mcp_capabilities
            WHERE server_id = ? AND capability_type = 'resource'
            """,
            (server_id,),
        ).fetchall()

        resources = []
        for r in rows:
            meta = json.loads(r["schema_json"] or "{}")
            resources.append({
                "id": r["id"],
                "name": r["name"],
                "uri": r["uri"],
                "description": r["description"],
                "mime_type": meta.get("mime_type", "text/plain"),
            })

    return {
        "success": True,
        "server_id": server_id,
        "total": len(resources),
        "resources": resources,
    }


@router.post("/servers/{server_id}/resources/read")
async def read_server_resource(
    server_id: str,
    request: Request,
    body: ReadMcpResourceRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Reads content of a permitted resource from a connected server."""
    validate_origin(request)
    manager = get_mcp_manager()

    if not McpTrustManager.is_server_approved(server_id):
        raise HTTPException(status_code=403, detail=f"Server '{server_id}' is not in APPROVED trust state.")

    client = manager.get_active_client(server_id)
    if not client or not client.is_connected:
        raise HTTPException(status_code=503, detail=f"Server '{server_id}' is not connected.")

    try:
        content = await client.read_resource(body.uri)
        return {
            "success": True,
            "uri": body.uri,
            "content": content,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed reading resource '{body.uri}': {exc}")


@router.get("/servers/{server_id}/prompts")
async def list_server_prompts(
    server_id: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists prompt templates exposed by the MCP server."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, name, description, schema_json
            FROM mcp_capabilities
            WHERE server_id = ? AND capability_type = 'prompt'
            """,
            (server_id,),
        ).fetchall()

        prompts = []
        for r in rows:
            meta = json.loads(r["schema_json"] or "{}")
            prompts.append({
                "id": r["id"],
                "name": r["name"],
                "description": r["description"],
                "arguments": meta.get("arguments", []),
            })

    return {
        "success": True,
        "server_id": server_id,
        "total": len(prompts),
        "prompts": prompts,
    }


@router.post("/servers/{server_id}/prompts/get")
async def get_server_prompt(
    server_id: str,
    request: Request,
    body: GetMcpPromptRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieves a rendered prompt template from an approved MCP server."""
    validate_origin(request)
    manager = get_mcp_manager()

    if not McpTrustManager.is_server_approved(server_id):
        raise HTTPException(status_code=403, detail=f"Server '{server_id}' is not in APPROVED trust state.")

    client = manager.get_active_client(server_id)
    if not client or not client.is_connected:
        raise HTTPException(status_code=503, detail=f"Server '{server_id}' is not connected.")

    try:
        res = await client.get_prompt(body.name, body.arguments)
        return {
            "success": True,
            "prompt_name": body.name,
            "rendered": res,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed retrieving prompt '{body.name}': {exc}")


@router.get("/audit")
async def list_mcp_audit_logs(
    server_id: Optional[str] = None,
    limit: int = 50,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Returns persistent audit records for MCP trust transitions and tool executions."""
    with get_db() as conn:
        sql = "SELECT * FROM mcp_audit_logs"
        params: List[Any] = []
        if server_id:
            sql += " WHERE server_id = ?"
            params.append(server_id)
        sql += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(sql, tuple(params)).fetchall()
        logs = []
        for r in rows:
            data = dict(r)
            data["details"] = json.loads(data.pop("details_json") or "{}")
            logs.append(data)

    return {
        "success": True,
        "total": len(logs),
        "logs": logs,
    }


@router.post("/agent/execute")
async def execute_controlled_agent(
    request: Request,
    body: ExecuteAgentTaskRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """
    Executes a bounded, sandboxed controlled agent subtask.
    Enforces maximum step ceilings, tool allowlists, and execution timeouts.
    """
    validate_origin(request)

    agent_id = f"agt_{uuid.uuid4().hex[:12]}"
    task_id = body.task_id or f"tsk_{uuid.uuid4().hex[:10]}"

    contract = ControlledAgentContract(
        agent_id=agent_id,
        task_id=task_id,
        user_id=user["id"],
        objective=body.objective,
        allowed_tools=body.allowed_tools,
        allowed_servers=body.allowed_servers,
        max_steps=body.max_steps,
        max_tool_calls=body.max_tool_calls,
        max_duration_seconds=body.max_duration_seconds,
    )

    runner = ControlledAgentRunner(contract)
    result = await runner.run(body.steps)
    return {
        "success": result.status == "COMPLETED",
        "result": result.model_dump(),
    }
