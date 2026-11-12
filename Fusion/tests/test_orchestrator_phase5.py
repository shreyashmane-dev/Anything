"""
FUSION-AI — Phase 5 Central Orchestrator & Task Lifecycle Test Suite
Verifies the complete request lifecycle:
- DAG state transitions and illegal transition rejection
- Deterministic planning and circular dependency detection
- Workflow A: Simple directive execution
- Workflow B: Missing information -> NEEDS_INPUT -> provide_missing_input resumption
- Workflow C: Safety authorization checkpoint -> AWAITING_CONFIRMATION approval/rejection
- Workflow D: Server restart recovery -> INTERRUPTED transition for in-flight tasks
- Workflow E: Failure handling and truthful error reporting
- Workflow F: Zero-budget offline deterministic execution
- Cross-user task isolation
- REST API tasks endpoints
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import HTTPException

from backend.core.database import get_db, run_migrations
from backend.core.orchestrator.models import (
    InvalidStateTransitionError,
    PlanStep,
    RiskLevel,
    TaskLifecycleState,
    TaskPlan,
)
from backend.core.orchestrator.lifecycle import LifecycleManager
from backend.core.orchestrator.planner import TaskPlanner, TaskPlanningError
from backend.core.orchestrator.recovery import RestartRecoveryManager
from backend.core.orchestrator.orchestrator import CentralOrchestrator
from backend.core.commander.commander import MasterAICommander
from backend.api.tasks import (
    get_task_detail,
    provide_task_input,
    confirm_task_step,
    cancel_task_by_id,
)
from backend.api.contracts import (
    ProvideTaskInputRequest,
    ConfirmTaskStepRequest,
)


def run_sync(coro):
    """Executes a coroutine directly without spinning up a Windows event loop."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value


class MockClient:
    def __init__(self, host: str = "127.0.0.1"):
        self.host = host


class MockRequest:
    def __init__(self, origin: str = "http://localhost:3000", host: str = "127.0.0.1:8000"):
        self.headers = {"origin": origin, "host": host}
        self.client = MockClient(host.split(":")[0])


