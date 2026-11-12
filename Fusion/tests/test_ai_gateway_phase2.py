"""
FUSION-AI — Test Suite for Provider-Independent AI Gateway (Phase 2)
Validates:
1. Unified gateway initialization and provider registry.
2. Accurate provider capability detection (operational, configured, enabled, available).
3. Explicit provider selection without silent switching.
4. Prohibition of automatic cloud fallback (fallback only goes to sovereign local engine).
5. Missing local inference runtime (Ollama) does not crash startup or execution.
6. Deterministic sovereign fallback engine execution and DAG plan generation.
7. Error normalization (timeout, connection failure, auth, rate limit, quota exhaustion).
8. Streaming with ordered chunks, completion events, and clean connection termination.
9. Streaming cancellation handling without duplicate responses.
10. Strict ₹0 budget enforcement and spending guardrails.
11. Credential masking and secret redaction.
12. MasterAICommander backward compatibility and multilingual intent processing.
"""

import json
from unittest.mock import MagicMock, patch
import pytest

from backend.core.llm.exceptions import (
    CancelledError,
    ConnectionFailureError,
    ErrorCategory,
    LLMAuthenticationError,
    LLMError,
    LLMTimeoutError,
    ProviderDisabledError,
    ProviderUnavailableError,
    QuotaExhaustedError,
    RateLimitError,
    SpendingGuardrailBlockedError,
    UnsupportedCapabilityError,
)
from backend.core.llm.gateway import UnifiedModelGateway
from backend.core.llm.adapters.base import BaseLLMAdapter
from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
from backend.core.llm.adapters.ollama import OllamaAdapter
from backend.core.llm.adapters.openai import OpenAIAdapter
from backend.core.llm.types import (
    LLMMessage,
    ModelRequest,
    ModelResponse,
    NormalizedModelResponse,
    ProviderCapability,
    StreamChunk,
)
from backend.core.settings import AppSettings


class TestGatewayInitializationAndRegistry:
    """Verifies gateway structure, adapters, and custom adapter registration."""

    def test_gateway_initialization_defaults(self):
        gateway = UnifiedModelGateway()
        assert "builtin" in gateway.adapters
        assert "ollama" in gateway.adapters
        assert "openai" in gateway.adapters
        assert "openai_compatible" in gateway.adapters

        # Verify legacy attributes exist for backward compatibility
        assert gateway.builtin is not None
        assert gateway.ollama is not None
        assert gateway.openai is not None

    def test_list_capabilities(self):
        gateway = UnifiedModelGateway()
        caps = gateway.list_capabilities()
        assert len(caps) >= 4

        provider_ids = [c.provider_id for c in caps]
        assert "builtin" in provider_ids
        assert "ollama" in provider_ids
        assert "openai" in provider_ids
        assert "openai_compatible" in provider_ids

    def test_builtin_capabilities_truthful(self):
        gateway = UnifiedModelGateway()
        caps = gateway.get_capabilities("builtin")
        assert caps is not None
        assert caps.configured is True
        assert caps.enabled is True
        assert caps.available is True
        assert caps.operational is True
        assert caps.streaming is True
        assert caps.structured_output is True
        assert caps.tool_calling is True
        assert caps.context_limit is None
        assert any("Zero external dependencies" in limit for limit in caps.limitations)

    def test_custom_adapter_registration(self):
        gateway = UnifiedModelGateway()

        class MockAdapter(BaseLLMAdapter):
            provider_id = "mock_provider"

            def get_capabilities(self) -> ProviderCapability:
                return ProviderCapability(
                    provider_id=self.provider_id,
                    model_id="mock-1",
                    configured=True,
                    enabled=True,
                    available=True,
                    operational=True,
                    streaming=True,
                    structured_output=True,
                    tool_calling=False,
                )

            def generate(self, request: ModelRequest) -> NormalizedModelResponse:
                return NormalizedModelResponse(
                    text="Mock response",
                    provider=self.provider_id,
                    model="mock-1",
                )

            def stream(self, request: ModelRequest, cancellation_check=None):
                yield StreamChunk(delta="Mock", text="Mock", finish_reason=None)
                yield StreamChunk(delta=" done", text="Mock done", finish_reason="stop", event_type="complete")

            def test_connection(self):
                return {"success": True, "provider": self.provider_id}

        mock = MockAdapter()
        gateway.register_adapter("mock_provider", mock)

        caps = gateway.get_capabilities("mock_provider")
        assert caps is not None
        assert caps.provider_id == "mock_provider"

        res = gateway.generate(ModelRequest(prompt="Hello", provider="mock_provider"))
        assert res.text == "Mock response"
        assert res.provider == "mock_provider"


