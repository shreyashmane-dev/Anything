"""
FUSION-AI — Central Tool Execution Engine (Phase 6)
Coordinates the complete lifecycle of tool execution:
1. Tool resolution & contract validation
2. User ownership & platform compatibility checks
3. Risk assessment & confirmation enforcement
4. Idempotency & duplicate execution prevention
5. Controlled adapter dispatch
6. Independent postcondition verification
7. Structured error classification & safe bounded recovery
8. Transactional persistence in SQLite
"""

from typing import Any, Dict, Optional, Tuple
import json
import logging
import threading
import time
import uuid
from datetime import datetime

from backend.core.database import get_db
from backend.core.security.audit import log_security_event
from backend.core.security.guardrails import is_emergency_stop_active
from backend.core.tools.contracts import (
    RiskLevel,
    SafetyCategory,
    ToolDefinition,
    ToolErrorCode,
    ToolExecutionResult,
    VerificationResult,
    VerificationStatus,
)
from backend.core.tools.registry import ToolRegistry, get_tool_registry
from backend.core.tools.verifier import ExecutionVerifier
from backend.core.tools.recovery import ExecutionRecoveryManager

logger = logging.getLogger("fusion.tools.engine")


class IdempotencyLeaseManager:
    """
    Guarantees concurrency safety for idempotent tool executions.
    Two simultaneous requests with the same idempotency key will never
    execute the same side effect twice.
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._in_flight: Dict[str, str] = {}
        self._completed: Dict[str, ToolExecutionResult] = {}

    def get_completed(self, key: str) -> Optional[ToolExecutionResult]:
        with self._cv:
            return self._completed.get(key)

    def acquire_lease(self, key: str, user_id: str, timeout: float = 10.0) -> Tuple[bool, bool, Optional[ToolExecutionResult]]:
        """
        Attempts to acquire an execution lease for the idempotency key.
        If another thread holds the lease, waits on condition variable for it to complete.
        Returns: (acquired: bool, was_in_flight: bool, cached_result: Optional[ToolExecutionResult])
        """
        start = time.time()
        with self._cv:
            if key in self._completed:
                return False, True, self._completed[key]

            was_in_flight = False
            while key in self._in_flight:
                was_in_flight = True
                elapsed = time.time() - start
                remaining = timeout - elapsed
                if remaining <= 0:
                    return False, True, None
                self._cv.wait(timeout=remaining)
                if key in self._completed:
                    return False, True, self._completed[key]

            self._in_flight[key] = user_id
            return True, was_in_flight, None

    def record_completion(self, key: str, result: ToolExecutionResult) -> None:
        """Stores the result and wakes up all concurrent waiters."""
        with self._cv:
            self._completed[key] = result
            self._in_flight.pop(key, None)
            self._cv.notify_all()

    def release_lease(self, key: str) -> None:
        """Releases the execution lease without completion (e.g. on unhandled crash)."""
        with self._cv:
            self._in_flight.pop(key, None)
            self._cv.notify_all()
            self._cv.notify_all()


class ToolExecutionEngine:
    """The central execution engine controlling all tool invocations in FUSION-AI."""

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        verifier: Optional[ExecutionVerifier] = None,
        recovery: Optional[ExecutionRecoveryManager] = None,
        db_path: Optional[str] = None,
    ):
        self.registry = registry or get_tool_registry()
        self.verifier = verifier or ExecutionVerifier(db_path=db_path)
        self.recovery = recovery or ExecutionRecoveryManager(verifier=self.verifier)
        self.db_path = db_path
        self._lease_manager = IdempotencyLeaseManager()

    def execute_tool(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        user_id: str,
        task_id: Optional[str] = None,
        step_id: Optional[str] = None,
        step_number: int = 1,
        confirmed: bool = False,
        idempotency_key: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> ToolExecutionResult:
        """
        Executes a registered tool through controlled adapters with independent verification.
        Enforces user ownership, argument schemas, safety gates, and error taxonomy.
        """
        start_time = time.time()
        context = dict(context or {})
        context["user_id"] = user_id
        if self.db_path and "db_path" not in context:
            context["db_path"] = self.db_path
        if task_id:
            context["task_id"] = task_id

        # ── 0. Emergency Stop Interlock Check ─────────────────────────────────
        if is_emergency_stop_active():
            log_security_event("TOOL_EXECUTION_BLOCKED", tool_name, "denied", user_id=user_id)
            return ToolExecutionResult(
                success=False,
                tool_id=tool_name,
                action=tool_name,
                error="Operation halted: Emergency Stop Interlock is currently active.",
                error_code=ToolErrorCode.PERMISSION_DENIED,
                message="Emergency Stop Interlock is active.",
            )

        # ── 1. Tool Resolution ────────────────────────────────────────────────
        tool = self.registry.get(tool_name)
        if not tool:
            logger.error(f"Unregistered tool invocation attempted: '{tool_name}'")
            return self._record_and_return(
                task_id=task_id,
                step_number=step_number,
                step_id=step_id,
                tool_name=tool_name,
                parameters=parameters,
                success=False,
                error=f"Tool '{tool_name}' is not registered in the tool registry.",
                error_code=ToolErrorCode.TOOL_NOT_FOUND,
                start_time=start_time,
                idempotency_key=idempotency_key,
                user_id=user_id,
            )

        adapter = self.registry.get_adapter(tool_name)

        # ── 2. Platform Availability Check ────────────────────────────────────
        if adapter:
            available, reason = adapter.check_availability(tool_name)
            if not available:
                return self._record_and_return(
                    task_id=task_id,
                    step_number=step_number,
                    step_id=step_id,
                    tool_name=tool.name,
                    parameters=parameters,
                    success=False,
                    error=reason or f"Tool '{tool_name}' is not available on this platform.",
                    error_code=ToolErrorCode.UNSUPPORTED_PLATFORM,
                    start_time=start_time,
                    idempotency_key=idempotency_key,
                    user_id=user_id,
                )

        # ── 3. Parameter Validation ───────────────────────────────────────────
        validation_error = tool.validate_inputs(parameters)
        if validation_error:
            return self._record_and_return(
                task_id=task_id,
                step_number=step_number,
                step_id=step_id,
                tool_name=tool.name,
                parameters=parameters,
                success=False,
                error=validation_error,
                error_code=ToolErrorCode.INVALID_ARGUMENTS,
                start_time=start_time,
                idempotency_key=idempotency_key,
                user_id=user_id,
            )

        # ── 4. Confirmation & Risk Authorization Gate ─────────────────────────
        if tool.is_confirmation_required(confirmed=confirmed):
            log_security_event("CONFIRMATION_REQUIRED", tool.name, "denied", user_id=user_id)
            return self._record_and_return(
                task_id=task_id,
                step_number=step_number,
                step_id=step_id,
                tool_name=tool.name,
                parameters=parameters,
                success=False,
                error=f"The operation '{tool.name}' requires explicit user authorization before execution.",
                error_code=ToolErrorCode.CONFIRMATION_REQUIRED,
                start_time=start_time,
                idempotency_key=idempotency_key,
                user_id=user_id,
            )

        # ── 5. Idempotency Check (Duplicate Execution Prevention) ─────────────
        has_lease = False
        if idempotency_key:
            cached_result = self._check_idempotent_execution(idempotency_key, user_id)
            if cached_result:
                logger.info(f"Idempotent replay detected for key '{idempotency_key}'. Returning verified cache.")
                return cached_result

            acquired, was_in_flight, cached_result = self._lease_manager.acquire_lease(idempotency_key, user_id, timeout=10.0)
            if cached_result:
                return cached_result
            if was_in_flight:
                cached_result = self._check_idempotent_execution(idempotency_key, user_id)
                if cached_result:
                    if acquired:
                        self._lease_manager.record_completion(idempotency_key, cached_result)
                    return cached_result
            if not acquired:
                return self._record_and_return(
                    task_id=task_id,
                    step_number=step_number,
                    step_id=step_id,
                    tool_name=tool.name,
                    parameters=parameters,
                    success=False,
                    error=f"A concurrent operation with idempotency key '{idempotency_key}' is already in progress.",
                    error_code=ToolErrorCode.DUPLICATE_EXECUTION,
                    start_time=start_time,
                    idempotency_key=idempotency_key,
                    user_id=user_id,
                )
            has_lease = True

        try:
            # ── 6. Adapter Dispatch with Safe Bounded Recovery ────────────────────
            max_attempts = (tool.max_retries + 1) if tool.max_retries > 0 else (2 if tool.idempotent else 1)
            attempt = 0
            last_error: Optional[str] = None
            last_error_code: Optional[ToolErrorCode] = None
            data: Dict[str, Any] = {}
            execution_succeeded = False

            while attempt < max_attempts:
                attempt += 1
                try:
                    if adapter:
                        data = adapter.execute(tool.action, parameters, context)
                    else:
                        raise RuntimeError(f"No execution adapter bound to tool '{tool.name}'.")

                    execution_succeeded = True
                    break

                except TimeoutError as te:
                    last_error = f"Execution timed out after {tool.timeout_seconds}s: {str(te)}"
                    last_error_code = ToolErrorCode.TIMEOUT

                    # Probe postcondition: did it actually succeed before timeout?
                    probe_res = self.recovery.investigate_ambiguous_failure(tool, parameters, context)
                    if probe_res and probe_res.status == VerificationStatus.VERIFIED:
                        execution_succeeded = True
                        data = {"timeout_recovered": True, "probe": probe_res.actual_observations}
                        break

                except PermissionError as pe:
                    last_error = f"Permission denied: {str(pe)}"
                    last_error_code = ToolErrorCode.PERMISSION_DENIED
                    break  # Never retry permission denials

                except FileNotFoundError as fnf:
                    last_error = f"Resource not found: {str(fnf)}"
                    last_error_code = ToolErrorCode.RESOURCE_UNAVAILABLE
                    break

                except Exception as e:
                    last_error = str(e)
                    last_error_code = ToolErrorCode.ADAPTER_FAILURE

                # Evaluate retry safety
                retry_safe, _ = self.recovery.is_retry_safe(tool, last_error_code, attempt)
                if not retry_safe or attempt >= max_attempts:
                    break

                logger.warning(f"Transient error on '{tool.name}' (attempt {attempt}). Retrying...")
                time.sleep(0.1 * (2 ** (attempt - 1)))

            # If execution failed across all attempts
            if not execution_succeeded:
                return self._record_and_return(
                    task_id=task_id,
                    step_number=step_number,
                    step_id=step_id,
                    tool_name=tool.name,
                    parameters=parameters,
                    success=False,
                    error=last_error or "Execution failed.",
                    error_code=last_error_code or ToolErrorCode.ADAPTER_FAILURE,
                    retry_count=attempt - 1,
                    start_time=start_time,
                    idempotency_key=idempotency_key,
                    user_id=user_id,
                )

            # ── 7. Independent Postcondition Verification ─────────────────────────
            verification_result: Optional[VerificationResult] = None
            if tool.verification_supported:
                verification_result = self.verifier.verify_postconditions(
                    tool=tool,
                    parameters=parameters,
                    output=data,
                    context=context,
                )

                # If the independent verification fails, execution is NOT marked verified!
                if verification_result.status == VerificationStatus.FAILED:
                    fail_msg = verification_result.failure_reason or "Postcondition verification check failed."
                    logger.warning(f"Tool '{tool.name}' executed but failed independent verification: {fail_msg}")
                    return self._record_and_return(
                        task_id=task_id,
                        step_number=step_number,
                        step_id=step_id,
                        tool_name=tool.name,
                        parameters=parameters,
                        success=False,
                        data=data,
                        error=fail_msg,
                        error_code=ToolErrorCode.VERIFICATION_FAILED,
                        verification=verification_result,
                        retry_count=attempt - 1,
                        start_time=start_time,
                        idempotency_key=idempotency_key,
                        user_id=user_id,
                    )

            # Respect explicit failure flag returned by adapter payload
            if isinstance(data, dict) and data.get("success") is False:
                fail_msg = data.get("message") or data.get("error") or f"Tool '{tool.name}' reported failure."
                return self._record_and_return(
                    task_id=task_id,
                    step_number=step_number,
                    step_id=step_id,
                    tool_name=tool.name,
                    parameters=parameters,
                    success=False,
                    data=data,
                    error=fail_msg,
                    error_code=ToolErrorCode.ADAPTER_FAILURE,
                    verification=verification_result,
                    retry_count=attempt - 1,
                    start_time=start_time,
                    idempotency_key=idempotency_key,
                    message=fail_msg,
                    user_id=user_id,
                )

            # ── 8. Success & Persistence ──────────────────────────────────────────
            log_security_event("TOOL_EXECUTION_SUCCESS", tool.name, "allowed", user_id=user_id)
            if verification_result and verification_result.status == VerificationStatus.UNVERIFIABLE:
                default_msg = f"Tool '{tool.name}' executed, but postcondition is unverified."
            else:
                default_msg = f"Tool '{tool.name}' executed and verified successfully."

            return self._record_and_return(
                task_id=task_id,
                step_number=step_number,
                step_id=step_id,
                tool_name=tool.name,
                parameters=parameters,
                success=True,
                data=data,
                verification=verification_result,
                retry_count=attempt - 1,
                start_time=start_time,
                idempotency_key=idempotency_key,
                message=data.get("message", default_msg),
                user_id=user_id,
            )
        finally:
            if has_lease and idempotency_key:
                self._lease_manager.release_lease(idempotency_key)

    def _check_idempotent_execution(self, idempotency_key: str, user_id: str) -> Optional[ToolExecutionResult]:
        """Checks if a matching idempotency key was previously verified in memory or SQLite."""
        mem_cached = self._lease_manager.get_completed(idempotency_key)
        if mem_cached:
            return mem_cached

        try:
            with get_db(self.db_path) as conn:
                row = conn.execute(
                    """
                    SELECT ts.* FROM task_steps ts
                    LEFT JOIN task_executions te ON ts.task_id = te.id
                    WHERE ts.idempotency_key = ? AND (te.user_id = ? OR ts.task_id LIKE 'standalone_%' OR ts.task_id IS NULL) AND ts.status = 'success'
                    ORDER BY ts.executed_at DESC LIMIT 1
                    """,
                    (idempotency_key, user_id),
                ).fetchone()

                if row:
                    d = dict(row)
                    output_data = json.loads(d.get("output_json") or "{}")
                    evidence_data = json.loads(d.get("verification_evidence_json") or "{}")
                    v_res = VerificationResult(
                        status=VerificationStatus(d.get("verification_status") or "VERIFIED"),
                        method="idempotent_cache_hit",
                        expected_postconditions={"idempotency_key": idempotency_key},
                        actual_observations=evidence_data,
                    )
                    cached = ToolExecutionResult(
                        success=True,
                        tool_id=d.get("tool_id") or d.get("action"),
                        action=d.get("action"),
                        data=output_data,
                        verification=v_res,
                        message="Idempotent replay: previous verified execution returned.",
                    )
                    self._lease_manager.record_completion(idempotency_key, cached)
                    return cached
        except Exception as e:
            logger.debug(f"Idempotency lookup note: {e}")
        return None

    def _record_and_return(
        self,
        task_id: Optional[str],
        step_number: int,
        step_id: Optional[str],
        tool_name: str,
        parameters: Dict[str, Any],
        success: bool,
        data: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        error_code: Optional[ToolErrorCode] = None,
        verification: Optional[VerificationResult] = None,
        retry_count: int = 0,
        start_time: float = 0.0,
        idempotency_key: Optional[str] = None,
        message: str = "",
        user_id: Optional[str] = None,
    ) -> ToolExecutionResult:
        """Persists execution record to SQLite and constructs standardized result."""
        data = data or {}
        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        exec_ms = round((time.time() - start_time) * 1000, 2)
        v_status = verification.status.value if verification else (VerificationStatus.VERIFIED.value if success else VerificationStatus.FAILED.value)
        v_evidence = json.dumps(verification.to_dict() if verification else {})

        # Redact sensitive parameters before writing to audit/db
        clean_params = dict(parameters)
        for sensitive_key in ("password", "token", "secret", "api_key", "pin"):
            if sensitive_key in clean_params:
                clean_params[sensitive_key] = "[REDACTED]"

        if task_id:
            db_row_id = f"stp_{uuid.uuid4().hex[:10]}"
            logical_step_id = step_id or f"step_{step_number}"
            status_val = "success" if success else "failed"

            try:
                with get_db(self.db_path) as conn:
                    # Check if step row already exists
                    existing = conn.execute(
                        "SELECT id FROM task_steps WHERE task_id = ? AND step_number = ?",
                        (task_id, step_number),
                    ).fetchone()

                    if existing:
                        conn.execute(
                            """
                            UPDATE task_steps
                            SET tool_id = ?,
                                status = ?,
                                output_json = ?,
                                verified = ?,
                                verification_status = ?,
                                verification_evidence_json = ?,
                                error_message = ?,
                                error_code = ?,
                                retry_count = ?,
                                idempotency_key = ?,
                                updated_at = ?
                            WHERE task_id = ? AND step_number = ?
                            """,
                            (
                                tool_name,
                                status_val,
                                json.dumps(data),
                                success and (v_status == VerificationStatus.VERIFIED.value),
                                v_status,
                                v_evidence,
                                error,
                                error_code.value if error_code else None,
                                retry_count,
                                idempotency_key,
                                now_str,
                                task_id,
                                step_number,
                            ),
                        )
                    else:
                        conn.execute(
                            "INSERT OR IGNORE INTO task_executions (id, user_id, prompt, status) VALUES (?, ?, ?, 'running')",
                            (task_id, user_id or "usr_system", f"Tool execution: {tool_name}"),
                        )
                        conn.execute(
                            """
                            INSERT INTO task_steps (
                                id, task_id, step_number, step_id, specialist_name, action,
                                parameters_json, status, output_json, verified,
                                tool_id, verification_status, verification_evidence_json,
                                error_message, error_code, retry_count, idempotency_key,
                                executed_at, updated_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                db_row_id,
                                task_id,
                                step_number,
                                logical_step_id,
                                "ToolEngine",
                                tool_name,
                                json.dumps(clean_params),
                                status_val,
                                json.dumps(data),
                                success and (v_status == VerificationStatus.VERIFIED.value),
                                tool_name,
                                v_status,
                                v_evidence,
                                error,
                                error_code.value if error_code else None,
                                retry_count,
                                idempotency_key,
                                now_str,
                                now_str,
                            ),
                        )
            except Exception as e:
                logger.error(f"Failed to record task_step in database: {e}")

        res = ToolExecutionResult(
            success=success,
            tool_id=tool_name,
            action=tool_name,
            data=data,
            error=error,
            error_code=error_code,
            verification=verification,
            retry_count=retry_count,
            execution_time_ms=exec_ms,
            message=message or error or f"Tool '{tool_name}' completed.",
        )
        if success and idempotency_key:
            self._lease_manager.record_completion(idempotency_key, res)
        return res


_GLOBAL_TOOL_ENGINE: Optional[ToolExecutionEngine] = None


def get_tool_engine(db_path: Optional[str] = None) -> ToolExecutionEngine:
    """Returns singleton central tool execution engine."""
    global _GLOBAL_TOOL_ENGINE
    if db_path is not None:
        return ToolExecutionEngine(db_path=db_path)
    if _GLOBAL_TOOL_ENGINE is None or _GLOBAL_TOOL_ENGINE.db_path is not None:
        _GLOBAL_TOOL_ENGINE = ToolExecutionEngine(db_path=None)
    return _GLOBAL_TOOL_ENGINE
