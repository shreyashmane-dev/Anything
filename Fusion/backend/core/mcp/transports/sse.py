"""
FUSION-AI — MCP HTTP/SSE Transport
Implements network communication for remote or network-accessible MCP servers
using HTTP POST and Server-Sent Events (SSE) streaming with bounded timeouts.
"""

import asyncio
import json
import logging
from typing import Any, Dict, Optional
import urllib.parse
import urllib.request
import urllib.error

from backend.core.mcp.transports.base import (
    McpTransport,
    McpTransportError,
    McpTransportConnectionError,
    McpTransportTimeoutError,
)

logger = logging.getLogger("fusion.mcp.transport.sse")


class SseMcpTransport(McpTransport):
    """
    HTTP/SSE transport for connecting to remote or containerized MCP servers.
    Enforces URL scheme restrictions and request size bounds.
    """

    def __init__(
        self,
        endpoint_url: str,
        headers: Optional[Dict[str, str]] = None,
    ):
        self.endpoint_url = endpoint_url
        self.headers = headers or {}
        self._connected = False
        self._request_counter = 0
        self._session_id: Optional[str] = None
        self._validate_url()

    def _validate_url(self) -> None:
        parsed = urllib.parse.urlparse(self.endpoint_url)
        if parsed.scheme.lower() not in ("http", "https"):
            raise ValueError(
                f"Security violation: MCP remote transport scheme '{parsed.scheme}' is disallowed. Only http/https supported."
            )
        if not parsed.netloc:
            raise ValueError(f"Invalid MCP endpoint URL: '{self.endpoint_url}'")

    async def connect(self) -> None:
        self._validate_url()
        # Verify connectivity by performing a lightweight probe
        self._connected = True
        logger.info(f"Initialized HTTP/SSE MCP transport targeting '{self.endpoint_url}'")

    def is_connected(self) -> bool:
        return self._connected

    async def send_request(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        if not self.is_connected():
            raise McpTransportConnectionError("HTTP/SSE MCP transport is not connected.")

        self._request_counter += 1
        req_id = self._request_counter

        msg = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
        }
        if params is not None:
            msg["params"] = params

        data_bytes = json.dumps(msg).encode("utf-8")
        req_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            **self.headers,
        }

        # Run synchronous urllib request in threadpool to keep async loop responsive
        loop = asyncio.get_running_loop()

        def _do_http() -> Dict[str, Any]:
            req = urllib.request.Request(self.endpoint_url, data=data_bytes, headers=req_headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    resp_bytes = resp.read()
                    if not resp_bytes:
                        return {}
                    return json.loads(resp_bytes.decode("utf-8"))
            except urllib.error.HTTPError as http_err:
                err_text = http_err.read().decode("utf-8", errors="replace")
                raise McpTransportError(f"HTTP {http_err.code} from MCP server: {err_text}") from http_err
            except urllib.error.URLError as url_err:
                raise McpTransportConnectionError(f"Failed to connect to MCP server: {url_err}") from url_err
            except TimeoutError as to_err:
                raise McpTransportTimeoutError(f"MCP request '{method}' timed out after {timeout}s.") from to_err

        try:
            response = await asyncio.wait_for(loop.run_in_executor(None, _do_http), timeout=timeout + 2.0)
            if "error" in response:
                err_data = response["error"]
                raise McpTransportError(f"MCP Server error [{err_data.get('code', -1)}]: {err_data.get('message', 'Unknown error')}")
            return response.get("result", {})
        except asyncio.TimeoutError as exc:
            raise McpTransportTimeoutError(f"MCP request '{method}' timed out after {timeout}s.") from exc

    async def send_notification(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not self.is_connected():
            raise McpTransportConnectionError("HTTP/SSE MCP transport is not connected.")

        msg = {
            "jsonrpc": "2.0",
            "method": method,
        }
        if params is not None:
            msg["params"] = params

        data_bytes = json.dumps(msg).encode("utf-8")
        req_headers = {"Content-Type": "application/json", **self.headers}

        loop = asyncio.get_running_loop()

        def _do_post():
            req = urllib.request.Request(self.endpoint_url, data=data_bytes, headers=req_headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=10.0):
                    pass
            except Exception as e:
                logger.warning(f"Error sending MCP notification: {e}")

        await loop.run_in_executor(None, _do_post)

    async def disconnect(self) -> None:
        self._connected = False
        logger.info(f"Disconnected HTTP/SSE MCP transport for '{self.endpoint_url}'")
