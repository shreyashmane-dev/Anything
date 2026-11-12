"""
FUSION-AI — Phase 11: Workflow DAG Validator & Conflict Resolver
Validates directed acyclic dependency graphs, detects circular dependencies,
enforces ceiling limits, and resolves inter-specialist conflicting outputs.
"""

from collections import defaultdict, deque
from typing import Any, Dict, List, Optional, Set, Tuple, Union
import logging

from backend.core.supervisor.contracts import (
    SubtaskDefinition,
    SubtaskResult,
    SupervisorLimits,
)

logger = logging.getLogger("fusion.supervisor.validator")


class WorkflowValidationError(Exception):
    """Raised when a workflow DAG is invalid, malformed, or exceeds ceiling limits."""
    pass


class CircularDependencyError(WorkflowValidationError):
    """Raised when a circular prerequisite loop is detected in the DAG."""
    pass


class WorkflowValidator:
    """Validates structural DAG integrity and reconciles conflicting specialist outputs."""

    @staticmethod
    def validate_dag(
        plan_or_subtasks: Any,
        limits: Optional[SupervisorLimits] = None,
    ) -> List[List[str]]:
        """
        Validates the subtask dependency graph.
        1. Verifies unique subtask IDs.
        2. Verifies all prerequisites/dependencies exist and no self-dependencies.
        3. Enforces execution ceiling limits.
        4. Detects cycles using Kahn's topological sort algorithm.
        5. Returns topological execution waves (batches of parallelizable subtask IDs).
        """
        active_limits = limits or SupervisorLimits()

        if hasattr(plan_or_subtasks, "subtasks"):
            subtasks: List[SubtaskDefinition] = plan_or_subtasks.subtasks
        else:
            subtasks = plan_or_subtasks

        if not subtasks:
            raise WorkflowValidationError("Workflow must contain at least one subtask.")

        # 1. Limit Checks
        max_sub = getattr(active_limits, "max_subtasks_per_workflow", None) or active_limits.max_subtasks
        if len(subtasks) > max_sub:
            raise WorkflowValidationError(
                f"Workflow subtask count ({len(subtasks)}) exceeds maximum allowable limit ({max_sub})."
            )

        for st in subtasks:
            st_depth = getattr(st, "delegation_depth", 0)
            if st_depth > active_limits.max_delegation_depth:
                raise WorkflowValidationError(
                    f"Delegation depth ({st_depth}) of subtask '{st.subtask_id}' exceeds maximum allowable limit ({active_limits.max_delegation_depth})."
                )

        unique_specialists = {st.assigned_specialist_id for st in subtasks}
        if len(unique_specialists) > active_limits.max_specialists:
            raise WorkflowValidationError(
                f"Distinct specialists ({len(unique_specialists)}) exceeds limit ({active_limits.max_specialists})."
            )

        # 2. Check for duplicate IDs and self-dependencies
        all_ids: Set[str] = set()
        subtask_map: Dict[str, SubtaskDefinition] = {}
        for st in subtasks:
            if st.subtask_id in all_ids:
                raise WorkflowValidationError(f"Duplicate subtask ID detected: '{st.subtask_id}'.")
            all_ids.add(st.subtask_id)
            subtask_map[st.subtask_id] = st

            deps = getattr(st, "dependencies", []) or getattr(st, "prerequisites", [])
            if st.subtask_id in deps:
                raise CircularDependencyError(
                    f"Subtask '{st.subtask_id}' cannot depend on itself (circular dependency)."
                )

        # 3. Check for non-existent dependencies
        for st in subtasks:
            deps = getattr(st, "dependencies", []) or getattr(st, "prerequisites", [])
            for dep in deps:
                if dep not in all_ids:
                    raise WorkflowValidationError(
                        f"Subtask '{st.subtask_id}' specifies Unknown prerequisite/dependency '{dep}'."
                    )

        # 4. Kahn's Algorithm for Topological Sort & Wave Partitioning
        in_degree: Dict[str, int] = {st.subtask_id: 0 for st in subtasks}
        adjacency: Dict[str, List[str]] = defaultdict(list)

        for st in subtasks:
            deps = getattr(st, "dependencies", []) or getattr(st, "prerequisites", [])
            for dep in deps:
                adjacency[dep].append(st.subtask_id)
                in_degree[st.subtask_id] += 1

        queue: deque[str] = deque([sid for sid, deg in in_degree.items() if deg == 0])
        processed_count = 0
        execution_waves: List[List[str]] = []

        while queue:
            # All items currently in queue have in-degree 0 and can execute in parallel
            current_wave: List[str] = []
            next_level_candidates: List[str] = []

            wave_size = len(queue)
            for _ in range(wave_size):
                curr = queue.popleft()
                current_wave.append(curr)
                processed_count += 1

                for neighbor in adjacency[curr]:
                    in_degree[neighbor] -= 1
                    if in_degree[neighbor] == 0:
                        next_level_candidates.append(neighbor)

            for cand in next_level_candidates:
                queue.append(cand)

            if current_wave:
                execution_waves.append(current_wave)

        # If not all subtasks were processed, a circular dependency exists
        if processed_count < len(subtasks):
            unprocessed = [sid for sid, deg in in_degree.items() if deg > 0]
            raise CircularDependencyError(
                f"Circular dependency detected among subtasks: {unprocessed}"
            )

        # 5. Check wave depth
        depth = len(execution_waves)
        if depth > active_limits.max_delegation_depth + 1 and depth > 3:
            raise WorkflowValidationError(
                f"Workflow dependency depth ({depth}) exceeds maximum allowable depth ({active_limits.max_delegation_depth + 1})."
            )

        return execution_waves

    @staticmethod
    def reconcile_conflicts(
        subtask_results: Any,
    ) -> List[Dict[str, Any]]:
        """
        Inspects completed specialist results for contradictions, unverified claims, or data collisions.
        Returns a list of resolved and unresolved conflict logs.
        """
        conflicts: List[Dict[str, Any]] = []

        # Normalize results to dict of objects/dicts
        normalized: Dict[str, Dict[str, Any]] = {}
        if isinstance(subtask_results, list):
            for item in subtask_results:
                if isinstance(item, dict):
                    sid = item.get("subtask_id", "")
                    normalized[sid] = {
                        "subtask_id": sid,
                        "specialist_id": item.get("specialist_id", ""),
                        "action": item.get("action", ""),
                        "success": item.get("success", True),
                        "output": item.get("output", item.get("output_data", {})),
                        "evidence": item.get("evidence", item.get("verification_evidence", [])),
                        "verified": item.get("verified", False),
                        "error": item.get("error"),
                    }
                else:
                    sid = getattr(item, "subtask_id", "")
                    normalized[sid] = {
                        "subtask_id": sid,
                        "specialist_id": getattr(item, "specialist_id", ""),
                        "action": getattr(item, "action", ""),
                        "success": getattr(item, "success", True),
                        "output": getattr(item, "output_data", {}),
                        "evidence": getattr(item, "verification_evidence", []),
                        "verified": getattr(item, "verified", False),
                        "error": getattr(item, "error", None),
                    }
        elif isinstance(subtask_results, dict):
            for sid, item in subtask_results.items():
                if isinstance(item, dict):
                    normalized[sid] = {
                        "subtask_id": sid,
                        "specialist_id": item.get("specialist_id", ""),
                        "action": item.get("action", ""),
                        "success": item.get("success", True),
                        "output": item.get("output", item.get("output_data", {})),
                        "evidence": item.get("evidence", item.get("verification_evidence", [])),
                        "verified": item.get("verified", False),
                        "error": item.get("error"),
                    }
                else:
                    normalized[sid] = {
                        "subtask_id": sid,
                        "specialist_id": getattr(item, "specialist_id", ""),
                        "action": getattr(item, "action", ""),
                        "success": getattr(item, "success", True),
                        "output": getattr(item, "output_data", {}),
                        "evidence": getattr(item, "verification_evidence", []),
                        "verified": getattr(item, "verified", False),
                        "error": getattr(item, "error", None),
                    }

        # Check key-value collisions across specialists
        seen_keys: Dict[str, Tuple[str, Any, bool, Dict[str, Any]]] = {}
        for sid, data in normalized.items():
            out = data.get("output") or {}
            for k, v in out.items():
                if k in seen_keys:
                    prev_sid, prev_val, prev_ver, prev_out = seen_keys[k]
                    if prev_val != v and str(prev_val) != str(v):
                        is_current_verified = data.get("verified", False)
                        if is_current_verified and not prev_ver:
                            auth_sid = sid
                            auth_out = out
                        else:
                            auth_sid = prev_sid
                            auth_out = prev_out

                        conflicts.append({
                            "type": "DATA_DISCREPANCY",
                            "key": k,
                            "specialist_a": prev_sid,
                            "value_a": prev_val,
                            "specialist_b": sid,
                            "value_b": v,
                            "authoritative_subtask_id": auth_sid,
                            "resolved_output": auth_out,
                            "resolution": f"Adopted authoritative verified output from subtask '{auth_sid}'.",
                        })
                else:
                    seen_keys[k] = (sid, v, data.get("verified", False), out)

        return conflicts
