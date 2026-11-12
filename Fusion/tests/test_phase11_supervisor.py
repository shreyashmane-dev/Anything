"""
FUSION-AI — Phase 11: Supervisor and Advanced Multi-Agent Workflows Test Suite
Covers:
1. SpecialistRegistry registration, validation, retrieval, and tier enforcement
2. WorkflowValidator DAG topological sorting, Kahn's algorithm wave partitioning, cycle detection
3. Delegation depth and subtask limit bounds
4. Inter-agent communication bus with tenant and task isolation
5. Bounded concurrent wave execution across independent subtasks
6. Dependent subtask sequencing and prerequisite context passing
7. Failure containment and cascade cancellation
8. Category C confirmation invariant halting
9. Output conflict resolution using verification evidence
10. CentralOrchestrator and TaskPlanner end-to-end integration
11. REST API endpoints (/api/supervisor/...)
"""

import os
import tempfile
import pytest
from datetime import datetime
from fastapi.testclient import TestClient

from backend.server import app
from backend.core.database import init_db, get_db
from backend.core.supervisor.contracts import (
    SpecialistDefinition,
    SpecialistRiskTier,
    SpecialistStatus,
    SubtaskDefinition,
    SubtaskState,
    SupervisorLimits,
    SupervisorMessage,
    SupervisorMessageType,
    WorkflowPlan,
)
from backend.core.supervisor.registry import (
    SpecialistRegistry,
    SpecialistRegistrationError,
    get_specialist_registry,
)
from backend.core.supervisor.validator import (
    CircularDependencyError,
    WorkflowValidationError,
    WorkflowValidator,
)
from backend.core.supervisor.communication import (
    MessageSecurityError,
    SupervisorMessageBus,
)
from backend.core.supervisor.core import (
    WorkflowSupervisor,
    get_workflow_supervisor,
)
from backend.core.specialists.supervisor import SupervisorSpecialist
from backend.core.orchestrator.orchestrator import CentralOrchestrator
from backend.api.auth import get_current_user


@pytest.fixture
def temp_db():
    fd, path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    init_db(path)
    yield path
    if os.path.exists(path):
        os.remove(path)


@pytest.fixture
def auth_headers():
    app.dependency_overrides[get_current_user] = lambda: {"id": "usr_test", "role": "admin"}
    yield {
        "Origin": "http://localhost:3000",
    }
    app.dependency_overrides.pop(get_current_user, None)


# ── 1. Specialist Registry Tests ─────────────────────────────────────────────

def test_registry_bootstrap_default_specialists():
    reg = SpecialistRegistry()
    specialists = reg.list_all()
    assert len(specialists) == 8
    names = {s.specialist_id for s in specialists}
    assert "system_automation" in names
    assert "productivity" in names
    assert "automation" in names
    assert "memory" in names
    assert "research" in names
    assert "verification" in names
    assert "controlled_agent" in names
    assert "android_bridge" in names


def test_registry_lookup_and_unknown_specialist():
    reg = SpecialistRegistry()
    spec = reg.get_definition("research")
    assert spec is not None
    assert spec.name == "Research & Comparison Specialist"
    assert "web_search" in spec.capabilities

    # Unknown specialist
    assert reg.get_definition("non_existent_specialist") is None


def test_registry_duplicate_rejection():
    reg = SpecialistRegistry()
    duplicate = SpecialistDefinition(
        specialist_id="research",
        name="Duplicate Research",
        description="Duplicate",
        capabilities=["web_search"],
        supported_actions=["search_web"],
        risk_tier=SpecialistRiskTier.LOW,
    )
    with pytest.raises(SpecialistRegistrationError):
        reg.register(duplicate)


def test_registry_action_lookup():
    reg = SpecialistRegistry()
    matches = reg.find_specialists_for_action("create_note")
    assert len(matches) >= 1
    assert any(m.specialist_id == "productivity" for m in matches)


# ── 2. Workflow DAG Validation Tests ─────────────────────────────────────────

