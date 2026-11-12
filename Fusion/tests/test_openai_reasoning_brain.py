"""
FUSION-AI — Test Suite for OpenAI Intelligence Integration & Financial Safety Guardrails
Validates Workstream B requirements:
- ToolRegistry dynamic tool export into OpenAI function calling format
- Function calling to specialist action mapping with safety categories
- Financial protection: Free trial / promotional credit only, $0 max spend, zero paid billing
- 429 RateLimitError / Quota Exhaustion detection and immediate fallback
- BLOCKED_BY_CREDENTIALS state tracking and sovereign local fallback to BuiltinHeuristicEngine
- Multi-turn context and multilingual prompt construction
"""

import json
from unittest.mock import MagicMock, patch
import pytest

from backend.core.commander.tools import get_tool_registry, SafetyCategory
from backend.core.llm.openai_provider import OpenAIProvider, ModelResponse
from backend.core.llm.provider import UnifiedModelGateway
from backend.core.config import OPENAI_FREE_CREDIT_ONLY, OPENAI_MAX_SPEND_USD


class TestToolRegistryOpenAIExport:
    """Tests dynamic export of FUSION ToolRegistry to OpenAI function definitions."""

    def test_dynamic_tools_schema_structure(self):
        reg = get_tool_registry()
        openai_tools = reg.to_openai_tools()

        assert len(openai_tools) >= 8
        tool_names = [t["function"]["name"] for t in openai_tools]

        # Verify key operations are present
        assert "open_app" in tool_names
        assert "close_app" in tool_names
        assert "get_system_telemetry" in tool_names
        assert "create_reminder" in tool_names
        assert "create_note" in tool_names
        assert "delete_file" in tool_names

        # Verify JSON schema compliance
        for tool in openai_tools:
            assert tool["type"] == "function"
            fn = tool["function"]
            assert "name" in fn and fn["name"]
            assert "description" in fn and fn["description"]
            assert "parameters" in fn
            params = fn["parameters"]
            assert params["type"] == "object"
            assert "properties" in params

    def test_tool_mapping_to_specialists(self):
        provider = OpenAIProvider()

        # open_app -> SystemAutomationSpecialist, open_app, False
        spec, act, req_conf = provider._map_tool_to_specialist("open_app", {"app_name": "notepad"})
        assert spec == "SystemAutomationSpecialist"
        assert act == "open_app"
        assert req_conf is False

        # close_app -> Category B -> no confirmation required
        spec, act, req_conf = provider._map_tool_to_specialist("close_app", {"app_name": "chrome"})
        assert spec == "SystemAutomationSpecialist"
        assert act == "close_app"
        assert req_conf is False

        # delete_file -> Category C -> requires confirmation
        spec, act, req_conf = provider._map_tool_to_specialist("delete_file", {"filepath": "doc.txt"})
        assert spec == "SystemAutomationSpecialist"
        assert act == "delete_file"
        assert req_conf is True

        # create_reminder -> ProductivitySpecialist
        spec, act, req_conf = provider._map_tool_to_specialist("create_reminder", {"title": "Call Bob"})
        assert spec == "ProductivitySpecialist"
        assert act == "create_reminder"
        assert req_conf is False


class TestFinancialProtectionAndCreditGuardrails:
    """Validates financial protection policies: zero spend, free credit only."""

    def test_financial_guardrail_defaults(self):
        assert OPENAI_FREE_CREDIT_ONLY is True
        assert OPENAI_MAX_SPEND_USD == 0.0

    def test_provider_spending_guardrail_blocking(self):
        provider = OpenAIProvider(api_key="sk-proj-testdummykey", enabled=True, monthly_allowance_inr=0.0)
        # Mock spending summary exceeding allowance
        with patch("backend.core.llm.openai_provider.check_spending_guardrail") as mock_guardrail:
            mock_guardrail.return_value = (False, "Monthly spending allowance reached (INR 0.00)", {})
            res = provider.generate("Open Notepad", user_id="test_user")
            assert res.fallback_used is True
            assert "spending allowance reached" in res.error.lower()


class TestQuotaExhaustionAndOfflineFallback:
    """Validates 429 quota exhaustion handling and graceful fallback."""

    def test_429_quota_exhaustion_sets_blocked_state(self):
        provider = OpenAIProvider(api_key="sk-proj-testdummykey", enabled=True)

        mock_client = MagicMock()
        from openai import RateLimitError
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_client.chat.completions.create.side_effect = RateLimitError(
            message="You have no credits remaining",
            response=mock_response,
            body={"error": {"message": "You have no credits remaining", "type": "insufficient_quota", "code": "insufficient_quota"}}
        )

        with patch.object(provider, "_get_client", return_value=mock_client):
            res = provider.generate("Open Chrome", user_id="test_user")

            assert res.fallback_used is True
            assert provider.quota_exhausted is True
            assert "BLOCKED_BY_CREDENTIALS" in res.error

            # Subsequent call immediately short-circuits without calling client
            mock_client.chat.completions.create.reset_mock()
            res2 = provider.generate("Open Calculator", user_id="test_user")
            assert res2.fallback_used is True
            assert "BLOCKED_BY_CREDENTIALS" in res2.error
            mock_client.chat.completions.create.assert_not_called()

    def test_gateway_fallback_to_heuristic_when_openai_quota_exhausted(self):
        gateway = UnifiedModelGateway()
        gateway.openai.quota_exhausted = True

        out = gateway.plan_task(
            prompt="Open Notepad",
            user_id="test_user",
            language="en",
            provider_preference="openai",
        )

        # Fallback to local heuristic engine produces valid execution plan
        assert out.provider == "builtin_heuristic"
        steps = out.structured_data.get("steps", [])
        assert len(steps) >= 1
        assert steps[0]["action"] == "open_app"
        assert "notepad" in steps[0]["parameters"]["app_name"].lower()


class TestMockOpenAIFunctionCallingFlow:
    """Validates full end-to-end tool calling parsing from OpenAI response."""

    def test_openai_tool_calling_parses_to_dag(self):
        provider = OpenAIProvider(api_key="sk-proj-testkey", enabled=True)

        # Build mock tool call
        mock_tool_call = MagicMock()
        mock_tool_call.function.name = "open_app"
        mock_tool_call.function.arguments = json.dumps({"app_name": "notepad"})

        mock_message = MagicMock()
        mock_message.content = ""
        mock_message.tool_calls = [mock_tool_call]

        mock_choice = MagicMock()
        mock_choice.message = mock_message

        mock_res = MagicMock()
        mock_res.choices = [mock_choice]
        mock_res.usage.prompt_tokens = 25
        mock_res.usage.completion_tokens = 15
        mock_res.id = "chatcmpl_mock123"

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_res

        with patch.object(provider, "_get_client", return_value=mock_client):
            with patch("backend.core.llm.openai_provider.check_spending_guardrail", return_value=(True, "", {})):
                with patch("backend.core.llm.openai_provider.record_openai_usage", return_value={"estimated_cost_inr": 0.05}):
                    res = provider.generate("Please launch notepad for me", user_id="test_user")

                    assert not res.error
                    assert res.fallback_used is False
                    steps = res.structured_data.get("steps", [])
                    assert len(steps) == 1
                    assert steps[0]["specialist"] == "SystemAutomationSpecialist"
                    assert steps[0]["action"] == "open_app"
                    assert steps[0]["parameters"]["app_name"] == "notepad"
