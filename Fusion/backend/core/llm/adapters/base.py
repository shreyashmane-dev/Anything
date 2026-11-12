"""
FUSION-AI — Base AI Provider Adapter Interface
Defines the required contract for all model runtime adapters.
"""

from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, Generator, Optional

from backend.core.llm.types import (
    ModelRequest,
    NormalizedModelResponse,
    ProviderCapability,
    StreamChunk,
)


class BaseLLMAdapter(ABC):
    """Abstract base adapter for AI model providers."""

    provider_id: str = "base"

    @abstractmethod
    def get_capabilities(self) -> ProviderCapability:
        """Reports the provider/model capabilities, configuration, and operational status."""
        raise NotImplementedError

    @abstractmethod
    def generate(self, request: ModelRequest) -> NormalizedModelResponse:
        """Executes non-streaming text generation or task planning."""
        raise NotImplementedError

    @abstractmethod
    def stream(
        self,
        request: ModelRequest,
        cancellation_check: Optional[Callable[[], bool]] = None,
    ) -> Generator[StreamChunk, None, None]:
        """Yields ordered streaming chunks with completion and cancellation support."""
        raise NotImplementedError

    @abstractmethod
    def test_connection(self) -> Dict[str, Any]:
        """Tests runtime connectivity, authentication, and endpoint availability."""
        raise NotImplementedError