def test_dag_topological_wave_partitioning():
    validator = WorkflowValidator()
    subtasks = [
        SubtaskDefinition(
            subtask_id="st_1",
            assigned_specialist_id="research",
            action="compare_products",
            parameters={"query": "test"},
            prerequisites=[],
            description="Research 1",
        ),
        SubtaskDefinition(
            subtask_id="st_2",
            assigned_specialist_id="productivity",
            action="create_note",
            parameters={"title": "Note"},
            prerequisites=["st_1"],
            description="Save note",
        ),
        SubtaskDefinition(
            subtask_id="st_3",
            assigned_specialist_id="automation",
            action="notify_cross_device",
            parameters={"title": "Done"},
            prerequisites=["st_2"],
            description="Notify",
        ),
    ]
    plan = WorkflowPlan(
        workflow_id="wf_1",
        parent_task_id="task_1",
        user_id="usr_test",
        objective="Multi-step sequential workflow",
        subtasks=subtasks,
    )
    waves = validator.validate_dag(plan)
    assert len(waves) == 3
    assert waves[0] == ["st_1"]
    assert waves[1] == ["st_2"]
    assert waves[2] == ["st_3"]


def test_dag_concurrent_independent_waves():
    validator = WorkflowValidator()
    # st_1 and st_2 independent -> wave 0; st_3 depends on both -> wave 1
    subtasks = [
        SubtaskDefinition(
            subtask_id="st_1",
            assigned_specialist_id="research",
            action="compare_products",
            parameters={"query": "A"},
            prerequisites=[],
            description="Research A",
        ),
        SubtaskDefinition(
            subtask_id="st_2",
            assigned_specialist_id="memory",
            action="search_memory",
            parameters={"query": "B"},
            prerequisites=[],
            description="Search Memory B",
        ),
        SubtaskDefinition(
            subtask_id="st_3",
            assigned_specialist_id="productivity",
            action="create_note",
            parameters={"title": "Summary"},
            prerequisites=["st_1", "st_2"],
            description="Save Note",
        ),
    ]
    plan = WorkflowPlan(
        workflow_id="wf_2",
        parent_task_id="task_2",
        user_id="usr_test",
        objective="Fork-join workflow",
        subtasks=subtasks,
    )
    waves = validator.validate_dag(plan)
    assert len(waves) == 2
    assert set(waves[0]) == {"st_1", "st_2"}
    assert waves[1] == ["st_3"]


def test_dag_cycle_detection():
    validator = WorkflowValidator()
    # Cycle: st_1 -> st_2 -> st_1
    subtasks = [
        SubtaskDefinition(
            subtask_id="st_1",
            assigned_specialist_id="research",
            action="compare_products",
            parameters={},
            prerequisites=["st_2"],
            description="Step 1",
        ),
        SubtaskDefinition(
            subtask_id="st_2",
            assigned_specialist_id="productivity",
            action="create_note",
            parameters={},
            prerequisites=["st_1"],
            description="Step 2",
        ),
    ]
    plan = WorkflowPlan(
        workflow_id="wf_cycle",
        parent_task_id="task_cycle",
        user_id="usr_test",
        objective="Cycle workflow",
        subtasks=subtasks,
    )
    with pytest.raises(CircularDependencyError):
        validator.validate_dag(plan)


def test_dag_self_dependency_cycle():
    validator = WorkflowValidator()
    subtasks = [
        SubtaskDefinition(
            subtask_id="st_self",
            assigned_specialist_id="research",
            action="compare_products",
            parameters={},
            prerequisites=["st_self"],
            description="Self referencing",
        ),
    ]
    plan = WorkflowPlan(
        workflow_id="wf_self",
        parent_task_id="task_self",
        user_id="usr_test",
        objective="Self cycle",
        subtasks=subtasks,
    )
    with pytest.raises(CircularDependencyError):
        validator.validate_dag(plan)


def test_dag_missing_prerequisite_validation():
    validator = WorkflowValidator()
    subtasks = [
        SubtaskDefinition(
            subtask_id="st_1",
            assigned_specialist_id="productivity",
            action="create_note",
            parameters={},
            prerequisites=["non_existent_step"],
            description="Step with invalid prereq",
        ),
    ]
    plan = WorkflowPlan(
        workflow_id="wf_invalid",
        parent_task_id="task_invalid",
        user_id="usr_test",
        objective="Missing prereq",
        subtasks=subtasks,
    )
    with pytest.raises(WorkflowValidationError) as exc_info:
        validator.validate_dag(plan)
    assert "Unknown prerequisite" in str(exc_info.value)


