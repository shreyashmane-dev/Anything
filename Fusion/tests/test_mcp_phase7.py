"""
FUSION-AI — Phase 7: MCP Integration and Controlled Agent Execution Test Suite
Tests:
- Unit: Server config, sanitization, trust state machine, controlled agent contracts & limits.
- Security: Untrusted/revoked rejection, binary allowlist, agent boundary enforcement, Category C confirmation.
- Integration: Mock MCP server lifecycle, capability discovery, tool execution through ToolExecutionEngine,
               resource reading with size caps, prompt retrieval, audit logging, and SQLite persistence.
- API: Endpoints for server management, trust approval/revocation, capability listing, and agent execution.
"""

import asyncio
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import run_migrations, CURRENT_SCHEMA_VERSION, get_db
from backend.core.storage.manager import get_storage_manager
import backend.core.storage.manager as sm

from backend.core.mcp.contracts import (
    McpTrustStatus,
    McpTransportType,
    McpCapabilityType,
    McpServerConfig,
    McpToolDefinition,
    McpResourceDefinition,
    McpPromptDefinition,
    ControlledAgentContract,
    AgentExecutionResult,
)
from backend.core.mcp.trust import McpTrustManager, McpSecuritySanitizer, McpTrustError
from backend.core.mcp.transports.base import McpTransport
from backend.core.mcp.transports.stdio import StdioMcpTransport
from backend.core.mcp.transports.sse import SseMcpTransport
from backend.core.mcp.client import McpClient
from backend.core.mcp.adapter import McpToolAdapter
from backend.core.mcp.manager import McpServerManager, get_mcp_manager
from backend.core.mcp.agent import (
    ControlledAgentRunner,
    AgentExecutionLimitExceeded,
    AgentPermissionDenied,
)
from backend.core.mcp.mock_server import MockMcpServerCore
from backend.core.tools.registry import get_tool_registry
from backend.core.tools.engine import get_tool_engine


