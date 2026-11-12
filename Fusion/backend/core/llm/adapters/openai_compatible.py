"""
FUSION-AI — Generic OpenAI-Compatible HTTP Provider Adapter
Enables integration with local and sovereign OpenAI-compatible endpoints
(LM Studio, vLLM, Ollama /v1, LocalAI, Groq, Cerebras).
"""

import json
import logging
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Generator, List, Optional

from backend.core.llm.adapters.base import BaseLLMAdapter
from backend.core.llm.exceptions import (
    ConnectionFailureError,
    LLMAuthenticationError,
    LLMTimeoutError,
    ProviderUnavailableError,
)
from backend.core.llm.types import (
    ModelRequest,
    NormalizedModelResponse,
    NormalizedUsage,
    ProviderCapability,
    StreamChunk,
)
from backend.core.settings import get_settings

logger = logging.getLogger("fusion.llm.adapters.openai_compatible")


class OpenAICompatibleAdapter(BaseLLMAdapter):
    """Adapter for any HTTP endpoint serving OpenAI-compatible chat completions."""

    provider_id: str = "openai_compatible"

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 20.0,
    ):
        settings = get_settings()
        self.base_url = (base_url or settings.openai_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else (settings.effective_openai_api_key or "")
        self.model = model or settings.openai_model
        self.timeout = timeout

    def get_capabilities(self) -> ProviderCapability:
        is_remote = not ("localhost" in self.base_url or "127.0.0.1" in self.base_url)
        requires_key = any(h in self.base_url for h in ("generativelanguage.googleapis.com", "api.groq.com", "api.openai.com"))
        is_configured = bool(self.base_url) and (bool(self.api_key) if (is_remote and requires_key) else True)
        return ProviderCapability(
            provider_id=self.provider_id,
            model_id=self.model,
            configured=is_configured,
            enabled=is_configured,
            available=is_configured,
            operational=is_configured,
            streaming=True,
            structured_output=True,
            tool_calling=False,
            context_limit=8192,
            limitations=[
                "Connects to arbitrary OpenAI-compatible /v1 endpoints",
                "Can be used with local LM Studio, vLLM, or sovereign Ollama /v1 servers",
                "Tool calling depends on remote server capabilities",
            ],
        )

    def test_connection(self) -> Dict[str, Any]:
        from backend.core.llm.provider import OpenAICompatibleProvider
        provider = OpenAICompatibleProvider(
            base_url=self.base_url,
            api_key=self.api_key,
            model=self.model,
            timeout=self.timeout,
        )
        return provider.test_connection()

    def generate(self, request: ModelRequest) -> NormalizedModelResponse:
        start_t = time.perf_counter()
        from backend.core.llm.provider import OpenAICompatibleProvider
        effective_model = request.model or self.model
        provider = OpenAICompatibleProvider(
            base_url=self.base_url,
            api_key=self.api_key,
            model=effective_model,
            timeout=request.timeout or self.timeout,
        )
        res = provider.generate(
            prompt=request.get_prompt(),
            system_prompt=request.system_instruction,
            language=request.language,
            conversation_context=request.conversation_context,
            memory_context=request.memory_context,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
        )
        latency = (time.perf_counter() - start_t) * 1000.0

        return NormalizedModelResponse(
            text=res.text,
            structured_data=res.structured_data,
            provider=f"openai_compatible_{effective_model}",
            model=effective_model,
            error=res.error,
            tokens_used=0,
            estimated_cost_inr=0.0,
            latency_ms=round(latency, 2),
            fallback_used=getattr(res, "fallback_used", False),
        )

    def stream(
        self,
        request: ModelRequest,
        cancellation_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[StreamChunk, None, None]:
        # Non-streaming fallback for compatibility endpoints that lack chunking
        res = self.generate(request)
        words = res.text.split(" ")
        accumulated = ""
        for idx, w in enumerate(words):
            if cancellation_check and cancellation_check():
                yield StreamChunk(
                    delta="",
                    text=accumulated,
                    finish_reason="cancelled",
                    event_type="cancelled",
                    provider_id=self.provider_id,
                    model_id=self.model,
                )
                return
            prefix = " " if idx > 0 else ""
            delta = f"{prefix}{w}"
            accumulated += delta
            yield StreamChunk(
                delta=delta,
                text=accumulated,
                finish_reason=None,
                event_type="chunk",
                provider_id=self.provider_id,
                model_id=self.model,
            )

        yield StreamChunk(
            delta="",
            text=accumulated,
            finish_reason="stop",
            event_type="complete",
            provider_id=self.provider_id,
            model_id=self.model,
        )

