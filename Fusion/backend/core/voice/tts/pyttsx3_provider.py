"""
FUSION-AI — Pyttsx3 / SAPI5 Offline TTS Provider (Phase 9)
Offline local text-to-speech synthesis using Windows SAPI5 / pyttsx3.
"""

import logging
import os
import tempfile
from typing import Any, List, Optional

from backend.core.voice.base import BaseTTSProvider
from backend.core.voice.contracts import TTSProviderType, TTSResult

logger = logging.getLogger("fusion.voice.tts.pyttsx3")


class Pyttsx3TTSProvider(BaseTTSProvider):
    """Local offline Windows SAPI5 / pyttsx3 speech synthesizer."""

    @property
    def provider_type(self) -> TTSProviderType:
        return TTSProviderType.SAPI5

    def is_available(self) -> bool:
        try:
            import pyttsx3  # noqa: F401
            return True
        except ImportError:
            pass
        if os.name == "nt":
            try:
                import pythoncom  # noqa: F401
                import win32com.client  # noqa: F401
                return True
            except ImportError:
                return False
        return False

    def supported_languages(self) -> List[str]:
        return ["en"]

    @staticmethod
    def _synthesize_sapi_com(clean_text: str, voice: Optional[str], rate: float, tmp_path: str) -> bytes:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        try:
            sp_voice = win32com.client.Dispatch("SAPI.SpVoice")
            # SAPI5 Rate accepts [-10, 10] where 0 is normal speed (rate=1.0).
            sapi_rate = max(-10, min(10, int(round((rate - 1.0) * 6))))
            sp_voice.Rate = sapi_rate

            if voice:
                try:
                    for token in sp_voice.GetVoices():
                        desc = token.GetDescription()
                        if voice.lower() in desc.lower() or voice.lower() in token.Id.lower():
                            sp_voice.Voice = token
                            break
                except Exception:
                    pass

            stream = win32com.client.Dispatch("SAPI.SpFileStream")
            # SSFMCreateForWrite = 3
            stream.Open(tmp_path, 3, False)
            sp_voice.AudioOutputStream = stream
            try:
                sp_voice.Speak(clean_text)
            finally:
                stream.Close()
        finally:
            pythoncom.CoUninitialize()

        with open(tmp_path, "rb") as f:
            return f.read()

    def synthesize(
        self,
        text: str,
        language: str = "en",
        voice: Optional[str] = None,
        rate: float = 1.0,
        pitch: float = 1.0,
        **kwargs: Any,
    ) -> TTSResult:
        clean_text = text.strip()
        if not clean_text:
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=self.provider_type.value,
                error="EMPTY_TEXT",
            )

        if not self.is_available():
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=self.provider_type.value,
                error="PYTTSX3_UNAVAILABLE",
            )

        # Cap length to prevent unbounded generation
        if len(clean_text) > 3000:
            clean_text = clean_text[:3000]

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name

            audio_bytes = b""
            pyttsx3_error: Optional[Exception] = None
            try:
                import pyttsx3

                engine = pyttsx3.init()
                base_rate = 175
                engine.setProperty("rate", int(base_rate * rate))

                if voice:
                    try:
                        engine.setProperty("voice", voice)
                    except Exception:
                        pass

                engine.save_to_file(clean_text, tmp_path)
                engine.runAndWait()

                with open(tmp_path, "rb") as f:
                    audio_bytes = f.read()
            except Exception as exc:
                pyttsx3_error = exc

            if not audio_bytes and os.name == "nt":
                audio_bytes = self._synthesize_sapi_com(clean_text, voice, rate, tmp_path)
            elif not audio_bytes and pyttsx3_error is not None:
                raise pyttsx3_error

            return TTSResult(
                success=bool(audio_bytes),
                audio_bytes=audio_bytes,
                mime_type="audio/wav",
                format="wav",
                language="en",
                provider=self.provider_type.value,
                error=None if audio_bytes else "EMPTY_AUDIO",
            )
        except Exception as exc:
            logger.error(f"Pyttsx3 synthesis failed: {exc}", exc_info=True)
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=self.provider_type.value,
                error=str(exc),
            )
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
