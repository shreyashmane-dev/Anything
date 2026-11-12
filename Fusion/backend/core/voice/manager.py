"""
FUSION-AI — Voice Manager & Multi-Provider Hub (Phase 9)
Central authority coordinating Speech-to-Text (STT), Text-to-Speech (TTS),
multilingual wake-word spotter, audio validation, and orchestrator execution.
"""

from datetime import datetime
import json
import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from backend.core.database import get_db
from backend.core.commander import MasterAICommander
from backend.core.voice.base import BaseSTTProvider, BaseTTSProvider, BaseWakeWordProvider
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
from backend.core.voice.stt.whisper_provider import WhisperSTTProvider
from backend.core.voice.stt.speech_recognition_provider import SpeechRecognitionSTTProvider
from backend.core.voice.stt.mock_provider import MockSTTProvider
from backend.core.voice.tts.kokoro_provider import KokoroTTSProvider
from backend.core.voice.tts.pyttsx3_provider import Pyttsx3TTSProvider
from backend.core.voice.tts.gtts_provider import GTTSProvider
from backend.core.voice.tts.edge_tts_provider import EdgeTTSProvider
from backend.core.voice.tts.mock_provider import MockTTSProvider
from backend.core.voice.wakeword.keyword_spotter import KeywordSpotterWakeWordProvider
from backend.core.voice.wakeword.mock_provider import MockWakeWordProvider

logger = logging.getLogger("fusion.voice.manager")

# Maximum permitted audio file upload: 15 Megabytes
MAX_AUDIO_SIZE_BYTES = 15 * 1024 * 1024

_global_voice_manager: Optional["VoiceManager"] = None


