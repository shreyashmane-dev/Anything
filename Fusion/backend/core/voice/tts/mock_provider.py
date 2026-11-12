"""
FUSION-AI — Mock TTS Provider (Phase 9)
Deterministic synthetic audio provider generating valid audio headers for testing.
"""

from typing import Any, Dict, List, Optional
import struct
from backend.core.voice.base import BaseTTSProvider
from backend.core.voice.contracts import TTSProviderType, TTSResult


def _generate_synthetic_wav(duration_ms: int = 500) -> bytes:
    """Generates a minimal valid PCM WAV audio byte buffer."""
    sample_rate = 8000
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    data = b"\x80" * num_samples  # 8-bit unsigned PCM silence
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(data),
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM format
        1,  # mono
        sample_rate,
        sample_rate,
        1,  # block align
        8,  # bits per sample
        b"data",
        len(data),
    )
    return header + data


class MockTTSProvider(BaseTTSProvider):
    """Deterministic in-memory speech synthesizer for unit tests."""

    def __init__(self):
        self.syntheses_handled: List[Dict[str, Any]] = []
        self._available: bool = True

    @property
    def provider_type(self) -> TTSProviderType:
        return TTSProviderType.MOCK

    def is_available(self) -> bool:
        return self._available

    def set_available(self, available: bool) -> None:
        self._available = available

    def supported_languages(self) -> List[str]:
        return ["en", "mr", "hi"]

    def synthesize(
        self,
        text: str,
        language: str = "en",
        voice: Optional[str] = None,
        rate: float = 1.0,
        pitch: float = 1.0,
        **kwargs: Any,
    ) -> TTSResult:
        if not self._available:
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=self.provider_type.value,
                error="MOCK_TTS_UNAVAILABLE",
            )

        clean_text = text.strip()
        if not clean_text:
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=self.provider_type.value,
                error="EMPTY_TEXT",
            )

        self.syntheses_handled.append({
            "text": clean_text,
            "language": language,
            "rate": rate,
            "pitch": pitch,
        })

        return TTSResult(
            success=True,
            audio_bytes=_generate_synthetic_wav(duration_ms=400),
            mime_type="audio/wav",
            format="wav",
            language=language,
            provider=self.provider_type.value,
        )
