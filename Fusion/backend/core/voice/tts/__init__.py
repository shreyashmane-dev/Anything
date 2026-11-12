from typing import List, Optional
from backend.core.voice.tts.kokoro_provider import KokoroTTSProvider
from backend.core.voice.tts.pyttsx3_provider import Pyttsx3TTSProvider
from backend.core.voice.tts.gtts_provider import GTTSProvider
from backend.core.voice.tts.edge_tts_provider import EdgeTTSProvider
from backend.core.voice.tts.mock_provider import MockTTSProvider


class TextToSpeechManager:
    """Backward compatibility shim for earlier phase tests."""

    def __init__(self, **kwargs):
        self._languages = ["en", "mr", "hi"]

    @property
    def supported_languages(self) -> List[str]:
        return self._languages

    def synthesize(
        self,
        text: str,
        language: str = "en",
        voice: Optional[str] = None,
        rate: float = 1.0,
        pitch: float = 1.0,
        provider_name: Optional[str] = None,
    ) -> dict:
        from backend.core.voice.manager import get_voice_manager
        vm = get_voice_manager()
        res = vm.synthesize(
            text,
            language=language,
            voice=voice,
            rate=rate,
            pitch=pitch,
            provider_name=provider_name,
        )
        return {
            "success": res.success,
            "audio_bytes": res.audio_bytes,
            "mime_type": res.mime_type,
            "format": res.format,
            "provider": res.provider,
            "error": res.error,
        }


__all__ = [
    "KokoroTTSProvider",
    "Pyttsx3TTSProvider",
    "GTTSProvider",
    "EdgeTTSProvider",
    "MockTTSProvider",
    "TextToSpeechManager",
]