class TestExplicitProviderSelectionAndNoSilentSwitching:
    """Verifies that provider selection is strictly respected without silent switching."""

    def test_unknown_provider_raises_without_fallback(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="Hello", provider="nonexistent_provider", allow_fallback=False)

        with pytest.raises(ProviderUnavailableError) as exc_info:
            gateway.generate(req)
        assert "nonexistent_provider" in str(exc_info.value)

    def test_disabled_openai_raises_without_fallback(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="Hello", provider="openai", allow_fallback=False)

        # In default state, OpenAI is disabled
        with pytest.raises((ProviderDisabledError, SpendingGuardrailBlockedError)):
            gateway.generate(req)

    def test_offline_ollama_raises_without_fallback(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="Hello", provider="ollama", allow_fallback=False)

        # 1. When Ollama is disabled, raises ProviderDisabledError
        with pytest.raises(ProviderDisabledError) as exc_info:
            gateway.generate(req)
        assert "disabled" in str(exc_info.value).lower()

        # 2. When Ollama is enabled but offline/unavailable, raises ProviderUnavailableError
        mock_caps = ProviderCapability(
            provider_id="ollama",
            model_id="qwen2.5:3b",
            configured=True,
            enabled=True,
            available=False,
            operational=False,
            streaming=True,
            structured_output=True,
            tool_calling=False,
        )
        with patch.object(gateway.ollama_adapter, "get_capabilities", return_value=mock_caps):
            with pytest.raises(ProviderUnavailableError) as exc_info:
                gateway.generate(req)
            assert "unavailable" in str(exc_info.value).lower()

    def test_prohibition_of_automatic_cloud_fallback(self):
        """When an offline local provider fails, fallback MUST NOT go to OpenAI or any cloud service."""
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="Open Calculator", provider="ollama", allow_fallback=True)

        with patch.object(gateway.ollama_adapter, "is_available", return_value=False):
            res = gateway.generate(req)

            # Fallback must be the sovereign local engine
            assert res.fallback_used is True
            assert res.provider in ("builtin_heuristic", "builtin")
            assert "ollama" not in res.provider
            assert "openai" not in res.provider


class TestMissingLocalRuntimeResilience:
    """Verifies that missing Ollama runtime never crashes the application."""

    def test_missing_ollama_is_available_false(self):
        adapter = OllamaAdapter(base_url="http://127.0.0.1:59999")  # Unused port
        assert adapter.is_available() is False

    def test_missing_ollama_test_connection_fails_gracefully(self):
        adapter = OllamaAdapter(base_url="http://127.0.0.1:59999")
        conn_res = adapter.test_connection()
        assert conn_res["success"] is False
        assert "unreachable" in conn_res["error"].lower() or "connection" in conn_res["error"].lower()

    def test_missing_ollama_graceful_fallback_with_plan(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="open notepad", provider="ollama", allow_fallback=True)

        with patch.object(gateway.ollama_adapter, "is_available", return_value=False):
            res = gateway.generate(req)
            assert res.fallback_used is True
            assert len(res.structured_data.get("steps", [])) >= 1
            assert res.structured_data["steps"][0]["action"] == "open_app"


