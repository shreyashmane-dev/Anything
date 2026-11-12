"""
FUSION-AI — Kokoro ONNX Offline Neural TTS Provider
Local, offline 24kHz neural speech synthesis powered by Kokoro v1.0 ONNX models.
"""

from io import BytesIO
import logging
import os
from pathlib import Path
import threading
from typing import Any, List, Optional, Tuple
import wave

from backend.core.voice.base import BaseTTSProvider, clean_speech_text
from backend.core.voice.contracts import TTSProviderType, TTSResult

logger = logging.getLogger("fusion.voice.tts.kokoro")

_DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[3] / "data" / "models" / "kokoro"
_MODEL_CANDIDATES = (
    "kokoro-v1.0.int8.onnx",
    "kokoro-v1.0.fp16.onnx",
    "kokoro-v1.0.onnx",
)


class KokoroTTSProvider(BaseTTSProvider):
    """Offline local 24kHz neural voice synthesizer using kokoro-onnx."""

    VOICE_MAP = {
        "en": "af_heart",
        "hi": "hf_alpha",
    }

    LANG_MAP = {
        "en": "en-us",
        "hi": "hi",
    }

    VOICE_ALIASES = {
        "heart": "af_heart",
        "bella": "af_bella",
        "sky": "af_sky",
        "nova": "af_nova",
        "sarah": "af_sarah",
        "adam": "am_adam",
        "michael": "am_michael",
        "emma": "bf_emma",
        "daniel": "bm_daniel",
        "alpha": "hf_alpha",
        "beta": "hf_beta",
        "ava": "af_heart",
        "neerja": "af_bella",
    }

    def __init__(self, model_dir: Optional[Path] = None):
        self._model_dir = Path(model_dir) if model_dir else _DEFAULT_MODEL_DIR
        self._lock = threading.Lock()
        self._engine: Any = None
        self._loaded_paths: Optional[Tuple[str, str]] = None

    def _resolve_model_paths(self) -> Optional[Tuple[str, str]]:
        env_model = os.getenv("FUSION_KOKORO_MODEL_PATH")
        env_voices = os.getenv("FUSION_KOKORO_VOICES_PATH")
        if env_model and env_voices and os.path.exists(env_model) and os.path.exists(env_voices):
            return env_model, env_voices

        voices_path = self._model_dir / "voices-v1.0.bin"
        if not voices_path.exists():
            return None

        for candidate in _MODEL_CANDIDATES:
            model_path = self._model_dir / candidate
            if model_path.exists():
                return str(model_path), str(voices_path)
        return None

    @property
    def provider_type(self) -> TTSProviderType:
        return TTSProviderType.KOKORO

    def is_available(self) -> bool:
        try:
            import kokoro_onnx  # noqa: F401
        except ImportError:
            return False
        return self._resolve_model_paths() is not None

    def supported_languages(self) -> List[str]:
        return ["en", "hi"]

    def _get_engine(self) -> Any:
        paths = self._resolve_model_paths()
        if not paths:
            raise FileNotFoundError("Kokoro ONNX model or voices-v1.0.bin not found.")
        if self._engine is not None and self._loaded_paths == paths:
            return self._engine

        with self._lock:
            if self._engine is not None and self._loaded_paths == paths:
                return self._engine
            from kokoro_onnx import Kokoro
            import onnxruntime as ort

            engine = Kokoro(paths[0], paths[1])
            # Tune CPU ONNX Runtime session threads and graph optimization when running on CPU
            env_provider = os.getenv("ONNX_PROVIDER")
            if not env_provider:
                try:
                    so = ort.SessionOptions()
                    so.intra_op_num_threads = min(8, max(2, os.cpu_count() or 4))
                    so.inter_op_num_threads = 1
                    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                    engine.sess = ort.InferenceSession(paths[0], sess_options=so, providers=["CPUExecutionProvider"])
                except Exception as opt_exc:
                    logger.debug(f"ORT session tuning skipped: {opt_exc}")

            self._engine = engine
            self._loaded_paths = paths
            return self._engine

    def warmup(self) -> bool:
        """Preloads Kokoro ONNX engine and runs a tiny warmup pass so first speech is instant."""
        if not self.is_available():
            return False
        try:
            engine = self._get_engine()
            engine.create("Ready.", voice=self.VOICE_MAP["en"], speed=1.2, lang=self.LANG_MAP["en"])
            return True
        except Exception as exc:
            logger.debug(f"Kokoro warmup skipped: {exc}")
            return False

    @staticmethod
    def _samples_to_wav_bytes(samples: Any, sample_rate: int) -> bytes:
        import numpy as np

        arr = np.asarray(samples, dtype=np.float32).flatten()
        # Trim excess leading/trailing silence to eliminate dead-air lag between sentences
        if arr.size > 0:
            non_silent = np.flatnonzero(np.abs(arr) > 0.004)
            if non_silent.size > 0:
                pad = min(int(sample_rate * 0.035), 960)
                start = max(0, int(non_silent[0]) - pad)
                end = min(arr.size, int(non_silent[-1]) + pad)
                arr = arr[start:end]

        arr = np.clip(arr, -1.0, 1.0)
        pcm16 = (arr * 32767.0).astype(np.int16)

        buf = BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(int(sample_rate))
            wf.writeframes(pcm16.tobytes())
        return buf.getvalue()

    def synthesize(
        self,
        text: str,
        language: str = "en",
        voice: Optional[str] = None,
        rate: float = 1.0,
        pitch: float = 1.0,
        **kwargs: Any,
    ) -> TTSResult:
        clean_text = clean_speech_text(text) or (text or "").strip()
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
                error="KOKORO_MODEL_UNAVAILABLE",
            )

        lang_key = (language or "en").lower()
        kokoro_lang = self.LANG_MAP.get(lang_key, "en-us")
        default_voice = self.VOICE_MAP.get(lang_key, "af_heart")

        voice_key = (voice or "").strip()
        selected_voice = (
            self.VOICE_ALIASES.get(voice_key.lower(), voice_key)
            if voice_key and voice_key.lower() not in ("default", "auto", "neural", "kokoro")
            else default_voice
        )

        speed = max(0.5, min(2.0, float(rate or 1.0)))

        try:
            engine = self._get_engine()
            if hasattr(engine, "voices") and selected_voice not in engine.voices:
                selected_voice = default_voice

            samples, sr = engine.create(
                clean_text,
                voice=selected_voice,
                speed=speed,
                lang=kokoro_lang,
            )
            wav_bytes = self._samples_to_wav_bytes(samples, sr)
            return TTSResult(
                success=True,
                audio_bytes=wav_bytes,
                mime_type="audio/wav",
                format="wav",
                language=language,
                provider=self.provider_type.value,
            )
        except Exception as exc:
            logger.warning(f"Kokoro neural synthesis failed: {exc}")
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=self.provider_type.value,
                error=str(exc),
            )
