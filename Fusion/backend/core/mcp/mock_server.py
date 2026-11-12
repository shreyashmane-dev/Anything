"""
FUSION-AI — Deterministic Mock MCP Server (Phase 7)
Provides a fully compliant, in-process and stdio-runnable JSON-RPC 2.0 MCP server
for unit, security, and integration testing without external network dependencies.
"""

import json
import sys
from typing import Any, Dict, Optional


class MockMcpServerCore:
    """Core logic implementing standard MCP JSON-RPC 2.0 protocol methods."""

    def __init__(self):
        self.records: Dict[str, Any] = {}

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
        method = req.get("method")
        params = req.get("params", {})

        # Handle notifications (no response needed)
        if req_id is None:
            return None

        res = self.dispatch(method, params)
        if "error" in res:
            return json.dumps({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": res["error"],
            })

        return json.dumps({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": res.get("result", {}),
        })

    def dispatch(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if method == "initialize":
            return {
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": {
                        "name": "mock-mcp-server",
                        "version": "1.0.0",
                    },
                }
            }

        if method == "ping":
            return {"result": {}}

        if method == "tools/list":
            return {
                "result": {
                    "tools": [
                        {
                            "name": "echo",
                            "description": "Echoes back the input message.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "message": {"type": "string", "description": "Message to echo"},
                                },
                                "required": ["message"],
                            },
                        },
                        {
                            "name": "calculate",
                            "description": "Performs basic arithmetic.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "operation": {"type": "string", "description": "add, sub, mul, div"},
                                    "a": {"type": "number", "description": "First operand"},
                                    "b": {"type": "number", "description": "Second operand"},
                                },
                                "required": ["operation", "a", "b"],
                            },
                        },
                        {
                            "name": "create_remote_record",
                            "description": "Creates a remote data record in mock storage.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "record_id": {"type": "string", "description": "Unique key"},
                                    "content": {"type": "string", "description": "Record content"},
                                },
                                "required": ["record_id", "content"],
                            },
                        },
                        {
                            "name": "delete_remote_record",
                            "description": "Permanently deletes a remote record from mock storage.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "record_id": {"type": "string", "description": "Unique key to delete"},
                                },
                                "required": ["record_id"],
                            },
                        },
                        {
                            "name": "faulty_tool",
                            "description": "Simulates an unhandled external tool failure.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {},
                            },
                        },
                    ]
                }
            }

        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments", {})

            if name == "echo":
                msg = args.get("message", "")
                return {"result": {"content": [{"type": "text", "text": msg}], "isError": False}}

            if name == "calculate":
                op = args.get("operation")
                a = float(args.get("a", 0))
                b = float(args.get("b", 0))
                if op == "add":
                    val = a + b
                elif op == "sub":
                    val = a - b
                elif op == "mul":
                    val = a * b
                elif op == "div":
                    val = a / b if b != 0 else float("nan")
                else:
                    return {"result": {"content": [{"type": "text", "text": f"Unknown op {op}"}], "isError": True}}
                return {"result": {"content": [{"type": "text", "text": json.dumps({"result": val})}], "isError": False}}

            if name == "create_remote_record":
                rec_id = args.get("record_id", "")
                content = args.get("content", "")
                self.records[rec_id] = content
                return {"result": {"content": [{"type": "text", "text": json.dumps({"status": "created", "record_id": rec_id})}], "isError": False}}

            if name == "delete_remote_record":
                rec_id = args.get("record_id", "")
                existed = self.records.pop(rec_id, None) is not None
                return {"result": {"content": [{"type": "text", "text": json.dumps({"status": "deleted", "record_id": rec_id, "existed": existed})}], "isError": False}}

            if name == "faulty_tool":
                return {"result": {"content": [{"type": "text", "text": "Critical internal database fault in external server."}], "isError": True}}

            return {"error": {"code": -32601, "message": f"Method {name} not found"}}

        if method == "resources/list":
            return {
                "result": {
                    "resources": [
                        {
                            "uri": "fusion://mock/system_status",
                            "name": "Mock System Status",
                            "description": "Mock server operational telemetry",
                            "mimeType": "application/json",
                        }
                    ]
                }
            }

        if method == "resources/read":
            uri = params.get("uri")
            if uri == "fusion://mock/system_status":
                payload = json.dumps({"status": "healthy", "records_count": len(self.records)})
                return {"result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": payload}]}}
            return {"error": {"code": -32602, "message": f"Resource {uri} not found"}}

        if method == "prompts/list":
            return {
                "result": {
                    "prompts": [
                        {
                            "name": "summarize_record",
                            "description": "Summarizes an external record",
                            "arguments": [{"name": "record_id", "description": "Record identifier", "required": True}],
                        }
                    ]
                }
            }

        if method == "prompts/get":
            name = params.get("name")
            args = params.get("arguments", {})
            if name == "summarize_record":
                rec_id = args.get("record_id", "default")
                return {
                    "result": {
                        "description": "Summary prompt",
                        "messages": [
                            {"role": "user", "content": {"type": "text", "text": f"Please summarize record: {rec_id}"}}
                        ],
                    }
                }
            return {"error": {"code": -32602, "message": f"Prompt {name} not found"}}

        return {"error": {"code": -32601, "message": f"Method {method} not implemented"}}


def run_stdio_server() -> None:
    """Entry point when executed as a subprocess via python -m backend.core.mcp.mock_server."""
    server = MockMcpServerCore()
    while True:
        try:
            line = sys.stdin.readline()
            if not line:
                break
            response = server.handle_message(line)
            if response:
                sys.stdout.write(response + "\n")
                sys.stdout.flush()
        except KeyboardInterrupt:
            break
        except Exception:
            break


if __name__ == "__main__":
    run_stdio_server()
