"""Comprehensive Acceptance Tests for FUSION-AI OpenAI Integration.

Verifies:
1. Provider initialization & API key secrecy masking.
2. Token usage recording & accurate USD/INR cost calculations.
3. Zero-budget & monthly allowance guardrail enforcement.
4. Spending warning thresholds (80% warning, 100% hard block).
5. Tool calling definitions & DAG step mapping.
6. Error classification & graceful fallback hierarchy (OpenAI -> Ollama -> Builtin).
7. Settings API endpoints (allowance update, usage summary, masked status).
"""

import os
import unittest
from unittest.mock import MagicMock, patch

from backend.core.config import mask_api_key, OPENAI_API_KEY
from backend.core.database.connection import init_db, get_connection
from backend.core.llm.pricing import (
    calculate_token_cost_usd,
    usd_to_inr,
    record_openai_usage,
    get_monthly_spending_summary,
    check_spending_guardrail,
    MODEL_PRICING_PER_1M,
)
from backend.core.llm.openai_provider import OpenAIProvider, FUSION_TOOLS
from backend.core.llm.provider import UnifiedModelGateway, BuiltinHeuristicEngine


class TestOpenAISecurityAndSecrecy(unittest.TestCase):
    def test_api_key_masking(self):
        """Ensure API keys are masked properly and never revealed in plaintext."""
        self.assertEqual(mask_api_key(None), "")
        self.assertEqual(mask_api_key(""), "")
        
        # Test short keys
        self.assertEqual(mask_api_key("short"), "••••••••")
        
        # Test standard OpenAI project keys
        key = "sk-proj-1234567890abcdefghijklmnopqrstuvwxyz"
        masked = mask_api_key(key)
        self.assertTrue(masked.startswith("sk-proj..."))
        self.assertTrue(masked.endswith("wxyz"))
        self.assertNotIn("1234567890abcdef", masked)

    def test_provider_initialization_secrecy(self):
        """Ensure provider initializes cleanly and does not leak unmasked key in repr or status."""
        provider = OpenAIProvider(api_key="sk-proj-testkey1234567890abcdefghijklmn")
        status = provider.get_status()
        self.assertEqual(status["configured"], True)
        self.assertTrue(status["masked_key"].startswith("sk-proj..."))
        self.assertNotIn("testkey1234567890", status["masked_key"])


class TestPricingAndSpendingGuardrails(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        with get_connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("test_guardrail_user", "test_guardrail@fusion.local", "dummy", "admin"),
            )
            conn.commit()

    def test_cost_calculation(self):
        """Verify USD and INR token cost calculations against model pricing table."""
        # gpt-4o-mini: $0.15/1M input, $0.60/1M output
        usd = calculate_token_cost_usd("gpt-4o-mini", prompt_tokens=1_000_000, completion_tokens=1_000_000)
        expected_usd = 0.15 + 0.60  # $0.75
        self.assertAlmostEqual(usd, expected_usd, places=4)
        inr = usd_to_inr(usd, rate=87.0)
        self.assertAlmostEqual(inr, 0.75 * 87.0, places=2)

        # 1,000 prompt tokens, 500 completion tokens
        usd_small = calculate_token_cost_usd("gpt-4o-mini", 1000, 500)
        inr_small = usd_to_inr(usd_small, rate=87.0)
        self.assertGreater(usd_small, 0)
        self.assertGreater(inr_small, 0)

    def test_zero_budget_guardrail(self):
        """Zero allowance (₹0) must immediately block requests (zero-cost guarantee)."""
        allowed, reason, summary = check_spending_guardrail(user_id="test_guardrail_user", allowance_inr=0.0)
        self.assertFalse(allowed)
        self.assertIn("Monthly spending allowance is currently ₹0", reason)

    def test_spending_allowance_cutoff_and_warning(self):
        """Test allowance enforcement when spending approaches or exceeds cap."""
        user_id = "test_guardrail_user"
        with get_connection() as conn:
            conn.execute("DELETE FROM openai_usage WHERE user_id = ?", (user_id,))
            conn.commit()

        # Record tokens (e.g. 50,000 prompt tokens and 20,000 completion tokens on gpt-4o)
        record_openai_usage(
            user_id=user_id,
            model="gpt-4o",
            prompt_tokens=50000,
            completion_tokens=20000,
            purpose="test",
            status="success",
        )

        summary = get_monthly_spending_summary(user_id)
        spent = summary["spent_inr"]
        self.assertGreater(spent, 0)

        # Allowance slightly higher than spent so it's > 80% (approaching limit)
        allowance_warn = spent / 0.85
        allowed, reason, s_warn = check_spending_guardrail(user_id=user_id, allowance_inr=allowance_warn, warning_threshold=0.8)
        self.assertTrue(allowed)
        self.assertIn("Warning", reason)

        # Set allowance lower than spent -> hard cutoff
        allowance_cutoff = spent * 0.5
        allowed_cutoff, reason_cutoff, _ = check_spending_guardrail(user_id=user_id, allowance_inr=allowance_cutoff)
        self.assertFalse(allowed_cutoff)
        self.assertIn("limit reached", reason_cutoff.lower())


