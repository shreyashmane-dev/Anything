"""
FUSION-AI — Provider-Independent Model Types & Contracts
Standardizes requests, responses, streaming chunks, capabilities, and token metrics.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class LLMMessage:
    """Standard conversational message."""
    role: str  # 'system', 'user', 'assistant', 'tool'
    content: str
    name: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {"role": self.role, "content": self.content}
        if self.name:
            d["name"] = self.name
        return d


@dataclass
class NormalizedUsage:
    """Accurate token usage metrics without fabrication."""
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost_inr: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost_inr": self.estimated_cost_inr,
        }


@dataclass
class ProviderCapability:
    """Accurate capability metadata for an AI provider/model runtime."""
    provider_id: str
    model_id: str
    configured: bool
    enabled: bool
    available: bool
    operational: bool
    streaming: bool
    structured_output: bool
    tool_calling: bool
    context_limit: Optional[int] = None
    limitations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "configured": self.configured,
            "enabled": self.enabled,
            "available": self.available,
            "operational": self.operational,
            "streaming": self.streaming,
            "structured_output": self.structured_output,
            "tool_calling": self.tool_calling,
            "context_limit": self.context_limit,
            "limitations": list(self.limitations),
        }


@dataclass
class StreamChunk:
    """Normalized chunk for streaming responses."""
    delta: str = ""
    text: str = ""
    finish_reason: Optional[str] = None
    event_type: str = "chunk"  # 'chunk', 'complete', 'error', 'cancelled'
    error: Optional[str] = None
    provider_id: Optional[str] = None
    model_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "delta": self.delta,
            "text": self.text,
            "finish_reason": self.finish_reason,
            "event_type": self.event_type,
            "error": self.error,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
        }


class ModelResponse:
    """
    Normalized response returned by all AI providers and gateways.
    Preserves 100% backward compatibility with legacy ModelResponse fields.
    """

    def __init__(
        self,
        text: str,
        structured_data: Optional[Dict[str, Any]] = None,
        provider: str = "builtin",
        model: str = "default",
        error: Optional[str] = None,
        error_category: Optional[str] = None,
        tokens_used: int = 0,
        estimated_cost_inr: float = 0.0,
        latency_ms: float = 0.0,
        fallback_used: bool = False,
        fallback_reason: Optional[str] = None,
        tool_calls: Optional[List[Dict[str, Any]]] = None,
        finish_reason: Optional[str] = None,
        request_id: Optional[str] = None,
        usage: Optional[NormalizedUsage] = None,
    ):
        self.text = text
        self.structured_data = structured_data or {}
        self.provider = provider
        self.model = model
        self.error = error
        self.error_category = error_category
        self.tokens_used = tokens_used
        self.estimated_cost_inr = estimated_cost_inr
        self.latency_ms = latency_ms
        self.fallback_used = fallback_used
        self.fallback_reason = fallback_reason
        self.tool_calls = tool_calls or []
        self.finish_reason = finish_reason
        self.request_id = request_id
        self.usage = usage or NormalizedUsage(
            total_tokens=tokens_used if tokens_used > 0 else None,
            estimated_cost_inr=estimated_cost_inr,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "structured_data": self.structured_data,
            "provider": self.provider,
            "model": self.model,
            "error": self.error,
            "error_category": self.error_category,
            "tokens_used": self.tokens_used,
            "estimated_cost_inr": self.estimated_cost_inr,
            "latency_ms": self.latency_ms,
            "fallback_used": self.fallback_used,
            "fallback_reason": self.fallback_reason,
            "tool_calls": self.tool_calls,
            "finish_reason": self.finish_reason,
            "request_id": self.request_id,
            "usage": self.usage.to_dict() if self.usage else None,
        }

    def __repr__(self) -> str:
        return (
            f"<ModelResponse provider='{self.provider}' model='{self.model}' "
            f"fallback_used={self.fallback_used} error={bool(self.error)}>"
        )


NormalizedModelResponse = ModelResponse


@dataclass
class ModelRequest:
    """Standardized input request for AI model inference."""
    prompt: Optional[str] = None
    messages: Optional[List[LLMMessage]] = None
    system_instruction: Optional[str] = None
    provider: Optional[str] = None  # None / 'auto' / 'builtin' / 'ollama' / 'openai' / 'openai_compatible'
    model: Optional[str] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    tools: Optional[List[Dict[str, Any]]] = None
    structured_output_schema: Optional[Dict[str, Any]] = None
    stream: bool = False
    timeout: Optional[float] = None
    language: str = "en"
    allow_fallback: bool = False
    user_id: str = "commander"
    conversation_context: Optional[List[Dict[str, str]]] = None
    memory_context: Optional[List[Dict[str, Any]]] = None

    def get_prompt(self) -> str:
        """Returns the prompt string, extracting from messages if necessary."""
        if self.prompt:
            return self.prompt
        if self.messages:
            for msg in reversed(self.messages):
                if msg.role == "user":
                    return msg.content
        return ""

    def get_messages(self) -> List[LLMMessage]:
        """Returns formatted messages, wrapping prompt if needed."""
        if self.messages:
            return list(self.messages)
        msgs: List[LLMMessage] = []
        if self.system_instruction:
            msgs.append(LLMMessage(role="system", content=self.system_instruction))
        if self.conversation_context:
            for c in self.conversation_context:
                role = "assistant" if c.get("sender") == "assistant" else "user"
                msgs.append(LLMMessage(role=role, content=c.get("content", "")))
        if self.prompt:
            msgs.append(LLMMessage(role="user", content=self.prompt))
        return msgs

