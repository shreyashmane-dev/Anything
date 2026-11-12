"""
FUSION-AI — Voice Subsystem Package (Phase 9)
Exports provider-independent STT, TTS, Wake-Word engines and the central VoiceManager.
"""

from backend.core.voice.contracts import (
    AudioFormat,
    STTProviderType,
    STTResult,
    TTSProviderType,
    TTSResult,
    VoiceCommandResult,
    WakeWordProviderType,
    WakeWordStatus,
)
from backend.core.voice.base import (
    BaseSTTProvider,
    BaseTTSProvider,
    BaseWakeWordProvider,
)
from backend.core.voice.manager import (
    VoiceManager,
    get_voice_manager,
    validate_audio_bytes,
)
from backend.core.voice.stt import (
    WhisperSTTProvider,
    SpeechRecognitionSTTProvider,
    MockSTTProvider,
)
from backend.core.voice.tts import (
    KokoroTTSProvider,
    Pyttsx3TTSProvider,
    GTTSProvider,
    EdgeTTSProvider,
    MockTTSProvider,
)
from backend.core.voice.wakeword import (
    KeywordSpotterWakeWordProvider,
    MockWakeWordProvider,
)

# Backward-compatibility adapter aliases
class SpeechToTextManager:
    def __init__(self, *args, **kwargs):
        self._vm = get_voice_manager()

    def transcribe(self, audio_bytes: bytes, language: str = "en"):
        res = self._vm.transcribe(audio_bytes, language=language)
        return {
            "success": res.success,
            "transcript": res.transcript,
            "language": res.language,
            "engine": res.provider,
            "error": res.error,
        }


class TextToSpeechManager:
    def __init__(self, *args, **kwargs):
        self._vm = get_voice_manager()

    def synthesize(self, text: str, language: str = "en"):
        res = self._vm.synthesize(text, language=language)
        return {
            "success": res.success,
            "audio_bytes": res.audio_bytes,
            "mime_type": res.mime_type,
            "engine": res.provider,
            "language": res.language,
            "error": res.error,
        }


__all__ = [
    "AudioFormat",
    "STTProviderType",
    "STTResult",
    "TTSProviderType",
    "TTSResult",
    "WakeWordProviderType",
    "WakeWordStatus",
    "VoiceCommandResult",
    "BaseSTTProvider",
    "BaseTTSProvider",
    "BaseWakeWordProvider",
    "VoiceManager",
    "get_voice_manager",
    "validate_audio_bytes",
    "WhisperSTTProvider",
    "SpeechRecognitionSTTProvider",
    "MockSTTProvider",
    "KokoroTTSProvider",
    "Pyttsx3TTSProvider",
    "GTTSProvider",
    "EdgeTTSProvider",
    "MockTTSProvider",
    "KeywordSpotterWakeWordProvider",
    "MockWakeWordProvider",
    "SpeechToTextManager",
    "TextToSpeechManager",
]