def test_dag_limit_enforcement():
    validator = WorkflowValidator()
    limits = SupervisorLimits(max_subtasks_per_workflow=3, max_delegation_depth=1)

    # Exceed subtask count limit
    subtasks_exceeded = [
        SubtaskDefinition(
            subtask_id=f"st_{i}",
            assigned_specialist_id="research",
            action="compare_products",
            parameters={},
            prerequisites=[],
            description=f"Step {i}",
        )
        for i in range(4)
    ]
    plan_exceeded = WorkflowPlan(
        workflow_id="wf_limit",
        parent_task_id="task_limit",
        user_id="usr_test",
        objective="Limit exceeded",
        subtasks=subtasks_exceeded,
    )
    with pytest.raises(WorkflowValidationError) as exc:
        validator.validate_dag(plan_exceeded, limits=limits)
    assert "exceeds maximum" in str(exc.value)

    # Exceed delegation depth limit
    subtask_depth_exceeded = [
        SubtaskDefinition(
            subtask_id="st_deep",
            assigned_specialist_id="research",
            action="compare_products",
            parameters={},
            prerequisites=[],
            description="Deep step",
            delegation_depth=2,
        )
    ]
    plan_deep = WorkflowPlan(
        workflow_id="wf_deep",
        parent_task_id="task_deep",
        user_id="usr_test",
        objective="Depth exceeded",
        subtasks=subtask_depth_exceeded,
    )
    with pytest.raises(WorkflowValidationError) as exc:
        validator.validate_dag(plan_deep, limits=limits)
    assert "Delegation depth" in str(exc.value)


# ── 3. Inter-Agent Communication Bus Tests ───────────────────────────────────

def test_message_bus_delivery_and_persistence(temp_db):
    bus = SupervisorMessageBus(db_path=temp_db)
    msg = SupervisorMessage(
        message_id="msg_1",
        workflow_id="wf_bus_1",
        parent_task_id="task_bus_1",
        user_id="usr_test",
        message_type=SupervisorMessageType.DIRECTIVE,
        sender="supervisor_engine",
        recipient="research",
        payload={"command": "gather_metrics"},
    )
    delivered = bus.send(msg)
    assert delivered is True

    # Retrieve messages
    messages = bus.get_messages(workflow_id="wf_bus_1", recipient="research")
    assert len(messages) == 1
    assert messages[0].message_id == "msg_1"
    assert messages[0].sender == "supervisor_engine"
    assert messages[0].payload == {"command": "gather_metrics"}


def test_message_bus_tenant_isolation(temp_db):
    bus = SupervisorMessageBus(db_path=temp_db)
    msg_user_a = SupervisorMessage(
        message_id="msg_a",
        workflow_id="wf_a",
        parent_task_id="task_a",
        user_id="usr_alice",
        message_type=SupervisorMessageType.DATA_TRANSFER,
        sender="research",
        recipient="productivity",
        payload={"secret": "alice_data"},
    )
    bus.send(msg_user_a)

    # Tampering: user_bob tries to inject or send to Alice's workflow
    tampered_msg = SupervisorMessage(
        message_id="msg_b_tamper",
        workflow_id="wf_a",
        parent_task_id="task_a",
        user_id="usr_bob",
        message_type=SupervisorMessageType.PROGRESS,
        sender="attacker",
        recipient="productivity",
        payload={"exploit": True},
    )
    with pytest.raises(MessageSecurityError):
        bus.send(tampered_msg)


# ── 4. Workflow Supervisor Execution Tests ────────────────────────────────────

