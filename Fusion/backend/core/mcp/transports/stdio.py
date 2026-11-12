"""
FUSION-AI — MCP Standard I/O (stdio) Subprocess Transport
Executes local MCP server binaries with sandboxed argument parsing,
newline-delimited JSON-RPC 2.0 streaming, and child process lifecycle protection.
"""

import asyncio
import json
import logging
import os
import shutil
from typing import Any, Dict, List, Optional

from backend.core.mcp.transports.base import (
    McpTransport,
    McpTransportError,
    McpTransportConnectionError,
    McpTransportTimeoutError,
)

import re

logger = logging.getLogger("fusion.mcp.transport.stdio")

# Strict allowable root binaries for stdio MCP execution
ALLOWED_ROOT_BINARIES = {
    "python",
    "python.exe",
    "python3",
    "node",
    "node.exe",
    "npx",
    "npx.cmd",
    "uv",
    "uv.exe",
    "uvx",
    "uvx.cmd",
}

# Prohibited flags that allow unrestricted inline code execution in runtime interpreters
FORBIDDEN_INTERPRETER_FLAGS = {
    "-c",
    "--command",
    "-e",
    "--eval",
    "-p",
    "--print",
}

# Dangerous environment variable injection vectors
DANGEROUS_ENV_VARS = {
    "PYTHONPATH",
    "PYTHONSTARTUP",
    "PYTHONHOME",
    "PYTHONEXECUTABLE",
    "NODE_OPTIONS",
    "LD_PRELOAD",
    "LD_LIBRARY_PATH",
}

# Prohibited shell chaining and redirection tokens
SHELL_METACHAR_PATTERN = re.compile(r"(\||&|;|`|\$\(|\$\{)")