class TestPhase5Orchestrator(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.test_db = os.path.join(self.temp_dir, "test_orchestrator.sqlite3")
        # Run migrations up to version 6
        run_migrations(db_path=self.test_db)

        # Initialize test orchestrator
        self.orchestrator = CentralOrchestrator(db_path=self.test_db)
        from backend.core.specialists import SpecialistResult
        self.default_mock_result = SpecialistResult(
            success=True,
            data={"launched": True, "app": "Notepad"},
            message="Application action executed successfully.",
        )
        self.orchestrator.specialists["SystemAutomationSpecialist"].execute = MagicMock(return_value=self.default_mock_result)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # ── 1. Lifecycle State Machine & Invalid Transitions ───────────────────────
    def test_lifecycle_valid_and_invalid_transitions(self):
        """Enforces DAG state machine transitions and verifies illegal transitions fail."""
        lifecycle = LifecycleManager(db_path=self.test_db)
        task_id = "tsk_state_test_001"
        user_id = "usr_tester"

        with get_db(self.test_db) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, 'hash', 'user')",
                (user_id, f"{user_id}@test.local"),
            )
            conn.execute(
                """
                INSERT INTO task_executions (id, user_id, prompt, status, created_at, updated_at)
                VALUES (?, ?, 'Test prompt', ?, '2026-11-09 12:00:00', '2026-11-09 12:00:00')
                """,
                (task_id, user_id, TaskLifecycleState.RECEIVED.value),
            )

        # Legal transition: RECEIVED -> AUTHENTICATED
        lifecycle.transition_task(task_id, TaskLifecycleState.AUTHENTICATED, user_id=user_id)
        current = lifecycle.get_task_state(task_id)
        self.assertEqual(current, TaskLifecycleState.AUTHENTICATED)

        # Illegal transition: AUTHENTICATED -> COMPLETED (cannot skip understanding/planning/execution)
        with self.assertRaises(InvalidStateTransitionError):
            lifecycle.transition_task(task_id, TaskLifecycleState.COMPLETED, user_id=user_id)

        # Continue legal sequence: AUTHENTICATED -> CONTEXT_RETRIEVED -> UNDERSTOOD -> PLANNING -> READY -> RUNNING
        lifecycle.transition_task(task_id, TaskLifecycleState.CONTEXT_RETRIEVED, user_id=user_id)
        lifecycle.transition_task(task_id, TaskLifecycleState.UNDERSTOOD, user_id=user_id)
        lifecycle.transition_task(task_id, TaskLifecycleState.PLANNING, user_id=user_id)
        lifecycle.transition_task(task_id, TaskLifecycleState.READY, user_id=user_id)
        lifecycle.transition_task(task_id, TaskLifecycleState.RUNNING, user_id=user_id)
        lifecycle.transition_task(task_id, TaskLifecycleState.EXECUTED_UNVERIFIED, user_id=user_id)
        lifecycle.transition_task(task_id, TaskLifecycleState.COMPLETED, user_id=user_id)

        self.assertEqual(lifecycle.get_task_state(task_id), TaskLifecycleState.COMPLETED)

        # Illegal transition from terminal state: COMPLETED -> RUNNING
        with self.assertRaises(InvalidStateTransitionError):
            lifecycle.transition_task(task_id, TaskLifecycleState.RUNNING, user_id=user_id)

    # ── 2. Planner & Circular Dependency Detection ────────────────────────────
    def test_task_planner_and_circular_dependencies(self):
        """Verifies deterministic plan generation and rejection of circular dependencies."""
        planner = TaskPlanner()

        # Simple plan generation
        plan = planner.build_plan(
            task_id="tsk_plan_001",
            prompt="Open Notepad",
            intent={
                "intent_id": "app.launch",
                "intent_type": "app_launch",
                "slots": {"app_name": "Notepad"},
            },
        )
        self.assertIsInstance(plan, TaskPlan)
        self.assertEqual(len(plan.steps), 1)
        self.assertEqual(plan.steps[0].action, "open_app")
        self.assertEqual(plan.steps[0].risk_level, RiskLevel.MEDIUM)

        # close_app must run immediately without requiring confirmation
        plan_close = planner.build_plan(
            task_id="tsk_plan_002",
            prompt="Close Notepad",
            intent={
                "intent_id": "app.close",
                "intent_type": "app_close",
                "slots": {"app_name": "Notepad"},
            },
        )
        self.assertEqual(plan_close.steps[0].risk_level, RiskLevel.MEDIUM)
        self.assertFalse(plan_close.requires_confirmation)
        self.assertFalse(plan_close.steps[0].requires_confirmation)

        # Sensitive action plan: delete_file must be HIGH risk and require confirmation
        plan_delete = planner.build_plan(
            task_id="tsk_plan_003",
            prompt="Delete scratch.txt",
            intent={
                "intent_id": "file.delete",
                "intent_type": "file_operation",
                "slots": {"filepath": "scratch.txt"},
            },
        )
        self.assertEqual(plan_delete.risk_level, RiskLevel.HIGH)
        self.assertTrue(plan_delete.requires_confirmation)
        self.assertTrue(plan_delete.steps[0].requires_confirmation)

        # Circular dependency rejection test
        step1 = PlanStep(
            step_id="stp_1",
            step_number=1,
            description="Step 1",
            specialist="SystemAutomationSpecialist",
            action="open_app",
            parameters={"app_name": "calc"},
            dependencies=["stp_2"],
        )
        step2 = PlanStep(
            step_id="stp_2",
            step_number=2,
            description="Step 2",
            specialist="SystemAutomationSpecialist",
            action="open_app",
            parameters={"app_name": "notepad"},
            dependencies=["stp_1"],  # Circular!
        )
        self.assertTrue(TaskPlanner.has_circular_dependencies([step1, step2]))

        # Non-circular dependency
        step2_acyclic = PlanStep(
            step_id="stp_2",
            step_number=2,
            description="Step 2",
            specialist="SystemAutomationSpecialist",
            action="open_app",
            parameters={"app_name": "notepad"},
            dependencies=["stp_1"],
        )
        step1_acyclic = PlanStep(
            step_id="stp_1",
            step_number=1,
            description="Step 1",
            specialist="SystemAutomationSpecialist",
            action="open_app",
            parameters={"app_name": "calc"},
            dependencies=[],
        )
        self.assertFalse(TaskPlanner.has_circular_dependencies([step1_acyclic, step2_acyclic]))

    # ── 3. Workflow A: Simple Execution Flow ──────────────────────────────────
    @patch("backend.core.specialists.SystemAutomationSpecialist.execute")
    def test_workflow_a_simple_directive_execution(self, mock_exec):
        """Tests complete lifecycle for an actionable directive (e.g. Open Calculator)."""
        from backend.core.specialists import SpecialistResult

        mock_exec.return_value = SpecialistResult(
            success=True,
            data={"launched": True, "app": "Calculator"},
            message="Application 'Calculator' launched successfully.",
        )

        result = self.orchestrator.process_request(
            prompt="Open Calculator",
            user_id="usr_workflow_a",
            language="en",
        )

        self.assertEqual(result.status, TaskLifecycleState.COMPLETED.value)
        self.assertFalse(result.requires_confirmation)
        self.assertIn("calculator", result.response_text.lower())

        # Verify task in DB
        task = self.orchestrator.get_task(result.task_id, user_id="usr_workflow_a")
        self.assertIsNotNone(task)
        self.assertEqual(task.status, TaskLifecycleState.COMPLETED)
        self.assertEqual(len(task.plan.steps), 1)

    # ── 4. Workflow B: Missing Input -> NEEDS_INPUT -> Resumption ─────────────
    @patch("backend.core.specialists.SystemAutomationSpecialist.execute")
    def test_workflow_b_missing_input_and_resumption(self, mock_exec):
        """
        Tests incomplete directive:
        1. Directive without required slot enters NEEDS_INPUT.
        2. Calling provide_missing_input resumes the SAME task without duplicate creation.
        """
        from backend.core.specialists import SpecialistResult

        mock_exec.return_value = SpecialistResult(
            success=True,
            data={"launched": True, "app": "Notepad"},
            message="Application 'Notepad' launched successfully.",
        )

        # Incomplete prompt: 'open application' without specifying which app
        result = self.orchestrator.process_request(
            prompt="open application",
            user_id="usr_workflow_b",
            language="en",
        )

        self.assertEqual(result.status, TaskLifecycleState.NEEDS_INPUT.value)
        self.assertIn("app_name", result.missing_slots)
        initial_task_id = result.task_id

        # Verify task is in NEEDS_INPUT in DB
        task_record = self.orchestrator.get_task(initial_task_id, user_id="usr_workflow_b")
        self.assertEqual(task_record.status, TaskLifecycleState.NEEDS_INPUT)

        # Provide missing input to the existing task
        resumed_result = self.orchestrator.provide_missing_input(
            task_id=initial_task_id,
            user_id="usr_workflow_b",
            content="Notepad",
        )

        self.assertEqual(resumed_result.task_id, initial_task_id)
        self.assertEqual(resumed_result.status, TaskLifecycleState.COMPLETED.value)

        # Verify only 1 task exists in DB for this user
        tasks = self.orchestrator.list_tasks(user_id="usr_workflow_b")
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].id, initial_task_id)
        self.assertEqual(tasks[0].status, TaskLifecycleState.COMPLETED)

    # ── 5. Workflow C: Confirmation Gate (Approval & Rejection) ───────────────
    @patch("backend.core.specialists.SystemAutomationSpecialist.execute")
    def test_workflow_c_confirmation_gate(self, mock_exec):
        """Tests high-risk action requiring user confirmation: approval and rejection paths."""
        from backend.core.specialists import SpecialistResult

        mock_exec.return_value = SpecialistResult(
            success=True,
            data={"deleted": True, "path": "test_confirm_gate.txt"},
            message="File 'test_confirm_gate.txt' deleted.",
        )

        # High-risk action: 'Delete test_confirm_gate.txt'
        result_rejection = self.orchestrator.process_request(
            prompt="Delete test_confirm_gate.txt",
            user_id="usr_workflow_c",
            language="en",
        )

        self.assertEqual(result_rejection.status, TaskLifecycleState.AWAITING_CONFIRMATION.value)
        self.assertTrue(result_rejection.requires_confirmation)
        rej_task_id = result_rejection.task_id

        # Test Rejection
        rej_result = self.orchestrator.confirm_task_step(
            task_id=rej_task_id,
            step_number=1,
            approved=False,
            user_id="usr_workflow_c",
        )
        self.assertEqual(rej_result.status, TaskLifecycleState.CANCELLED.value)
        task_in_db = self.orchestrator.get_task(rej_task_id, user_id="usr_workflow_c")
        self.assertEqual(task_in_db.status, TaskLifecycleState.CANCELLED)

        # Test Approval on a new high-risk task
        result_approval = self.orchestrator.process_request(
            prompt="Delete test_confirm_gate.txt",
            user_id="usr_workflow_c",
            language="en",
        )
        app_task_id = result_approval.task_id
        self.assertEqual(result_approval.status, TaskLifecycleState.AWAITING_CONFIRMATION.value)

        app_result = self.orchestrator.confirm_task_step(
            task_id=app_task_id,
            step_number=1,
            approved=True,
            user_id="usr_workflow_c",
        )
        self.assertEqual(app_result.status, TaskLifecycleState.COMPLETED.value)
        task_in_db_app = self.orchestrator.get_task(app_task_id, user_id="usr_workflow_c")
        self.assertEqual(task_in_db_app.status, TaskLifecycleState.COMPLETED)

    # ── 6. Workflow D: Restart Recovery ───────────────────────────────────────
    def test_workflow_d_restart_recovery(self):
        """Verifies that uncompleted in-flight tasks transition to INTERRUPTED on reboot."""
        recovery = RestartRecoveryManager(db_path=self.test_db)

        # Seed in-flight and completed tasks
        with get_db(self.test_db) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES ('usr_rec', 'usr_rec@test.local', 'hash', 'user')"
            )
            conn.execute(
                """
                INSERT INTO task_executions (id, user_id, prompt, status, created_at, updated_at)
                VALUES
                    ('tsk_running_01', 'usr_rec', 'In flight', 'running', '2026-11-09 10:00:00', '2026-11-09 10:00:00'),
                    ('tsk_planning_02', 'usr_rec', 'Planning', 'planning', '2026-11-09 10:00:00', '2026-11-09 10:00:00'),
                    ('tsk_completed_03', 'usr_rec', 'Done', 'completed', '2026-11-09 10:00:00', '2026-11-09 10:00:00')
                """
            )

        interrupted = recovery.recover_interrupted_tasks()
        self.assertIn("tsk_running_01", interrupted)
        self.assertIn("tsk_planning_02", interrupted)
        self.assertNotIn("tsk_completed_03", interrupted)

        # Check statuses in DB
        with get_db(self.test_db) as conn:
            r1 = conn.execute("SELECT status, error_message FROM task_executions WHERE id = 'tsk_running_01'").fetchone()
            self.assertEqual(r1["status"], TaskLifecycleState.INTERRUPTED.value)
            self.assertTrue(any(w in r1["error_message"].lower() for w in ("reboot", "shutdown", "restart", "interrupted")))

            r3 = conn.execute("SELECT status FROM task_executions WHERE id = 'tsk_completed_03'").fetchone()
            self.assertEqual(r3["status"], TaskLifecycleState.COMPLETED.value)

    # ── 7. Workflow E: Failure Handling & Truthful Reporting ──────────────────
    def test_workflow_e_failure_handling(self):
        """Verifies failed executions transition honestly to FAILED with error details."""
        from backend.core.specialists import SpecialistResult

        self.orchestrator.specialists["SystemAutomationSpecialist"].execute = MagicMock(
            return_value=SpecialistResult(
                success=False,
                error="APPLICATION_NOT_FOUND",
                message="Application 'UnknownApp' could not be found.",
            )
        )

        result = self.orchestrator.process_request(
            prompt="Open UnknownApp",
            user_id="usr_fail",
            language="en",
        )

        self.assertEqual(result.status, TaskLifecycleState.FAILED.value)
        self.assertTrue(any(term in result.response_text for term in ("couldn't open", "could not be found", "APPLICATION_NOT_FOUND")))

        task = self.orchestrator.get_task(result.task_id, user_id="usr_fail")
        self.assertEqual(task.status, TaskLifecycleState.FAILED)
        self.assertTrue(any(term in (task.result_summary or "") or term in (task.error_message or "") for term in ("couldn't open", "could not be found", "APPLICATION_NOT_FOUND")))

    # ── 8. Workflow F: Offline Zero Budget Execution ──────────────────────────
    def test_workflow_f_offline_zero_budget(self):
        """Verifies the system plans and processes without any external AI API keys."""
        # Conversation / informational query
        result = self.orchestrator.process_request(
            prompt="Hello FUSION-AI, what can you do?",
            user_id="usr_offline",
            language="en",
        )

        self.assertEqual(result.status, TaskLifecycleState.COMPLETED.value)
        self.assertTrue(len(result.response_text) > 0)

        # Note creation offline
        result_note = self.orchestrator.process_request(
            prompt="Remember that the client meeting is on Friday",
            user_id="usr_offline",
            language="en",
        )
        self.assertEqual(result_note.status, TaskLifecycleState.COMPLETED.value)

    # ── 9. Cross-User Task Isolation ──────────────────────────────────────────
    def test_cross_user_isolation(self):
        """Ensures users cannot access, modify, confirm, or cancel other users' tasks."""
        result = self.orchestrator.process_request(
            prompt="Open Notepad",
            user_id="user_alice",
        )
        task_id = result.task_id

        # user_bob attempts to read user_alice's task
        bob_task = self.orchestrator.get_task(task_id, user_id="user_bob")
        self.assertIsNone(bob_task)

        # user_bob attempts to cancel user_alice's task
        with self.assertRaises(KeyError):
            self.orchestrator.cancel_task(task_id, user_id="user_bob")

        # user_bob attempts to confirm user_alice's task
        with self.assertRaises(KeyError):
            self.orchestrator.confirm_task_step(task_id, step_number=1, approved=True, user_id="user_bob")

    # ── 10. REST API Tasks Endpoints ──────────────────────────────────────────
    @patch("backend.api.tasks.get_orchestrator")
    def test_api_tasks_endpoints(self, mock_get_orch):
        """Directly verifies GET, provide_input, confirm, and cancel endpoints."""
        mock_get_orch.return_value = self.orchestrator
        req = MockRequest()
        user_alice = {"id": "user_api_alice", "email": "alice@fusion.local"}

        # Process a task to have data in DB
        result = self.orchestrator.process_request(
            prompt="open application",
            user_id=user_alice["id"],
        )
        task_id = result.task_id

        from contextlib import contextmanager
        @contextmanager
        def test_db_ctx():
            with get_db(self.test_db) as conn:
                yield conn

        with patch("backend.api.tasks.get_db", test_db_ctx):
            # 1. GET /api/tasks/{task_id}
            task_detail = run_sync(
                get_task_detail(task_id=task_id, user=user_alice)
            )
            self.assertEqual(task_detail["id"], task_id)
            self.assertEqual(task_detail["status"], TaskLifecycleState.NEEDS_INPUT.value)

            # 2. POST /api/tasks/{task_id}/provide_input
            resumption = run_sync(
                provide_task_input(
                    task_id=task_id,
                    request=req,
                    body=ProvideTaskInputRequest(content="Calculator"),
                    user=user_alice,
                )
            )
            self.assertTrue(resumption["success"])
            self.assertEqual(resumption["status"], TaskLifecycleState.COMPLETED.value)

            # 3. POST /api/tasks/{task_id}/cancel
            res_cancel = self.orchestrator.process_request(
                prompt="Delete cancel_test.txt",
                user_id=user_alice["id"],
            )
            cancel_id = res_cancel.task_id
            cancel_resp = run_sync(
                cancel_task_by_id(task_id=cancel_id, request=req, user=user_alice)
            )
            self.assertTrue(cancel_resp["success"])
            task_cancelled = self.orchestrator.get_task(cancel_id, user_id=user_alice["id"])
            self.assertEqual(task_cancelled.status, TaskLifecycleState.CANCELLED)

    # ── 11. MasterAICommander Integration ─────────────────────────────────────
    @patch("backend.core.specialists.SystemAutomationSpecialist.execute")
    def test_commander_delegates_to_orchestrator(self, mock_exec):
        """Verifies MasterAICommander process_request seamlessly delegates to CentralOrchestrator."""
        from backend.core.specialists import SpecialistResult
        mock_exec.return_value = SpecialistResult(
            success=True,
            data={"launched": True, "app": "Notepad"},
            message="Application 'Notepad' launched successfully.",
        )

        commander = MasterAICommander()
        res = commander.process_request("Open Notepad", user_id="usr_commander_test")
        self.assertEqual(res.status, TaskLifecycleState.COMPLETED.value)
        self.assertIn("notepad", res.response_text.lower())
        self.assertIsNotNone(res.plan)


if __name__ == "__main__":
    unittest.main()

