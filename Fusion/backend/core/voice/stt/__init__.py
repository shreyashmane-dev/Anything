from backend.core.voice.stt.whisper_provider import WhisperSTTProvider
from backend.core.voice.stt.speech_recognition_provider import SpeechRecognitionSTTProvider
from backend.core.voice.stt.mock_provider import MockSTTProvider

SUPPORTED_STT_LANGUAGES = {
    "en": "en-US",
    "mr": "mr-IN",
    "hi": "hi-IN",
}


class SpeechToTextManager:
    """Backward compatibility shim for earlier phase tests."""

    def __init__(self, **kwargs):
        self._stt = WhisperSTTProvider()

    def transcribe(self, audio_bytes: bytes, language: str = "en") -> str:
        res = self._stt.transcribe(audio_bytes, language=language)
        return res.transcript if res.success else ""


__all__ = [
    "WhisperSTTProvider",
    "SpeechRecognitionSTTProvider",
    "MockSTTProvider",
    "SpeechToTextManager",
    "SUPPORTED_STT_LANGUAGES",
]
