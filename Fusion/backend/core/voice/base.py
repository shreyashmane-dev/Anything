"""
FUSION-AI — Provider-Independent Voice Interfaces (Phase 9)
Defines abstract contracts for STT, TTS, and Wake-Word engines.
"""

from abc import ABC, abstractmethod
import re
from typing import Any, Dict, List, Optional
from backend.core.voice.contracts import (
    STTProviderType,
    STTResult,
    TTSProviderType,
    TTSResult,
    WakeWordProviderType,
    WakeWordStatus,
)


def clean_speech_text(text: str) -> str:
    """Normalizes assistant text into crisp, natural spoken prose without markdown artifacts."""
    cleaned = (text or "").strip()
    cleaned = re.sub(r"\[([^\]]+)\]\((?:https?://[^\)]+)\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"[`*_~>#]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class BaseSTTProvider(ABC):
    """Abstract provider interface for Speech-to-Text engines."""

    @property
    @abstractmethod
    def provider_type(self) -> STTProviderType:
        """Unique identifier for this STT engine."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Verifies if required binaries or models are available on the host."""
        pass

    @abstractmethod
    def supported_languages(self) -> List[str]:
        """List of supported language codes (e.g. ['en', 'mr', 'hi'])."""
        pass

    @abstractmethod
    def transcribe(
        self,
        audio_bytes: bytes,
        language: str = "en",
        **kwargs: Any,
    ) -> STTResult:
        """Transcribes raw audio bytes into text."""
        pass


class BaseTTSProvider(ABC):
    """Abstract provider interface for Text-to-Speech synthesis engines."""

    @property
    @abstractmethod
    def provider_type(self) -> TTSProviderType:
        """Unique identifier for this TTS engine."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Verifies if required speech synthesizers are available on host."""
        pass

    @abstractmethod
    def supported_languages(self) -> List[str]:
        """List of supported language codes."""
        pass

    @abstractmethod
    def synthesize(
        self,
        text: str,
        language: str = "en",
        voice: Optional[str] = None,
        rate: float = 1.0,
        pitch: float = 1.0,
        **kwargs: Any,
    ) -> TTSResult:
        """Synthesizes text into playable audio bytes."""
        pass


class BaseWakeWordProvider(ABC):
    """Abstract provider interface for Wake-Word detection."""

    @property
    @abstractmethod
    def provider_type(self) -> WakeWordProviderType:
        """Unique identifier for this wake-word detector."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Verifies if wake-word detection is functional on host."""
        pass

    @abstractmethod
    def get_status(self) -> WakeWordStatus:
        """Returns live capability and activation status."""
        pass

    @abstractmethod
    def set_enabled(self, enabled: bool) -> None:
        """Toggles wake-word listening on or off."""
        pass

    @abstractmethod
    def detect(self, text_or_transcript: str, language: str = "en") -> Optional[Dict[str, Any]]:
        """
        Evaluates input text or transcript against wake-word patterns.
        Returns match dict if triggered, or None.
        """
        pass
