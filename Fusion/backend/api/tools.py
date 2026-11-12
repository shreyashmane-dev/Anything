"""
FUSION-AI — Tool Engine & Verification API Router (Phase 6)
Provides REST endpoints to discover registered tools, inspect schemas,
query device capability matrix, and execute individual tools with verification.
"""

from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import ExecuteToolRequest
from backend.core.database import get_db
from backend.core.tools import get_tool_registry, get_tool_engine, ToolErrorCode

router = APIRouter(prefix="/api/tools", tags=["tools"])


@router.get("")
async def list_tools(
    category: Optional[str] = None,
    risk_level: Optional[str] = None,
    platform: Optional[str] = None,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Lists registered tools and device capabilities."""
    registry = get_tool_registry()
    capabilities = registry.list_capabilities()

    tools = capabilities["tools"]
    if category:
        tools = [t for t in tools if t.get("category", "").lower() == category.lower()]
    if risk_level:
        tools = [t for t in tools if t.get("risk_level", "").lower() == risk_level.lower()]
    if platform:
        tools = [t for t in tools if platform.lower() in [p.lower() for p in t.get("platforms", [])]]

    return {
        "success": True,
        "total_tools": len(tools),
        "categories": capabilities["categories"],
        "risk_levels": capabilities["risk_levels"],
        "tools": tools,
    }


@router.get("/capabilities")
async def get_capabilities(
    user: dict[str, Any] = Depends(get_current_user),
):
    """Returns complete capability matrix and OpenAI tool specifications."""
    registry = get_tool_registry()
    return {
        "success": True,
        "capabilities": registry.list_capabilities(),
        "openai_tools": registry.to_openai_tools(),
    }


@router.get("/{tool_name}")
async def get_tool_detail(
    tool_name: str,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieves full specification, parameter schema, and safety rules for a tool."""
    registry = get_tool_registry()
    tool = registry.get(tool_name)
    if not tool:
        raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found.")

    return {
        "success": True,
        "tool": tool.to_dict(),
    }


@router.post("/{tool_name}/execute")
async def execute_tool(
    tool_name: str,
    request: Request,
    body: ExecuteToolRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """
    Executes a registered tool through the central ToolExecutionEngine.
    Enforces authorization, argument validation, and postcondition verification.
    """
    validate_origin(request)

    # Multi-tenant user ownership verification: task must belong to authenticated user
    if body.task_id:
        with get_db() as conn:
            task_row = conn.execute(
                "SELECT id FROM task_executions WHERE id = ? AND user_id = ?",
                (body.task_id, user["id"]),
            ).fetchone()
            if not task_row:
                raise HTTPException(
                    status_code=403,
                    detail=f"Authorization failure: Task '{body.task_id}' does not belong to authenticated user '{user['id']}'.",
                )

    import asyncio
    engine = get_tool_engine()

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        import anyio
        result = await anyio.to_thread.run_sync(
            lambda: engine.execute_tool(
                tool_name=tool_name,
                parameters=body.parameters,
                user_id=user["id"],
                task_id=body.task_id,
                confirmed=body.confirmed,
                idempotency_key=body.idempotency_key,
            )
        )
    else:
        result = engine.execute_tool(
            tool_name=tool_name,
            parameters=body.parameters,
            user_id=user["id"],
            task_id=body.task_id,
            confirmed=body.confirmed,
            idempotency_key=body.idempotency_key,
        )

    if not result.success:
        if result.error_code == ToolErrorCode.TOOL_NOT_FOUND:
            raise HTTPException(status_code=404, detail=result.error_message)
        if result.error_code in (ToolErrorCode.CONFIRMATION_REQUIRED, ToolErrorCode.PERMISSION_DENIED):
            raise HTTPException(status_code=403, detail=result.error_message)
        if result.error_code == ToolErrorCode.INVALID_ARGUMENTS:
            raise HTTPException(status_code=422, detail=result.error_message)

    return result.to_dict()
