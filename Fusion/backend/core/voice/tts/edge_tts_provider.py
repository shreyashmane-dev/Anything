"""
FUSION-AI — Edge TTS Neural Voice Provider (Phase 9)
High-fidelity neural speech synthesis for Indian English, Hindi, and Marathi.
"""

import asyncio
from io import BytesIO
import logging
from typing import Any, List, Optional

from backend.core.voice.base import BaseTTSProvider, clean_speech_text
from backend.core.voice.contracts import TTSProviderType, TTSResult

logger = logging.getLogger("fusion.voice.tts.edge_tts")


class EdgeTTSProvider(BaseTTSProvider):
    """Neural text-to-speech provider utilizing Edge neural voices."""

    VOICE_MAP = {
        "en": "en-US-AvaMultilingualNeural",
        "hi": "hi-IN-SwaraNeural",
        "mr": "mr-IN-AarohiNeural",
    }

    VOICE_ALIASES = {
        "ava": "en-US-AvaMultilingualNeural",
        "emma": "en-US-EmmaMultilingualNeural",
        "aria": "en-US-AriaNeural",
        "neerja": "en-IN-NeerjaExpressiveNeural",
        "andrew": "en-US-AndrewMultilingualNeural",
        "swara": "hi-IN-SwaraNeural",
        "aarohi": "mr-IN-AarohiNeural",
    }

    @property
    def provider_type(self) -> TTSProviderType:
        return TTSProviderType.EDGE_TTS

    def is_available(self) -> bool:
        try:
            import edge_tts
            return True
        except ImportError:
            return False

    def supported_languages(self) -> List[str]:
        return ["en", "mr", "hi"]

    async def _synthesize_async(self, text: str, voice: str, rate_pct: int, pitch_hz: int = 0) -> bytes:
        import edge_tts

        rate_str = f"{rate_pct:+d}%" if rate_pct != 0 else "+0%"
        pitch_str = f"{pitch_hz:+d}Hz" if pitch_hz != 0 else "+0Hz"
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate_str, pitch=pitch_str)
        buf = BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
        buf.seek(0)
        return buf.read()

    def synthesize(
        self,
        text: str,
        language: str = "en",
        voice: Optional[str] = None,
        rate: float = 1.0,
        pitch: float = 1.0,
        **kwargs: Any,
    ) -> TTSResult:
        clean_text = clean_speech_text(text) or text.strip()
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
                error="EDGE_TTS_UNAVAILABLE",
            )

        voice_key = (voice or "").strip()
        selected_voice = (
            self.VOICE_ALIASES.get(voice_key.lower(), voice_key)
            if voice_key and voice_key.lower() not in ("default", "auto", "neural")
            else self.VOICE_MAP.get(language.lower(), "en-US-AvaMultilingualNeural")
        )
        rate_pct = max(-50, min(80, int(round((rate - 1.0) * 100))))
        pitch_hz = max(-30, min(30, int(round((pitch - 1.0) * 20))))

        try:
            # Handle event loop if running synchronously
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor() as pool:
                        audio_bytes = pool.submit(
                            lambda: asyncio.run(self._synthesize_async(clean_text, selected_voice, rate_pct, pitch_hz))
                        ).result(timeout=12.0)
                else:
                    audio_bytes = loop.run_until_complete(
                        self._synthesize_async(clean_text, selected_voice, rate_pct, pitch_hz)
                    )
            except RuntimeError:
                audio_bytes = asyncio.run(self._synthesize_async(clean_text, selected_voice, rate_pct, pitch_hz))

            return TTSResult(
                success=True,
                audio_bytes=audio_bytes,
                mime_type="audio/mpeg",
                format="mp3",
                language=language,
                provider=self.provider_type.value,
            )
        except Exception as exc:
            logger.warning(f"EdgeTTS synthesis failed: {exc}")
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=self.provider_type.value,
                error=str(exc),
            )
