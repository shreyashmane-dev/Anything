"""
FUSION-AI — Normalized LLM Exception Hierarchy
Defines standard, classified exceptions across all AI providers.
"""

from typing import Optional


class ErrorCategory:
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    CONNECTION_FAILURE = "CONNECTION_FAILURE"
    TIMEOUT = "TIMEOUT"
    AUTHENTICATION_FAILURE = "AUTHENTICATION_FAILURE"
    RATE_LIMIT = "RATE_LIMIT"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    UNSUPPORTED_CAPABILITY = "UNSUPPORTED_CAPABILITY"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    MALFORMED_STRUCTURED_OUTPUT = "MALFORMED_STRUCTURED_OUTPUT"
    CANCELLED = "CANCELLED"
    SPENDING_GUARDRAIL_BLOCKED = "SPENDING_GUARDRAIL_BLOCKED"
    PROVIDER_DISABLED = "PROVIDER_DISABLED"
    UNKNOWN = "UNKNOWN"


class LLMError(Exception):
    """Base class for all normalized AI provider exceptions."""

    def __init__(
        self,
        message: str,
        category: str = ErrorCategory.UNKNOWN,
        provider_id: Optional[str] = None,
        model_id: Optional[str] = None,
        retryable: bool = False,
    ):
        super().__init__(message)
        self.message = message
        self.category = category
        self.provider_id = provider_id
        self.model_id = model_id
        self.retryable = retryable

    def __str__(self) -> str:
        prov = f"[{self.provider_id}] " if self.provider_id else ""
        return f"{prov}{self.category}: {self.message}"


class ProviderUnavailableError(LLMError):
    """Provider runtime or server is offline or unreachable."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.PROVIDER_UNAVAILABLE,
            provider_id=provider_id,
            model_id=model_id,
            retryable=False,
        )


class ConnectionFailureError(LLMError):
    """Network connection failure, dropped connection, or DNS resolution failure."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.CONNECTION_FAILURE,
            provider_id=provider_id,
            model_id=model_id,
            retryable=True,
        )


class LLMTimeoutError(LLMError):
    """Inference or HTTP request timed out."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.TIMEOUT,
            provider_id=provider_id,
            model_id=model_id,
            retryable=True,
        )


class LLMAuthenticationError(LLMError):
    """Invalid or missing credentials / API key."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.AUTHENTICATION_FAILURE,
            provider_id=provider_id,
            model_id=model_id,
            retryable=False,
        )


class RateLimitError(LLMError):
    """Rate limit (HTTP 429) hit on provider endpoint."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.RATE_LIMIT,
            provider_id=provider_id,
            model_id=model_id,
            retryable=True,
        )


class QuotaExhaustedError(LLMError):
    """Provider credit or account balance exhausted."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.QUOTA_EXHAUSTED,
            provider_id=provider_id,
            model_id=model_id,
            retryable=False,
        )


class UnsupportedCapabilityError(LLMError):
    """Requested capability (streaming, structured output, tool calling) is unsupported by provider."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.UNSUPPORTED_CAPABILITY,
            provider_id=provider_id,
            model_id=model_id,
            retryable=False,
        )


class InvalidResponseError(LLMError):
    """Provider returned malformed, unparseable, or HTTP 5xx error payload."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.INVALID_RESPONSE,
            provider_id=provider_id,
            model_id=model_id,
            retryable=False,
        )


class MalformedStructuredOutputError(LLMError):
    """Provider response could not be parsed into the requested structured format."""

    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.MALFORMED_STRUCTURED_OUTPUT,
            provider_id=provider_id,
            model_id=model_id,
            retryable=False,
        )


class CancelledError(LLMError):
    """Request or stream was cancelled by consumer."""

    def __init__(self, message: str = "Inference request was cancelled.", provider_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.CANCELLED,
            provider_id=provider_id,
            retryable=False,
        )


class SpendingGuardrailBlockedError(LLMError):
    """Operation blocked by zero-spend budget policy or monthly allowance threshold."""

    def __init__(self, message: str, provider_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.SPENDING_GUARDRAIL_BLOCKED,
            provider_id=provider_id,
            retryable=False,
        )


class ProviderDisabledError(LLMError):
    """Provider is currently disabled in application configuration."""

    def __init__(self, message: str, provider_id: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.PROVIDER_DISABLED,
            provider_id=provider_id,
            retryable=False,
        )