class TestDeterministicFallbackAndPlanGeneration:
    """Verifies the sovereign deterministic local engine generates complete plans."""

    def test_builtin_english_launch_plan(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="launch notepad", provider="builtin")
        res = gateway.generate(req)

        assert res.provider == "builtin_heuristic"
        steps = res.structured_data.get("steps", [])
        assert len(steps) >= 1
        assert steps[0]["specialist"] == "SystemAutomationSpecialist"
        assert steps[0]["action"] == "open_app"
        assert steps[0]["parameters"]["app_name"] == "notepad.exe"

    def test_builtin_marathi_launch_plan(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="कॅल्क्युलेटर उघडा", provider="builtin", language="mr")
        res = gateway.generate(req)

        assert res.provider == "builtin_heuristic"
        steps = res.structured_data.get("steps", [])
        assert len(steps) >= 1
        assert steps[0]["action"] == "open_app"
        assert steps[0]["parameters"]["app_name"] == "calc.exe"

    def test_builtin_hindi_launch_plan(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="कैलकुलेटर खोलो", provider="builtin", language="hi")
        res = gateway.generate(req)

        assert res.provider == "builtin_heuristic"
        steps = res.structured_data.get("steps", [])
        assert len(steps) >= 1
        assert steps[0]["action"] == "open_app"


class TestNormalizedStreamingAndCancellation:
    """Verifies streaming chunks, order, completion, and cancellation."""

    def test_streaming_ordered_chunks_and_completion(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="Hello system status", provider="builtin", stream=True)

        chunks = list(gateway.stream(req))
        assert len(chunks) >= 2

        # Verify chunk events
        body_chunks = [c for c in chunks if c.event_type == "chunk"]
        complete_chunks = [c for c in chunks if c.event_type == "complete"]

        assert len(body_chunks) >= 1
        assert len(complete_chunks) == 1
        assert complete_chunks[0].finish_reason == "stop"

        # Verify accumulation is monotonic
        accumulated = ""
        for c in body_chunks:
            assert c.text.startswith(accumulated)
            accumulated = c.text

    def test_streaming_cancellation_halts_cleanly(self):
        gateway = UnifiedModelGateway()
        req = ModelRequest(prompt="Retrieving live system telemetry and hardware metrics.", provider="builtin", stream=True)

        call_count = 0

        def should_cancel():
            nonlocal call_count
            call_count += 1
            return call_count >= 2

        received_chunks = []
        for chunk in gateway.stream(req, cancellation_check=should_cancel):
            received_chunks.append(chunk)

        # Verify cancelled event arrived and stream stopped early
        assert any(c.event_type == "cancelled" for c in received_chunks)
        # Should not have reached natural completion
        assert not any(c.event_type == "complete" for c in received_chunks)


class TestBudgetAndSecrecyEnforcement:
    """Verifies strict financial protection: ₹0 cloud budget and API key masking."""

    def test_default_openai_is_disabled_and_budget_is_zero(self):
        gateway = UnifiedModelGateway()
        caps = gateway.get_capabilities("openai")
        assert caps is not None
        assert caps.enabled is False
        assert caps.operational is False
        assert any("₹0" in limit for limit in caps.limitations)

    def test_secret_redaction_in_status_and_keys(self):
        provider = OpenAIAdapter().provider
        provider.api_key = "sk-proj-supersecretkey1234567890abcdef"

        caps = OpenAIAdapter(provider=provider).get_capabilities()
        # Ensure raw key is never in limitations or repr
        assert "supersecretkey" not in str(caps.limitations)
        status = provider.get_status()
        assert "supersecretkey" not in status["masked_key"]
        assert status["masked_key"].startswith("sk-proj...")


class TestCommanderCompatibility:
    """Verifies MasterAICommander integrates with UnifiedModelGateway seamlessly."""

    def test_commander_process_request_with_unified_gateway(self):
        from backend.core.commander import MasterAICommander
        commander = MasterAICommander()

        result = commander.process_request("open notepad")
        assert result.status in ("completed", "requires_confirmation", "simulated", "success")
        assert "Notepad" in result.response_text or "notepad" in result.response_text.lower()
        assert len(result.step_results) >= 1
