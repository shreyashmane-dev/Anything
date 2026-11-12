"""
FUSION-AI — OpenAI Token Usage, Pricing & Cost-Control Guardrail System
Tracks granular token metrics, estimates costs in USD and INR, provides monthly
spending allowances, and enforces strict application-side limits to prevent unexpected charges.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
import os
import uuid
import logging

from backend.core.database import get_db
from backend.core.settings import get_settings

logger = logging.getLogger("fusion.llm.pricing")

# Configurable Model Pricing per 1 Million Tokens (USD)
# Source: OpenAI Official Pricing (Updated 2025/2026)
MODEL_PRICING_PER_1M: Dict[str, Dict[str, float]] = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-2024-08-06": {"input": 2.50, "output": 10.00},
    "gpt-4-turbo": {"input": 10.00, "output": 30.00},
    "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
    "o3-mini": {"input": 1.10, "output": 4.40},
    "o1-mini": {"input": 3.00, "output": 12.00},
}

DEFAULT_PRICING = {"input": 0.15, "output": 0.60}
DEFAULT_USD_TO_INR = 87.0


def get_model_rates(model_name: str) -> Dict[str, float]:
    """Retrieves token pricing per 1M tokens for a given model, with safe fallback."""
    clean_name = (model_name or "gpt-4o-mini").lower().strip()
    for key, rates in MODEL_PRICING_PER_1M.items():
        if key in clean_name:
            return rates
    return DEFAULT_PRICING


def calculate_token_cost_usd(model_name: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Calculates estimated cost in USD based on model pricing per 1M tokens."""
    rates = get_model_rates(model_name)
    input_cost = (prompt_tokens / 1_000_000.0) * rates["input"]
    output_cost = (completion_tokens / 1_000_000.0) * rates["output"]
    return round(input_cost + output_cost, 6)


def usd_to_inr(cost_usd: float, rate: Optional[float] = None) -> float:
    """Converts USD cost to INR using configured exchange rate."""
    effective_rate = rate or get_settings().openai_usd_to_inr_rate
    return round(cost_usd * effective_rate, 4)


def record_openai_usage(
    user_id: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    request_id: Optional[str] = None,
    purpose: str = "chat",
    status: str = "success",
    error_message: Optional[str] = None,
    usd_to_inr_rate: Optional[float] = None,
) -> Dict[str, Any]:
    """Persists an immutable token usage and cost record into SQLite."""
    total_tokens = prompt_tokens + completion_tokens
    cost_usd = calculate_token_cost_usd(model, prompt_tokens, completion_tokens)
    cost_inr = usd_to_inr(cost_usd, usd_to_inr_rate)
    record_id = f"usg_{uuid.uuid4().hex[:12]}"

    try:
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO openai_usage (
                    id, user_id, request_id, model, prompt_tokens, completion_tokens,
                    total_tokens, estimated_cost_usd, estimated_cost_inr, purpose,
                    status, error_message, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (
                    record_id,
                    user_id,
                    request_id,
                    model,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    cost_usd,
                    cost_inr,
                    purpose,
                    status,
                    error_message,
                ),
            )
    except Exception as e:
        logger.warning(f"Failed to record OpenAI token usage in SQLite: {e}")

    return {
        "id": record_id,
        "model": model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "estimated_cost_usd": cost_usd,
        "estimated_cost_inr": cost_inr,
    }