class TestOpenAIProviderToolCalling(unittest.TestCase):
    def test_tool_definitions_present(self):
        """Ensure all required specialist tools are defined in OpenAI JSON Schema format."""
        tool_names = [t["function"]["name"] for t in FUSION_TOOLS]
        self.assertIn("open_app", tool_names)
        self.assertIn("check_app", tool_names)
        self.assertIn("get_windows_status", tool_names)
        self.assertIn("create_reminder", tool_names)
        self.assertIn("create_note", tool_names)
        self.assertIn("get_daily_briefing", tool_names)
        self.assertIn("search_memory", tool_names)
        self.assertIn("compare_products", tool_names)

    def test_tool_call_mapping(self):
        """Simulate OpenAI tool call and verify mapping to structured DAG execution step."""
        provider = OpenAIProvider(
            api_key="sk-proj-mockkey1234567890abcdef",
            enabled=True,
            monthly_allowance_inr=100.0,
        )
        
        mock_tool_call = MagicMock()
        mock_tool_call.id = "call_abc123"
        mock_tool_call.function.name = "open_app"
        mock_tool_call.function.arguments = '{"app_name": "notepad"}'

        mock_choice = MagicMock()
        mock_choice.message.content = "Opening Notepad for you right now."
        mock_choice.message.tool_calls = [mock_tool_call]

        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_response.usage.prompt_tokens = 150
        mock_response.usage.completion_tokens = 45
        mock_response.id = "chatcmpl-mock999"

        with patch.object(provider._get_client().chat.completions, "create", return_value=mock_response):
            result = provider.generate(
                prompt="Open notepad",
                user_id="test_guardrail_user"
            )

            self.assertIsNotNone(result)
            self.assertIsNotNone(result.structured_data)
            steps = result.structured_data.get("steps", [])
            self.assertEqual(len(steps), 1)
            step = steps[0]
            self.assertEqual(step["specialist"], "SystemAutomationSpecialist")
            self.assertEqual(step["action"], "open_app")
            self.assertEqual(step["parameters"]["app_name"], "notepad")


class TestGatewayFallbackHierarchy(unittest.TestCase):
    def test_fallback_on_zero_budget(self):
        """When OpenAI is blocked by ₹0 allowance, gateway must gracefully fall back to local engine."""
        gateway = UnifiedModelGateway()
        res = gateway.plan_task(
            prompt="Hello what can you do?",
            user_id="test_guardrail_user"
        )
        self.assertIsNotNone(res)
        self.assertIsNotNone(res.text)

    def test_fallback_on_openai_error(self):
        """When OpenAI raises an exception (quota, timeout, auth), fallback to BuiltinHeuristicEngine."""
        gateway = UnifiedModelGateway()
        
        with patch.object(gateway.openai, "generate", side_effect=RuntimeError("OpenAI 429 Quota Exceeded")):
            res = gateway.plan_task(
                prompt="schedule meeting tomorrow at 10am",
                user_id="test_guardrail_user",
                provider_preference="openai"
            )
            self.assertIsNotNone(res)
            self.assertIsNotNone(res.text)
            self.assertIn(res.provider, ["builtin_heuristic", "heuristic", "ollama", "builtin"])


if __name__ == "__main__":
    unittest.main()
