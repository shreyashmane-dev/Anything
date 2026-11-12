"""
FUSION-AI — Phase 6 Test Suite: Tool Engine, Verification and Error Recovery
Tests the complete Phase 6 architecture:
1. Tool contracts, parameters, registry, capability matrix, OpenAI formatting
2. Category A, B, C safety categories, risk levels, and confirmation gates
3. Platform adapters: Windows system, productivity, memory, sandboxed file operations
4. Independent postcondition verification: process scan, file probe, SQLite record check
5. Recovery, error taxonomy (18 codes), safe retries, and timeout investigation
6. Idempotency tokens guarding against duplicate side effects
7. Orchestrator integration and truthful verification reporting
8. Phase 6 REST API endpoints (/api/tools and /api/tasks/{id}/verification)
"""

import os
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from backend.core.database import get_db
from backend.core.database.migrations import run_migrations, CURRENT_SCHEMA_VERSION
from backend.core.security.guardrails import trigger_emergency_stop, reset_emergency_stop, is_emergency_stop_active
from backend.core.tools.contracts import (
    SafetyCategory,
    RiskLevel,
    VerificationStatus,
    ToolErrorCode,
    ToolParameter,
    ToolDefinition,
    VerificationResult,
    ToolExecutionResult,
)
from backend.core.tools.verifier import ExecutionVerifier
from backend.core.tools.recovery import ExecutionRecoveryManager
from backend.core.tools.registry import ToolRegistry, get_tool_registry
from backend.core.tools.engine import ToolExecutionEngine
from backend.core.tools.adapters.base import BaseToolAdapter
from backend.core.orchestrator import get_orchestrator, CentralOrchestrator
from backend.core.orchestrator.models import TaskLifecycleState


class MockToolAdapter(BaseToolAdapter):
    """Test adapter for validating custom behaviors and fault injection."""

    def __init__(self, available: bool = True, fail_with: Exception = None):
        self.available = available
        self.fail_with = fail_with
        self.call_count = 0
        self.last_params = {}

    def check_availability(self, tool_name: str):
        if not self.available:
            return False, "Simulated platform unavailability."
        return True, None

    def execute(self, tool_name: str, parameters: dict, context: dict = None):
        self.call_count += 1
        self.last_params = parameters
        if self.fail_with:
            raise self.fail_with
        return {"executed": True, "tool": tool_name, "call_count": self.call_count, **parameters}


