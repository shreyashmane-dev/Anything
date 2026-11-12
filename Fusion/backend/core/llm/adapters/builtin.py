"""
FUSION-AI — Sovereign Built-in Deterministic Heuristic Adapter
Zero-dependency, 100% offline rule and DAG planning engine.
"""

import time
from typing import Any, Callable, Dict, Generator, Optional

from backend.core.llm.adapters.base import BaseLLMAdapter
from backend.core.llm.types import (
    ModelRequest,
    NormalizedModelResponse,
    NormalizedUsage,
    ProviderCapability,
    StreamChunk,
)


class BuiltinHeuristicAdapter(BaseLLMAdapter):
    """Adapter wrapping the sovereign local heuristic engine."""

    provider_id: str = "builtin"

    def __init__(self, engine=None):
        if engine is None:
            from backend.core.llm.provider import BuiltinHeuristicEngine
            self.engine = BuiltinHeuristicEngine()
        else:
            self.engine = engine
        self.model_id = "heuristic-v1"

    def get_capabilities(self) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            model_id=self.model_id,
            configured=True,
            enabled=True,
            available=True,
            operational=True,
            streaming=True,
            structured_output=True,
            tool_calling=True,
            context_limit=None,
            limitations=[
                "Deterministic pattern-based rule engine",
                "Supports English, Marathi, and Hindi intent parsing",
                "Zero external dependencies (requires no Ollama or cloud connection)",
                "No generative open-domain chat reasoning",
            ],
        )

    def generate(self, request: ModelRequest) -> NormalizedModelResponse:
        start_t = time.perf_counter()
        prompt = request.get_prompt()
        res = self.engine.generate(
            prompt=prompt,
            system_prompt=request.system_instruction,
            language=request.language,
        )
        latency = (time.perf_counter() - start_t) * 1000.0

        return NormalizedModelResponse(
            text=res.text,
            structured_data=res.structured_data,
            provider="builtin_heuristic",
            model=self.model_id,
            error=res.error,
            tokens_used=0,
            estimated_cost_inr=0.0,
            latency_ms=round(latency, 2),
            fallback_used=getattr(res, "fallback_used", False),
            usage=NormalizedUsage(prompt_tokens=0, completion_tokens=0, total_tokens=0, estimated_cost_inr=0.0),
        )

    def stream(
        self,
        request: ModelRequest,
        cancellation_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[StreamChunk, None, None]:
        res = self.generate(request)
        words = res.text.split(" ")
        accumulated = ""

        for idx, word in enumerate(words):
            if cancellation_check and cancellation_check():
                yield StreamChunk(
                    delta="",
                    text=accumulated,
                    finish_reason="cancelled",
                    event_type="cancelled",
                    provider_id=self.provider_id,
                    model_id=self.model_id,
                )
                return

            prefix = " " if idx > 0 else ""
            delta = f"{prefix}{word}"
            accumulated += delta

            yield StreamChunk(
                delta=delta,
                text=accumulated,
                finish_reason=None,
                event_type="chunk",
                provider_id=self.provider_id,
                model_id=self.model_id,
            )

        yield StreamChunk(
            delta="",
            text=accumulated,
            finish_reason="stop",
            event_type="complete",
            provider_id=self.provider_id,
            model_id=self.model_id,
        )

    def test_connection(self) -> Dict[str, Any]:
        return {
            "success": True,
            "provider": self.provider_id,
            "model": self.model_id,
            "latency_ms": 0.1,
            "message": "Built-in deterministic heuristic rule engine is active and ready (zero external dependencies).",
        }

