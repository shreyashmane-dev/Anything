"""
FUSION-AI — gTTS Provider (Phase 9)
Free speech synthesis for Marathi (mr) and Hindi (hi).
"""

from io import BytesIO
import logging
from typing import Any, List, Optional

from backend.core.voice.base import BaseTTSProvider
from backend.core.voice.contracts import TTSProviderType, TTSResult

logger = logging.getLogger("fusion.voice.tts.gtts")


class GTTSProvider(BaseTTSProvider):
    """Google Translate TTS synthesizer for Indic languages."""

    @property
    def provider_type(self) -> TTSProviderType:
        return TTSProviderType.GTTS

    def is_available(self) -> bool:
        try:
            import gtts
            return True
        except ImportError:
            return False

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
                error="GTTS_UNAVAILABLE",
            )

        # Cap length to prevent runaway synthesis
        if len(clean_text) > 3000:
            clean_text = clean_text[:3000]

        lang_code = language.lower()
        if lang_code not in ("mr", "hi", "en"):
            lang_code = "en"

        try:
            from gtts import gTTS

            tts = gTTS(text=clean_text, lang=lang_code, slow=False)
            buf = BytesIO()
            tts.write_to_fp(buf)
            buf.seek(0)
            audio_bytes = buf.read()

            return TTSResult(
                success=True,
                audio_bytes=audio_bytes,
                mime_type="audio/mpeg",
                format="mp3",
                language=lang_code,
                provider=self.provider_type.value,
            )
        except Exception as exc:
            logger.warning(f"gTTS synthesis failed: {exc}")
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=self.provider_type.value,
                error=str(exc),
            )
