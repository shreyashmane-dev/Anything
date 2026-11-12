"""
FUSION-AI — Mock STT Provider (Phase 9)
Deterministic in-memory STT provider for automated testing and CI pipelines.
"""

from typing import Any, Dict, List, Optional
from backend.core.voice.base import BaseSTTProvider
from backend.core.voice.contracts import STTProviderType, STTResult


class MockSTTProvider(BaseSTTProvider):
    """Deterministic in-memory STT engine for unit testing."""

    def __init__(self, canned_transcript: str = "check system health"):
        self.canned_transcript = canned_transcript
        self.transcriptions_handled: List[Dict[str, Any]] = []
        self._available: bool = True

    @property
    def provider_type(self) -> STTProviderType:
        return STTProviderType.MOCK

    def is_available(self) -> bool:
        return self._available

    def set_available(self, available: bool) -> None:
        self._available = available

    def supported_languages(self) -> List[str]:
        return ["en", "mr", "hi"]

    def transcribe(
        self,
        audio_bytes: bytes,
        language: str = "en",
        **kwargs: Any,
    ) -> STTResult:
        if not self._available:
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=self.provider_type.value,
                error="MOCK_STT_UNAVAILABLE",
            )

        if not audio_bytes:
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=self.provider_type.value,
                error="EMPTY_AUDIO_BUFFER",
            )

        self.transcriptions_handled.append({
            "bytes_length": len(audio_bytes),
            "language": language,
        })

        return STTResult(
            success=True,
            transcript=self.canned_transcript,
            language=language,
            confidence=1.0,
            duration_seconds=2.5,
            provider=self.provider_type.value,
        )