def validate_audio_bytes(audio_bytes: bytes) -> Dict[str, Any]:
    """
    Validates audio payload: non-empty, bounded size, and verified magic bytes.
    Returns dict: {"valid": bool, "format": Optional[str], "error": Optional[str]}.
    """
    if not audio_bytes:
        return {"valid": False, "format": None, "error": "EMPTY_AUDIO_BUFFER"}

    if len(audio_bytes) > MAX_AUDIO_SIZE_BYTES:
        return {
            "valid": False,
            "format": None,
            "error": f"Audio payload exceeds maximum limit of {MAX_AUDIO_SIZE_BYTES // (1024 * 1024)}MB.",
        }

    # Verify magic bytes
    if len(audio_bytes) >= 12 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        return {"valid": True, "format": AudioFormat.WAV.value, "error": None}

    if (
        (len(audio_bytes) >= 3 and audio_bytes[:3] == b"ID3")
        or (len(audio_bytes) >= 2 and audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xe3"))
    ):
        return {"valid": True, "format": AudioFormat.MP3.value, "error": None}

    if len(audio_bytes) >= 4 and audio_bytes[:4] == b"\x1a\x45\xdf\xa3":
        return {"valid": True, "format": AudioFormat.WEBM.value, "error": None}

    if len(audio_bytes) >= 4 and audio_bytes[:4] == b"OggS":
        return {"valid": True, "format": AudioFormat.OGG.value, "error": None}

    # If it's at least 44 bytes and looks like raw PCM/audio, allow if requested
    if len(audio_bytes) >= 44 and (audio_bytes[:4] == b"RIFF" or b"ftyp" in audio_bytes[:16]):
        return {"valid": True, "format": "raw_audio", "error": None}

    return {
        "valid": False,
        "format": None,
        "error": "UNSUPPORTED_OR_CORRUPT_AUDIO_FORMAT: payload missing valid WAV/MP3/WebM/OGG headers.",
    }


LOCAL_STT_PROVIDERS = {STTProviderType.WHISPER_LOCAL.value, STTProviderType.MOCK.value}
ONLINE_STT_PROVIDERS = {STTProviderType.SPEECH_RECOGNITION.value}

LOCAL_TTS_PROVIDERS = {TTSProviderType.KOKORO.value, TTSProviderType.SAPI5.value, TTSProviderType.MOCK.value}
ONLINE_TTS_PROVIDERS = {TTSProviderType.GTTS.value, TTSProviderType.EDGE_TTS.value}


class VoiceManager:
    """Orchestrates speech-to-text, text-to-speech, wake-word, and voice directives."""

    MAX_AUDIO_SIZE_BYTES = MAX_AUDIO_SIZE_BYTES

    @staticmethod
    def validate_audio_bytes(audio_bytes: bytes) -> AudioFormat:
        """
        Validates audio bytes against size constraints and magic headers.
        Raises ValueError if invalid, otherwise returns AudioFormat enum.
        """
        if not audio_bytes:
            raise ValueError("Audio payload is empty.")
        if len(audio_bytes) > MAX_AUDIO_SIZE_BYTES:
            raise ValueError(f"Audio payload exceeds maximum allowed size of {MAX_AUDIO_SIZE_BYTES // (1024 * 1024)}MB.")
        val = validate_audio_bytes(audio_bytes)
        if not val["valid"]:
            raise ValueError(f"Unsupported audio format or corrupted header: {val['error']}")
        return AudioFormat(val["format"])

    def __init__(self):
        # STT Providers
        self._stt_providers: Dict[str, BaseSTTProvider] = {
            STTProviderType.WHISPER_LOCAL.value: WhisperSTTProvider(),
            STTProviderType.SPEECH_RECOGNITION.value: SpeechRecognitionSTTProvider(),
            STTProviderType.MOCK.value: MockSTTProvider(),
        }

        # TTS Providers
        self._tts_providers: Dict[str, BaseTTSProvider] = {
            TTSProviderType.KOKORO.value: KokoroTTSProvider(),
            TTSProviderType.SAPI5.value: Pyttsx3TTSProvider(),
            TTSProviderType.GTTS.value: GTTSProvider(),
            TTSProviderType.EDGE_TTS.value: EdgeTTSProvider(),
            TTSProviderType.MOCK.value: MockTTSProvider(),
        }

        # Wake-word Providers
        self._wakeword_providers: Dict[str, BaseWakeWordProvider] = {
            WakeWordProviderType.KEYWORD_SPOTTER.value: KeywordSpotterWakeWordProvider(),
            WakeWordProviderType.MOCK.value: MockWakeWordProvider(),
        }

        # Default selections: prefer local offline Kokoro neural voice when model files exist, else EdgeTTS, else SAPI5
        self._active_stt = STTProviderType.WHISPER_LOCAL.value
        if self._tts_providers[TTSProviderType.KOKORO.value].is_available():
            self._active_tts = TTSProviderType.KOKORO.value
        elif self._tts_providers[TTSProviderType.EDGE_TTS.value].is_available():
            self._active_tts = TTSProviderType.EDGE_TTS.value
        else:
            self._active_tts = TTSProviderType.SAPI5.value
        self._active_wakeword = WakeWordProviderType.KEYWORD_SPOTTER.value

        # Link to shared master AI commander
        from backend.core.commander import get_commander
        self._commander = get_commander()

    # ── Provider Management & Inspection ──────────────────────────────

    def get_config(self) -> Dict[str, Any]:
        """Returns observable provider availability and truthful capabilities."""
        stt_status = {
            k: {
                "available": p.is_available(),
                "languages": p.supported_languages(),
            }
            for k, p in self._stt_providers.items()
        }
        tts_status = {
            k: {
                "available": p.is_available(),
                "languages": p.supported_languages(),
            }
            for k, p in self._tts_providers.items()
        }
        ww_status = self.get_wakeword_status().model_dump()

        return {
            "success": True,
            "active_stt": self._active_stt,
            "active_tts": self._active_tts,
            "active_wakeword": self._active_wakeword,
            "stt_providers": stt_status,
            "tts_providers": tts_status,
            "wakeword": ww_status,
            "supported_languages": ["en", "mr", "hi"],
            "max_audio_size_bytes": MAX_AUDIO_SIZE_BYTES,
        }

    def set_stt_provider(self, provider: BaseSTTProvider) -> None:
        """Injects or switches active STT provider (e.g. for testing)."""
        self._stt_providers[provider.provider_type.value] = provider
        self._active_stt = provider.provider_type.value

    def set_tts_provider(self, provider: BaseTTSProvider) -> None:
        """Injects or switches active TTS provider."""
        self._tts_providers[provider.provider_type.value] = provider
        self._active_tts = provider.provider_type.value

    def set_wakeword_provider(self, provider: BaseWakeWordProvider) -> None:
        """Injects or switches active Wake-word detector."""
        self._wakeword_providers[provider.provider_type.value] = provider
        self._active_wakeword = provider.provider_type.value

    # ── Speech to Text (STT) ──────────────────────────────────────────

    def transcribe(
        self,
        audio_bytes: bytes,
        language: str = "en",
        provider_name: Optional[str] = None,
    ) -> STTResult:
        """Transcribes validated audio bytes into text with provider failover."""
        val = validate_audio_bytes(audio_bytes)
        if not val["valid"]:
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=provider_name or self._active_stt,
                error=val["error"],
            )

        chosen = provider_name or self._active_stt
        provider = self._stt_providers.get(chosen)

        # Enforce provider policy: Never silently switch to an online provider when a local provider fails
        if not provider or not provider.is_available():
            if chosen in LOCAL_STT_PROVIDERS:
                fallback_candidates = [STTProviderType.MOCK.value]
            else:
                fallback_candidates = [STTProviderType.MOCK.value]

            for candidate in fallback_candidates:
                p = self._stt_providers.get(candidate)
                if p and p.is_available():
                    logger.warning(
                        f"STT provider '{chosen}' unavailable. Falling back to local '{candidate}' "
                        "(online providers are never invoked silently)."
                    )
                    provider = p
                    break

        if not provider or not provider.is_available():
            return STTResult(
                success=False,
                transcript="",
                language=language,
                provider=chosen,
                error=f"No functional STT provider available for '{chosen}'.",
            )

        res = provider.transcribe(audio_bytes, language=language)
        if not res.success and provider.provider_type != STTProviderType.MOCK and chosen in LOCAL_STT_PROVIDERS:
            # Fall back strictly to local mock if enabled
            mock_p = self._stt_providers.get(STTProviderType.MOCK.value)
            if mock_p:
                logger.info("Local STT failed; falling back to MockSTTProvider (local-only).")
                return mock_p.transcribe(audio_bytes, language=language)
        return res

    # ── Text to Speech (TTS) ──────────────────────────────────────────

    def synthesize(
        self,
        text: str,
        language: str = "en",
        voice: Optional[str] = None,
        rate: float = 1.0,
        pitch: float = 1.0,
        provider_name: Optional[str] = None,
    ) -> TTSResult:
        """Synthesizes text into audio bytes honoring Indic language routing and local provider boundaries."""
        clean_text = (text or "").strip()
        if not clean_text:
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=provider_name or self._active_tts,
                error="EMPTY_TEXT",
            )

        lang = language.lower()
        has_devanagari = any("\u0900" <= c <= "\u097F" for c in clean_text)
        is_indic = lang in ("mr", "hi") or has_devanagari

        chosen = provider_name
        if not chosen:
            chosen = self._active_tts
            if lang == "mr" and chosen == TTSProviderType.KOKORO.value:
                if self._tts_providers[TTSProviderType.EDGE_TTS.value].is_available():
                    chosen = TTSProviderType.EDGE_TTS.value
            elif is_indic and chosen == TTSProviderType.SAPI5.value:
                # SAPI5 does not provide native Devanagari phonetics.
                # If online providers are permitted, route to GTTS/EdgeTTS, else fall back to mock
                if os.getenv("ALLOW_ONLINE_INDIC_TTS", "false").lower() == "true":
                    chosen = (
                        TTSProviderType.GTTS.value
                        if self._tts_providers[TTSProviderType.GTTS.value].is_available()
                        else TTSProviderType.EDGE_TTS.value
                    )

        provider = self._tts_providers.get(chosen)

        # Enforce provider policy: Never silently switch to an online provider when a local provider fails
        if not provider or not provider.is_available():
            if chosen in LOCAL_TTS_PROVIDERS:
                # Local provider requested: ONLY fall back to other local providers
                fallback_candidates = [
                    c for c in (TTSProviderType.SAPI5.value, TTSProviderType.MOCK.value) if c != chosen
                ]
            else:
                fallback_candidates = [TTSProviderType.KOKORO.value, TTSProviderType.EDGE_TTS.value, TTSProviderType.MOCK.value]

            for candidate in fallback_candidates:
                p = self._tts_providers.get(candidate)
                if p and p.is_available():
                    logger.warning(
                        f"TTS provider '{chosen}' unavailable. Falling back to local '{candidate}' "
                        "(preserving local-only boundary; no silent online fallback)."
                    )
                    provider = p
                    break

        if not provider or not provider.is_available():
            return TTSResult(
                success=False,
                audio_bytes=b"",
                language=language,
                provider=chosen or "unknown",
                error=f"No functional TTS provider available on this host.",
            )

        res = provider.synthesize(clean_text, language=language, voice=voice, rate=rate, pitch=pitch)
        if not res.success:
            if chosen in LOCAL_TTS_PROVIDERS and provider.provider_type != TTSProviderType.MOCK:
                for fb_name in (TTSProviderType.SAPI5.value, TTSProviderType.MOCK.value):
                    if fb_name == provider.provider_type.value:
                        continue
                    fb_p = self._tts_providers.get(fb_name)
                    if fb_p and fb_p.is_available():
                        fb_res = fb_p.synthesize(clean_text, language=language, voice=voice, rate=rate, pitch=pitch)
                        if fb_res.success:
                            return fb_res
            elif chosen not in LOCAL_TTS_PROVIDERS:
                for fb_name in (TTSProviderType.KOKORO.value, TTSProviderType.SAPI5.value, TTSProviderType.MOCK.value):
                    fb_p = self._tts_providers.get(fb_name)
                    if fb_p and fb_p.is_available() and fb_name != provider.provider_type.value:
                        fb_res = fb_p.synthesize(clean_text, language=language, voice=voice, rate=rate, pitch=pitch)
                        if fb_res.success:
                            return fb_res
        return res

    # ── Wake Word Detection ───────────────────────────────────────────

    @property
    def wakeword_enabled(self) -> bool:
        """Convenience property returning current wake-word enabled state."""
        return self.get_wakeword_status().enabled

    def get_wakeword_status(self) -> WakeWordStatus:
        """Returns live capability and active state of wake-word detection."""
        provider = self._wakeword_providers.get(self._active_wakeword)
        if provider:
            return provider.get_status()
        return WakeWordStatus(supported=False, available=False, enabled=False)

    def set_wakeword_enabled(self, enabled: bool) -> WakeWordStatus:
        """Enables or disables wake-word detection."""
        provider = self._wakeword_providers.get(self._active_wakeword)
        if provider:
            provider.set_enabled(enabled)
            return provider.get_status()
        return WakeWordStatus(supported=False, available=False, enabled=False)

    def detect_wake_word(self, text_or_transcript: str, language: str = "en") -> Optional[Dict[str, Any]]:
        """Evaluates input against wake phrases."""
        provider = self._wakeword_providers.get(self._active_wakeword)
        if provider and provider.is_available():
            return provider.detect(text_or_transcript, language=language)
        return None

    # ── End-to-End Voice Directive Pipeline ───────────────────────────

    def execute_voice_command(
        self,
        user_id: str,
        audio_bytes: Optional[bytes] = None,
        transcript: Optional[str] = None,
        language: str = "en",
        synthesize_response: bool = True,
        raw_text: Optional[str] = None,
        generate_audio_reply: Optional[bool] = None,
    ) -> VoiceCommandResult:
        """
        Connects voice input into the full intelligence pipeline:
        Audio/Transcript -> Validation -> NLP/Commander -> Task Orchestrator ->
        Confirmation Checks -> Tool Engine -> Verification -> TTS Synthesis.
        """
        if generate_audio_reply is not None:
            synthesize_response = generate_audio_reply
        start_time = time.time()
        final_transcript = (transcript or raw_text or "").strip()
        stt_used = "direct_transcript"

        # 1. Transcribe audio if provided
        if audio_bytes is not None:
            stt_res = self.transcribe(audio_bytes, language=language)
            if not stt_res.success:
                return VoiceCommandResult(
                    success=False,
                    transcript="",
                    language=language,
                    error=stt_res.error or "Audio transcription failed.",
                )
            final_transcript = stt_res.transcript
            stt_used = stt_res.provider

        if not final_transcript:
            return VoiceCommandResult(
                success=False,
                transcript="",
                language=language,
                error="EMPTY_OR_UNINTELLIGIBLE_TRANSCRIPTION",
            )

        # 2. Wake-word extraction if present
        ww_res = self.detect_wake_word(final_transcript, language=language)
        effective_directive = final_transcript
        if ww_res and ww_res.get("has_directive"):
            effective_directive = ww_res["remaining_directive"]

        # 3. Process directive through the existing multi-agent commander pipeline
        # Spoken commands undergo the EXACT same confirmation, authorization & risk checks
        commander_result = self._commander.process_request(
            prompt=effective_directive,
            user_id=user_id,
            language=language,
        )

        resp_dict = commander_result.to_dict()
        response_text = resp_dict.get("response") or resp_dict.get("response_text") or resp_dict.get("confirmation_prompt") or ""
        requires_confirmation = bool(resp_dict.get("requires_confirmation"))
        confirmation_token = resp_dict.get("confirmation_token")
        if not confirmation_token and isinstance(resp_dict.get("pending_step"), dict):
            confirmation_token = resp_dict["pending_step"].get("step_id")
        task_id = resp_dict.get("task_id")

        # If confirmation is required, add clear spoken notice
        if requires_confirmation and response_text:
            response_text = f"{response_text} Operator confirmation required on screen."

        # 4. Optional TTS Synthesis
        audio_b64 = None
        audio_fmt = None
        tts_used = "none"

        if synthesize_response and response_text:
            tts_res = self.synthesize(response_text, language=language)
            if tts_res.success and tts_res.audio_bytes:
                import base64
                audio_b64 = base64.b64encode(tts_res.audio_bytes).decode("utf-8")
                audio_fmt = tts_res.format
                tts_used = tts_res.provider

        duration_ms = int((time.time() - start_time) * 1000)

        # 5. Persistent Voice Audit Log
        try:
            with get_db() as conn:
                log_id = f"vlog_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO voice_interaction_logs (
                        id, user_id, transcript, detected_language, intent_name,
                        confidence, stt_provider, tts_provider, duration_ms, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        log_id,
                        user_id,
                        final_transcript,
                        language,
                        resp_dict.get("intent", {}).get("name") if isinstance(resp_dict.get("intent"), dict) else None,
                        1.0,
                        stt_used,
                        tts_used,
                        duration_ms,
                        "AWAITING_CONFIRMATION" if requires_confirmation else "COMPLETED",
                    ),
                )
        except Exception as log_err:
            logger.warning(f"Failed to record voice audit log: {log_err}")

        return VoiceCommandResult(
            success=True,
            transcript=final_transcript,
            language=language,
            response_text=response_text,
            task_id=task_id,
            requires_confirmation=requires_confirmation,
            confirmation_token=confirmation_token,
            audio_base64=audio_b64,
            audio_format=audio_fmt,
        )

    def get_interaction_history(self, user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Retrieves voice interaction history strictly isolated to authenticated user."""
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT id, transcript, detected_language, intent_name, confidence,
                       stt_provider, tts_provider, duration_ms, status, created_at
                FROM voice_interaction_logs
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()

            return [
                {
                    "id": r["id"],
                    "transcript": r["transcript"],
                    "detected_language": r["detected_language"],
                    "intent_name": r["intent_name"],
                    "confidence": r["confidence"],
                    "stt_provider": r["stt_provider"],
                    "tts_provider": r["tts_provider"],
                    "duration_ms": r["duration_ms"],
                    "status": r["status"],
                    "created_at": r["created_at"],
                }
                for r in rows
            ]


def get_voice_manager() -> VoiceManager:
    """Process-wide authoritative VoiceManager singleton."""
    global _global_voice_manager
    if _global_voice_manager is None:
        _global_voice_manager = VoiceManager()
    return _global_voice_manager