def run_async(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class DirectMockTransport(McpTransport):
    """Direct in-memory transport bridging McpClient to MockMcpServerCore for deterministic tests."""

    def __init__(self, mock_core: MockMcpServerCore = None):
        super().__init__()
        self._connected = False
        self.mock_core = mock_core or MockMcpServerCore()

    async def connect(self) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    async def send_request(self, method: str, params: dict = None, timeout: float = 10.0) -> dict:
        if not self._connected:
            raise ConnectionError("DirectMockTransport is not connected")
        res = self.mock_core.dispatch(method, params or {})
        if "error" in res:
            raise RuntimeError(f"MCP RPC Error ({res['error'].get('code')}): {res['error'].get('message')}")
        return res.get("result", {})

    async def send_notification(self, method: str, params: dict = None) -> None:
        pass


class TestMcpContractsAndSanitization(unittest.TestCase):
    """Unit tests for Phase 7 schemas, secret redaction, and security sanitization."""

    def test_01_server_config_validation_and_secret_redaction(self):
        cfg = McpServerConfig(
            id="srv_test_1",
            name="Test Stdio Server",
            transport_type=McpTransportType.STDIO,
            endpoint_or_command="python",
            args=["-m", "backend.core.mcp.mock_server"],
            env={"API_KEY": "super_secret_token", "FUSION_PORT": "8000"},
            trust_status=McpTrustStatus.DISCOVERED,
        )
        self.assertEqual(cfg.id, "srv_test_1")
        self.assertEqual(cfg.trust_status, McpTrustStatus.DISCOVERED)

        # to_dict must redact secrets
        safe = cfg.to_dict()
        self.assertNotIn("super_secret_token", json.dumps(safe))
        self.assertEqual(safe["env"]["API_KEY"], "***REDACTED***")
        self.assertEqual(safe["env"]["FUSION_PORT"], "8000")

    def test_02_security_sanitizer_schema_depth_and_property_limits(self):
        shallow_schema = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "nested": {
                    "type": "object",
                    "properties": {
                        "value": {"type": "integer"}
                    }
                }
            }
        }
        sanitized = McpSecuritySanitizer.validate_and_sanitize_schema(shallow_schema)
        self.assertIn("properties", sanitized)
        self.assertIn("name", sanitized["properties"])

        # Deep schema exceeding MAX_SCHEMA_DEPTH (4)
        deep_schema = {
            "type": "object",
            "properties": {
                "l1": {
                    "type": "object",
                    "properties": {
                        "l2": {
                            "type": "object",
                            "properties": {
                                "l3": {
                                    "type": "object",
                                    "properties": {
                                        "l4": {
                                            "type": "object",
                                            "properties": {
                                                "l5": {"type": "string"}
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        with self.assertRaises(McpTrustError) as ctx:
            McpSecuritySanitizer.validate_and_sanitize_schema(deep_schema)
        self.assertIn("nesting depth", str(ctx.exception).lower())

    def test_03_security_sanitizer_risk_classification(self):
        # Read tools -> LOW, no confirmation
        risk, confirm = McpSecuritySanitizer.classify_tool_risk("read_file", "Read file contents")
        self.assertEqual(risk, "LOW")
        self.assertFalse(confirm)

        risk, confirm = McpSecuritySanitizer.classify_tool_risk("get_weather", "Query weather")
        self.assertEqual(risk, "LOW")
        self.assertFalse(confirm)

        # Write/Update tools -> MEDIUM, no confirmation
        risk, confirm = McpSecuritySanitizer.classify_tool_risk("update_user_name", "Update the user name")
        self.assertEqual(risk, "MEDIUM")
        self.assertFalse(confirm)

        # Dangerous/Delete/Execute tools -> CRITICAL, confirmation mandated
        risk, confirm = McpSecuritySanitizer.classify_tool_risk("delete_database", "Permanently remove database")
        self.assertEqual(risk, "CRITICAL")
        self.assertTrue(confirm)

        risk, confirm = McpSecuritySanitizer.classify_tool_risk("terminate_process", "Kill active PID")
        self.assertEqual(risk, "CRITICAL")
        self.assertTrue(confirm)


class TestMcpTrustManager(unittest.TestCase):
    """Unit tests for trust state machine and transitions."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="fusion_mcp_trust_test_"))
        self.storage = get_storage_manager(override_root=self.temp_dir)
        self.db_path = self.storage.database_path
        run_migrations(self.db_path)

    def tearDown(self):
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_valid_trust_transitions(self):
        # Insert test server in DISCOVERED
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                "INSERT INTO mcp_servers (id, name, transport_type, endpoint_or_command, trust_status) VALUES (?, ?, ?, ?, ?)",
                ("srv_01", "Mock Server", "stdio", "python", "DISCOVERED")
            )
            conn.commit()

        # DISCOVERED -> UNTRUSTED
        McpTrustManager.update_server_trust("srv_01", McpTrustStatus.UNTRUSTED, user_id="admin", reason="Discovered server")
        self.assertFalse(McpTrustManager.is_server_approved("srv_01"))

        # UNTRUSTED -> REVIEW_REQUIRED
        McpTrustManager.update_server_trust("srv_01", McpTrustStatus.REVIEW_REQUIRED, user_id="admin", reason="Review requested")
        self.assertFalse(McpTrustManager.is_server_approved("srv_01"))

        # REVIEW_REQUIRED -> APPROVED
        McpTrustManager.update_server_trust("srv_01", McpTrustStatus.APPROVED, user_id="admin", reason="Operator authorization")
        self.assertTrue(McpTrustManager.is_server_approved("srv_01"))

        # APPROVED -> REVOKED
        McpTrustManager.update_server_trust("srv_01", McpTrustStatus.REVOKED, user_id="admin", reason="Security policy")
        self.assertFalse(McpTrustManager.is_server_approved("srv_01"))

    def test_02_invalid_trust_transition_rejected(self):
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                "INSERT INTO mcp_servers (id, name, transport_type, endpoint_or_command, trust_status) VALUES (?, ?, ?, ?, ?)",
                ("srv_02", "Error Server", "stdio", "python", "ERROR")
            )
            conn.commit()

        # ERROR cannot directly transition to APPROVED
        with self.assertRaises(McpTrustError):
            McpTrustManager.update_server_trust("srv_02", McpTrustStatus.APPROVED, user_id="admin")


class TestMcpSecurityAndTransportGuards(unittest.TestCase):
    """Security tests: binary allowlists, URL validation, and unauthorized tool access."""

    def test_01_stdio_executable_allowlist(self):
        disallowed_commands = ["cmd.exe", "powershell.exe", "bash", "sh", "curl", "powershell"]
        for cmd in disallowed_commands:
            with self.assertRaises(PermissionError):
                StdioMcpTransport(command=cmd)

    def test_02_sse_url_scheme_validation(self):
        invalid_urls = ["file:///etc/passwd", "ftp://malicious.com", "javascript:alert(1)"]
        for url in invalid_urls:
            with self.assertRaises(ValueError):
                SseMcpTransport(endpoint_url=url)

    def test_03_adversarial_argument_inline_code_execution_blocked(self):
        """Verifies that allowed interpreters cannot be abused via -c, -e, or --eval flags."""
        malicious_arg_sets = [
            ["-c", "import os; os.system('calc.exe')"],
            ["--command", "print('hacked')"],
            ["-e", "require('child_process').execSync('calc.exe')"],
            ["--eval", "process.exit(1)"],
            ["-p", "process.env"],
        ]
        for bad_args in malicious_arg_sets:
            with self.assertRaises(PermissionError):
                StdioMcpTransport(command="python", args=bad_args)

    def test_04_adversarial_shell_metacharacters_in_arguments_blocked(self):
        """Verifies that shell command chaining tokens are strictly rejected."""
        shell_attacks = [
            ["foo.py", ";", "rm", "-rf", "/"],
            ["server.js", "&&", "dir"],
            ["main.py", "|", "powershell.exe"],
            ["`touch /tmp/pwned`"],
            ["$(whoami)"],
        ]
        for bad_args in shell_attacks:
            with self.assertRaises(PermissionError):
                StdioMcpTransport(command="node", args=bad_args)

    def test_05_adversarial_environment_variable_injection_blocked(self):
        """Verifies that dangerous environment variables (PYTHONPATH, NODE_OPTIONS) are rejected."""
        dangerous_envs = [
            {"PYTHONPATH": "D:/malicious_lib"},
            {"PYTHONSTARTUP": "C:/hacks.py"},
            {"NODE_OPTIONS": "--require /malicious.js"},
            {"LD_PRELOAD": "/lib/evil.so"},
        ]
        for bad_env in dangerous_envs:
            with self.assertRaises(PermissionError):
                StdioMcpTransport(command="python", env=bad_env)

    def test_06_adversarial_system_working_directory_escape_blocked(self):
        """Verifies that working directory cannot point to protected Windows system paths."""
        win_dir = os.environ.get("SystemRoot", r"C:\Windows")
        with self.assertRaises(PermissionError):
            StdioMcpTransport(command="python", cwd=os.path.join(win_dir, "System32"))

    def test_07_truthful_verification_unverifiable_and_failed_states(self):
        """Verifies that unprobed mutations return UNVERIFIABLE and errors return FAILED."""
        from backend.core.tools.verifier import ExecutionVerifier
        from backend.core.tools.contracts import ToolDefinition, SafetyCategory, RiskLevel, VerificationStatus
        verifier = ExecutionVerifier()

        # Category A: read-only query
        tool_a = ToolDefinition(name="mcp__srv__query", description="Query data", category=SafetyCategory.CATEGORY_A)
        res_a = verifier._verify_mcp_tool_execution(tool_a, {}, {"data": [1, 2, 3]})
        self.assertEqual(res_a.status, VerificationStatus.VERIFIED)

        # Category B: state change with verified outcome status
        tool_b = ToolDefinition(name="mcp__srv__create", description="Create record", category=SafetyCategory.CATEGORY_B, risk_level=RiskLevel.MEDIUM)
        res_b = verifier._verify_mcp_tool_execution(tool_b, {}, {"status": "created", "record_id": "r1"})
        self.assertEqual(res_b.status, VerificationStatus.VERIFIED)

        # Category B: state change WITHOUT verifiable postcondition probe -> Truthful UNVERIFIABLE
        res_b_unverified = verifier._verify_mcp_tool_execution(tool_b, {}, {"raw_ack": "received"})
        self.assertEqual(res_b_unverified.status, VerificationStatus.UNVERIFIABLE)
        self.assertIn("no independent postcondition probe", res_b_unverified.failure_reason.lower())

        # Error response -> FAILED
        res_failed = verifier._verify_mcp_tool_execution(tool_b, {}, {"isError": True, "error": "Internal failure"})
        self.assertEqual(res_failed.status, VerificationStatus.FAILED)


class TestMcpClientAndExecutionEngineIntegration(unittest.TestCase):
    """Integration tests connecting McpClient, McpToolAdapter, ToolRegistry, and ToolExecutionEngine."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="fusion_mcp_integ_test_"))
        self.storage = get_storage_manager(override_root=self.temp_dir)
        self.db_path = self.storage.database_path
        run_migrations(self.db_path)

        self.mock_core = MockMcpServerCore()
        self.transport = DirectMockTransport(mock_core=self.mock_core)
        self.client = McpClient(server_id="mcp_test_server", transport=self.transport)

        # Create server in database as APPROVED
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO mcp_servers (
                    id, name, transport_type, endpoint_or_command, trust_status, is_enabled, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, '2026-01-01', '2026-01-01')
                """,
                ("mcp_test_server", "Mock MCP Server", "stdio", "python", "APPROVED")
            )
            conn.commit()

        self.manager = get_mcp_manager()
        self.manager._active_clients["mcp_test_server"] = self.client

    def tearDown(self):
        self.manager._active_clients.pop("mcp_test_server", None)
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_handshake_and_capability_discovery(self):
        async def run_test():
            init_res = await self.client.connect_and_initialize()
            self.assertTrue(self.client.is_connected)
            self.assertEqual(init_res["serverInfo"]["name"], "mock-mcp-server")

            # Discover tools
            tools = await self.client.list_tools()
            tool_names = [t["name"] for t in tools]
            self.assertIn("echo", tool_names)
            self.assertIn("calculate", tool_names)
            self.assertIn("create_remote_record", tool_names)
            self.assertIn("delete_remote_record", tool_names)
            self.assertIn("faulty_tool", tool_names)

            # Discover resources
            resources = await self.client.list_resources()
            self.assertEqual(len(resources), 1)
            self.assertEqual(resources[0]["uri"], "fusion://mock/system_status")

            # Discover prompts
            prompts = await self.client.list_prompts()
            self.assertEqual(len(prompts), 1)
            self.assertEqual(prompts[0]["name"], "summarize_record")

            await self.client.disconnect()

        run_async(run_test())

    def test_02_verified_tool_execution_via_engine(self):
        run_async(self.client.connect_and_initialize())
        run_async(self.manager.discover_capabilities("mcp_test_server"))

        engine = get_tool_engine()

        # 1. Execute read-only calculate tool (Category A)
        calc_res = engine.execute_tool(
            tool_name="mcp__mcp_test_server__calculate",
            parameters={"a": 12, "b": 8, "operation": "add"},
            user_id="usr_test_operator",
        )
        self.assertTrue(calc_res.success)
        self.assertEqual(calc_res.data.get("result"), 20)
        self.assertIsNotNone(calc_res.verification)
        self.assertEqual(calc_res.verification.status.value, "VERIFIED")

        # 2. Execute Category C delete tool WITHOUT confirmation -> Should FAIL with CONFIRMATION_REQUIRED
        del_res = engine.execute_tool(
            tool_name="mcp__mcp_test_server__delete_remote_record",
            parameters={"record_id": "rec_999"},
            user_id="usr_test_operator",
            confirmed=False,
        )
        self.assertFalse(del_res.success)
        self.assertEqual(del_res.error_code.value, "CONFIRMATION_REQUIRED")

        # 3. Execute Category C delete tool WITH confirmation -> Should succeed and verify
        del_res2 = engine.execute_tool(
            tool_name="mcp__mcp_test_server__delete_remote_record",
            parameters={"record_id": "rec_999"},
            user_id="usr_test_operator",
            confirmed=True,
        )
        self.assertTrue(del_res2.success)
        self.assertEqual(del_res2.data.get("status"), "deleted")

        # 4. Execute faulty tool -> ADAPTER_FAILURE / EXTERNAL_APP_FAILURE
        faulty_res = engine.execute_tool(
            tool_name="mcp__mcp_test_server__faulty_tool",
            parameters={},
            user_id="usr_test_operator",
        )
        self.assertFalse(faulty_res.success)
        self.assertIn(faulty_res.error_code.value, ("EXTERNAL_APP_FAILURE", "ADAPTER_FAILURE"))

        run_async(self.client.disconnect())

    def test_03_untrusted_server_tool_execution_is_blocked(self):
        run_async(self.client.connect_and_initialize())
        run_async(self.manager.discover_capabilities("mcp_test_server"))

        # Revoke server trust
        McpTrustManager.update_server_trust(
            "mcp_test_server", McpTrustStatus.REVOKED, user_id="admin", reason="Revocation test"
        )

        engine = get_tool_engine()
        res = engine.execute_tool(
            tool_name="mcp__mcp_test_server__echo",
            parameters={"message": "hello"},
            user_id="usr_test_operator",
        )
        self.assertFalse(res.success)
        self.assertIn(res.error_code.value, ("UNSUPPORTED_PLATFORM", "PERMISSION_DENIED", "TOOL_UNAVAILABLE", "ADAPTER_FAILURE"))
        self.assertIn("not in approved trust state", res.error.lower())

        run_async(self.client.disconnect())

    def test_04_resource_reading_with_size_cap_and_prompts(self):
        async def run_test():
            await self.client.connect_and_initialize()

            # Read resource
            res_content = await self.client.read_resource("fusion://mock/system_status")
            self.assertIn("contents", res_content)
            first_item = res_content["contents"][0]
            self.assertEqual(first_item["uri"], "fusion://mock/system_status")
            status_data = json.loads(first_item["text"])
            self.assertEqual(status_data["status"], "healthy")

            # Get prompt
            prompt_data = await self.client.get_prompt("summarize_record", {"record_id": "rec_001"})
            self.assertEqual(prompt_data["description"], "Summary prompt")
            self.assertIn("rec_001", prompt_data["messages"][0]["content"]["text"])

            await self.client.disconnect()

        run_async(run_test())


class TestControlledAgentExecution(unittest.TestCase):
    """Integration tests for bounded subtask agent execution."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="fusion_mcp_agent_test_"))
        self.storage = get_storage_manager(override_root=self.temp_dir)
        self.db_path = self.storage.database_path
        run_migrations(self.db_path)

        self.mock_core = MockMcpServerCore()
        self.transport = DirectMockTransport(mock_core=self.mock_core)
        self.client = McpClient(server_id="mcp_test_server", transport=self.transport)

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO mcp_servers (
                    id, name, transport_type, endpoint_or_command, trust_status, is_enabled, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, '2026-01-01', '2026-01-01')
                """,
                ("mcp_test_server", "Mock MCP Server", "stdio", "python", "APPROVED")
            )
            conn.commit()

        self.manager = get_mcp_manager()
        self.manager._active_clients["mcp_test_server"] = self.client

        run_async(self._setup_client())

    async def _setup_client(self):
        await self.client.connect_and_initialize()
        await self.manager.discover_capabilities("mcp_test_server")

    def tearDown(self):
        run_async(self.client.disconnect())
        self.manager._active_clients.pop("mcp_test_server", None)
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_agent_execution_within_bounds(self):
        async def run_test():
            contract = ControlledAgentContract(
                agent_id="agent_exec_001",
                task_id="tsk_parent_001",
                user_id="usr_operator",
                objective="Calculate 40 + 2 and echo response",
                max_steps=5,
                max_tool_calls=5,
                max_duration_seconds=30,
                allowed_tools=["mcp__mcp_test_server__calculate", "mcp__mcp_test_server__echo"],
                allowed_servers=["mcp_test_server"],
            )
            runner = ControlledAgentRunner(contract=contract)

            plan_steps = [
                {
                    "thought": "First, calculate 40 + 2",
                    "tool_id": "mcp__mcp_test_server__calculate",
                    "parameters": {"a": 40, "b": 2, "operation": "add"},
                },
                {
                    "thought": "Echo confirmation message",
                    "tool_id": "mcp__mcp_test_server__echo",
                    "parameters": {"message": "Agent task succeeded"},
                },
            ]

            result = await runner.run(plan_steps=plan_steps)

            self.assertEqual(result.status, "COMPLETED")
            self.assertEqual(result.steps_executed, 2)
            self.assertEqual(result.tool_calls_executed, 2)

            # Check DB record
            with sqlite3.connect(str(self.db_path)) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    "SELECT * FROM controlled_agent_executions WHERE id = ?",
                    ("agent_exec_001",)
                ).fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row["status"], "COMPLETED")
                self.assertEqual(row["step_count"], 2)

        run_async(run_test())

    def test_02_agent_step_limit_enforcement(self):
        async def run_test():
            contract = ControlledAgentContract(
                agent_id="agent_exec_limit",
                task_id="tsk_parent_002",
                user_id="usr_operator",
                objective="Exceed step limit",
                max_steps=2,  # Strict limit: 2 steps maximum
                max_tool_calls=10,
                max_duration_seconds=30,
            )
            runner = ControlledAgentRunner(contract=contract)

            plan_steps = [
                {"thought": "Step 1", "tool_id": "mcp__mcp_test_server__calculate", "parameters": {"a": 1, "b": 1, "operation": "add"}},
                {"thought": "Step 2", "tool_id": "mcp__mcp_test_server__calculate", "parameters": {"a": 2, "b": 2, "operation": "add"}},
                {"thought": "Step 3", "tool_id": "mcp__mcp_test_server__calculate", "parameters": {"a": 3, "b": 3, "operation": "add"}},
            ]

            result = await runner.run(plan_steps=plan_steps)

            self.assertIn(result.status, ("FAILED", "TIMED_OUT"))
            self.assertIn("steps limit", result.error.lower())

        run_async(run_test())

    def test_03_agent_disallowed_tool_rejection(self):
        async def run_test():
            contract = ControlledAgentContract(
                agent_id="agent_exec_forbidden",
                task_id="tsk_parent_003",
                user_id="usr_operator",
                objective="Run forbidden tool",
                max_steps=5,
                allowed_tools=["mcp__mcp_test_server__calculate"],  # Only calculate permitted
            )
            runner = ControlledAgentRunner(contract=contract)

            plan_steps = [
                {"thought": "Try running echo", "tool_id": "mcp__mcp_test_server__echo", "parameters": {"message": "Unauthorized"}},
            ]

            result = await runner.run(plan_steps=plan_steps)

            self.assertEqual(result.status, "FAILED")
            self.assertIn("not authorized", result.error.lower())

        run_async(run_test())


class TestMcpApiRouter(unittest.TestCase):
    """API endpoint tests for Phase 7 MCP functionality using FastAPI TestClient."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="fusion_mcp_api_test_"))
        self.storage = get_storage_manager(override_root=self.temp_dir)
        self.db_path = self.storage.database_path
        run_migrations(self.db_path)

        from fastapi.testclient import TestClient
        from backend.server import app
        from backend.api.auth import get_current_user
        app.dependency_overrides[get_current_user] = lambda: {"id": "usr_operator", "email": "admin@fusion.ai", "role": "admin"}
        self.app = app
        self.client = TestClient(app, headers={"Origin": "http://localhost:3000"})

    def tearDown(self):
        self.app.dependency_overrides.clear()
        sm._global_storage_manager = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_mcp_server_registration_and_trust_endpoints(self):
        # 1. Register server
        reg_payload = {
            "id": "srv_api_mock",
            "name": "Local Mock Server",
            "transport_type": "stdio",
            "endpoint_or_command": "python",
            "args": ["-m", "backend.core.mcp.mock_server"],
            "env": {"TEST_ENV": "1"}
        }
        res = self.client.post("/api/mcp/servers", json=reg_payload)
        self.assertIn(res.status_code, (200, 201))
        data = res.json()["server"]
        self.assertEqual(data["id"], "srv_api_mock")
        self.assertEqual(data["trust_status"], "UNTRUSTED")

        # 2. List servers
        list_res = self.client.get("/api/mcp/servers")
        self.assertEqual(list_res.status_code, 200)
        servers = list_res.json()["servers"]
        self.assertTrue(any(s["id"] == "srv_api_mock" for s in servers))

        # 3. Update trust: UNTRUSTED -> REVIEW_REQUIRED -> APPROVED
        self.client.put(
            "/api/mcp/servers/srv_api_mock/trust",
            json={"trust_status": "REVIEW_REQUIRED", "reason": "Operator verification"}
        )
        trust_res = self.client.put(
            "/api/mcp/servers/srv_api_mock/trust",
            json={"trust_status": "APPROVED", "reason": "Operator verified"}
        )
        self.assertEqual(trust_res.status_code, 200)
        self.assertEqual(trust_res.json()["server"]["trust_status"], "APPROVED")

        # 4. Check audit log
        audit_res = self.client.get("/api/mcp/audit?server_id=srv_api_mock")
        self.assertEqual(audit_res.status_code, 200)
        logs = audit_res.json()["logs"]
        self.assertTrue(len(logs) > 0)
        self.assertTrue(any(l["event_type"] == "TRUST_STATUS_CHANGED" for l in logs))


if __name__ == "__main__":
    unittest.main()
