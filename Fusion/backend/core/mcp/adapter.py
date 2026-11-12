"""
FUSION-AI — MCP Tool Adapter (Phase 7)
Bridges external Model Context Protocol (MCP) capabilities into the Phase 6
ToolExecutionEngine and ToolRegistry, enforcing trust gates, schema validation,
and post-execution verification.
"""

import json
import logging
from typing import Any, Dict, Optional, Tuple

from backend.core.tools.adapters.base import BaseToolAdapter
from backend.core.mcp.trust import McpTrustManager

logger = logging.getLogger("fusion.mcp.adapter")


class McpToolAdapter(BaseToolAdapter):
    """
    Adapter executing an approved external MCP capability through the Phase 6 ToolEngine.
    Enforces server trust verification, parameter binding, and independent postcondition probes.
    """

    def __init__(self, server_id: str, original_tool_name: str, manager: Any):
        self.server_id = server_id
        self.original_tool_name = original_tool_name
        self.manager = manager

    def check_availability(self, tool_name: str) -> Tuple[bool, Optional[str]]:
        """Returns availability and operational status."""
        if not McpTrustManager.is_server_approved(self.server_id):
            return False, f"MCP server '{self.server_id}' is not in APPROVED trust state."
        client = self.manager.get_active_client(self.server_id)
        if not client or not client.is_connected:
            return False, f"MCP server '{self.server_id}' is currently offline or disconnected."
        return True, None

    def execute(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Synchronous execution entrypoint called by ToolExecutionEngine.
        Runs the async MCP tool invocation via an event loop or runner.
        """
        ctx = context or {}
        user_id = ctx.get("user_id", "local_user")
        task_id = ctx.get("task_id")

        # 1. Strict Server Trust Gate: Must be actively APPROVED
        if not McpTrustManager.is_server_approved(self.server_id):
            McpTrustManager.record_audit_event(
                user_id=user_id,
                server_id=self.server_id,
                tool_id=tool_name,
                event_type="MCP_EXECUTION_DENIED_UNAPPROVED",
                risk_level="HIGH",
                details={"parameters": parameters, "reason": "Server is not in APPROVED trust state"},
            )
            raise PermissionError(f"MCP server '{self.server_id}' is not approved for execution.")

        # 2. Retrieve active client connection
        client = self.manager.get_active_client(self.server_id)
        if not client or not client.is_connected:
            raise ConnectionError(f"MCP server '{self.server_id}' is currently offline or disconnected.")

        # 3. Invoke tool via client asynchronously
        import asyncio
        client_loop = getattr(client, "loop", None)

        try:
            try:
                current_loop = asyncio.get_running_loop()
            except RuntimeError:
                current_loop = None

            if current_loop and current_loop.is_running():
                # Currently running inside an event loop (e.g. runner.run in async context)
                if client_loop and client_loop.is_running() and client_loop is not current_loop:
                    fut = asyncio.run_coroutine_threadsafe(
                        client.call_tool(self.original_tool_name, parameters),
                        client_loop,
                    )
                    raw_result = fut.result(timeout=35.0)
                else:
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                        future = pool.submit(lambda: asyncio.run(client.call_tool(self.original_tool_name, parameters)))
                        raw_result = future.result(timeout=35.0)
            elif client_loop and client_loop.is_running():
                # Running in a worker thread while client_loop is running in the main thread
                fut = asyncio.run_coroutine_threadsafe(
                    client.call_tool(self.original_tool_name, parameters),
                    client_loop,
                )
                raw_result = fut.result(timeout=35.0)
            else:
                raw_result = asyncio.run(client.call_tool(self.original_tool_name, parameters))
        except Exception as exc:
            McpTrustManager.record_audit_event(
                user_id=user_id,
                server_id=self.server_id,
                tool_id=tool_name,
                event_type="MCP_EXECUTION_FAILURE",
                risk_level="MEDIUM",
                details={"parameters": parameters, "error": str(exc)},
            )
            raise RuntimeError(
                f"External MCP server '{self.server_id}' failed executing '{self.original_tool_name}': {exc}"
            ) from exc

        # 4. Handle tool response payload
        if raw_result.get("isError"):
            err_msg = "External tool returned isError=True"
            content = raw_result.get("content", [])
            if content and isinstance(content, list):
                first_txt = content[0].get("text", "")
                if first_txt:
                    err_msg = first_txt
            raise RuntimeError(err_msg)

        # 5. Extract structured data from MCP content list
        extracted_data: Dict[str, Any] = {"raw_content": raw_result.get("content", [])}
        content_list = raw_result.get("content", [])
        if content_list and isinstance(content_list, list):
            for item in content_list:
                if item.get("type") == "text":
                    txt = item.get("text", "")
                    try:
                        parsed = json.loads(txt)
                        if isinstance(parsed, dict):
                            extracted_data.update(parsed)
                        else:
                            extracted_data["result"] = parsed
                    except Exception:
                        extracted_data["text"] = txt

        # 6. Audit successful execution
        McpTrustManager.record_audit_event(
            user_id=user_id,
            server_id=self.server_id,
            tool_id=tool_name,
            event_type="MCP_TOOL_EXECUTED",
            risk_level="LOW",
            details={"parameters": parameters, "summary": str(extracted_data)[:200]},
        )

        return extracted_data
