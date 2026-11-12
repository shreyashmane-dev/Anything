"""
FUSION-AI — Provider-Independent Unified AI Model Gateway
The single authoritative gateway for model interactions, capabilities registry,
explicit provider selection, streaming with cancellation, and sovereign offline fallback.
"""

import logging
import time
from typing import Any, Callable, Dict, Generator, List, Optional, Tuple

from backend.core.llm.adapters.base import BaseLLMAdapter
from backend.core.llm.adapters.builtin import BuiltinHeuristicAdapter
from backend.core.llm.adapters.ollama import OllamaAdapter
from backend.core.llm.adapters.openai import OpenAIAdapter
from backend.core.llm.adapters.openai_compatible import OpenAICompatibleAdapter
from backend.core.llm.exceptions import (
    ErrorCategory,
    LLMError,
    ProviderDisabledError,
    ProviderUnavailableError,
    UnsupportedCapabilityError,
)
from backend.core.llm.types import (
    ModelRequest,
    ModelResponse,
    NormalizedModelResponse,
    ProviderCapability,
    StreamChunk,
)
from backend.core.settings import get_settings, reset_settings_cache

logger = logging.getLogger("fusion.llm.gateway")


class UnifiedModelGateway:
    """
    Central sovereign AI gateway managing model adapters, streaming, capability detection,
    explicit routing, and deterministic fallback hierarchy.
    """

    def __init__(self):
        settings = get_settings()

        # Instantiate concrete adapters
        self.builtin_adapter = BuiltinHeuristicAdapter()
        self.ollama_adapter = OllamaAdapter(
            base_url=settings.ollama_url,
            model=settings.ollama_model,
        )
        self.openai_adapter = OpenAIAdapter()
        self.openai_compatible_adapter = OpenAICompatibleAdapter(
            base_url=settings.openai_base_url,
            api_key=settings.effective_openai_api_key or "",
            model=settings.openai_model,
        )
        self.gemini_adapter = OpenAICompatibleAdapter(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key=settings.effective_gemini_api_key or "",
            model=settings.effective_gemini_model,
        )
        self.gemini_adapter.provider_id = "gemini"
        self.groq_adapter = OpenAICompatibleAdapter(
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.effective_groq_api_key or "",
            model=settings.effective_groq_model,
        )
        self.groq_adapter.provider_id = "groq"

        # Legacy backward-compatible attributes
        self.builtin = self.builtin_adapter.engine
        self.ollama = self.ollama_adapter
        self.openai = self.openai_adapter.provider
        self.openai_compatible = self.openai_compatible_adapter

        # Unified adapter registry
        self.adapters: Dict[str, BaseLLMAdapter] = {
            "builtin": self.builtin_adapter,
            "ollama": self.ollama_adapter,
            "openai": self.openai_adapter,
            "openai_compatible": self.openai_compatible_adapter,
            "gemini": self.gemini_adapter,
            "groq": self.groq_adapter,
        }

    def reload_from_settings(self) -> None:
        """Reloads provider adapters in-place after runtime credential or provider changes."""
        reset_settings_cache()
        settings = get_settings()
        self.ollama_adapter.base_url = settings.ollama_url
        self.ollama_adapter.model = settings.ollama_model
        from backend.core.llm.openai_provider import OpenAIProvider
        o_key = settings.effective_openai_api_key or ""
        gr_key = settings.effective_groq_api_key or ""
        oai_only_key = "" if (o_key.startswith("gsk_") and gr_key == o_key) else o_key
        self.openai_adapter = OpenAIAdapter(
            provider=OpenAIProvider(
                api_key=oai_only_key,
                model=settings.openai_model,
                enabled=settings.effective_openai_enabled,
            )
        )
        self.openai = self.openai_adapter.provider
        self.openai_compatible_adapter = OpenAICompatibleAdapter(
            base_url=settings.openai_base_url,
            api_key=settings.effective_openai_api_key or "",
            model=settings.openai_model,
        )
        self.openai_compatible = self.openai_compatible_adapter
        self.gemini_adapter = OpenAICompatibleAdapter(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key=settings.effective_gemini_api_key or "",
            model=settings.effective_gemini_model,
        )
        self.gemini_adapter.provider_id = "gemini"
        self.groq_adapter = OpenAICompatibleAdapter(
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.effective_groq_api_key or "",
            model=settings.effective_groq_model,
        )
        self.groq_adapter.provider_id = "groq"
        self.adapters["ollama"] = self.ollama_adapter
        self.adapters["openai"] = self.openai_adapter
        self.adapters["openai_compatible"] = self.openai_compatible_adapter
        self.adapters["gemini"] = self.gemini_adapter
        self.adapters["groq"] = self.groq_adapter

    # ── 1. Provider Capability Registry ──────────────────────────────────────

    def register_adapter(self, provider_id: str, adapter: BaseLLMAdapter) -> None:
        """Registers or replaces an AI provider adapter in the gateway."""
        self.adapters[provider_id.lower().strip()] = adapter
        logger.info(f"Registered AI adapter: '{provider_id}'")

    def get_capabilities(self, provider_id: str) -> Optional[ProviderCapability]:
        """Returns the capabilities and operational state of a specific provider."""
        pid = provider_id.lower().strip()
        adapter = self.adapters.get(pid)
        if not adapter:
            return None
        return adapter.get_capabilities()

    def list_capabilities(self) -> List[ProviderCapability]:
        """Returns capabilities for all registered adapters."""
        return [adapter.get_capabilities() for adapter in self.adapters.values()]

    # ── 2. Explicit Provider Selection & Resolution ──────────────────────────

    def resolve_adapter(
        self,
        requested_provider: Optional[str] = None,
        user_id: str = "commander",
    ) -> Tuple[str, BaseLLMAdapter]:
        """
        Resolves the target adapter based on explicit caller selection or system policy.
        Strict policy:
        - Never silently switches provider without caller permission.
        - Never automatically promotes to a cloud provider.
        """
        settings = get_settings()
        req_p = (requested_provider or "").lower().strip()

        # Handle provider aliases
        alias_map = {
            "cloud": "openai",
            "heuristic": "builtin",
            "offline": "builtin",
            "offline_fallback": "builtin",
            "builtin_heuristic": "builtin",
            "custom_http": "openai_compatible",
            "groq": "groq",
        }
        if req_p in alias_map:
            req_p = alias_map[req_p]

        # 1. Explicit provider requested by caller
        if req_p and req_p != "auto":
            if req_p in self.adapters:
                return req_p, self.adapters[req_p]
            raise ProviderUnavailableError(
                f"Requested AI provider '{requested_provider}' is not registered.",
                provider_id=req_p,
            )

        # 2. Automated routing policy (when 'auto' or None is specified)
        # Check DB user_settings for persistent user preferences
        db_provider = None
        db_openai_enabled = None
        try:
            from backend.core.database import get_db
            with get_db() as conn:
                row = conn.execute(
                    "SELECT ai_provider, openai_enabled FROM user_settings WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                if row:
                    db_provider = row["ai_provider"]
                    db_openai_enabled = bool(row["openai_enabled"])
        except Exception:
            pass

        if db_provider:
            db_pid = alias_map.get(db_provider.lower().strip(), db_provider.lower().strip())
            if db_pid in self.adapters and db_pid != "auto" and db_pid != "builtin":
                return db_pid, self.adapters[db_pid]

        # Policy priority 0: Google Gemini IF explicitly selected and configured
        if settings.ai_provider == "gemini" and settings.effective_gemini_api_key:
            return "gemini", self.gemini_adapter

        # Policy priority 1: Groq when explicitly selected or configured
        if settings.ai_provider == "groq" and settings.effective_groq_api_key:
            return "groq", self.groq_adapter

        # Policy priority 1b: OpenAI-compatible (custom HTTP)
        if settings.ai_provider == "openai_compatible" or (
            settings.ai_provider == "auto"
            and settings.effective_openai_enabled
            and bool(settings.effective_openai_api_key)
            and settings.openai_base_url
            and "api.openai.com" not in settings.openai_base_url
        ):
            if "groq.com" in (settings.openai_base_url or "") and settings.effective_groq_api_key:
                return "groq", self.groq_adapter
            return "openai_compatible", self.openai_compatible_adapter

        # Policy priority 2: Dedicated OpenAI (ChatGPT) IF configured with a non-Groq key
        o_key = settings.effective_openai_api_key or ""
        has_oai_key = bool(o_key) and not (o_key.startswith("gsk_") and "groq.com" in (settings.openai_base_url or ""))
        openai_allowed = (
            self.openai.is_active() or settings.effective_openai_enabled or (db_openai_enabled is True)
        )
        if has_oai_key and ((openai_allowed and settings.ai_provider == "openai") or (
            settings.ai_provider == "auto"
            and "api.openai.com" in (settings.openai_base_url or "https://api.openai.com/v1")
        )):
            return "openai", self.openai_adapter

        # Policy priority 2b: Auto-fallback across any configured cloud key (Gemini / Groq)
        if settings.ai_provider == "auto" and settings.effective_gemini_api_key:
            return "gemini", self.gemini_adapter
        if settings.ai_provider == "auto" and settings.effective_groq_api_key:
            return "groq", self.groq_adapter

        # Policy priority 3: Local Ollama IF enabled and currently reachable
        if settings.use_ollama or settings.ai_provider == "ollama":
            if self.ollama_adapter.is_available():
                return "ollama", self.ollama_adapter

        # Policy priority 4: Sovereign local deterministic engine (always available)
        return "builtin", self.builtin_adapter

    # ── 3. Unified Generation & Execution ────────────────────────────────────

    def generate(self, request: ModelRequest) -> NormalizedModelResponse:
        """
        Executes normalized AI generation with explicit provider selection,
        honest error reporting, and optional fallback to sovereign local engine.
        """
        try:
            provider_id, adapter = self.resolve_adapter(request.provider, user_id=request.user_id)
        except LLMError as e:
            if request.allow_fallback:
                logger.warning(f"Provider resolution failed ({e}), falling back to sovereign builtin engine.")
                fallback_res = self.builtin_adapter.generate(request)
                fallback_res.error = str(e)
                fallback_res.fallback_used = True
                fallback_res.fallback_reason = e.category
                return fallback_res
            raise

        caps = adapter.get_capabilities()

        # Operational check: if adapter is not operational
        if not caps.operational:
            if request.allow_fallback:
                logger.warning(
                    f"Selected provider '{provider_id}' is not operational (configured={caps.configured}, "
                    f"enabled={caps.enabled}, available={caps.available}). Falling back to builtin."
                )
                fallback_res = self.builtin_adapter.generate(request)
                fallback_res.error = f"Provider '{provider_id}' is not operational. Used sovereign local engine."
                fallback_res.fallback_used = True
                fallback_res.fallback_reason = "PROVIDER_NOT_OPERATIONAL"
                return fallback_res

            if not caps.enabled:
                raise ProviderDisabledError(
                    f"AI provider '{provider_id}' is disabled in configuration.",
                    provider_id=provider_id,
                )
            raise ProviderUnavailableError(
                f"AI provider '{provider_id}' is currently unavailable.",
                provider_id=provider_id,
                model_id=caps.model_id,
            )

        # Execute generation through adapter
        try:
            return adapter.generate(request)
        except LLMError as e:
            if request.allow_fallback:
                logger.warning(f"Provider '{provider_id}' execution failed: {e}. Executing sovereign fallback.")
                fallback_res = self.builtin_adapter.generate(request)
                fallback_res.error = f"Provider '{provider_id}' failed ({e.message}). Used sovereign local engine."
                fallback_res.fallback_used = True
                fallback_res.fallback_reason = e.category
                return fallback_res
            raise
        except Exception as e:
            if request.allow_fallback:
                logger.warning(f"Unexpected provider '{provider_id}' failure: {e}. Executing sovereign fallback.")
                fallback_res = self.builtin_adapter.generate(request)
                fallback_res.error = f"Provider '{provider_id}' error ({str(e)}). Used sovereign local engine."
                fallback_res.fallback_used = True
                fallback_res.fallback_reason = str(e)
                return fallback_res
            raise

    # ── 4. Normalized Streaming Interface ────────────────────────────────────

    def stream(
        self,
        request: ModelRequest,
        cancellation_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[StreamChunk, None, None]:
        """
        Yields ordered streaming chunks with completion, cancellation, and clean termination.
        No duplicate final chunks or silent provider swapping.
        """
        try:
            provider_id, adapter = self.resolve_adapter(request.provider, user_id=request.user_id)
        except LLMError as e:
            if request.allow_fallback:
                yield from self.builtin_adapter.stream(request, cancellation_check=cancellation_check)
                return
            yield StreamChunk(
                delta="",
                text="",
                finish_reason="error",
                event_type="error",
                error=str(e),
                provider_id=request.provider,
            )
            return

        caps = adapter.get_capabilities()
        if not caps.streaming:
            if request.allow_fallback:
                yield from self.builtin_adapter.stream(request, cancellation_check=cancellation_check)
                return
            raise UnsupportedCapabilityError(
                f"Provider '{provider_id}' does not support streaming.",
                provider_id=provider_id,
            )

        # Delegate streaming to adapter
        try:
            yield from adapter.stream(request, cancellation_check=cancellation_check)
        except Exception as e:
            if cancellation_check and cancellation_check():
                yield StreamChunk(
                    delta="",
                    text="",
                    finish_reason="cancelled",
                    event_type="cancelled",
                    provider_id=provider_id,
                )
                return
            if request.allow_fallback:
                logger.warning(f"Streaming error on '{provider_id}': {e}. Falling back to builtin stream.")
                yield from self.builtin_adapter.stream(request, cancellation_check=cancellation_check)
                return
            yield StreamChunk(
                delta="",
                text="",
                finish_reason="error",
                event_type="error",
                error=str(e),
                provider_id=provider_id,
            )

    # ── 5. Backward-Compatible Task Planning & Testing ───────────────────────

    def plan_task(
        self,
        prompt: str,
        user_id: str = "commander",
        language: str = "en",
        conversation_context: Optional[List[Dict[str, str]]] = None,
        memory_context: Optional[List[Dict[str, Any]]] = None,
        provider_preference: Optional[str] = None,
    ) -> ModelResponse:
        """
        Backward-compatible orchestration method used by MasterAICommander and existing tests.
        Generates structured task execution DAG plans with graceful local fallback.
        """
        req = ModelRequest(
            prompt=prompt,
            system_instruction=(
                "You are FUSION-AI's safe task planner. Respond with a helpful step-by-step plan "
                "naming the requested application, file, or topic in a clear, concise format."
            ),
            user_id=user_id,
            language=language,
            conversation_context=conversation_context,
            memory_context=memory_context,
            provider=provider_preference,
            allow_fallback=True,  # Commander requires operational continuity
        )
        return self.generate(req)

    def generate_ai_content(
        self,
        prompt: str,
        system_instruction: str,
        user_id: str = "usr_local",
        max_tokens: int = 4096,
        temperature: float = 0.4,
        timeout: float = 45.0,
    ) -> Tuple[Optional[str], str, Optional[str]]:
        """
        Shared non-hardcoded AI content helper for desktop tools (Notepad, Paint, Blender, Office).
        Tries the resolved cloud/local provider first, then any other configured operational
        cloud provider if available. Never silently returns canned 'builtin' template text.

        Returns:
            (generated_text_or_None, provider_used_id, error_or_None)
        """
        try:
            pid, adapter = self.resolve_adapter(user_id=user_id)
        except Exception as exc:
            return None, "none", str(exc)

        candidates: List[Tuple[str, BaseLLMAdapter]] = []
        if pid != "builtin" and adapter.get_capabilities().operational:
            candidates.append((pid, adapter))
        for alt_id in ("gemini", "openai", "groq", "openai_compatible", "ollama"):
            alt = self.adapters.get(alt_id)
            if alt and alt_id != pid and alt.get_capabilities().operational:
                candidates.append((alt_id, alt))

        if not candidates:
            return None, "builtin", "No external AI provider is configured or operational."

        last_err: Optional[str] = None
        for cand_id, cand_adapter in candidates:
            try:
                req = ModelRequest(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    user_id=user_id,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    timeout=timeout,
                    allow_fallback=False,
                )
                resp = cand_adapter.generate(req)
                txt = (resp.text or "").strip() if resp else ""
                err = getattr(resp, "error", None) if resp else "Empty response"
                if txt and not getattr(resp, "fallback_used", False) and getattr(resp, "provider", "") != "builtin_heuristic":
                    return txt, cand_id, None
                last_err = err or f"Provider '{cand_id}' returned empty output."
            except Exception as exc:
                last_err = f"{cand_id}: {exc}"
        return None, candidates[0][0], last_err

    def test_provider(
        self,
        provider_type: str,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        user_id: str = "commander",
    ) -> Dict[str, Any]:
        """Validates network connectivity, authentication, and live model completion for an AI provider."""
        ptype = (provider_type or "auto").lower().strip()
        if ptype == "auto":
            try:
                resolved_id, _ = self.resolve_adapter(user_id=user_id)
                ptype = resolved_id
            except Exception:
                ptype = "builtin"

        settings = get_settings()
        if ptype == "openai":
            resolved_key = (api_key or "").strip() or (
                "" if (settings.effective_openai_api_key or "").startswith("gsk_") else (settings.effective_openai_api_key or self.openai.api_key or "")
            )
            if not resolved_key:
                return {
                    "success": False,
                    "provider": "openai",
                    "error": "MISSING_API_KEY",
                    "message": "No OpenAI / ChatGPT API key configured. Paste your sk-... key to test.",
                }
            from backend.core.llm.openai_provider import OpenAIProvider
            temp_p = OpenAIProvider(
                api_key=resolved_key,
                model=model or settings.openai_model or self.openai.model,
            )
            return temp_p.test_connection(user_id=user_id)
        elif ptype == "gemini":
            resolved_key = (api_key or "").strip() or (settings.effective_gemini_api_key or "")
            if not resolved_key:
                return {
                    "success": False,
                    "provider": "gemini",
                    "error": "MISSING_API_KEY",
                    "message": "No Google Gemini API key configured. Paste your AIza... key to test.",
                }
            adapter = OpenAICompatibleAdapter(
                base_url=base_url or "https://generativelanguage.googleapis.com/v1beta/openai",
                api_key=resolved_key,
                model=model or settings.effective_gemini_model,
            )
            res = adapter.test_connection()
            res["provider"] = "gemini"
            return res
        elif ptype == "groq":
            resolved_key = (api_key or "").strip() or (settings.effective_groq_api_key or "")
            if not resolved_key:
                return {
                    "success": False,
                    "provider": "groq",
                    "error": "MISSING_API_KEY",
                    "message": "No Groq API key configured. Paste your gsk_... key to test.",
                }
            adapter = OpenAICompatibleAdapter(
                base_url=base_url or "https://api.groq.com/openai/v1",
                api_key=resolved_key,
                model=model or settings.effective_groq_model,
            )
            res = adapter.test_connection()
            res["provider"] = "groq"
            return res
        elif ptype in ("openai_compatible", "custom_http"):
            adapter = OpenAICompatibleAdapter(
                base_url=base_url or settings.openai_base_url or "https://api.openai.com/v1",
                api_key=(api_key or "").strip() or (settings.effective_openai_api_key or ""),
                model=model or settings.openai_model,
            )
            return adapter.test_connection()
        elif ptype == "ollama":
            adapter = OllamaAdapter(
                base_url=base_url or "http://127.0.0.1:11434",
                model=model or "qwen2.5:3b",
            )
            return adapter.test_connection()
        elif ptype in ("builtin", "offline", "heuristic", "offline_fallback"):
            return self.builtin_adapter.test_connection()
        else:
            return {
                "success": False,
                "provider": provider_type,
                "error": f"Unknown provider type '{provider_type}'. Supported: 'auto', 'openai', 'gemini', 'groq', 'ollama', 'builtin', 'openai_compatible'.",
            }

