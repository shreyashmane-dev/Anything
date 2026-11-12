"""
FUSION-AI — Execution Recovery & Safe Retry Engine (Phase 6)
Enforces bounded, safe recovery policies:
- Retries transient failures ONLY for idempotent or harmless actions.
- Never blindly retries uncertain side-effecting operations (e.g., SMS, external deletions).
- Probes postcondition verification before declaring failure on ambiguous timeouts.
- Integrates with Phase 5 restart recovery to reconcile interrupted operations without side effects.
"""

from typing import Any, Dict, Optional, Tuple
import logging
import time

from backend.core.tools.contracts import (
    RiskLevel,
    ToolDefinition,
    ToolErrorCode,
    VerificationResult,
    VerificationStatus,
)
from backend.core.tools.verifier import ExecutionVerifier

logger = logging.getLogger("fusion.tools.recovery")


class ExecutionRecoveryManager:
    """Manages recovery policies, safe retries, and post-timeout investigation."""

    # Error codes that represent transient, network, or resource hiccups
    TRANSIENT_ERROR_CODES = {
        ToolErrorCode.TIMEOUT,
        ToolErrorCode.RESOURCE_UNAVAILABLE,
        ToolErrorCode.ADAPTER_FAILURE,
    }

    # Tools that are inherently side-effecting and must NEVER be retried automatically
    NON_RETRYABLE_ACTIONS = {
        "send_sms",
        "delete_file",
        "remove_file",
        "install_app",
        "execute_command",
    }

    def __init__(self, verifier: Optional[ExecutionVerifier] = None):
        self.verifier = verifier or ExecutionVerifier()

    def is_retry_safe(
        self,
        tool: ToolDefinition,
        error_code: ToolErrorCode,
        attempt_count: int,
    ) -> Tuple[bool, str]:
        """
        Evaluates whether a failed execution is safe to retry automatically.
        Enforces maximum retries, idempotency, and side-effect safety.
        """
        # 1. Check max retries (attempt_count is 1 on first try, so retries so far = attempt_count - 1)
        max_retries = tool.max_retries if tool.max_retries > 0 else (1 if tool.idempotent else 0)
        retries_so_far = attempt_count - 1
        if retries_so_far >= max_retries:
            return False, f"Maximum retry limit ({max_retries}) reached."

        # 2. Permanent / Authorization errors must never be retried
        if error_code in (
            ToolErrorCode.PERMISSION_DENIED,
            ToolErrorCode.CONFIRMATION_REQUIRED,
            ToolErrorCode.CONFIRMATION_REJECTED,
            ToolErrorCode.INVALID_ARGUMENTS,
            ToolErrorCode.TOOL_NOT_FOUND,
            ToolErrorCode.UNSUPPORTED_PLATFORM,
            ToolErrorCode.CANCELLATION,
        ):
            return False, f"Error '{error_code.value}' is non-retryable."

        # 3. Guard non-retryable actions
        if tool.action in self.NON_RETRYABLE_ACTIONS:
            return False, f"Action '{tool.action}' produces sensitive external side effects and cannot be retried automatically."

        # 4. High or Critical risk tools cannot be retried without confirmation
        if tool.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            return False, f"Tools with {tool.risk_level.value} risk cannot be retried automatically."

        # 5. Idempotent read operations or safe idempotent actions with transient errors are safe
        if tool.idempotent and error_code in self.TRANSIENT_ERROR_CODES:
            return True, "Safe idempotent transient retry allowed."

        return False, f"Retry policy does not permit automated retry for action '{tool.action}'."

    def investigate_ambiguous_failure(
        self,
        tool: ToolDefinition,
        parameters: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> Optional[VerificationResult]:
        """
        When an execution encounters a timeout or connection sever on a potentially
        successful operation, probes the actual environment postcondition to establish truth.
        """
        if not tool.verification_supported:
            return None

        try:
            logger.info(f"Probing postconditions for ambiguous failure on '{tool.name}'...")
            probe_res = self.verifier.verify_postconditions(tool, parameters, {}, context)
            if probe_res.status == VerificationStatus.VERIFIED:
                logger.info(f"Ambiguous failure resolved: postcondition satisfied for '{tool.name}'.")
                return probe_res
        except Exception as e:
            logger.warning(f"Error during postcondition investigation: {e}")

        return None
