"""
FUSION-AI — Local Ollama Runtime Provider Adapter
Connects to a locally running Ollama server with streaming, cancellation, and error normalization.
Missing Ollama never crashes the application.
"""

import json
import logging
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Generator, List, Optional

from backend.core.llm.adapters.base import BaseLLMAdapter
from backend.core.llm.exceptions import (
    CancelledError,
    ConnectionFailureError,
    LLMTimeoutError,
    ProviderDisabledError,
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

logger = logging.getLogger("fusion.llm.adapters.ollama")


class OllamaAdapter(BaseLLMAdapter):
    """Adapter for local Ollama AI model inference."""

    provider_id: str = "ollama"

    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None):
        settings = get_settings()
        self.base_url = (base_url or settings.ollama_url).rstrip("/")
        self.model = model or settings.ollama_model

    def is_available(self) -> bool:
        """Fast non-blocking socket probe to verify if local Ollama daemon is active."""
        try:
            parsed = urllib.parse.urlparse(self.base_url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except Exception:
            return False

    def get_capabilities(self) -> ProviderCapability:
        settings = get_settings()
        is_avail = self.is_available()
        is_enabled = settings.use_ollama or (settings.ai_provider == "ollama")
        is_configured = bool(self.base_url)

        return ProviderCapability(
            provider_id=self.provider_id,
            model_id=self.model,
            configured=is_configured,
            enabled=is_enabled,
            available=is_avail,
            operational=is_configured and is_enabled and is_avail,
            streaming=True,
            structured_output=True,
            tool_calling=False,  # Accurate reporting: local small models lack deterministic function calling
            context_limit=32768,
            limitations=[
                "Requires local Ollama daemon running on host machine",
                "Speed and context window depend on local GPU/RAM availability",
                "Tool calling fidelity depends on the specific loaded model weights",
                "Offline operation without cloud fees or external telemetry",
            ],
        )

    def test_connection(self) -> Dict[str, Any]:
        from backend.core.llm.provider import OllamaProvider
        return OllamaProvider(base_url=self.base_url, model=self.model).test_connection()

    def generate(self, request: ModelRequest) -> NormalizedModelResponse:
        start_t = time.perf_counter()
        if not self.is_available():
            if request.allow_fallback:
                from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                res = BuiltinHeuristicAdapter().generate(request)
                res.error = "Ollama server is offline. Used sovereign local engine."
                res.fallback_used = True
                res.fallback_reason = "OLLAMA_OFFLINE"
                return res
            raise ProviderUnavailableError(
                f"Ollama server is offline or unreachable at {self.base_url}.",
                provider_id=self.provider_id,
                model_id=self.model,
            )

        prompt = request.get_prompt()
        sys_prompt = request.system_instruction or "You are FUSION-AI, an intelligent sovereign AI assistant."
        if request.memory_context:
            mem_summary = "\n".join([f"- [{m.get('category', 'fact')}] {m.get('title', '')}: {m.get('content', '')}" for m in request.memory_context[:5]])
            sys_prompt += f"\nRelevant Memory Context:\n{mem_summary}"

        full_prompt = prompt
        if request.conversation_context:
            history_str = "\n".join([f"{msg.get('sender', 'user')}: {msg.get('content', '')}" for msg in request.conversation_context[-4:]])
            full_prompt = f"Recent conversation:\n{history_str}\n\nCurrent directive: {prompt}"

        payload: Dict[str, Any] = {
            "model": request.model or self.model,
            "prompt": full_prompt,
            "system": sys_prompt,
            "stream": False,
        }
        if request.structured_output_schema:
            payload["format"] = "json"

        req_timeout = request.timeout or 15.0
        try:
            req = urllib.request.Request(
                f"{self.base_url}/api/generate",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "FusionAI/2.0"},
            )
            with urllib.request.urlopen(req, timeout=req_timeout) as res:
                data = json.loads(res.read().decode("utf-8"))
                text = data.get("response", "").strip()
                latency = (time.perf_counter() - start_t) * 1000.0

                prompt_tokens = data.get("prompt_eval_count")
                eval_tokens = data.get("eval_count")
                total_tokens = ((prompt_tokens or 0) + (eval_tokens or 0)) if (prompt_tokens or eval_tokens) else None

                return NormalizedModelResponse(
                    text=text,
                    structured_data={"goal": prompt, "reply": text},
                    provider=f"ollama_{self.model}",
                    model=self.model,
                    tokens_used=total_tokens or 0,
                    estimated_cost_inr=0.0,
                    latency_ms=round(latency, 2),
                    fallback_used=False,
                    usage=NormalizedUsage(
                        prompt_tokens=prompt_tokens,
                        completion_tokens=eval_tokens,
                        total_tokens=total_tokens,
                        estimated_cost_inr=0.0,
                    ),
                )
        except urllib.error.URLError as e:
            if isinstance(e.reason, socket.timeout) or "timed out" in str(e).lower():
                raise LLMTimeoutError(
                    f"Ollama request timed out after {req_timeout}s.",
                    provider_id=self.provider_id,
                    model_id=self.model,
                )
            raise ConnectionFailureError(
                f"Failed to communicate with Ollama at {self.base_url}: {e.reason}",
                provider_id=self.provider_id,
                model_id=self.model,
            )
        except TimeoutError:
            raise LLMTimeoutError(
                f"Ollama request timed out after {req_timeout}s.",
                provider_id=self.provider_id,
                model_id=self.model,
            )
        except Exception as e:
            if request.allow_fallback:
                from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                res = BuiltinHeuristicAdapter().generate(request)
                res.error = f"Ollama error ({str(e)}). Used sovereign local engine."
                res.fallback_used = True
                res.fallback_reason = str(e)
                return res
            raise

    def stream(
        self,
        request: ModelRequest,
        cancellation_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[StreamChunk, None, None]:
        if not self.is_available():
            if request.allow_fallback:
                from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
                yield from BuiltinHeuristicAdapter().stream(request, cancellation_check=cancellation_check)
                return
            yield StreamChunk(
                delta="",
                text="",
                finish_reason="error",
                event_type="error",
                error=f"Ollama server is offline at {self.base_url}.",
                provider_id=self.provider_id,
                model_id=self.model,
            )
            return

        prompt = request.get_prompt()
        payload = {
            "model": request.model or self.model,
            "prompt": prompt,
            "system": request.system_instruction or "You are FUSION-AI.",
            "stream": True,
        }

        req = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "FusionAI/2.0"},
        )

        accumulated = ""
        resp_obj = None
        try:
            resp_obj = urllib.request.urlopen(req, timeout=request.timeout or 30.0)
            for line in resp_obj:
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

                if not line or not line.strip():
                    continue

                try:
                    chunk_data = json.loads(line.decode("utf-8"))
                    delta = chunk_data.get("response", "")
                    accumulated += delta
                    done = chunk_data.get("done", False)

                    if delta:
                        yield StreamChunk(
                            delta=delta,
                            text=accumulated,
                            finish_reason=None,
                            event_type="chunk",
                            provider_id=self.provider_id,
                            model_id=self.model,
                        )

                    if done:
                        yield StreamChunk(
                            delta="",
                            text=accumulated,
                            finish_reason="stop",
                            event_type="complete",
                            provider_id=self.provider_id,
                            model_id=self.model,
                        )
                        return
                except json.JSONDecodeError:
                    continue

            # In case stream finishes without explicit done=True
            yield StreamChunk(
                delta="",
                text=accumulated,
                finish_reason="stop",
                event_type="complete",
                provider_id=self.provider_id,
                model_id=self.model,
            )
        except Exception as e:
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
            yield StreamChunk(
                delta="",
                text=accumulated,
                finish_reason="error",
                event_type="error",
                error=str(e),
                provider_id=self.provider_id,
                model_id=self.model,
            )
        finally:
            if resp_obj is not None:
                try:
                    resp_obj.close()
                except Exception:
                    pass

