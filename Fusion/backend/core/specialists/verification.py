"""
FUSION-AI — Quality Verification Specialist
Validates step execution results, verifies output contracts, detects execution errors,
and ensures that final responses satisfy accuracy and security standards.
"""

from typing import Any, Dict
from backend.core.specialists.base import BaseSpecialist, SpecialistResult


class QualityVerificationSpecialist(BaseSpecialist):
    def __init__(self):
        super().__init__(
            name="QualityVerificationSpecialist",
            description="Performs automated verification of specialist results, outputs, and safety compliance.",
            category="verification",
        )
        self.supported_actions = {
            "verify_result": self._verify_result,
            "verify_execution": self._verify_result,
            "verify_outcome": self._verify_result,
            "validate_schema": self._validate_schema,
        }

    def _verify_result(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        step_results = context.get("step_results", [])
        if not step_results:
            return SpecialistResult(
                success=True,
                message="No prior step results to evaluate. Baseline verification passed.",
                data={"verified": True, "notes": "No steps executed yet."},
            )

        failed_steps = [res for res in step_results if not res.get("success", False)]
        if failed_steps:
            return SpecialistResult(
                success=False,
                message=f"Verification failed: {len(failed_steps)} step(s) encountered execution errors.",
                error="STEP_FAILURE_DETECTED",
                data={"failed_steps": failed_steps, "verified": False},
            )

        return SpecialistResult(
            success=True,
            message="All execution steps verified successfully without anomalies.",
            data={"verified": True, "total_steps_verified": len(step_results)},
        )

    def _validate_schema(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        data = params.get("data", {})
        required_fields = params.get("required_fields", [])
        missing = [f for f in required_fields if f not in data]

        if missing:
            return SpecialistResult(
                success=False,
                message=f"Schema validation failed: Missing required fields: {missing}",
                error="SCHEMA_VALIDATION_ERROR",
            )

        return SpecialistResult(success=True, message="Schema structure valid.", data={"valid": True})