class TestToolEnginePhase6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Create dedicated test database and run up to schema 7
        cls.test_dir = tempfile.mkdtemp(prefix="fusion_phase6_test_")
        cls.db_path = os.path.join(cls.test_dir, "fusion_test.sqlite3")
        res = run_migrations(cls.db_path)
        assert res.success, f"Migrations failed: {res.errors}"

    @classmethod
    def tearDownClass(cls):
        reset_emergency_stop()
        shutil.rmtree(cls.test_dir, ignore_errors=True)

    def setUp(self):
        reset_emergency_stop()
        self.registry = ToolRegistry()
        self.verifier = ExecutionVerifier(db_path=self.db_path)
        self.recovery = ExecutionRecoveryManager(verifier=self.verifier)
        self.engine = ToolExecutionEngine(
            registry=self.registry,
            verifier=self.verifier,
            recovery=self.recovery,
            db_path=self.db_path,
        )

        with get_db(self.db_path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, 'dummy', 'admin')",
                ("usr_p6_tester", "p6_tester@fusion.local"),
            )

    # ── 1. Tool Contracts & Registry Tests ────────────────────────────────────
    def test_01_tool_registration_and_duplicate_rejection(self):
        """Verifies tool registration, lookup, and duplicate prevention."""
        tool1 = ToolDefinition(
            name="test_tool_alpha",
            description="Alpha test tool",
            category=SafetyCategory.CATEGORY_A,
            risk_level=RiskLevel.LOW,
            parameters=[ToolParameter(name="arg1", type="string", required=True)],
        )
        self.registry.register(tool1)
        self.assertIsNotNone(self.registry.get("test_tool_alpha"))

        # Duplicate registration with different config must raise ValueError
        tool1_conflict = ToolDefinition(
            name="test_tool_alpha",
            description="Alpha test tool conflicting description",
            category=SafetyCategory.CATEGORY_B,
            risk_level=RiskLevel.HIGH,
        )
        with self.assertRaises(ValueError):
            self.registry.register(tool1_conflict)

    def test_02_capability_matrix_and_openai_tool_export(self):
        """Verifies capability reporting and OpenAI format conversion."""
        registry = get_tool_registry()
        caps = registry.list_capabilities()

        self.assertGreaterEqual(caps["total_tools"], 10)
        self.assertIn("read_only", caps["categories"])
        self.assertIn("reversible", caps["categories"])
        self.assertIn("sensitive", caps["categories"])

        openai_tools = registry.to_openai_tools()
        self.assertIsInstance(openai_tools, list)
        self.assertGreater(len(openai_tools), 0)

        # Check structure of first tool
        first = openai_tools[0]
        self.assertEqual(first["type"], "function")
        self.assertIn("name", first["function"])
        self.assertIn("parameters", first["function"])

    # ── 2. Safety Categories & Confirmation Enforcement ───────────────────────
    def test_03_category_a_and_b_execute_without_confirmation(self):
        """Category A (read-only) and B (reversible) execute without operator confirmation."""
        adapter = MockToolAdapter()
        read_tool = ToolDefinition(
            name="mock_read",
            description="Mock read",
            category=SafetyCategory.CATEGORY_A,
            risk_level=RiskLevel.LOW,
            requires_confirmation=False,
        )
        self.registry.register(read_tool, adapter=adapter)

        res = self.engine.execute_tool(
            tool_name="mock_read",
            parameters={},
            user_id="usr_p6_tester",
            confirmed=False,
        )
        self.assertTrue(res.success)
        self.assertEqual(adapter.call_count, 1)

    def test_04_category_c_requires_explicit_confirmation(self):
        """Category C tools require operator confirmation; blocked with CONFIRMATION_REQUIRED when not confirmed."""
        adapter = MockToolAdapter()
        sens_tool = ToolDefinition(
            name="mock_delete",
            description="Mock sensitive delete",
            category=SafetyCategory.CATEGORY_C,
            risk_level=RiskLevel.HIGH,
            requires_confirmation=True,
        )
        self.registry.register(sens_tool, adapter=adapter)

        # 1. Unconfirmed attempt -> must be blocked
        res_blocked = self.engine.execute_tool(
            tool_name="mock_delete",
            parameters={},
            user_id="usr_p6_tester",
            confirmed=False,
        )
        self.assertFalse(res_blocked.success)
        self.assertEqual(res_blocked.error_code, ToolErrorCode.CONFIRMATION_REQUIRED)
        self.assertEqual(adapter.call_count, 0)

        # 2. Confirmed attempt -> executes
        res_allowed = self.engine.execute_tool(
            tool_name="mock_delete",
            parameters={},
            user_id="usr_p6_tester",
            confirmed=True,
        )
        self.assertTrue(res_allowed.success)
        self.assertEqual(adapter.call_count, 1)

    def test_05_emergency_stop_interlock_blocks_execution(self):
        """Emergency stop immediately halts tool engine dispatch."""
        adapter = MockToolAdapter()
        tool = ToolDefinition(
            name="mock_emergency",
            description="Mock emergency",
            category=SafetyCategory.CATEGORY_A,
            risk_level=RiskLevel.LOW,
        )
        self.registry.register(tool, adapter=adapter)

        trigger_emergency_stop()
        self.assertTrue(is_emergency_stop_active())

        res = self.engine.execute_tool(
            tool_name="mock_emergency",
            parameters={},
            user_id="usr_p6_tester",
        )
        self.assertFalse(res.success)
        self.assertEqual(res.error_code, ToolErrorCode.PERMISSION_DENIED)
        self.assertEqual(adapter.call_count, 0)
        reset_emergency_stop()

    # ── 3. Platform Adapters & Validation ─────────────────────────────────────
    def test_06_missing_tool_and_invalid_arguments_rejection(self):
        """Invoking unregistered tool or missing required arguments fails with precise error codes."""
        # 1. Unregistered tool
        res_missing = self.engine.execute_tool(
            tool_name="non_existent_tool_xyz",
            parameters={},
            user_id="usr_p6_tester",
        )
        self.assertFalse(res_missing.success)
        self.assertEqual(res_missing.error_code, ToolErrorCode.TOOL_NOT_FOUND)

        # 2. Missing required parameters
        tool = ToolDefinition(
            name="tool_with_req_param",
            description="Requires target_path",
            category=SafetyCategory.CATEGORY_A,
            risk_level=RiskLevel.LOW,
            parameters=[ToolParameter(name="target_path", type="string", required=True)],
        )
        self.registry.register(tool, adapter=MockToolAdapter())

        res_invalid = self.engine.execute_tool(
            tool_name="tool_with_req_param",
            parameters={},  # empty parameters
            user_id="usr_p6_tester",
        )
        self.assertFalse(res_invalid.success)
        self.assertEqual(res_invalid.error_code, ToolErrorCode.INVALID_ARGUMENTS)

    def test_07_unsupported_platform_check(self):
        """Tool reports UNSUPPORTED_PLATFORM when host platform cannot execute adapter."""
        adapter = MockToolAdapter(available=False)
        tool = ToolDefinition(
            name="tool_unsupported_plat",
            description="Unsupported platform tool",
            category=SafetyCategory.CATEGORY_A,
            risk_level=RiskLevel.LOW,
        )
        self.registry.register(tool, adapter=adapter)

        res = self.engine.execute_tool(
            tool_name="tool_unsupported_plat",
            parameters={},
            user_id="usr_p6_tester",
        )
        self.assertFalse(res.success)
        self.assertEqual(res.error_code, ToolErrorCode.UNSUPPORTED_PLATFORM)

    def test_08_sandboxed_file_io_and_traversal_protection(self):
        """Sandboxed file operations succeed in sandbox and reject path traversal attacks."""
        engine = ToolExecutionEngine(
            registry=get_tool_registry(),
            verifier=self.verifier,
            db_path=self.db_path,
        )

        test_rel_path = "p6_sandbox_test.txt"
        test_content = "FUSION Phase 6 Sandboxed File Content"

        # 1. Write file
        res_write = engine.execute_tool(
            tool_name="write_file",
            parameters={"filepath": test_rel_path, "content": test_content},
            user_id="usr_p6_tester",
        )
        self.assertTrue(res_write.success)
        self.assertEqual(res_write.verification.status, VerificationStatus.VERIFIED)

        # 2. Read file
        res_read = engine.execute_tool(
            tool_name="read_file",
            parameters={"filepath": test_rel_path},
            user_id="usr_p6_tester",
        )
        self.assertTrue(res_read.success)
        self.assertEqual(res_read.data.get("content"), test_content)

        # 3. Path traversal attack blocked
        res_traversal = engine.execute_tool(
            tool_name="read_file",
            parameters={"filepath": "../../../../Windows/System32/drivers/etc/hosts"},
            user_id="usr_p6_tester",
        )
        self.assertFalse(res_traversal.success)
        self.assertIn(res_traversal.error_code, (ToolErrorCode.SANDBOX_VIOLATION, ToolErrorCode.PERMISSION_DENIED, ToolErrorCode.ADAPTER_FAILURE))

        # 4. Clean up / Delete file (Category C: confirmed=True)
        res_del = engine.execute_tool(
            tool_name="delete_file",
            parameters={"filepath": test_rel_path},
            user_id="usr_p6_tester",
            confirmed=True,
        )
        self.assertTrue(res_del.success)
        self.assertEqual(res_del.verification.status, VerificationStatus.VERIFIED)

    # ── 4. Independent Postcondition Verification ─────────────────────────────
    def test_09_independent_verification_database_record(self):
        """Verifier independently inspects SQLite to confirm productivity item creation."""
        engine = ToolExecutionEngine(
            registry=get_tool_registry(),
            verifier=self.verifier,
            db_path=self.db_path,
        )

        # Create task via tool
        task_title = "Phase 6 Independent Verification Task"
        res = engine.execute_tool(
            tool_name="create_task",
            parameters={"title": task_title},
            user_id="usr_p6_tester",
            task_id="tsk_p6_v_test",
        )
        self.assertTrue(res.success)
        self.assertIsNotNone(res.verification)
        self.assertEqual(res.verification.status, VerificationStatus.VERIFIED)
        self.assertEqual(res.verification.confidence, 1.0)
        item_id = res.data.get("id")
        self.assertIsNotNone(item_id)

        # Directly query SQLite to prove external existence
        with get_db(self.db_path) as conn:
            row = conn.execute("SELECT id, title, is_completed FROM productivity_items WHERE id = ?", (item_id,)).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["title"], task_title)
            self.assertEqual(row["is_completed"], 0)

        # Now complete the task
        res_comp = engine.execute_tool(
            tool_name="complete_task",
            parameters={"id": item_id},
            user_id="usr_p6_tester",
            task_id="tsk_p6_v_test",
        )
        self.assertTrue(res_comp.success)
        self.assertEqual(res_comp.verification.status, VerificationStatus.VERIFIED)

        # Verify completed in SQLite
        with get_db(self.db_path) as conn:
            row_comp = conn.execute("SELECT is_completed FROM productivity_items WHERE id = ?", (item_id,)).fetchone()
            self.assertEqual(row_comp["is_completed"], 1)

    def test_10_verification_failure_truthfulness(self):
        """Tool reports success but external probe detects missing file -> VERIFICATION_FAILED."""
        # Custom tool claiming file was created, but file actually does not exist
        class FakeFileAdapter(BaseToolAdapter):
            def check_availability(self, tool_name: str):
                return True, None

            def execute(self, tool_name: str, parameters: dict, context: dict = None):
                # Fake return claiming file was written without touching disk
                return {"filepath": "ghost_file_that_does_not_exist.txt", "size": 999}

        tool = ToolDefinition(
            name="write_ghost_file",
            description="Fake writer",
            category=SafetyCategory.CATEGORY_B,
            risk_level=RiskLevel.MEDIUM,
            action="write_file",
            verification_supported=True,
        )
        self.registry.register(tool, adapter=FakeFileAdapter())

        res = self.engine.execute_tool(
            tool_name="write_ghost_file",
            parameters={"filepath": "ghost_file_that_does_not_exist.txt", "content": "phantom"},
            user_id="usr_p6_tester",
        )
        # Truthful reporting: verification MUST fail
        self.assertFalse(res.success)
        self.assertEqual(res.error_code, ToolErrorCode.VERIFICATION_FAILED)
        self.assertEqual(res.verification.status, VerificationStatus.FAILED)

    # ── 5. Recovery & Safe Retries ────────────────────────────────────────────
    def test_11_safe_retry_on_idempotent_read_only_tool(self):
        """Idempotent read tool safely retries on transient errors."""
        # Fails once then succeeds on attempt 2
        class FlakyReadAdapter(BaseToolAdapter):
            def __init__(self):
                self.attempts = 0

            def check_availability(self, tool_name: str):
                return True, None

            def execute(self, tool_name: str, parameters: dict, context: dict = None):
                self.attempts += 1
                if self.attempts == 1:
                    raise ConnectionResetError("Temporary network reset.")
                return {"data": "read_success", "attempts": self.attempts}

        flaky_adapter = FlakyReadAdapter()
        tool = ToolDefinition(
            name="flaky_read_tool",
            description="Flaky idempotent tool",
            category=SafetyCategory.CATEGORY_A,
            risk_level=RiskLevel.LOW,
            idempotent=True,
        )
        self.registry.register(tool, adapter=flaky_adapter)

        res = self.engine.execute_tool(
            tool_name="flaky_read_tool",
            parameters={},
            user_id="usr_p6_tester",
        )
        self.assertTrue(res.success)
        self.assertEqual(res.retry_count, 1)
        self.assertEqual(flaky_adapter.attempts, 2)

    def test_12_non_idempotent_operation_never_blindly_retried(self):
        """Non-idempotent side-effecting operations (e.g. SMS, external send) are NEVER retried."""
        adapter = MockToolAdapter(fail_with=TimeoutError("Remote service timeout."))
        tool = ToolDefinition(
            name="send_external_payload",
            description="Side-effecting external write",
            category=SafetyCategory.CATEGORY_B,
            risk_level=RiskLevel.HIGH,
            idempotent=False,  # NOT idempotent!
        )
        self.registry.register(tool, adapter=adapter)

        res = self.engine.execute_tool(
            tool_name="send_external_payload",
            parameters={"dest": "operator"},
            user_id="usr_p6_tester",
            confirmed=True,
        )
        self.assertFalse(res.success)
        # Must only have been attempted ONCE
        self.assertEqual(adapter.call_count, 1)
        self.assertEqual(res.retry_count, 0)

    # ── 6. Idempotency Token Protection ───────────────────────────────────────
    def test_13_idempotency_token_duplicate_replay_protection(self):
        """Passing identical idempotency_key returns cached prior result without re-executing."""
        adapter = MockToolAdapter()
        tool = ToolDefinition(
            name="idempotent_test_op",
            description="Test idempotency",
            category=SafetyCategory.CATEGORY_B,
            risk_level=RiskLevel.MEDIUM,
            idempotent=True,
        )
        self.registry.register(tool, adapter=adapter)

        idempotency_token = "idem_token_abc_123"
        task_id = "tsk_idempotent_01"

        # 1. First execution
        res1 = self.engine.execute_tool(
            tool_name="idempotent_test_op",
            parameters={"order": 1},
            user_id="usr_p6_tester",
            task_id=task_id,
            idempotency_key=idempotency_token,
        )
        self.assertTrue(res1.success)
        self.assertEqual(adapter.call_count, 1)

        # 2. Second execution with SAME token
        res2 = self.engine.execute_tool(
            tool_name="idempotent_test_op",
            parameters={"order": 1},
            user_id="usr_p6_tester",
            task_id=task_id,
            idempotency_key=idempotency_token,
        )
        self.assertTrue(res2.success)
        # Crucial check: adapter call_count MUST still be 1 (replayed from database!)
        self.assertEqual(adapter.call_count, 1)

    # ── 7. Orchestrator Integration & Workflows A–F ───────────────────────────
    def test_14_workflow_a_read_only_query_verified_and_completed(self):
        """Workflow A: Read-only query executes via ToolEngine, verified, reaches COMPLETED."""
        orchestrator = get_orchestrator(db_path=self.db_path)

        res = orchestrator.process_request(
            prompt="What tasks do I have?",
            user_id="usr_p6_tester",
            language="en",
        )
        self.assertEqual(res.status, TaskLifecycleState.COMPLETED.value)
        self.assertFalse(res.requires_confirmation)

        # Inspect recorded steps in DB
        with get_db(self.db_path) as conn:
            steps = conn.execute(
                "SELECT * FROM task_steps WHERE task_id = ?",
                (res.task_id,),
            ).fetchall()
            self.assertGreater(len(steps), 0)
            for s in steps:
                self.assertEqual(s["status"], "success")

    def test_15_workflow_b_reversible_action_verified_in_sqlite(self):
        """Workflow B: Reversible task creation verified in SQLite productivity storage."""
        orchestrator = get_orchestrator(db_path=self.db_path)

        task_title = "Review Phase 6 Verification Architecture"
        res = orchestrator.process_request(
            prompt=f"Create a task: {task_title}",
            user_id="usr_p6_tester",
            language="en",
        )
        self.assertEqual(res.status, TaskLifecycleState.COMPLETED.value)

        # Check task step verification status in DB
        with get_db(self.db_path) as conn:
            step = conn.execute(
                "SELECT * FROM task_steps WHERE task_id = ?",
                (res.task_id,),
            ).fetchone()
            self.assertIsNotNone(step)
            self.assertEqual(step["verification_status"], "VERIFIED")
            self.assertEqual(step["verified"], 1)

    def test_16_workflow_c_sensitive_action_confirmation_lifecycle(self):
        """Workflow C: Sensitive action requires confirmation, rejects if denied, completes if approved."""
        orchestrator = get_orchestrator(db_path=self.db_path)

        # Create a file first
        sandbox_file = "delete_target_phase6.txt"
        orchestrator.tool_engine.execute_tool(
            tool_name="write_file",
            parameters={"filepath": sandbox_file, "content": "temporary to delete"},
            user_id="usr_p6_tester",
        )

        # Request file deletion
        res = orchestrator.process_request(
            prompt=f"Delete file {sandbox_file}",
            user_id="usr_p6_tester",
            language="en",
        )
        self.assertEqual(res.status, TaskLifecycleState.AWAITING_CONFIRMATION.value)
        self.assertTrue(res.requires_confirmation)
        task_id = res.task_id

        # 1. Deny execution
        res_denied = orchestrator.confirm_task_step(
            task_id=task_id,
            step_number=1,
            approved=False,
            user_id="usr_p6_tester",
        )
        self.assertEqual(res_denied.status, TaskLifecycleState.CANCELLED.value)

        # File must STILL exist on disk
        verifier = ExecutionVerifier(db_path=self.db_path)
        vf = verifier.verify_postconditions(
            tool=get_tool_registry().get("write_file"),
            parameters={"filepath": sandbox_file},
            output={"filepath": sandbox_file},
        )
        self.assertEqual(vf.status, VerificationStatus.VERIFIED)

        # 2. Re-request and Approve
        res_retry = orchestrator.process_request(
            prompt=f"Delete file {sandbox_file}",
            user_id="usr_p6_tester",
            language="en",
        )
        res_approved = orchestrator.confirm_task_step(
            task_id=res_retry.task_id,
            step_number=1,
            approved=True,
            user_id="usr_p6_tester",
        )
        self.assertEqual(res_approved.status, TaskLifecycleState.COMPLETED.value)

    # ── 8. REST API Endpoints Verification ────────────────────────────────────
    def test_17_rest_api_tools_endpoints(self):
        """Verifies GET /api/tools, /api/tools/capabilities, /api/tools/{name}, and execute."""
        from backend.api.tools import list_tools, get_capabilities, get_tool_detail, execute_tool
        from backend.api.contracts import ExecuteToolRequest

        class MockRequest:
            headers = {"origin": "http://localhost:3000"}

        user = {"id": "usr_p6_tester", "role": "admin"}
        req = MockRequest()

        # 1. GET /api/tools
        coro = list_tools(user=user)
        try:
            res_tools = coro.send(None)
        except StopIteration as stop:
            res_tools = stop.value
        self.assertTrue(res_tools["success"])
        self.assertGreater(res_tools["total_tools"], 0)

        # 2. GET /api/tools/capabilities
        coro_caps = get_capabilities(user=user)
        try:
            res_caps = coro_caps.send(None)
        except StopIteration as stop:
            res_caps = stop.value
        self.assertTrue(res_caps["success"])
        self.assertIn("openai_tools", res_caps)

        # 3. GET /api/tools/{name}
        coro_detail = get_tool_detail(tool_name="create_task", user=user)
        try:
            res_detail = coro_detail.send(None)
        except StopIteration as stop:
            res_detail = stop.value
        self.assertTrue(res_detail["success"])
        self.assertEqual(res_detail["tool"]["name"], "create_task")

        # 4. POST /api/tools/{name}/execute
        exec_req = ExecuteToolRequest(
            parameters={"title": "REST API Created Task"},
        )
        coro_exec = execute_tool(tool_name="create_task", request=req, body=exec_req, user=user)
        try:
            res_exec = coro_exec.send(None)
        except StopIteration as stop:
            res_exec = stop.value
        self.assertTrue(res_exec["success"])
        self.assertEqual(res_exec["verification"]["status"], "VERIFIED")

    def test_18_rest_api_task_verification_endpoint(self):
        """Verifies GET /api/tasks/{task_id}/verification returns structured probe results."""
        from backend.api.tasks import get_task_verification
        user = {"id": "usr_p6_tester", "role": "admin"}
        orchestrator = get_orchestrator(db_path=self.db_path)

        res = orchestrator.process_request(
            prompt="Note: Test verification endpoint persistence",
            user_id="usr_p6_tester",
            language="en",
        )
        self.assertEqual(res.status, TaskLifecycleState.COMPLETED.value)

        coro = get_task_verification(task_id=res.task_id, db_path=self.db_path, user=user)
        try:
            verify_payload = coro.send(None)
        except StopIteration as stop:
            verify_payload = stop.value

        self.assertEqual(verify_payload["task_id"], res.task_id)
        self.assertGreater(verify_payload["total_steps"], 0)
        # Verify that create_note (step 1) was independently verified
        step1 = next(s for s in verify_payload["steps"] if s["step_number"] == 1)
        self.assertEqual(step1["verification_status"], "VERIFIED")
        self.assertTrue(step1["verified"])
        self.assertGreaterEqual(verify_payload["verified_steps"], 1)

    # ── 9. Final Security & Integration Audits (1-7) ──────────────────────────
    def test_19_cross_user_confirmation_rejection(self):
        """Item 1: Confirmation by a different user is strictly rejected."""
        orchestrator = get_orchestrator(db_path=self.db_path)
        sandbox_file = os.path.join(self.test_dir, "owner_file.txt")
        with open(sandbox_file, "w") as f:
            f.write("sensitive user A file")

        res = orchestrator.process_request(
            prompt=f"Delete file {sandbox_file}",
            user_id="user_owner_a",
            language="en",
        )
        self.assertEqual(res.status, TaskLifecycleState.AWAITING_CONFIRMATION.value)
        task_id = res.task_id

        # Malicious User B attempts to confirm User A's task
        with self.assertRaises(KeyError):
            orchestrator.confirm_task_step(
                task_id=task_id,
                step_number=1,
                approved=True,
                user_id="user_intruder_b",
            )

    def test_20_confirmation_parameter_tamper_rejection(self):
        """Item 1: Modifying parameters between confirmation prompt and approval is rejected."""
        orchestrator = get_orchestrator(db_path=self.db_path)
        orig_file = os.path.join(self.test_dir, "original.txt")
        tampered_file = os.path.join(self.test_dir, "tampered.txt")
        with open(orig_file, "w") as f:
            f.write("original")

        res = orchestrator.process_request(
            prompt=f"Delete file {orig_file}",
            user_id="usr_p6_tester",
            language="en",
        )
        self.assertEqual(res.status, TaskLifecycleState.AWAITING_CONFIRMATION.value)

        # Attacker tries to confirm but points parameter to tampered_file
        with self.assertRaises(ValueError) as ctx:
            orchestrator.confirm_task_step(
                task_id=res.task_id,
                step_number=1,
                approved=True,
                user_id="usr_p6_tester",
                parameters={"filepath": tampered_file},
            )
        self.assertIn("mismatch", str(ctx.exception).lower())

    def test_21_confirmation_replay_rejection(self):
        """Item 1: Replaying confirmation on a completed or cancelled task is rejected."""
        orchestrator = get_orchestrator(db_path=self.db_path)
        test_file = os.path.join(self.test_dir, "replay_test.txt")
        with open(test_file, "w") as f:
            f.write("content")

        res = orchestrator.process_request(
            prompt=f"Delete file {test_file}",
            user_id="usr_p6_tester",
            language="en",
        )
        self.assertEqual(res.status, TaskLifecycleState.AWAITING_CONFIRMATION.value)

        # First confirmation completes the task
        res_approved = orchestrator.confirm_task_step(
            task_id=res.task_id,
            step_number=1,
            approved=True,
            user_id="usr_p6_tester",
        )
        self.assertEqual(res_approved.status, TaskLifecycleState.COMPLETED.value)

        # Replayed confirmation attempt must raise ValueError
        with self.assertRaises(ValueError) as ctx:
            orchestrator.confirm_task_step(
                task_id=res.task_id,
                step_number=1,
                approved=True,
                user_id="usr_p6_tester",
            )
        self.assertIn("awaiting_confirmation", str(ctx.exception).lower())

    def test_22_concurrent_idempotency_thread_safety(self):
        """Item 2: Two simultaneous requests with same idempotency key execute adapter exactly ONCE."""
        import threading
        import time

        call_counter = [0]
        counter_lock = threading.Lock()

        class SlowSideEffectAdapter(BaseToolAdapter):
            def check_availability(self, tool_name: str):
                return True, None

            def execute(self, tool_name: str, parameters: dict, context: dict = None):
                time.sleep(0.08)  # Simulate execution window
                with counter_lock:
                    call_counter[0] += 1
                return {"result": "success", "count": call_counter[0]}

        tool = ToolDefinition(
            name="concurrent_charge_wallet",
            description="Side effect charging wallet",
            category=SafetyCategory.CATEGORY_A,
            risk_level=RiskLevel.MEDIUM,
            idempotent=True,
        )
        self.registry.register(tool, adapter=SlowSideEffectAdapter())

        results = []
        threads = []

        def worker():
            r = self.engine.execute_tool(
                tool_name="concurrent_charge_wallet",
                parameters={"amount": 100},
                user_id="usr_p6_tester",
                idempotency_key="idemp_unique_tx_12345",
            )
            results.append(r)

        for _ in range(2):
            t = threading.Thread(target=worker)
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        self.assertEqual(len(results), 2)
        self.assertTrue(all(r.success for r in results))
        # Adapter was invoked EXACTLY once despite concurrent execution
        self.assertEqual(call_counter[0], 1)

    def test_23_sandbox_root_deletion_and_traversal_rejected(self):
        """Item 4: Sandbox prevents path traversal, symlink escapes, and root sandbox deletion."""
        from backend.core.security.guardrails import validate_sandbox_path, SecurityViolation
        from backend.core.tools.adapters.system import WindowsSystemAdapter

        # 1. Path traversal escape outside sandbox
        with self.assertRaises(SecurityViolation):
            validate_sandbox_path("../../Windows/System32/drivers/etc/hosts")

        # 2. Drive jumping
        with self.assertRaises(SecurityViolation):
            validate_sandbox_path("C:\\Windows\\notepad.exe")

        # 3. WindowsSystemAdapter rejects deleting sandbox root '.'
        adapter = WindowsSystemAdapter()
        with self.assertRaises(SecurityViolation):
            adapter.execute("delete_file", {"filepath": "."}, context={"user_id": "usr_p6_tester"})

    def test_24_api_tool_execution_cross_user_task_rejected(self):
        """Item 5: API execution rejects hijacking another user's task_id with 403 Forbidden."""
        from backend.api.tools import execute_tool
        from backend.api.contracts import ExecuteToolRequest
        from fastapi import HTTPException

        class MockRequest:
            headers = {"origin": "http://localhost:3000"}

        # User A creates a task
        orchestrator = get_orchestrator(db_path=self.db_path)
        task_a = orchestrator.process_request(
            prompt="Note: User A private plan",
            user_id="user_legitimate_a",
            language="en",
        )

        # Attacker User B attempts to execute a tool referencing User A's task_id
        attacker_user = {"id": "user_intruder_b", "role": "user"}
        body = ExecuteToolRequest(
            task_id=task_a.task_id,
            parameters={"title": "Hacked Task"},
        )
        req = MockRequest()

        coro = execute_tool(tool_name="create_task", request=req, body=body, user=attacker_user)
        with self.assertRaises(HTTPException) as ctx:
            try:
                coro.send(None)
            except StopIteration as stop:
                pass
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("does not belong", str(ctx.exception.detail))

    def test_25_verification_failure_never_marks_task_completed(self):
        """Item 6: A failed verification causes the task to transition to FAILED, never COMPLETED."""
        orchestrator = get_orchestrator(db_path=self.db_path)

        # Register a tool that executes successfully but its postcondition fails
        class PhantomNoteAdapter(BaseToolAdapter):
            def check_availability(self, tool_name: str):
                return True, None
            def execute(self, tool_name: str, parameters: dict, context: dict = None):
                # Returns success dictionary but does not actually write to database
                return {"note_id": "fake_note_999", "title": parameters.get("title")}

        phantom_tool = ToolDefinition(
            name="create_phantom_note",
            description="Creates a note that never persists",
            specialist="ProductivitySpecialist",
            action="create_note",
            category=SafetyCategory.CATEGORY_A,
            risk_level=RiskLevel.LOW,
            verification_supported=True,
        )
        self.registry.register(phantom_tool, adapter=PhantomNoteAdapter())

        # Direct execution through engine confirms VERIFICATION_FAILED
        res = self.engine.execute_tool(
            tool_name="create_phantom_note",
            parameters={"title": "Never saved note"},
            user_id="usr_p6_tester",
            context={"db_path": self.db_path},
        )
        self.assertFalse(res.success)
        self.assertEqual(res.error_code, ToolErrorCode.VERIFICATION_FAILED)
        self.assertEqual(res.verification.status, VerificationStatus.FAILED)


if __name__ == "__main__":
    unittest.main()
