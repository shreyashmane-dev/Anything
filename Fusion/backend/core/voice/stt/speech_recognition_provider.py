"""
FUSION-AI — SpeechRecognition STT Provider (Phase 9)
Fallback STT provider using Python SpeechRecognition library.
"""

from io import BytesIO
import logging
from typing import Any, List

from backend.core.voice.base import BaseSTTProvider
from backend.core.voice.contracts import STTProviderType, STTResult

logger = logging.getLogger("fusion.voice.stt.speech_recognition")


class SpeechRecognitionSTTProvider(BaseSTTProvider):
    """Fallback STT provider using SpeechRecognition package."""

    LANG_MAP = {
        "en": "en-US",
        "mr": "mr-IN",
        "hi": "hi-IN",
    }

    @property
    def provider_type(self) -> STTProviderType:
        return STTProviderType.SPEECH_RECOGNITION

    def is_available(self) -> bool:
        try:
            import speech_recognition
            return True
        except ImportError:
            return False

    def supported_languages(self) -> List[str]:
        return ["en", "mr", "hi"]

    def transcribe(
        self,
        audio_bytes: bytes,
        language: str = "en",
        **kwargs: Any,
    ) -> STTResult:
        if not audio_bytes:
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=self.provider_type.value,
                error="EMPTY_AUDIO_BUFFER",
            )

        if not self.is_available():
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=self.provider_type.value,
                error="SPEECH_RECOGNITION_UNAVAILABLE",
            )

        lang_code = self.LANG_MAP.get(language.lower(), "en-US")

        try:
            import speech_recognition as sr

            recognizer = sr.Recognizer()
            with sr.AudioFile(BytesIO(audio_bytes)) as source:
                audio_data = recognizer.record(source)
                transcript = recognizer.recognize_google(audio_data, language=lang_code)
                return STTResult(
                    success=True,
                    transcript=transcript.strip(),
                    language=language,
                    confidence=0.88,
                    provider=self.provider_type.value,
                )
        except Exception as exc:
            logger.warning(f"SpeechRecognition recognition failed: {exc}")
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=self.provider_type.value,
                error=str(exc),
            )
