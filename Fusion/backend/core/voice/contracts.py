"""
FUSION-AI — Voice Subsystem Contracts & Capabilities (Phase 9)
Defines provider-independent models for STT, TTS, Wake-Word, and Voice Directives.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class STTProviderType(str, Enum):
    WHISPER_LOCAL = "whisper_local"
    SPEECH_RECOGNITION = "speech_recognition"
    MOCK = "mock"


class TTSProviderType(str, Enum):
    KOKORO = "kokoro"
    SAPI5 = "sapi5"
    GTTS = "gtts"
    EDGE_TTS = "edge_tts"
    MOCK = "mock"


class WakeWordProviderType(str, Enum):
    KEYWORD_SPOTTER = "keyword_spotter"
    MOCK = "mock"


class AudioFormat(str, Enum):
    WAV = "wav"
    MP3 = "mp3"
    WEBM = "webm"
    OGG = "ogg"


class STTResult(BaseModel):
    """Structured transcription output from an STT provider."""
    success: bool
    transcript: str = ""
    language: str = "en"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    duration_seconds: float = 0.0
    provider: str
    error: Optional[str] = None


class TTSResult(BaseModel):
    """Structured audio synthesis output from a TTS provider."""
    success: bool
    audio_bytes: bytes = b""
    mime_type: str = "audio/wav"
    format: str = "wav"
    language: str = "en"
    provider: str
    error: Optional[str] = None


class WakeWordStatus(BaseModel):
    """Capabilities and status of wake-word detection."""
    supported: bool = True
    available: bool = True
    enabled: bool = False
    provider: str = WakeWordProviderType.KEYWORD_SPOTTER.value
    detection_mode: str = "transcript_based"
    continuous_acoustic: bool = False
    fallback_modes: List[str] = Field(default_factory=lambda: ["transcript_based", "vad_fallback", "ptt"])
    notes: str = "Transcript-based keyword spotting; continuous acoustic wake detection unavailable."
    wake_words: List[str] = Field(default_factory=list)
    sensitivity: float = Field(default=0.5, ge=0.0, le=1.0)


class VoiceCommandResult(BaseModel):
    """End-to-end voice-to-orchestrator execution result."""
    success: bool
    transcript: str = ""
    language: str = "en"
    response_text: str = ""
    task_id: Optional[str] = None
    requires_confirmation: bool = False
    confirmation_token: Optional[str] = None
    audio_base64: Optional[str] = None
    audio_format: Optional[str] = None
    error: Optional[str] = None