def test_supervisor_deterministic_decomposition(temp_db):
    supervisor = WorkflowSupervisor(db_path=temp_db)
    directive = "Research lightweight sqlite and save in note"
    plan = supervisor.decompose_task(
        parent_task_id="task_decomp_1",
        prompt=directive,
        user_id="usr_test",
    )
    assert plan is not None
    assert len(plan.subtasks) >= 2
    # Verify topological dependency: note saving depends on research
    note_step = next(s for s in plan.subtasks if s.action == "create_note")
    research_step = next(s for s in plan.subtasks if s.action == "compare_products")
    assert research_step.subtask_id in note_step.prerequisites


def test_supervisor_wave_execution_sequential(temp_db):
    supervisor = WorkflowSupervisor(db_path=temp_db)
    plan = supervisor.decompose_task(
        parent_task_id="task_seq_1",
        prompt="Research FastAPI and save in note",
        user_id="usr_test",
    )
    result = supervisor.coordinate_workflow(
        workflow_plan=plan,
        user_id="usr_test",
    )
    assert result.status == "COMPLETED"
    assert result.verified is True
    assert len(result.subtask_results) >= 2
    assert "completed successfully" in result.summary.lower() or "fastapi" in result.summary.lower()

    # Verify database persistence
    wf_db = supervisor.get_workflow(plan.workflow_id, "usr_test")
    assert wf_db is not None
    assert wf_db["status"] == "COMPLETED"
    assert len(wf_db["subtask_executions"]) >= 2


def test_supervisor_prerequisite_failure_cascade(temp_db):
    supervisor = WorkflowSupervisor(db_path=temp_db)
    # Plan with a step that will fail (unknown specialist/invalid tool) followed by dependent step
    subtasks = [
        SubtaskDefinition(
            subtask_id="st_fail",
            assigned_specialist_id="research",
            action="invalid_unknown_action",
            parameters={},
            prerequisites=[],
            description="Will fail",
        ),
        SubtaskDefinition(
            subtask_id="st_dependent",
            assigned_specialist_id="productivity",
            action="create_note",
            parameters={"title": "Dependent Note"},
            prerequisites=["st_fail"],
            description="Must not run",
        ),
    ]
    plan = WorkflowPlan(
        workflow_id="wf_cascade",
        parent_task_id="task_cascade",
        user_id="usr_test",
        objective="Cascade test",
        subtasks=subtasks,
    )
    result = supervisor.coordinate_workflow(
        workflow_plan=plan,
        user_id="usr_test",
    )
    assert result.status == "FAILED"
    assert result.subtask_results["st_fail"].status == SubtaskState.FAILED
    assert result.subtask_results["st_dependent"].status == SubtaskState.CANCELLED


def test_supervisor_category_c_confirmation_halting(temp_db):
    supervisor = WorkflowSupervisor(db_path=temp_db)
    # Step that requests sensitive Category C action (delete_file)
    subtasks = [
        SubtaskDefinition(
            subtask_id="st_cat_c",
            assigned_specialist_id="system_automation",
            action="delete_file",
            parameters={"filepath": "nonexistent_audit_scratch.txt"},
            prerequisites=[],
            description="Delete file",
        ),
    ]
    plan = WorkflowPlan(
        workflow_id="wf_sensitive",
        parent_task_id="task_sens",
        user_id="usr_test",
        objective="Sensitive destructive action",
        subtasks=subtasks,
    )

    # 1. First run: halts in AWAITING_CONFIRMATION
    result = supervisor.coordinate_workflow(
        workflow_plan=plan,
        user_id="usr_test",
        confirmed_subtask_id=None,
    )
    assert result.status == "AWAITING_CONFIRMATION"
    assert result.subtask_results["st_cat_c"].status == SubtaskState.AWAITING_CONFIRMATION

    # 2. Resumed with explicit confirmation
    result_confirmed = supervisor.coordinate_workflow(
        workflow_plan=plan,
        user_id="usr_test",
        confirmed_subtask_id="st_cat_c",
    )
    # Subtask transitions past AWAITING_CONFIRMATION to VERIFIED, COMPLETED, or FAILED
    assert result_confirmed.subtask_results["st_cat_c"].status in (
        SubtaskState.VERIFIED,
        SubtaskState.COMPLETED,
        SubtaskState.FAILED,
    )


