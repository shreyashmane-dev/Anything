"""
FUSION-AI — Dedicated OpenAI Cloud Intelligence Adapter
Integrates official OpenAI models with strict financial spending guardrails (₹0 default),
token tracking, tool calling, and streaming with cancellation support.
"""

import logging
import time
from typing import Any, Callable, Dict, Generator, List, Optional

from backend.core.llm.adapters.base import BaseLLMAdapter
from backend.core.llm.exceptions import (
    CancelledError,
    LLMAuthenticationError,
    LLMTimeoutError,
    ProviderDisabledError,
    QuotaExhaustedError,
    RateLimitError,
    SpendingGuardrailBlockedError,
)
from backend.core.llm.types import (
    ModelRequest,
    NormalizedModelResponse,
    NormalizedUsage,
    ProviderCapability,
    StreamChunk,
)
from backend.core.settings import get_settings

logger = logging.getLogger("fusion.llm.adapters.openai")


class OpenAIAdapter(BaseLLMAdapter):
    """Adapter wrapping OpenAIProvider with unified gateway contracts."""

    provider_id: str = "openai"

    def __init__(self, provider=None):
        if provider is None:
            from backend.core.llm.openai_provider import OpenAIProvider
            self.provider = OpenAIProvider()
        else:
            self.provider = provider

    def get_capabilities(self) -> ProviderCapability:
        settings = get_settings()
        is_configured = bool(self.provider.api_key)
        is_enabled = bool(self.provider.enabled and settings.effective_openai_enabled)
        is_available = is_enabled and is_configured and not getattr(self.provider, "quota_exhausted", False)

        return ProviderCapability(
            provider_id=self.provider_id,
            model_id=self.provider.model,
            configured=is_configured,
            enabled=is_enabled,
            available=is_available,
            operational=is_configured and is_enabled and is_available,
            streaming=True,
            structured_output=True,
            tool_calling=True,
            context_limit=128000,
            limitations=[
                "Cloud-hosted provider requiring external network access",
                "Strict financial guardrails enforced (default ₹0 budget)",
                "Explicit user activation required to prevent unexpected charges",
                "API credentials protected with secure masking across all outputs",
            ],
        )

    def test_connection(self) -> Dict[str, Any]:
        return self.provider.test_connection()

    def generate(self, request: ModelRequest) -> NormalizedModelResponse:
        start_t = time.perf_counter()
        settings = get_settings()

        # Enforce zero-spend & enablement guardrails before touching network
        if not (self.provider.enabled and settings.effective_openai_enabled):
            if request.allow_fallback:
                from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                res = BuiltinHeuristicAdapter().generate(request)
                res.error = "OpenAI provider is disabled in configuration. Used sovereign local engine."
                res.fallback_used = True
                res.fallback_reason = "OPENAI_DISABLED"
                return res
            raise ProviderDisabledError(
                "OpenAI provider is currently disabled by policy.",
                provider_id=self.provider_id,
            )

        if getattr(self.provider, "quota_exhausted", False):
            if request.allow_fallback:
                from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                res = BuiltinHeuristicAdapter().generate(request)
                res.error = "OpenAI quota exhausted. Used sovereign local engine."
                res.fallback_used = True
                res.fallback_reason = "QUOTA_EXHAUSTED"
                return res
            raise QuotaExhaustedError(
                "OpenAI quota exhausted or 429 received.",
                provider_id=self.provider_id,
                model_id=self.provider.model,
            )

        try:
            res = self.provider.generate(
                prompt=request.get_prompt(),
                user_id=request.user_id,
                language=request.language,
                conversation_context=request.conversation_context,
                memory_context=request.memory_context,
            )
            latency = (time.perf_counter() - start_t) * 1000.0

            if res.error and ("quota" in res.error.lower() or "429" in res.error):
                if request.allow_fallback:
                    from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                    fb = BuiltinHeuristicAdapter().generate(request)
                    fb.error = f"OpenAI error ({res.error}). Used sovereign local engine."
                    fb.fallback_used = True
                    fb.fallback_reason = res.error
                    return fb
                raise QuotaExhaustedError(res.error, provider_id=self.provider_id, model_id=self.provider.model)

            return NormalizedModelResponse(
                text=res.text,
                structured_data=res.structured_data,
                provider=f"openai_{self.provider.model}",
                model=self.provider.model,
                error=res.error,
                tokens_used=getattr(res, "tokens_used", 0),
                estimated_cost_inr=getattr(res, "estimated_cost_inr", 0.0),
                latency_ms=round(latency, 2),
                fallback_used=getattr(res, "fallback_used", False),
                request_id=getattr(res, "request_id", None),
                usage=NormalizedUsage(
                    total_tokens=getattr(res, "tokens_used", 0),
                    estimated_cost_inr=getattr(res, "estimated_cost_inr", 0.0),
                ),
            )
        except (ProviderDisabledError, QuotaExhaustedError, SpendingGuardrailBlockedError):
            raise
        except Exception as e:
            if request.allow_fallback:
                from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                fb = BuiltinHeuristicAdapter().generate(request)
                fb.error = f"OpenAI exception ({str(e)}). Used sovereign local engine."
                fb.fallback_used = True
                fb.fallback_reason = str(e)
                return fb
            raise

    def stream(
        self,
        request: ModelRequest,
        cancellation_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[StreamChunk, None, None]:
        settings = get_settings()
        if not (self.provider.enabled and settings.effective_openai_enabled):
            if request.allow_fallback:
                from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                yield from BuiltinHeuristicAdapter().stream(request, cancellation_check=cancellation_check)
                return
            yield StreamChunk(
                delta="",
                text="",
                finish_reason="error",
                event_type="error",
                error="OpenAI provider is disabled by policy.",
                provider_id=self.provider_id,
                model_id=self.provider.model,
            )
            return

        client = self.provider._get_client()
        if not client:
            if request.allow_fallback:
                from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                yield from BuiltinHeuristicAdapter().stream(request, cancellation_check=cancellation_check)
                return
            yield StreamChunk(
                delta="",
                text="",
                finish_reason="error",
                event_type="error",
                error="OpenAI client could not be initialized.",
                provider_id=self.provider_id,
                model_id=self.provider.model,
            )
            return

        prompt = request.get_prompt()
        messages = [{"role": "user", "content": prompt}]
        if request.system_instruction:
            messages.insert(0, {"role": "system", "content": request.system_instruction})

        accumulated = ""
        try:
            stream_resp = client.chat.completions.create(
                model=request.model or self.provider.model,
                messages=messages,
                stream=True,
                temperature=request.temperature,
            )

            for chunk in stream_resp:
                if cancellation_check and cancellation_check():
                    yield StreamChunk(
                        delta="",
                        text=accumulated,
                        finish_reason="cancelled",
                        event_type="cancelled",
                        provider_id=self.provider_id,
                        model_id=self.provider.model,
                    )
                    return

                choices = getattr(chunk, "choices", [])
                if choices:
                    delta_text = choices[0].delta.content or ""
                    if delta_text:
                        accumulated += delta_text
                        yield StreamChunk(
                            delta=delta_text,
                            text=accumulated,
                            finish_reason=None,
                            event_type="chunk",
                            provider_id=self.provider_id,
                            model_id=self.provider.model,
                        )

            yield StreamChunk(
                delta="",
                text=accumulated,
                finish_reason="stop",
                event_type="complete",
                provider_id=self.provider_id,
                model_id=self.provider.model,
            )
        except Exception as e:
            if cancellation_check and cancellation_check():
                yield StreamChunk(
                    delta="",
                    text=accumulated,
                    finish_reason="cancelled",
                    event_type="cancelled",
                    provider_id=self.provider_id,
                    model_id=self.provider.model,
                )
                return
            yield StreamChunk(
                delta="",
                text=accumulated,
                finish_reason="error",
                event_type="error",
                error=str(e),
                provider_id=self.provider_id,
                model_id=self.provider.model,
            )