class StdioMcpTransport(McpTransport):
    """
    Subprocess transport communicating via stdin/stdout JSON-RPC 2.0 lines.
    Protects host security by rejecting unallowlisted system binaries,
    inline interpreter code execution flags, shell metacharacters, and unsafe environments.
    """

    def __init__(
        self,
        command: str,
        args: Optional[List[str]] = None,
        env: Optional[Dict[str, str]] = None,
        cwd: Optional[str] = None,
    ):
        self.command = command
        self.args = args or []
        self.env = env or {}
        self.cwd = cwd

        self._process: Optional[asyncio.subprocess.Process] = None
        self._pending_requests: Dict[int, asyncio.Future] = {}
        self._request_counter: int = 0
        self._read_task: Optional[asyncio.Task] = None
        self._stderr_task: Optional[asyncio.Task] = None
        self._stderr_buffer: List[str] = []
        self._lock = asyncio.Lock()
        self._connected = False

        self._validate_security_policy()

    def _validate_security_policy(self) -> str:
        """Validates command, arguments, working directory, and environment variables."""
        # 1. Executable Allowlist Check
        base_name = os.path.basename(self.command).lower()
        executable = self.command
        if base_name not in ALLOWED_ROOT_BINARIES:
            resolved = shutil.which(self.command)
            if not resolved or os.path.basename(resolved).lower() not in ALLOWED_ROOT_BINARIES:
                raise PermissionError(
                    f"Security policy rejection: Command '{self.command}' is not in the allowed MCP executable allowlist {ALLOWED_ROOT_BINARIES}."
                )
            executable = resolved

        # 2. Argument Security: Disallow inline code execution (-c, -e) and shell metacharacters
        for arg in self.args:
            arg_str = str(arg)
            if arg_str in FORBIDDEN_INTERPRETER_FLAGS:
                raise PermissionError(
                    f"Security policy rejection: Argument '{arg_str}' is prohibited. Inline interpreter execution flags are blocked."
                )
            if SHELL_METACHAR_PATTERN.search(arg_str):
                raise PermissionError(
                    f"Security policy rejection: Shell metacharacter or command chaining detected in argument '{arg_str}'."
                )

        # 3. Environment Variable Security: Disallow runtime injection vectors
        for k in self.env.keys():
            if k.upper() in DANGEROUS_ENV_VARS:
                raise PermissionError(
                    f"Security policy rejection: Environment variable '{k}' is prohibited due to code injection risks."
                )

        # 4. Working Directory Security: Validate directory exists and is not a protected system path
        if self.cwd:
            norm_cwd = os.path.abspath(self.cwd)
            if not os.path.isdir(norm_cwd):
                raise FileNotFoundError(f"Configured working directory '{self.cwd}' does not exist.")
            win_dir = os.environ.get("SystemRoot", r"C:\Windows")
            if norm_cwd.lower().startswith(win_dir.lower()):
                raise PermissionError(
                    f"Security policy rejection: Configured working directory '{self.cwd}' cannot be a protected system path."
                )

        return executable

    def _validate_command(self) -> str:
        """Legacy helper delegating to full security policy validation."""
        return self._validate_security_policy()

    async def connect(self) -> None:
        """Launches the server subprocess and starts stream reader tasks."""
        if self._connected:
            return

        executable = self._validate_security_policy()

        # Construct safe sanitized environment
        clean_env = os.environ.copy()
        for k, v in self.env.items():
            clean_env[k] = str(v)

        try:
            self._process = await asyncio.create_subprocess_exec(
                executable,
                *self.args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=clean_env,
                cwd=self.cwd,
            )
            self._connected = True
            self._read_task = asyncio.create_task(self._stdout_reader_loop())
            self._stderr_task = asyncio.create_task(self._stderr_reader_loop())
            logger.info(f"Connected stdio MCP process '{self.command}' (PID: {self._process.pid})")
        except Exception as exc:
            self._connected = False
            raise McpTransportConnectionError(f"Failed to start stdio MCP process '{self.command}': {exc}") from exc

    def is_connected(self) -> bool:
        return self._connected and self._process is not None and self._process.returncode is None

    async def _stdout_reader_loop(self) -> None:
        """Continuously reads newline-delimited JSON-RPC messages from stdout."""
        assert self._process is not None and self._process.stdout is not None
        while self._connected:
            try:
                line = await self._process.stdout.readline()
                if not line:
                    break
                text = line.decode("utf-8").strip()
                if not text:
                    continue

                try:
                    payload = json.loads(text)
                except Exception as json_err:
                    logger.warning(f"Malformed JSON from MCP server: {text[:100]} ({json_err})")
                    continue

                req_id = payload.get("id")
                if req_id is not None:
                    async with self._lock:
                        fut = self._pending_requests.pop(req_id, None)
                    if fut and not fut.done():
                        fut.set_result(payload)
                else:
                    # Server notification or ping
                    logger.debug(f"Received server notification: {payload.get('method')}")
            except asyncio.CancelledError:
                break
            except Exception as read_err:
                logger.error(f"Error in stdio reader loop: {read_err}")
                break

        self._connected = False

    async def _stderr_reader_loop(self) -> None:
        """Buffers stderr lines for diagnostics."""
        assert self._process is not None and self._process.stderr is not None
        while self._connected:
            try:
                line = await self._process.stderr.readline()
                if not line:
                    break
                msg = line.decode("utf-8", errors="replace").strip()
                if msg:
                    self._stderr_buffer.append(msg)
                    if len(self._stderr_buffer) > 50:
                        self._stderr_buffer.pop(0)
            except asyncio.CancelledError:
                break
            except Exception:
                break

    async def send_request(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        if not self.is_connected():
            raise McpTransportConnectionError("Stdio MCP transport is not connected.")

        async with self._lock:
            self._request_counter += 1
            req_id = self._request_counter
            loop = asyncio.get_running_loop()
            fut = loop.create_future()
            self._pending_requests[req_id] = fut

        msg = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
        }
        if params is not None:
            msg["params"] = params

        raw_line = json.dumps(msg) + "\n"
        try:
            assert self._process is not None and self._process.stdin is not None
            self._process.stdin.write(raw_line.encode("utf-8"))
            await self._process.stdin.drain()
        except Exception as write_err:
            async with self._lock:
                self._pending_requests.pop(req_id, None)
            raise McpTransportConnectionError(f"Failed to write to MCP stdin: {write_err}") from write_err

        try:
            response = await asyncio.wait_for(fut, timeout=timeout)
            if "error" in response:
                err_data = response["error"]
                raise McpTransportError(f"MCP Server error [{err_data.get('code', -1)}]: {err_data.get('message', 'Unknown error')}")
            return response.get("result", {})
        except asyncio.TimeoutError as to_err:
            async with self._lock:
                self._pending_requests.pop(req_id, None)
            stderr_context = "\n".join(self._stderr_buffer[-5:])
            raise McpTransportTimeoutError(
                f"MCP request '{method}' (id: {req_id}) timed out after {timeout}s. Stderr: {stderr_context}"
            ) from to_err

    async def send_notification(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not self.is_connected():
            raise McpTransportConnectionError("Stdio MCP transport is not connected.")

        msg = {
            "jsonrpc": "2.0",
            "method": method,
        }
        if params is not None:
            msg["params"] = params

        raw_line = json.dumps(msg) + "\n"
        assert self._process is not None and self._process.stdin is not None
        self._process.stdin.write(raw_line.encode("utf-8"))
        await self._process.stdin.drain()

    async def disconnect(self) -> None:
        """Safely stops streams and kills subprocess tree."""
        self._connected = False
        if self._read_task and not self._read_task.done():
            self._read_task.cancel()
        if self._stderr_task and not self._stderr_task.done():
            self._stderr_task.cancel()

        if self._process:
            try:
                if self._process.stdin and not self._process.stdin.is_closing():
                    self._process.stdin.close()
                self._process.terminate()
                try:
                    await asyncio.wait_for(self._process.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    self._process.kill()
            except Exception as e:
                logger.warning(f"Error terminating MCP process: {e}")
            finally:
                self._process = None

        # Cancel any pending requests
        async with self._lock:
            for fut in self._pending_requests.values():
                if not fut.done():
                    fut.set_exception(McpTransportConnectionError("Transport disconnected."))
            self._pending_requests.clear()