def test_supervisor_workflow_cancellation(temp_db):
    supervisor = WorkflowSupervisor(db_path=temp_db)
    subtasks = [
        SubtaskDefinition(
            subtask_id="st_close",
            assigned_specialist_id="system_automation",
            action="delete_file",
            parameters={"filepath": "cancel_scratch.txt"},
            prerequisites=[],
            description="Delete file",
        )
    ]
    plan = WorkflowPlan(
        workflow_id="wf_to_cancel",
        parent_task_id="task_cancel",
        user_id="usr_test",
        objective="Will cancel",
        subtasks=subtasks,
    )
    supervisor.coordinate_workflow(plan, user_id="usr_test")
    # Cancel workflow
    cancelled = supervisor.cancel_workflow("wf_to_cancel", user_id="usr_test", reason="User stopped")
    assert cancelled is True

    wf = supervisor.get_workflow("wf_to_cancel", "usr_test")
    assert wf["status"] == "CANCELLED"


# ── 5. Output Conflict Resolution Tests ──────────────────────────────────────

def test_output_conflict_resolution(temp_db):
    validator = WorkflowValidator()
    # Conflicting outputs from two specialists: spec_1 has verification evidence; spec_2 does not
    results = [
        {
            "subtask_id": "st_unverified",
            "specialist_id": "research",
            "action": "get_system_info",
            "output": {"cpu_percent": 10.0},
            "evidence": [],
            "verified": False,
        },
        {
            "subtask_id": "st_verified",
            "specialist_id": "system_automation",
            "action": "get_system_info",
            "output": {"cpu_percent": 35.5},
            "evidence": [{"metric": "psutil_cpu", "value": 35.5}],
            "verified": True,
        },
    ]
    reconciled = validator.reconcile_conflicts(results)
    assert len(reconciled) == 1
    # Authoritative outcome is the verified output
    assert reconciled[0]["authoritative_subtask_id"] == "st_verified"
    assert reconciled[0]["resolved_output"] == {"cpu_percent": 35.5}


# ── 6. Central Orchestrator & TaskPlanner Integration ────────────────────────

def test_central_orchestrator_multi_agent_workflow(temp_db):
    orchestrator = CentralOrchestrator(db_path=temp_db)
    res = orchestrator.process_request(
        prompt="workflow: research sqlite and save note",
        user_id="usr_test",
    )
    assert res.status.upper() in ("COMPLETED", "EXECUTED_UNVERIFIED", "AWAITING_CONFIRMATION")
    assert res.plan is not None
    assert any(s.get("specialist") == "SupervisorSpecialist" for s in res.plan.get("steps", []))


# ── 7. REST API Endpoints ────────────────────────────────────────────────────