def get_monthly_spending_summary(
    user_id: str,
    month_str: Optional[str] = None,
    allowance_inr: Optional[float] = None,
    warning_threshold: float = 0.8,
) -> Dict[str, Any]:
    """
    Computes cumulative monthly tokens, requests, and estimated spend in INR and USD.
    month_str format: 'YYYY-MM' (defaults to current UTC month).
    """
    target_month = month_str or datetime.utcnow().strftime("%Y-%m")
    effective_allowance = allowance_inr if allowance_inr is not None else get_settings().openai_monthly_allowance_inr

    try:
        with get_db() as conn:
            row = conn.execute(
                """
                SELECT 
                    COUNT(id) as total_requests,
                    COALESCE(SUM(prompt_tokens), 0) as total_prompt_tokens,
                    COALESCE(SUM(completion_tokens), 0) as total_completion_tokens,
                    COALESCE(SUM(total_tokens), 0) as total_tokens,
                    COALESCE(SUM(estimated_cost_usd), 0.0) as total_cost_usd,
                    COALESCE(SUM(estimated_cost_inr), 0.0) as total_cost_inr
                FROM openai_usage
                WHERE user_id = ?
                  AND strftime('%Y-%m', created_at) = ?
                  AND status = 'success'
                """,
                (user_id, target_month),
            ).fetchone()

            recent_rows = conn.execute(
                """
                SELECT id, request_id, model, total_tokens, estimated_cost_inr, purpose, status, created_at
                FROM openai_usage
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT 10
                """,
                (user_id,),
            ).fetchall()
            recent_records = [dict(r) for r in recent_rows]

    except Exception as e:
        logger.warning(f"Failed to query monthly OpenAI spending: {e}")
        row = None
        recent_records = []

    spent_inr = round(float(row["total_cost_inr"]) if row else 0.0, 4)
    spent_usd = round(float(row["total_cost_usd"]) if row else 0.0, 6)
    total_tokens = int(row["total_tokens"]) if row else 0
    total_requests = int(row["total_requests"]) if row else 0
    prompt_tokens = int(row["total_prompt_tokens"]) if row else 0
    completion_tokens = int(row["total_completion_tokens"]) if row else 0

    remaining_inr = max(0.0, round(effective_allowance - spent_inr, 2))
    percent_used = round((spent_inr / effective_allowance * 100.0), 1) if effective_allowance > 0 else 100.0

    is_exceeded = effective_allowance <= 0 or spent_inr >= effective_allowance
    is_warning = (not is_exceeded) and (effective_allowance > 0) and (spent_inr >= effective_allowance * warning_threshold)

    return {
        "month": target_month,
        "allowance_inr": effective_allowance,
        "spent_inr": spent_inr,
        "spent_usd": spent_usd,
        "remaining_inr": remaining_inr,
        "percent_used": percent_used,
        "total_requests": total_requests,
        "total_tokens": total_tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "is_exceeded": is_exceeded,
        "is_warning": is_warning,
        "warning_threshold": warning_threshold,
        "is_estimate": True,
        "disclaimer": (
            "NOTICE: Application-side usage tracking provides proactive local estimates based on reported token counts. "
            "It is not a guaranteed provider-side billing cap. Please configure hard billing limits in your OpenAI Platform dashboard."
        ),
        "recent_records": recent_records,
    }


def check_spending_guardrail(
    user_id: str,
    allowance_inr: Optional[float] = None,
    warning_threshold: float = 0.8,
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Pre-flight guardrail check before making any paid OpenAI call.
    Returns: (is_allowed, reason_message, spending_summary)
    """
    summary = get_monthly_spending_summary(user_id, allowance_inr=allowance_inr, warning_threshold=warning_threshold)

    # 1. Zero-spending allowance protection (mandatory default ₹0)
    if summary["allowance_inr"] <= 0.0:
        return (
            False,
            "OpenAI requests disabled: Monthly spending allowance is currently ₹0. "
            "Configure a non-zero spending limit in Settings to authorize cloud intelligence calls.",
            summary,
        )

    # 2. Hard budget limit reached
    if summary["spent_inr"] >= summary["allowance_inr"]:
        return (
            False,
            f"Monthly spending limit reached (₹{summary['spent_inr']:.2f} / ₹{summary['allowance_inr']:.2f}). "
            "Paid OpenAI requests are paused to prevent unexpected charges. Falling back to local intelligence.",
            summary,
        )

    # 3. Approaching limit warning
    if summary["is_warning"]:
        return (
            True,
            f"Warning: Monthly OpenAI spending is at {summary['percent_used']}% of allowance "
            f"(₹{summary['spent_inr']:.2f} of ₹{summary['allowance_inr']:.2f}).",
            summary,
        )

    return (True, "Within monthly spending allowance.", summary)
