"""
FUSION-AI — Controlled Agent Execution Engine (Phase 7)
Coordinates bounded, sandboxed execution workers under strict step ceilings,
tool allowlists, execution timeouts, and immutable audit tracking.
"""

import asyncio
from datetime import datetime
import json
import logging
import time
from typing import Any, Dict, List, Optional
import uuid

from backend.core.database import get_db
from backend.core.mcp.contracts import (
    AgentExecutionResult,
    AgentStepRecord,
    ControlledAgentContract,
)
from backend.core.tools.engine import get_tool_engine
from backend.core.tools.registry import get_tool_registry

logger = logging.getLogger("fusion.mcp.agent")


class AgentExecutionLimitExceeded(Exception):
    """Raised when an agent reaches its step, tool call, or timeout ceiling."""
    pass


class AgentPermissionDenied(Exception):
    """Raised when an agent attempts to access an unauthorized tool or capability."""
    pass


class ControlledAgentRunner:
    """
    Executes a bounded objective within strict sandboxed limits.
    All tool calls route strictly through Phase 6 ToolExecutionEngine.
    """

    def __init__(self, contract: ControlledAgentContract):
        self.contract = contract
        self.step_count = 0
        self.tool_call_count = 0
        self.steps_history: List[AgentStepRecord] = []
        self._cancelled = False
        self._start_time: Optional[float] = None

    def cancel(self) -> None:
        """Signals cancellation to the running agent."""
        self._cancelled = True

    def _persist_init(self) -> None:
        """Records initial execution state in SQLite."""
        now_iso = datetime.utcnow().isoformat()
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO controlled_agent_executions (
                    id, task_id, user_id, objective, allowed_tools_json, allowed_servers_json,
                    max_steps, max_tool_calls, max_duration_seconds, step_count, tool_call_count,
                    status, output_json, evidence_json, started_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 'RUNNING', '{}', '[]', ?, ?)
                """,
                (
                    self.contract.agent_id,
                    self.contract.task_id,
                    self.contract.user_id,
                    self.contract.objective,
                    json.dumps(self.contract.allowed_tools),
                    json.dumps(self.contract.allowed_servers),
                    self.contract.max_steps,
                    self.contract.max_tool_calls,
                    self.contract.max_duration_seconds,
                    now_iso,
                    now_iso,
                ),
            )

    def _persist_completion(
        self,
        status: str,
        output: Dict[str, Any],
        evidence: List[Dict[str, Any]],
        error: Optional[str] = None,
    ) -> None:
        """Atomically updates terminal execution state in SQLite."""
        now_iso = datetime.utcnow().isoformat()
        with get_db() as conn:
            conn.execute(
                """
                UPDATE controlled_agent_executions
                SET status = ?, step_count = ?, tool_call_count = ?, output_json = ?, evidence_json = ?,
                    error_message = ?, completed_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    self.step_count,
                    self.tool_call_count,
                    json.dumps(output),
                    json.dumps(evidence),
                    error,
                    now_iso,
                    self.contract.agent_id,
                ),
            )

    def check_limits(self) -> None:
        """Enforces step, tool invocation, and duration boundaries."""
        if self._cancelled:
            raise asyncio.CancelledError("Agent execution was cancelled by user or orchestrator.")

        if self.step_count >= self.contract.max_steps:
            raise AgentExecutionLimitExceeded(
                f"Agent reached maximum allowable steps limit ({self.contract.max_steps})."
            )

        if self.tool_call_count >= self.contract.max_tool_calls:
            raise AgentExecutionLimitExceeded(
                f"Agent reached maximum allowable tool calls limit ({self.contract.max_tool_calls})."
            )

        if self._start_time:
            elapsed = time.time() - self._start_time
            if elapsed > self.contract.max_duration_seconds:
                raise AgentExecutionLimitExceeded(
                    f"Agent exceeded maximum execution duration ({self.contract.max_duration_seconds}s)."
                )

    def invoke_tool(self, tool_id: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executes an authorized tool strictly through the Phase 6 ToolExecutionEngine.
        Enforces tool allowlist and server allowlist.
        """
        self.check_limits()

        # Enforce Tool Allowlist
        if self.contract.allowed_tools and tool_id not in self.contract.allowed_tools:
            raise AgentPermissionDenied(
                f"Agent '{self.contract.agent_id}' is not authorized to invoke tool '{tool_id}'."
            )

        # Enforce MCP Server Allowlist if invoking an MCP tool
        if tool_id.startswith("mcp__"):
            parts = tool_id.split("__")
            if len(parts) >= 3:
                server_id = parts[1]
                if self.contract.allowed_servers and server_id not in self.contract.allowed_servers:
                    raise AgentPermissionDenied(
                        f"Agent is not authorized to invoke tools on MCP server '{server_id}'."
                    )

        self.tool_call_count += 1
        engine = get_tool_engine()

        # Execute through central engine
        result = engine.execute_tool(
            tool_name=tool_id,
            parameters=parameters,
            user_id=self.contract.user_id,
            task_id=self.contract.task_id,
            confirmed=True,  # Delegated agent runs authorized steps under task scope
        )

        return result.to_dict()

    async def run(self, plan_steps: Optional[List[Dict[str, Any]]] = None) -> AgentExecutionResult:
        """
        Executes bounded plan steps sequentially with verification and audit persistence.
        """
        self._start_time = time.time()
        self._persist_init()

        evidence_list: List[Dict[str, Any]] = []
        final_output: Dict[str, Any] = {}
        status = "COMPLETED"
        err_msg = None

        try:
            steps = plan_steps or []
            for step_def in steps:
                self.check_limits()
                self.step_count += 1

                step_start = time.time()
                thought = step_def.get("thought", f"Executing step {self.step_count}")
                tool_id = step_def.get("tool_id")
                params = step_def.get("parameters", {})

                step_out = None
                step_success = True
                step_error = None

                if tool_id:
                    try:
                        step_out = self.invoke_tool(tool_id, params)
                        evidence_list.append({
                            "step": self.step_count,
                            "tool_id": tool_id,
                            "success": step_out.get("success", False),
                            "verification": step_out.get("verification"),
                        })
                    except Exception as step_exc:
                        step_success = False
                        step_error = str(step_exc)
                        raise

                step_duration = (time.time() - step_start) * 1000.0
                record = AgentStepRecord(
                    step_number=self.step_count,
                    thought=thought,
                    tool_id=tool_id,
                    parameters=params,
                    output=step_out,
                    success=step_success,
                    error=step_error,
                    duration_ms=step_duration,
                )
                self.steps_history.append(record)

            final_output = {
                "objective": self.contract.objective,
                "steps_completed": self.step_count,
                "history": [s.model_dump() for s in self.steps_history],
            }
        except asyncio.CancelledError:
            status = "CANCELLED"
            err_msg = "Agent execution was cancelled."
        except AgentExecutionLimitExceeded as le:
            status = "TIMED_OUT"
            err_msg = str(le)
        except Exception as exc:
            status = "FAILED"
            err_msg = str(exc)

        elapsed_total = time.time() - self._start_time
        self._persist_completion(status, final_output, evidence_list, err_msg)

        return AgentExecutionResult(
            agent_id=self.contract.agent_id,
            task_id=self.contract.task_id,
            status=status,
            steps_executed=self.step_count,
            tool_calls_executed=self.tool_call_count,
            execution_time_seconds=elapsed_total,
            output=final_output,
            evidence=evidence_list,
            error=err_msg,
        )