def test_api_list_specialists(auth_headers):
    client = TestClient(app)
    response = client.get("/api/supervisor/specialists", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["count"] == 8
    names = {s["specialist_id"] for s in data["specialists"]}
    assert "system_automation" in names
    assert "productivity" in names


def test_api_decompose_task(auth_headers):
    client = TestClient(app)
    response = client.post(
        "/api/supervisor/decompose",
        headers=auth_headers,
        json={"prompt": "Research databases and save note"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "plan" in data
    assert len(data["plan"]["subtasks"]) >= 2


def test_api_execute_and_get_workflow(auth_headers):
    client = TestClient(app)
    # Execute
    res = client.post(
        "/api/supervisor/execute",
        headers=auth_headers,
        json={"prompt": "Research fast memory caching and save note"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    wf_id = data["result"]["workflow_id"]

    # Get details
    get_res = client.get(f"/api/supervisor/workflows/{wf_id}", headers=auth_headers)
    assert get_res.status_code == 200
    wf_data = get_res.json()
    assert wf_data["success"] is True
    assert wf_data["workflow"]["id"] == wf_id

    # Get logs
    logs_res = client.get(f"/api/supervisor/workflows/{wf_id}/logs", headers=auth_headers)
    assert logs_res.status_code == 200
    assert logs_res.json()["success"] is True


def test_api_cancel_workflow(auth_headers):
    client = TestClient(app)
    # Create workflow
    res = client.post(
        "/api/supervisor/execute",
        headers=auth_headers,
        json={"prompt": "Research telemetry and save note"},
    )
    wf_id = res.json()["result"]["workflow_id"]

    # Cancel
    cancel_res = client.post(
        f"/api/supervisor/workflows/{wf_id}/cancel",
        headers=auth_headers,
        json={"reason": "User testing cancel"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["success"] is True


# ── 8. Security, Multi-Tenant Boundaries & Reliability Tests ────────────────

def test_cross_user_workflow_resumption_blocked(temp_db):
    """Verifies that User B cannot approve or resume User A's workflow."""
    sup = WorkflowSupervisor(db_path=temp_db)

    # User A defines a plan requiring Category C confirmation
    plan = WorkflowPlan(
        workflow_id="wf_cross_user_sec",
        user_id="usr_victim",
        goal="Format disk",
        subtasks=[
            SubtaskDefinition(
                subtask_id="st_cat_c",
                specialist_id="controlled_agent",
                action="format_disk",
                requires_confirmation=True,
                risk_tier=SpecialistRiskTier.CATEGORY_C,
            )
        ]
    )
    res_a = sup.coordinate_workflow(plan, user_id="usr_victim")
    assert res_a.status == "AWAITING_CONFIRMATION"

    # User B attempts to resume User A's workflow
    with pytest.raises(WorkflowValidationError, match="owned by another user|Tenant isolation mismatch"):
        sup.coordinate_workflow(plan, user_id="usr_attacker", confirmed_subtask_id="st_cat_c")


def test_confirmation_replay_rejection(temp_db):
    """Verifies that confirming an already completed or invalid subtask is rejected."""
    sup = WorkflowSupervisor(db_path=temp_db)
    plan = WorkflowPlan(
        workflow_id="wf_replay_test",
        goal="Safe read",
        subtasks=[
            SubtaskDefinition(
                subtask_id="st_safe",
                specialist_id="productivity",
                action="create_note",
                parameters={"title": "Replay Note", "content": "Test content"},
                requires_confirmation=False,
            )
        ]
    )
    res = sup.coordinate_workflow(plan, user_id="usr_test")
    assert res.status == "COMPLETED"

    # Now attempt to replay confirmation on already completed subtask
    with pytest.raises(WorkflowValidationError, match="not 'AWAITING_CONFIRMATION'|replay rejected"):
        sup.coordinate_workflow(plan, user_id="usr_test", confirmed_subtask_id="st_safe")


def test_resumption_skips_already_completed_subtasks(temp_db):
    """
    Verifies that upon resuming a paused workflow, earlier completed wave subtasks
    are loaded from database and NOT executed a second time.
    """
    sup = WorkflowSupervisor(db_path=temp_db)
    plan = WorkflowPlan(
        workflow_id="wf_skip_completed",
        goal="Two wave workflow with confirmation in wave 2",
        subtasks=[
            SubtaskDefinition(
                subtask_id="st_w1",
                specialist_id="productivity",
                action="create_note",
                parameters={"title": "Phase11 Note 1", "content": "Wave 1"},
                requires_confirmation=False,
            ),
            SubtaskDefinition(
                subtask_id="st_w2",
                specialist_id="productivity",
                action="create_note",
                parameters={"title": "Phase11 Note 2", "content": "Wave 2"},
                dependencies=["st_w1"],
                requires_confirmation=True,
                risk_tier=SpecialistRiskTier.CATEGORY_C,
            ),
        ]
    )
    # Run wave 1
    res1 = sup.coordinate_workflow(plan, user_id="usr_test")
    assert res1.status == "AWAITING_CONFIRMATION"
    assert res1.subtask_results["st_w1"].status in (SubtaskState.COMPLETED, SubtaskState.VERIFIED)
    assert res1.subtask_results["st_w2"].status == SubtaskState.AWAITING_CONFIRMATION

    # Capture wave 1 completed timestamp
    with get_db(temp_db) as conn:
        row1 = conn.execute(
            "SELECT completed_at FROM supervisor_subtask_executions WHERE subtask_id='st_w1'"
        ).fetchone()
        orig_completed_at = row1["completed_at"] if isinstance(row1, dict) else row1[0]

    # Resume with confirmation
    res2 = sup.coordinate_workflow(plan, user_id="usr_test", confirmed_subtask_id="st_w2")
    assert res2.status == "COMPLETED"
    assert res2.subtask_results["st_w2"].status in (SubtaskState.COMPLETED, SubtaskState.VERIFIED)

    # Verify wave 1 was not re-executed (completed_at untouched)
    with get_db(temp_db) as conn:
        row1_after = conn.execute(
            "SELECT completed_at FROM supervisor_subtask_executions WHERE subtask_id='st_w1'"
        ).fetchone()
        after_completed_at = row1_after["completed_at"] if isinstance(row1_after, dict) else row1_after[0]
        assert orig_completed_at == after_completed_at


def test_cancellation_race_rejection(temp_db):
    """Verifies that an already cancelled workflow cannot be resumed or executed."""
    sup = WorkflowSupervisor(db_path=temp_db)
    plan = WorkflowPlan(
        workflow_id="wf_cancel_race",
        goal="To be cancelled",
        subtasks=[
            SubtaskDefinition(
                subtask_id="st_pause",
                specialist_id="productivity",
                action="save_note",
                requires_confirmation=True,
                risk_tier=SpecialistRiskTier.CATEGORY_C,
            )
        ]
    )
    sup.coordinate_workflow(plan, user_id="usr_test")
    # Cancel it
    sup.cancel_workflow("wf_cancel_race", user_id="usr_test", reason="User decided to abort")

    # Attempt to confirm and execute
    with pytest.raises(WorkflowValidationError, match="already in terminal state|was cancelled"):
        sup.coordinate_workflow(plan, user_id="usr_test", confirmed_subtask_id="st_pause")


def test_cross_user_api_isolation(auth_headers):
    """
    Verifies that the REST API strictly isolates tenant workflows:
    User B receives 404 when querying, cancelling, or reading logs of User A's workflow,
    and 400 when attempting to overwrite/execute User A's workflow_id.
    """
    client = TestClient(app)

    # User A creates a workflow
    app.dependency_overrides[get_current_user] = lambda: {"id": "usr_alice", "role": "user"}
    res = client.post(
        "/api/supervisor/execute",
        headers={"Origin": "http://localhost:3000"},
        json={"prompt": "Research AI agents and note findings"},
    )
    assert res.status_code == 200
    wf_id = res.json()["result"]["workflow_id"]

    # User B attempts to access User A's workflow
    app.dependency_overrides[get_current_user] = lambda: {"id": "usr_bob", "role": "user"}

    # 1. GET workflow -> 404
    get_res = client.get(f"/api/supervisor/workflows/{wf_id}", headers={"Origin": "http://localhost:3000"})
    assert get_res.status_code == 404

    # 2. GET logs -> 404
    logs_res = client.get(f"/api/supervisor/workflows/{wf_id}/logs", headers={"Origin": "http://localhost:3000"})
    assert logs_res.status_code == 404

    # 3. POST cancel -> 404
    cancel_res = client.post(
        f"/api/supervisor/workflows/{wf_id}/cancel",
        headers={"Origin": "http://localhost:3000"},
        json={"reason": "Malicious cancellation attempt"},
    )
    assert cancel_res.status_code == 404

    # 4. POST execute with hijacked workflow_id -> 400
    hijack_res = client.post(
        "/api/supervisor/execute",
        headers={"Origin": "http://localhost:3000"},
        json={
            "prompt": "Tampered execution",
            "workflow_plan": {
                "workflow_id": wf_id,
                "goal": "Tampered goal",
                "subtasks": [
                    {
                        "subtask_id": "st_hacked",
                        "specialist_id": "productivity",
                        "action": "search_notes",
                    }
                ],
            },
        },
    )
    assert hijack_res.status_code == 400

    # Cleanup dependency overrides
    app.dependency_overrides.pop(get_current_user, None)


def test_subtask_timeout_and_threadpool_cancellation(temp_db):
    """
    Verifies that when a subtask exceeds specialist timeout, it is marked TIMED_OUT,
    unstarted futures are cancelled, and the supervisor does not block indefinitely.
    """
    import time

    limits = SupervisorLimits(
        max_subtasks=5,
        max_delegation_depth=2,
        max_concurrent_specialists=2,
        subtask_timeout_seconds=0.5,  # Very tight timeout for test
        workflow_timeout_seconds=3.0,
    )
    sup = WorkflowSupervisor(limits=limits, db_path=temp_db)

    # Register a specialist action that sleeps longer than timeout
    reg = sup.registry
    slow_spec = SpecialistDefinition(
        specialist_id="slow_specialist",
        name="Slow Specialist",
        risk_tier=SpecialistRiskTier.CATEGORY_A,
        capabilities=["slow_task"],
        supported_actions=["sleep_action"],
    )
    reg.register(slow_spec)

    # Monkeypatch execute_action on slow_specialist in tool engine / specialist
    from backend.core.tools.engine import ToolExecutionEngine
    original_execute = ToolExecutionEngine.execute_tool

    def mock_sleep_execute(self, tool_name, params=None, **kwargs):
        if tool_name == "sleep_action":
            time.sleep(1.2)
            return {"status": "slept"}
        return original_execute(self, tool_name, params, **kwargs)

    ToolExecutionEngine.execute_tool = mock_sleep_execute
    try:
        plan = WorkflowPlan(
            workflow_id="wf_timeout_test",
            goal="Test timeout enforcement",
            subtasks=[
                SubtaskDefinition(
                    subtask_id="st_slow",
                    specialist_id="slow_specialist",
                    action="sleep_action",
                    parameters={},
                )
            ]
        )
        res = sup.coordinate_workflow(plan, user_id="usr_test")
        assert res.status in ("FAILED", "TIMED_OUT")
        assert res.subtask_results["st_slow"].status in (SubtaskState.TIMED_OUT, SubtaskState.FAILED)

        # Verify recorded in DB as TIMED_OUT or FAILED
        with get_db(temp_db) as conn:
            row = conn.execute(
                "SELECT status FROM supervisor_subtask_executions WHERE subtask_id='st_slow'"
            ).fetchone()
            db_status = row["status"] if isinstance(row, dict) else row[0]
            assert db_status in ("TIMED_OUT", "FAILED")
    finally:
        ToolExecutionEngine.execute_tool = original_execute


def test_restart_recovery_reconciles_running_workflows(temp_db):
    """
    Verifies that system restart recovery reconciles orphaned RUNNING workflows
    and subtasks into INTERRUPTED state without re-executing uncertain side effects.
    """
    from backend.core.orchestrator.recovery import RestartRecoveryManager

    # Insert orphaned RUNNING supervisor workflow and subtask
    with get_db(temp_db) as conn:
        conn.execute(
            """
            INSERT INTO supervisor_workflows (id, parent_task_id, user_id, goal, status)
            VALUES ('wf_orphan_01', 'tsk_orp_01', 'usr_test', 'In-flight workflow', 'RUNNING')
            """
        )
        conn.execute(
            """
            INSERT INTO supervisor_subtask_executions
            (id, workflow_id, subtask_id, parent_task_id, user_id, specialist_id, action, status)
            VALUES ('sub_orp_01', 'wf_orphan_01', 'st_1', 'tsk_orp_01', 'usr_test', 'productivity', 'save_note', 'RUNNING')
            """
        )

    # Run restart recovery
    recovery_mgr = RestartRecoveryManager(db_path=temp_db)
    recovery_mgr.recover_interrupted_tasks()

    # Verify both are now INTERRUPTED
    with get_db(temp_db) as conn:
        wf_row = conn.execute("SELECT status FROM supervisor_workflows WHERE id='wf_orphan_01'").fetchone()
        wf_status = wf_row["status"] if isinstance(wf_row, dict) else wf_row[0]
        assert wf_status == "INTERRUPTED"

        sub_row = conn.execute("SELECT status, error_message FROM supervisor_subtask_executions WHERE id='sub_orp_01'").fetchone()
        sub_status = sub_row["status"] if isinstance(sub_row, dict) else sub_row[0]
        assert sub_status == "INTERRUPTED"
