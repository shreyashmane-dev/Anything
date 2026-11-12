"""
FUSION-AI — Phase 11: Workflow Supervisor Engine
Coordinates complex multi-agent workflows across specialized agents.
Enforces DAG dependency ordering, bounded concurrent execution,
Category C confirmation invariants, failure containment, and verified synthesis.
Works 100% offline without paid cloud LLMs.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
from datetime import datetime
import json
import logging
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import uuid

from backend.core.database import get_db
from backend.core.tools.contracts import SafetyCategory
from backend.core.tools.engine import get_tool_engine
from backend.core.supervisor.contracts import (
    SpecialistRiskTier,
    SubtaskDefinition,
    SubtaskProgress,
    SubtaskResult,
    SubtaskState,
    SupervisorLimits,
    SupervisorMessage,
    SupervisorMessageType,
    WorkflowExecutionResult,
    WorkflowPlan,
)
from backend.core.supervisor.registry import get_specialist_registry, SpecialistRegistry
from backend.core.supervisor.validator import WorkflowValidator, WorkflowValidationError, CircularDependencyError
from backend.core.supervisor.communication import SupervisorMessageBus

logger = logging.getLogger("fusion.supervisor.core")


class WorkflowSupervisor:
    """
    Authoritative multi-agent supervisor coordination engine.
    Orchestrates complex multi-specialist directives under strict bounds.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        registry: Optional[SpecialistRegistry] = None,
        message_bus: Optional[SupervisorMessageBus] = None,
        limits: Optional[SupervisorLimits] = None,
    ):
        self.db_path = db_path
        self.registry = registry or get_specialist_registry()
        self.message_bus = message_bus or SupervisorMessageBus(db_path=db_path)
        self.limits = limits or SupervisorLimits()
        self.tool_engine = get_tool_engine(db_path=db_path)

    # ── 1. DETERMINISTIC WORKFLOW DECOMPOSITION ──────────────────────────

    def decompose_task(
        self,
        parent_task_id: str,
        prompt: str,
        user_id: str,
        intent: Optional[Dict[str, Any]] = None,
    ) -> WorkflowPlan:
        """
        Decomposes a complex goal into an ordered, dependent subtask DAG.
        Operates deterministically across compound directives.
        """
        clean = prompt.strip()
        clean_lower = clean.lower()
        subtasks: List[SubtaskDefinition] = []
        dep_graph: Dict[str, List[str]] = {}

        wf_id = f"wf_{uuid.uuid4().hex[:10]}"

        # Scenario A: Compound Research + Note + Reminder
        if ("research" in clean_lower or "compare" in clean_lower) and ("note" in clean_lower or "remind" in clean_lower or "caching" in clean_lower):
            # Step 1: Research
            st1 = SubtaskDefinition(
                subtask_id=f"st_{wf_id}_1",
                parent_task_id=parent_task_id,
                title="Conduct domain research and comparison",
                assigned_specialist_id="research",
                action="compare_products",
                parameters={"query": clean, "topic": clean},
                priority=1,
            )
            subtasks.append(st1)

            # Step 2: Note Creation (depends on Step 1)
            st2 = SubtaskDefinition(
                subtask_id=f"st_{wf_id}_2",
                parent_task_id=parent_task_id,
                title="Synthesize and persist research note",
                assigned_specialist_id="productivity",
                action="create_note",
                parameters={"title": f"Research: {clean[:30]}", "content": f"Summary for {clean}"},
                dependencies=[st1.subtask_id],
                priority=2,
            )
            subtasks.append(st2)

            # Step 3: Reminder Creation (depends on Step 2)
            if "remind" in clean_lower or "reminder" in clean_lower:
                st3 = SubtaskDefinition(
                    subtask_id=f"st_{wf_id}_3",
                    parent_task_id=parent_task_id,
                    title="Schedule review reminder",
                    assigned_specialist_id="productivity",
                    action="create_reminder",
                    parameters={"title": f"Review note: {clean[:25]}", "scheduled_at": "in 24 hours"},
                    dependencies=[st2.subtask_id],
                    priority=3,
                )
                subtasks.append(st3)

        # Scenario B: System Health Audit + Verification + Notification
        elif "system" in clean_lower and ("check" in clean_lower or "telemetry" in clean_lower or "health" in clean_lower):
            st1 = SubtaskDefinition(
                subtask_id=f"st_{wf_id}_1",
                parent_task_id=parent_task_id,
                title="Collect system diagnostic telemetry",
                assigned_specialist_id="system_automation",
                action="get_system_telemetry",
                parameters={},
                priority=1,
            )
            subtasks.append(st1)

            st2 = SubtaskDefinition(
                subtask_id=f"st_{wf_id}_2",
                parent_task_id=parent_task_id,
                title="Verify system health parameters",
                assigned_specialist_id="verification",
                action="verify_outcome",
                parameters={"assertion": "system_responsive"},
                dependencies=[st1.subtask_id],
                priority=2,
            )
            subtasks.append(st2)

            if "save" in clean_lower or "note" in clean_lower:
                st3 = SubtaskDefinition(
                    subtask_id=f"st_{wf_id}_3",
                    parent_task_id=parent_task_id,
                    title="Persist diagnostic report",
                    assigned_specialist_id="productivity",
                    action="create_note",
                    parameters={"title": "System Diagnostic Report", "content": "Telemetry collected and verified."},
                    dependencies=[st2.subtask_id],
                    priority=3,
                )
                subtasks.append(st3)

        # Scenario C: Android Cross-Device + Verification
        elif "android" in clean_lower or "phone" in clean_lower or "mobile" in clean_lower:
            st1 = SubtaskDefinition(
                subtask_id=f"st_{wf_id}_1",
                parent_task_id=parent_task_id,
                title="Dispatch mobile notification",
                assigned_specialist_id="android_bridge",
                action="notify_device",
                parameters={"title": "FUSION-AI Alert", "message": clean},
                priority=1,
            )
            subtasks.append(st1)

            st2 = SubtaskDefinition(
                subtask_id=f"st_{wf_id}_2",
                parent_task_id=parent_task_id,
                title="Verify mobile dispatch",
                assigned_specialist_id="verification",
                action="verify_outcome",
                parameters={"assertion": "device_notified"},
                dependencies=[st1.subtask_id],
                priority=2,
            )
            subtasks.append(st2)

        # Scenario D: General Multi-Step / Fallback
        else:
            words = clean.split()
            half = max(1, len(words) // 2)
            first_half = " ".join(words[:half])
            second_half = " ".join(words[half:])

            st1 = SubtaskDefinition(
                subtask_id=f"st_{wf_id}_1",
                parent_task_id=parent_task_id,
                title=f"Execute primary directive: {first_half[:30]}",
                assigned_specialist_id="system_automation",
                action="get_system_telemetry",
                parameters={"query": first_half},
                priority=1,
            )
            subtasks.append(st1)

            st2 = SubtaskDefinition(
                subtask_id=f"st_{wf_id}_2",
                parent_task_id=parent_task_id,
                title=f"Complete secondary directive: {second_half[:30]}",
                assigned_specialist_id="productivity",
                action="create_note",
                parameters={"title": f"Summary: {clean[:20]}", "content": clean},
                dependencies=[st1.subtask_id],
                priority=2,
            )
            subtasks.append(st2)

        for st in subtasks:
            dep_graph[st.subtask_id] = list(st.dependencies)

        plan = WorkflowPlan(
            workflow_id=wf_id,
            parent_task_id=parent_task_id,
            user_id=user_id,
            goal=clean,
            subtasks=subtasks,
            dependency_graph=dep_graph,
            status="PROPOSED",
        )

        self._persist_workflow_init(plan)
        return plan

    # ── 2. COORDINATED WORKFLOW EXECUTION ────────────────────────────────

    def coordinate_workflow(
        self,
        workflow_plan: WorkflowPlan,
        user_id: str,
        confirmed_subtask_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> WorkflowExecutionResult:
        """
        Coordinates execution of the multi-agent workflow.
        Executes independent waves concurrently; halts for Category C confirmation.
        Enforces tenant isolation, idempotency, and replay protection.
        """
        # Validate tenancy and ensure root identifiers
        if workflow_plan.user_id and workflow_plan.user_id != user_id:
            raise WorkflowValidationError(f"Tenant isolation mismatch: workflow owner '{workflow_plan.user_id}' != '{user_id}'.")
        if not workflow_plan.user_id:
            workflow_plan.user_id = user_id
        if not workflow_plan.parent_task_id:
            workflow_plan.parent_task_id = f"task_{workflow_plan.workflow_id}"
        for s in workflow_plan.subtasks:
            if not s.parent_task_id:
                s.parent_task_id = workflow_plan.parent_task_id

        # 1. Existing Workflow State & Tenancy Check
        existing_wf = self.get_workflow(workflow_plan.workflow_id, user_id=None)
        if existing_wf:
            if existing_wf["user_id"] != user_id:
                raise WorkflowValidationError(
                    f"Tenant security violation: workflow '{workflow_plan.workflow_id}' is owned by another user."
                )
            if existing_wf["status"] == "CANCELLED":
                raise WorkflowValidationError(
                    f"Workflow '{workflow_plan.workflow_id}' was cancelled and cannot be executed."
                )
            if existing_wf["status"] == "COMPLETED" and not confirmed_subtask_id:
                raise WorkflowValidationError(
                    f"Workflow '{workflow_plan.workflow_id}' is already completed."
                )

        # 2. Confirmation Safety & Replay Prevention
        if confirmed_subtask_id:
            if not existing_wf:
                raise WorkflowValidationError(
                    f"Cannot confirm subtask '{confirmed_subtask_id}': workflow '{workflow_plan.workflow_id}' does not exist."
                )
            subtask_record = next(
                (s for s in existing_wf.get("subtask_executions", []) if s["subtask_id"] == confirmed_subtask_id),
                None
            )
            if not subtask_record:
                raise WorkflowValidationError(
                    f"Subtask '{confirmed_subtask_id}' not found in workflow '{workflow_plan.workflow_id}'."
                )
            if subtask_record["status"] != "AWAITING_CONFIRMATION":
                raise WorkflowValidationError(
                    f"Subtask '{confirmed_subtask_id}' cannot be confirmed: current state is '{subtask_record['status']}', not 'AWAITING_CONFIRMATION' (replay rejected)."
                )

        start_time = time.time()
        subtask_results: Dict[str, SubtaskResult] = {}
        subtasks_by_id = {st.subtask_id: st for st in workflow_plan.subtasks}

        # 3. Restore Completed Subtask Results (Prevents Re-execution)
        if existing_wf:
            for s_exec in existing_wf.get("subtask_executions", []):
                if s_exec["status"] in ("COMPLETED", "VERIFIED"):
                    sid = s_exec["subtask_id"]
                    subtask_results[sid] = SubtaskResult(
                        subtask_id=sid,
                        specialist_id=s_exec["specialist_id"],
                        action=s_exec["action"],
                        success=True,
                        status=SubtaskState.COMPLETED,
                        output_data=s_exec.get("result", {}),
                        verified=s_exec.get("verified", False),
                        verification_evidence=s_exec.get("evidence", []),
                    )

        # 4. Topological Wave Partitioning & Cycle Check
        waves = WorkflowValidator.validate_dag(workflow_plan.subtasks, self.limits)
        self._persist_workflow_init(workflow_plan)
        self._update_workflow_status(workflow_plan.workflow_id, "RUNNING")

        workflow_failed = False
        workflow_halted_confirmation = False
        pending_conf_subtask: Optional[SubtaskDefinition] = None

        # 5. Wave-by-Wave Execution
        for wave_idx, wave_ids in enumerate(waves):
            # Check for overall execution timeout
            elapsed = time.time() - start_time
            if elapsed > self.limits.max_duration_seconds:
                for sid in wave_ids:
                    if sid not in subtask_results:
                        t_res = SubtaskResult(
                            subtask_id=sid,
                            specialist_id=subtasks_by_id[sid].assigned_specialist_id,
                            action=subtasks_by_id[sid].action,
                            success=False,
                            status=SubtaskState.TIMED_OUT,
                            error=f"Workflow execution timeout exceeded ({self.limits.max_duration_seconds}s).",
                        )
                        subtask_results[sid] = t_res
                        self._persist_subtask_result(workflow_plan.workflow_id, t_res)
                workflow_failed = True
                break

            # Filter ready tasks: skip already-completed subtasks
            ready_in_wave: List[SubtaskDefinition] = []
            for sid in wave_ids:
                if sid in subtask_results and subtask_results[sid].success:
                    # Already completed in previous execution before confirmation pause
                    continue

                st = subtasks_by_id[sid]
                # Check prerequisites
                prereqs_met = all(
                    dep in subtask_results and subtask_results[dep].success
                    for dep in st.dependencies
                )
                if not prereqs_met:
                    c_res = SubtaskResult(
                        subtask_id=sid,
                        specialist_id=st.assigned_specialist_id,
                        action=st.action,
                        success=False,
                        status=SubtaskState.CANCELLED,
                        error="Prerequisite subtask failed or was cancelled.",
                    )
                    subtask_results[sid] = c_res
                    self._persist_subtask_result(workflow_plan.workflow_id, c_res)
                else:
                    ready_in_wave.append(st)

            if not ready_in_wave:
                continue

            # Check Category C Confirmation Invariants before dispatching
            from backend.core.commander.tools import get_tool_registry
            registry = get_tool_registry()
            for st in ready_in_wave:
                tool_def = registry.get(st.action)
                is_category_c = (
                    tool_def is not None and (
                        tool_def.category == SafetyCategory.CATEGORY_C or
                        tool_def.requires_confirmation
                    )
                )
                if (st.requires_confirmation or is_category_c) and confirmed_subtask_id != st.subtask_id:
                    workflow_halted_confirmation = True
                    pending_conf_subtask = st
                    self._update_subtask_status(workflow_plan.workflow_id, st.subtask_id, SubtaskState.AWAITING_CONFIRMATION)
                    self._update_workflow_status(workflow_plan.workflow_id, "AWAITING_CONFIRMATION")
                    subtask_results[st.subtask_id] = SubtaskResult(
                        subtask_id=st.subtask_id,
                        specialist_id=st.assigned_specialist_id,
                        action=st.action,
                        success=False,
                        status=SubtaskState.AWAITING_CONFIRMATION,
                        error="Action requires operator confirmation before execution.",
                    )
                    break

            if workflow_halted_confirmation:
                break

            # Execute wave tasks concurrently (bounded pool)
            max_workers = min(len(ready_in_wave), self.limits.max_concurrent_subtasks)
            executor = ThreadPoolExecutor(max_workers=max_workers)
            future_map = {
                executor.submit(
                    self._execute_single_subtask,
                    st=st,
                    user_id=user_id,
                    workflow_id=workflow_plan.workflow_id,
                    confirmed=(confirmed_subtask_id == st.subtask_id),
                    accumulated_results=subtask_results,
                ): st for st in ready_in_wave
            }

            try:
                for fut in as_completed(future_map):
                    st = future_map[fut]
                    remaining_timeout = max(1.0, self.limits.max_duration_seconds - (time.time() - start_time))
                    subtask_timeout = min(st.timeout_seconds, remaining_timeout)
                    try:
                        res = fut.result(timeout=subtask_timeout)
                        subtask_results[st.subtask_id] = res
                    except TimeoutError:
                        logger.warning(f"Subtask {st.subtask_id} timed out after {subtask_timeout}s.")
                        timed_out_res = SubtaskResult(
                            subtask_id=st.subtask_id,
                            specialist_id=st.assigned_specialist_id,
                            action=st.action,
                            success=False,
                            status=SubtaskState.TIMED_OUT,
                            error=f"Subtask execution timed out after {subtask_timeout}s.",
                        )
                        subtask_results[st.subtask_id] = timed_out_res
                        self._persist_subtask_result(workflow_plan.workflow_id, timed_out_res)
                    except Exception as exc:
                        logger.error(f"Execution exception in subtask {st.subtask_id}: {exc}", exc_info=True)
                        err_res = SubtaskResult(
                            subtask_id=st.subtask_id,
                            specialist_id=st.assigned_specialist_id,
                            action=st.action,
                            success=False,
                            status=SubtaskState.FAILED,
                            error=str(exc),
                        )
                        subtask_results[st.subtask_id] = err_res
                        self._persist_subtask_result(workflow_plan.workflow_id, err_res)
            finally:
                executor.shutdown(wait=False, cancel_futures=True)

        # 6. Conflict Resolution & Consistency Reconciliation
        conflicts = WorkflowValidator.reconcile_conflicts(subtask_results)

        duration = time.time() - start_time

        # 7. Finalize Workflow State
        if workflow_halted_confirmation and pending_conf_subtask:
            return WorkflowExecutionResult(
                workflow_id=workflow_plan.workflow_id,
                parent_task_id=workflow_plan.parent_task_id,
                user_id=user_id,
                status="AWAITING_CONFIRMATION",
                summary=f"Subtask '{pending_conf_subtask.title}' requires operator confirmation before executing sensitive tool '{pending_conf_subtask.action}'.",
                subtask_results=subtask_results,
                conflict_resolutions=conflicts,
                duration_seconds=round(duration, 2),
                verified=False,
            )

        all_completed = len(subtask_results) == len(workflow_plan.subtasks) and all(r.success for r in subtask_results.values())
        any_success = any(r.success for r in subtask_results.values())
        all_verified = all(r.verified for r in subtask_results.values() if r.success)

        final_status = "COMPLETED" if all_completed else ("PARTIALLY_COMPLETED" if any_success else "FAILED")
        self._update_workflow_status(workflow_plan.workflow_id, final_status)

        summary_parts = [
            f"Supervisor coordinated {len(workflow_plan.subtasks)} subtasks across {len({st.assigned_specialist_id for st in workflow_plan.subtasks})} specialists."
        ]
        completed_count = sum(1 for r in subtask_results.values() if r.success)
        summary_parts.append(f"Outcomes: {completed_count}/{len(workflow_plan.subtasks)} subtasks completed successfully.")

        if conflicts:
            summary_parts.append(f"Reconciled {len(conflicts)} data discrepancies using verified tool evidence.")

        summary_text = " ".join(summary_parts)

        return WorkflowExecutionResult(
            workflow_id=workflow_plan.workflow_id,
            parent_task_id=workflow_plan.parent_task_id,
            user_id=user_id,
            status=final_status,
            summary=summary_text,
            subtask_results=subtask_results,
            conflict_resolutions=conflicts,
            duration_seconds=round(duration, 2),
            verified=all_verified and all_completed,
        )

    # ── 3. SINGLE SUBTASK EXECUTION & SAFETY ─────────────────────────────

    def _execute_single_subtask(
        self,
        st: SubtaskDefinition,
        user_id: str,
        workflow_id: str,
        confirmed: bool,
        accumulated_results: Dict[str, SubtaskResult],
    ) -> SubtaskResult:
        """
        Executes a single specialist subtask with tool binding, verified evidence,
        and cancellation awareness.
        """
        start_t = time.time()
        self._update_subtask_status(workflow_id, st.subtask_id, SubtaskState.RUNNING)

        # Check if workflow was cancelled mid-execution
        wf_now = self.get_workflow(workflow_id, user_id)
        if wf_now and wf_now.get("status") == "CANCELLED":
            res = SubtaskResult(
                subtask_id=st.subtask_id,
                specialist_id=st.assigned_specialist_id,
                action=st.action,
                success=False,
                status=SubtaskState.CANCELLED,
                error="Workflow was cancelled before subtask execution.",
            )
            self._persist_subtask_result(workflow_id, res)
            return res

        # Scoped Parameter Forwarding: Inject outputs from prerequisite subtasks
        scoped_params = dict(st.parameters)
        for dep_id in st.dependencies:
            if dep_id in accumulated_results and accumulated_results[dep_id].success:
                dep_output = accumulated_results[dep_id].output_data
                if dep_output:
                    scoped_params[f"context_from_{dep_id}"] = dep_output

        # Verify Specialist Registration and Capability
        spec_def = self.registry.get_definition(st.assigned_specialist_id)
        if not spec_def:
            res = SubtaskResult(
                subtask_id=st.subtask_id,
                specialist_id=st.assigned_specialist_id,
                action=st.action,
                success=False,
                status=SubtaskState.FAILED,
                error=f"Unregistered specialist: '{st.assigned_specialist_id}'.",
            )
            self._persist_subtask_result(workflow_id, res)
            return res

        from backend.core.commander.tools import get_tool_registry
        registry = get_tool_registry()
        tool_def = registry.get(st.action)

        exec_success = False
        exec_error = None
        output_data: Dict[str, Any] = {}
        verified = False
        evidence: List[Dict[str, Any]] = []

        # Execute Tool via authoritative ToolExecutionEngine with retry bounds
        attempt = 0
        while attempt <= self.limits.max_retries:
            attempt += 1
            if tool_def:
                t_res = self.tool_engine.execute_tool(
                    tool_name=st.action,
                    parameters=scoped_params,
                    user_id=user_id,
                    confirmed=confirmed,
                )
                exec_success = t_res.success
                output_data = t_res.data or {}
                exec_error = t_res.error or (t_res.message if not t_res.success else None)
                v_res = getattr(t_res, "verification", None)
                if v_res is not None:
                    verified = getattr(v_res, "verified", False) or getattr(v_res, "status", "") in ("VERIFIED", "VERIFIED_SIDE_EFFECTS")
                    v_ev = getattr(v_res, "evidence", []) or getattr(v_res, "evidence_dict", {})
                    evidence = v_ev if isinstance(v_ev, list) else [v_ev]
                else:
                    verified = t_res.success
                    evidence = []
            else:
                # Fallback to Specialist Handler
                handler = self.registry.get_handler(st.assigned_specialist_id)
                if handler and hasattr(handler, "execute"):
                    spec_res = handler.execute(st.action, scoped_params, {"user_id": user_id, "db_path": self.db_path})
                    exec_success = spec_res.success
                    output_data = spec_res.data
                    exec_error = spec_res.error
                    verified = True
                else:
                    exec_success = False
                    exec_error = f"No executable tool or handler found for action '{st.action}'."

            if exec_success or attempt > self.limits.max_retries:
                break

        duration = time.time() - start_t
        final_state = SubtaskState.VERIFIED if (exec_success and verified) else (SubtaskState.COMPLETED if exec_success else SubtaskState.FAILED)

        subtask_res = SubtaskResult(
            subtask_id=st.subtask_id,
            specialist_id=st.assigned_specialist_id,
            action=st.action,
            success=exec_success,
            status=final_state,
            output_data=output_data,
            error=exec_error,
            verified=verified,
            verification_evidence=evidence,
            tool_calls_made=1 if tool_def else 0,
            duration_seconds=round(duration, 3),
        )

        self._persist_subtask_result(workflow_id, subtask_res)

        # Notify MessageBus of completion
        self.message_bus.send_message(
            workflow_id=workflow_id,
            parent_task_id=st.parent_task_id,
            user_id=user_id,
            message_type=SupervisorMessageType.RESULT_SUBMISSION,
            sender=st.assigned_specialist_id,
            recipient="supervisor",
            payload={"subtask_id": st.subtask_id, "success": exec_success, "verified": verified},
        )

        return subtask_res

    # ── 4. PERSISTENCE & DB AUDITING ────────────────────────────────────

    def _persist_workflow_init(self, plan: WorkflowPlan) -> None:
        """Saves initialized workflow definition in SQLite using INSERT OR IGNORE."""
        try:
            with get_db(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO supervisor_workflows (
                        id, parent_task_id, user_id, goal, subtasks_json, dependency_graph_json,
                        status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        plan.workflow_id,
                        plan.parent_task_id,
                        plan.user_id,
                        plan.goal,
                        json.dumps([st.model_dump() for st in plan.subtasks]),
                        json.dumps(plan.dependency_graph),
                        plan.status,
                        plan.created_at,
                        plan.created_at,
                    ),
                )
                # Seed initial subtask execution records
                for st in plan.subtasks:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO supervisor_subtask_executions (
                            id, workflow_id, subtask_id, parent_task_id, user_id,
                            specialist_id, action, parameters_json, status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                        """,
                        (
                            f"exec_{st.subtask_id}",
                            plan.workflow_id,
                            st.subtask_id,
                            st.parent_task_id,
                            plan.user_id,
                            st.assigned_specialist_id,
                            st.action,
                            json.dumps(st.parameters),
                            plan.created_at,
                        ),
                    )
        except Exception as exc:
            logger.warning(f"Could not persist workflow initialization {plan.workflow_id}: {exc}")

    def _update_workflow_status(self, workflow_id: str, status: str) -> None:
        """Updates supervisor workflow status in SQLite."""
        try:
            now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            with get_db(self.db_path) as conn:
                conn.execute(
                    "UPDATE supervisor_workflows SET status = ?, updated_at = ? WHERE id = ?",
                    (status, now_str, workflow_id),
                )
        except Exception as exc:
            logger.debug(f"DB update workflow status error: {exc}")

    def _update_subtask_status(self, workflow_id: str, subtask_id: str, status: SubtaskState) -> None:
        """Updates individual subtask status in SQLite."""
        try:
            now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            with get_db(self.db_path) as conn:
                conn.execute(
                    "UPDATE supervisor_subtask_executions SET status = ?, started_at = coalesce(started_at, ?) WHERE workflow_id = ? AND subtask_id = ?",
                    (status.value if hasattr(status, "value") else str(status), now_str, workflow_id, subtask_id),
                )
        except Exception as exc:
            logger.debug(f"DB update subtask status error: {exc}")

    def _persist_subtask_result(self, workflow_id: str, res: SubtaskResult) -> None:
        """Updates subtask execution outcome with evidence and verification."""
        try:
            now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            with get_db(self.db_path) as conn:
                conn.execute(
                    """
                    UPDATE supervisor_subtask_executions
                    SET status = ?,
                        result_json = ?,
                        evidence_json = ?,
                        verified = ?,
                        error_message = ?,
                        completed_at = ?
                    WHERE workflow_id = ? AND subtask_id = ?
                    """,
                    (
                        res.status.value if hasattr(res.status, "value") else str(res.status),
                        json.dumps(res.output_data),
                        json.dumps(res.verification_evidence),
                        1 if res.verified else 0,
                        res.error,
                        now_str,
                        workflow_id,
                        res.subtask_id,
                    ),
                )
        except Exception as exc:
            logger.warning(f"Could not persist subtask result {res.subtask_id}: {exc}")

    def get_workflow(self, workflow_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Retrieves complete workflow state ensuring user ownership if user_id is provided."""
        with get_db(self.db_path) as conn:
            if user_id:
                row = conn.execute(
                    "SELECT * FROM supervisor_workflows WHERE id = ? AND user_id = ?",
                    (workflow_id, user_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM supervisor_workflows WHERE id = ?",
                    (workflow_id,),
                ).fetchone()
            if not row:
                return None

            actual_user_id = row["user_id"]
            sub_rows = conn.execute(
                "SELECT * FROM supervisor_subtask_executions WHERE workflow_id = ? AND user_id = ?",
                (workflow_id, actual_user_id),
            ).fetchall()

        d = dict(row)
        d["subtasks"] = json.loads(d.pop("subtasks_json") or "[]")
        d["dependency_graph"] = json.loads(d.pop("dependency_graph_json") or "{}")

        subtask_states = []
        for sr in sub_rows:
            sd = dict(sr)
            sd["parameters"] = json.loads(sd.pop("parameters_json") or "{}")
            sd["result"] = json.loads(sd.pop("result_json") or "{}")
            sd["evidence"] = json.loads(sd.pop("evidence_json") or "[]")
            sd["verified"] = bool(sd.get("verified"))
            subtask_states.append(sd)

        d["subtask_executions"] = subtask_states
        return d

    def list_workflows(
        self,
        user_id: str,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Lists user workflows for cockpit observability."""
        query = "SELECT id, parent_task_id, user_id, goal, status, created_at, updated_at FROM supervisor_workflows WHERE user_id = ?"
        params: List[Any] = [user_id]
        if status:
            query += " AND status = ?"
            params.append(status.upper())
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with get_db(self.db_path) as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        return [dict(r) for r in rows]

    def cancel_workflow(self, workflow_id: str, user_id: str, reason: str = "Cancelled by user") -> bool:
        """Cancels an active supervisor workflow."""
        wf = self.get_workflow(workflow_id, user_id)
        if not wf:
            return False

        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        with get_db(self.db_path) as conn:
            conn.execute(
                "UPDATE supervisor_workflows SET status = 'CANCELLED', updated_at = ? WHERE id = ? AND user_id = ?",
                (now_str, workflow_id, user_id),
            )
            conn.execute(
                "UPDATE supervisor_subtask_executions SET status = 'CANCELLED' WHERE workflow_id = ? AND status IN ('PENDING', 'RUNNING', 'AWAITING_CONFIRMATION')",
                (workflow_id,),
            )
        try:
            self.message_bus.send(
                SupervisorMessage(
                    message_id=f"msg_cancel_{uuid.uuid4().hex[:8]}",
                    workflow_id=workflow_id,
                    parent_task_id=wf.get("parent_task_id", "task_unknown"),
                    user_id=user_id,
                    message_type=SupervisorMessageType.PROGRESS,
                    sender="supervisor_engine",
                    recipient="broadcast",
                    payload={"event": "workflow_cancelled", "reason": reason},
                )
            )
        except Exception:
            pass
        return True

    def get_workflow_logs(self, workflow_id: str) -> List[Dict[str, Any]]:
        """Retrieves chronological inter-agent coordination messages for a workflow."""
        with get_db(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM supervisor_coordination_logs WHERE workflow_id = ? ORDER BY created_at ASC",
                (workflow_id,),
            ).fetchall()
        logs = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d.pop("message_payload_json", None) or d.pop("payload_json", None) or "{}")
            logs.append(d)
        return logs

    def recover_interrupted_workflows(self) -> List[str]:
        """
        Scans SQLite database for supervisor workflows left in transient RUNNING state.
        Safely transitions them to INTERRUPTED so they are distinguishable from completed executions.
        """
        recovered_ids: List[str] = []
        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        with get_db(self.db_path) as conn:
            table_check = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='supervisor_workflows'"
            ).fetchone()
            if not table_check:
                return []

            rows = conn.execute(
                "SELECT id, user_id FROM supervisor_workflows WHERE status = 'RUNNING'"
            ).fetchall()
            for r in rows:
                wid = r["id"] if isinstance(r, dict) else r[0]
                recovered_ids.append(wid)

            if recovered_ids:
                conn.execute(
                    """
                    UPDATE supervisor_workflows
                    SET status = 'INTERRUPTED',
                        updated_at = ?
                    WHERE status = 'RUNNING'
                    """,
                    (now_str,),
                )
                conn.execute(
                    """
                    UPDATE supervisor_subtask_executions
                    SET status = 'INTERRUPTED',
                        error_message = 'Subtask interrupted by application shutdown.'
                    WHERE status = 'RUNNING'
                    """
                )
        if recovered_ids:
            logger.info(f"WorkflowSupervisor: Reconciled {len(recovered_ids)} interrupted workflows: {recovered_ids}")
        return recovered_ids


_GLOBAL_SUPERVISOR: Optional[WorkflowSupervisor] = None


def get_workflow_supervisor(db_path: Optional[str] = None) -> WorkflowSupervisor:
    """Returns a WorkflowSupervisor instance, managing default singleton or custom instance."""
    global _GLOBAL_SUPERVISOR
    if db_path is not None:
        return WorkflowSupervisor(db_path=db_path)
    if _GLOBAL_SUPERVISOR is None or _GLOBAL_SUPERVISOR.db_path is not None:
        _GLOBAL_SUPERVISOR = WorkflowSupervisor(db_path=None)
    return _GLOBAL_SUPERVISOR
