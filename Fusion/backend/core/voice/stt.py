"""
FUSION-AI — Speech-to-Text (STT) Subsystem
Supports bilingual transcription: English (en-US) and Marathi (mr-IN).
Dual-engine architecture: Local offline Whisper and SpeechRecognition Google API.
"""

from io import BytesIO
from typing import Any, Dict, Optional
import tempfile
import os

SUPPORTED_STT_LANGUAGES = {
    "en": "en-US",
    "mr": "mr-IN",
    "hi": "hi-IN",
}


class SpeechToTextManager:
    """Manages bilingual speech-to-text recognition."""

    def __init__(self, default_engine: str = "auto"):
        self.default_engine = default_engine
        self._whisper_model = None

    def _get_whisper_model(self):
        if self._whisper_model is None:
            try:
                import whisper
                model_size = os.environ.get("FUSION_WHISPER_MODEL", "tiny")
                self._whisper_model = whisper.load_model(model_size)
            except Exception:
                self._whisper_model = False
        return self._whisper_model

    def transcribe(self, audio_bytes: bytes, language: str = "en") -> Dict[str, Any]:
        """
        Transcribes audio bytes in English or Marathi.
        Accepts WAV, MP3, or WebM audio buffers.
        """
        lang_code = SUPPORTED_STT_LANGUAGES.get(language.lower(), "en-US")
        whisper_lang = "mr" if language.lower() == "mr" else "en"

        if not audio_bytes:
            return {"success": False, "transcript": "", "error": "EMPTY_AUDIO"}

        # Attempt 1: Local Whisper if available
        whisper_model = self._get_whisper_model()
        if whisper_model:
            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    tmp.write(audio_bytes)
                    tmp_path = tmp.name

                try:
                    result = whisper_model.transcribe(
                        tmp_path,
                        language=whisper_lang,
                        fp16=False,
                        condition_on_previous_text=False,
                        beam_size=1,
                        best_of=1,
                        temperature=0.0,
                    )
                    transcript = result.get("text", "").strip()
                    return {
                        "success": True,
                        "transcript": transcript,
                        "language": language,
                        "engine": "whisper_local",
                    }
                finally:
                    if os.path.exists(tmp_path):
                        os.unlink(tmp_path)
            except Exception:
                pass

        # Attempt 2: SpeechRecognition with Google Speech API
        try:
            import speech_recognition as sr

            r = sr.Recognizer()
            with sr.AudioFile(BytesIO(audio_bytes)) as source:
                audio_data = r.record(source)
                transcript = r.recognize_google(audio_data, language=lang_code)
                return {
                    "success": True,
                    "transcript": transcript,
                    "language": language,
                    "engine": "google_speech",
                }
        except Exception as exc:
            return {
                "success": False,
                "transcript": "",
                "language": language,
                "error": str(exc),
            }

