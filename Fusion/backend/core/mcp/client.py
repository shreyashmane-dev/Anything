"""
FUSION-AI — Model Context Protocol (MCP) Client
Implements JSON-RPC 2.0 protocol negotiation, capability discovery,
tool invocation, resource retrieval, and health diagnostics.
"""

import logging
from typing import Any, Dict, List, Optional

from backend.core.mcp.transports.base import (
    McpTransport,
    McpTransportError,
    McpTransportConnectionError,
    McpTransportTimeoutError,
)

logger = logging.getLogger("fusion.mcp.client")

PROTOCOL_VERSION = "2024-11-05"
MAX_RESOURCE_BYTES = 2 * 1024 * 1024  # 2MB response size limit


class McpProtocolError(McpTransportError):
    """Raised when an MCP server violates protocol specifications."""
    pass


class McpClient:
    """
    Standard MCP Client managing the lifecycle of an individual connection to an MCP server.
    """

    def __init__(self, server_id: str, transport: McpTransport):
        self.server_id = server_id
        self.transport = transport
        self.server_info: Dict[str, Any] = {}
        self.server_capabilities: Dict[str, Any] = {}
        self.protocol_version: str = PROTOCOL_VERSION
        self._initialized = False
        self.loop: Optional[Any] = None

    @property
    def is_connected(self) -> bool:
        return self.transport.is_connected() and self._initialized

    async def connect_and_initialize(self, timeout: float = 15.0) -> Dict[str, Any]:
        """
        Connects the underlying transport and performs standard MCP initialize handshake.
        """
        import asyncio
        try:
            self.loop = asyncio.get_running_loop()
        except RuntimeError:
            self.loop = None

        await self.transport.connect()

        init_params = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {
                "roots": {"listChanged": False},
                "sampling": {},
            },
            "clientInfo": {
                "name": "FUSION-AI",
                "version": "4.0.0",
            },
        }

        try:
            res = await self.transport.send_request("initialize", init_params, timeout=timeout)
        except Exception as exc:
            await self.transport.disconnect()
            raise McpProtocolError(f"MCP Handshake failed for server '{self.server_id}': {exc}") from exc

        self.server_info = res.get("serverInfo", {})
        self.server_capabilities = res.get("capabilities", {})
        negotiated_proto = res.get("protocolVersion", PROTOCOL_VERSION)
        self.protocol_version = negotiated_proto

        # Complete initialization sequence with initialized notification
        try:
            await self.transport.send_notification("notifications/initialized", {})
        except Exception as notify_err:
            logger.warning(f"Failed to send initialized notification to '{self.server_id}': {notify_err}")

        self._initialized = True
        logger.info(
            f"Successfully initialized MCP client for '{self.server_id}' (Server: {self.server_info.get('name')}, Proto: {self.protocol_version})"
        )
        return res

    async def ping(self, timeout: float = 5.0) -> bool:
        """Sends a ping request to probe server liveness."""
        if not self.transport.is_connected():
            return False
        try:
            await self.transport.send_request("ping", {}, timeout=timeout)
            return True
        except Exception:
            return False

    async def list_tools(self, timeout: float = 10.0) -> List[Dict[str, Any]]:
        """Queries the server for available tools via tools/list."""
        if not self._initialized:
            raise McpTransportConnectionError(f"Client for '{self.server_id}' is not initialized.")
        res = await self.transport.send_request("tools/list", {}, timeout=timeout)
        return res.get("tools", [])

    async def call_tool(
        self,
        name: str,
        arguments: Optional[Dict[str, Any]] = None,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        """
        Executes an external tool via tools/call.
        Returns normalized response: {'content': [...], 'isError': bool}
        """
        if not self._initialized:
            raise McpTransportConnectionError(f"Client for '{self.server_id}' is not initialized.")

        params = {
            "name": name,
            "arguments": arguments or {},
        }
        res = await self.transport.send_request("tools/call", params, timeout=timeout)
        return {
            "content": res.get("content", []),
            "isError": res.get("isError", False),
        }

    async def list_resources(self, timeout: float = 10.0) -> List[Dict[str, Any]]:
        """Queries the server for readable resources via resources/list."""
        if not self._initialized:
            raise McpTransportConnectionError(f"Client for '{self.server_id}' is not initialized.")
        res = await self.transport.send_request("resources/list", {}, timeout=timeout)
        return res.get("resources", [])

    async def read_resource(self, uri: str, timeout: float = 15.0) -> Dict[str, Any]:
        """
        Retrieves the content of a resource via resources/read.
        Enforces MAX_RESOURCE_BYTES size cap.
        """
        if not self._initialized:
            raise McpTransportConnectionError(f"Client for '{self.server_id}' is not initialized.")

        res = await self.transport.send_request("resources/read", {"uri": uri}, timeout=timeout)
        contents = res.get("contents", [])
        if contents:
            first = contents[0]
            text = first.get("text", "")
            if len(text.encode("utf-8")) > MAX_RESOURCE_BYTES:
                raise McpProtocolError(f"Resource '{uri}' exceeds maximum permissible payload size ({MAX_RESOURCE_BYTES} bytes).")
        return res

    async def list_prompts(self, timeout: float = 10.0) -> List[Dict[str, Any]]:
        """Queries the server for available prompt templates via prompts/list."""
        if not self._initialized:
            raise McpTransportConnectionError(f"Client for '{self.server_id}' is not initialized.")
        res = await self.transport.send_request("prompts/list", {}, timeout=timeout)
        return res.get("prompts", [])

    async def get_prompt(
        self,
        name: str,
        arguments: Optional[Dict[str, Any]] = None,
        timeout: float = 10.0,
    ) -> Dict[str, Any]:
        """Retrieves a prompt template with rendered arguments via prompts/get."""
        if not self._initialized:
            raise McpTransportConnectionError(f"Client for '{self.server_id}' is not initialized.")
        params = {
            "name": name,
            "arguments": arguments or {},
        }
        return await self.transport.send_request("prompts/get", params, timeout=timeout)

    async def disconnect(self) -> None:
        """Gracefully shuts down transport and tears down connection."""
        self._initialized = False
        await self.transport.disconnect()
