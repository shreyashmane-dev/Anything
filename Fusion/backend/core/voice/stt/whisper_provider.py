"""
FUSION-AI — Whisper Local STT Provider (Phase 9)
Offline local speech-to-text powered by OpenAI-Whisper on host CPU/GPU.
"""

import logging
import os
import tempfile
from typing import Any, List, Optional

from backend.core.voice.base import BaseSTTProvider
from backend.core.voice.contracts import STTProviderType, STTResult

logger = logging.getLogger("fusion.voice.stt.whisper")


class WhisperSTTProvider(BaseSTTProvider):
    """Local offline Whisper STT engine."""

    def __init__(self, model_size: Optional[str] = None):
        self.model_size = model_size or os.environ.get("FUSION_WHISPER_MODEL", "tiny")
        self._model: Any = None
        self._model_failed: bool = False

    def warmup(self) -> bool:
        """Preloads the local Whisper model into memory to eliminate cold-start STT latency."""
        return self._get_model() is not None

    @property
    def provider_type(self) -> STTProviderType:
        return STTProviderType.WHISPER_LOCAL

    def is_available(self) -> bool:
        if self._model_failed:
            return False
        try:
            import whisper
            return True
        except ImportError:
            return False

    def supported_languages(self) -> List[str]:
        return ["en", "mr", "hi"]

    def _get_model(self) -> Any:
        if self._model is None and not self._model_failed:
            try:
                import whisper
                logger.info(f"Loading local Whisper model '{self.model_size}'...")
                self._model = whisper.load_model(self.model_size)
            except Exception as e:
                logger.warning(f"Failed to load local Whisper model: {e}")
                self._model_failed = True
                self._model = None
        return self._model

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

        model = self._get_model()
        if model is None:
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=self.provider_type.value,
                error="WHISPER_MODEL_UNAVAILABLE",
            )

        # Map language code
        lang_code = "mr" if language.lower() == "mr" else ("hi" if language.lower() == "hi" else "en")

        # Write to temporary file with deterministic cleanup
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name

            result = model.transcribe(
                tmp_path,
                language=lang_code,
                fp16=False,
                condition_on_previous_text=False,
                beam_size=1,
                best_of=1,
                temperature=0.0,
            )
            raw_text = result.get("text", "").strip()
            return STTResult(
                success=True,
                transcript=raw_text,
                language=language,
                confidence=0.92,
                duration_seconds=result.get("duration", 0.0) or 0.0,
                provider=self.provider_type.value,
            )
        except Exception as exc:
            logger.error(f"Whisper transcription failed: {exc}", exc_info=True)
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=self.provider_type.value,
                error=f"Whisper error: {exc}",
            )
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
