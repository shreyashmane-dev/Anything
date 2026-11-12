"""
Phase 9 — Voice Subsystem Comprehensive Tests: STT, TTS, Wake-Word, Audio Validation,
Voice Directive Orchestration, Confirmation Enforcement, and REST API Endpoints.
"""

import io
import os
import wave
import pytest
from fastapi.testclient import TestClient

from backend.core.voice.contracts import (
    AudioFormat,
    STTProviderType,
    TTSProviderType,
    WakeWordProviderType,
    STTResult,
    TTSResult,
    WakeWordStatus,
    VoiceCommandResult,
)
from backend.core.voice.base import BaseSTTProvider, BaseTTSProvider, BaseWakeWordProvider
from backend.core.voice.stt.mock_provider import MockSTTProvider
from backend.core.voice.stt.whisper_provider import WhisperSTTProvider
from backend.core.voice.stt.speech_recognition_provider import SpeechRecognitionSTTProvider
from backend.core.voice.tts.mock_provider import MockTTSProvider
from backend.core.voice.tts.kokoro_provider import KokoroTTSProvider
from backend.core.voice.tts.pyttsx3_provider import Pyttsx3TTSProvider
from backend.core.voice.tts.gtts_provider import GTTSProvider
from backend.core.voice.tts.edge_tts_provider import EdgeTTSProvider
from backend.core.voice.wakeword.keyword_spotter import KeywordSpotterWakeWordProvider
from backend.core.voice.wakeword.mock_provider import MockWakeWordProvider
from backend.core.voice.manager import VoiceManager, get_voice_manager
from backend.server import app
from backend.api.auth import get_current_user


def _generate_valid_wav(duration_secs: float = 0.1, sample_rate: int = 16000) -> bytes:
    """Generate a minimal valid PCM WAV byte sequence with proper RIFF header."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        num_frames = int(duration_secs * sample_rate)
        wf.writeframes(b"\x00\x00" * num_frames)
    return buf.getvalue()


@pytest.fixture
def auth_headers():
    return {"Origin": "http://localhost:3000"}


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "phase9_voice_test_user",
        "email": "phase9@fusion.local",
        "role": "admin",
    }
    test_client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    yield test_client
    app.dependency_overrides.clear()


# ============================================================================
# 1. AUDIO FORMAT VALIDATION & SECURITY TESTS
# ============================================================================

class TestAudioValidation:
    def test_validate_empty_audio_raises_error(self):
        vm = get_voice_manager()
        with pytest.raises(ValueError, match="Audio payload is empty"):
            vm.validate_audio_bytes(b"")

    def test_validate_oversized_audio_raises_error(self):
        vm = get_voice_manager()
        oversized = b"0" * (vm.MAX_AUDIO_SIZE_BYTES + 1)
        with pytest.raises(ValueError, match="exceeds maximum allowed"):
            vm.validate_audio_bytes(oversized)

    def test_validate_wav_magic_bytes(self):
        vm = get_voice_manager()
        wav_bytes = _generate_valid_wav()
        fmt = vm.validate_audio_bytes(wav_bytes)
        assert fmt == AudioFormat.WAV

    def test_validate_mp3_id3_magic_bytes(self):
        vm = get_voice_manager()
        mp3_id3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 20
        assert vm.validate_audio_bytes(mp3_id3) == AudioFormat.MP3

    def test_validate_webm_magic_bytes(self):
        vm = get_voice_manager()
        webm_bytes = b"\x1a\x45\xdf\xa3" + b"\x00" * 20
        assert vm.validate_audio_bytes(webm_bytes) == AudioFormat.WEBM

    def test_validate_ogg_magic_bytes(self):
        vm = get_voice_manager()
        ogg_bytes = b"OggS\x00\x02" + b"\x00" * 20
        assert vm.validate_audio_bytes(ogg_bytes) == AudioFormat.OGG

    def test_validate_unsupported_format_raises_error(self):
        vm = get_voice_manager()
        corrupted = b"NOT_A_VALID_AUDIO_FILE_DATA_HERE"
        with pytest.raises(ValueError, match="Unsupported audio format or corrupted header"):
            vm.validate_audio_bytes(corrupted)


# ============================================================================
# 2. STT PROVIDER TESTS
# ============================================================================

class TestSTTProviders:
    def test_mock_stt_transcribes_valid_audio(self):
        provider = MockSTTProvider()
        assert provider.is_available() is True
        assert provider.provider_type == STTProviderType.MOCK
        assert "en" in provider.supported_languages()

        wav_data = _generate_valid_wav()
        res = provider.transcribe(wav_data, language="en")
        assert isinstance(res, STTResult)
        assert res.success is True
        assert len(res.transcript) > 0
        assert res.confidence == 1.0

    def test_whisper_provider_instantiation_and_availability(self):
        provider = WhisperSTTProvider()
        assert provider.provider_type == STTProviderType.WHISPER_LOCAL
        assert provider.is_available() is True
        assert "mr" in provider.supported_languages()
        assert "hi" in provider.supported_languages()

    def test_speech_recognition_provider_availability(self):
        provider = SpeechRecognitionSTTProvider()
        assert provider.provider_type == STTProviderType.SPEECH_RECOGNITION
        assert provider.is_available() is True


# ============================================================================
# 3. TTS PROVIDER TESTS
# ============================================================================

class TestTTSProviders:
    def test_mock_tts_produces_valid_wav(self):
        provider = MockTTSProvider()
        assert provider.is_available() is True
        assert provider.provider_type == TTSProviderType.MOCK

        res = provider.synthesize("Test speech synthesis", language="en")
        assert isinstance(res, TTSResult)
        assert res.success is True
        assert res.format == "wav"
        assert res.mime_type == "audio/wav"
        assert res.audio_bytes.startswith(b"RIFF")
        assert b"WAVE" in res.audio_bytes[:16]

    def test_pyttsx3_provider_availability(self):
        provider = Pyttsx3TTSProvider()
        assert provider.provider_type == TTSProviderType.SAPI5
        assert isinstance(provider.is_available(), bool)
        assert "en" in provider.supported_languages()

    def test_gtts_provider_availability_and_indic_languages(self):
        provider = GTTSProvider()
        assert provider.provider_type == TTSProviderType.GTTS
        assert provider.is_available() is True
        assert "mr" in provider.supported_languages()
        assert "hi" in provider.supported_languages()

    def test_edge_tts_provider_availability(self):
        provider = EdgeTTSProvider()
        assert provider.provider_type == TTSProviderType.EDGE_TTS
        assert provider.is_available() is True

    def test_kokoro_offline_neural_tts_provider(self):
        provider = KokoroTTSProvider()
        assert provider.provider_type == TTSProviderType.KOKORO
        assert provider.is_available() is True
        res = provider.synthesize("Hello! Testing offline Kokoro neural voice.", language="en")
        assert res.success is True
        assert res.format == "wav"
        assert res.mime_type == "audio/wav"
        assert res.audio_bytes[:4] == b"RIFF"
        assert len(res.audio_bytes) > 10000


# ============================================================================
# 4. WAKE-WORD DETECTION TESTS (MULTILINGUAL)
# ============================================================================

class TestWakeWordDetection:
    def test_keyword_spotter_english(self):
        spotter = KeywordSpotterWakeWordProvider(enabled=True)
        assert spotter.is_available() is True
        assert spotter.provider_type == WakeWordProviderType.KEYWORD_SPOTTER

        # Direct match with trailing directive
        res = spotter.detect("Hey Fusion open dashboard")
        assert res is not None
        assert res["triggered"] is True
        assert "fusion" in res["wake_word"].lower()
        assert res["remaining_directive"] == "open dashboard"

    def test_keyword_spotter_marathi(self):
        spotter = KeywordSpotterWakeWordProvider(enabled=True)
        res = spotter.detect("हॅलो फ्युजन काय चालू आहे", language="mr")
        assert res is not None
        assert res["triggered"] is True
        assert "फ्युजन" in res["wake_word"]
        assert res["remaining_directive"] == "काय चालू आहे"

    def test_keyword_spotter_hindi(self):
        spotter = KeywordSpotterWakeWordProvider(enabled=True)
        res = spotter.detect("हेलो फ्यूजन स्थिति बताओ", language="hi")
        assert res is not None
        assert res["triggered"] is True
        assert "फ्यूजन" in res["wake_word"]
        assert res["remaining_directive"] == "स्थिति बताओ"

    def test_keyword_spotter_negative(self):
        spotter = KeywordSpotterWakeWordProvider(enabled=True)
        res = spotter.detect("Just a regular message without keyword")
        assert res is None

    def test_mock_wake_word_provider(self):
        mock_spotter = MockWakeWordProvider(default_trigger=True)
        mock_spotter.set_enabled(True)
        res = mock_spotter.detect("run diagnostics")
        assert res is not None
        assert res["triggered"] is True


# ============================================================================
# 5. VOICE MANAGER INTEGRATION & CONFIRMATION ENFORCEMENT
# ============================================================================

class TestVoiceManager:
    def test_voice_manager_singleton_and_config(self):
        vm = get_voice_manager()
        config = vm.get_config()
        assert config["success"] is True
        assert "active_stt" in config
        assert "active_tts" in config
        assert "wakeword" in config
        assert config["max_audio_size_bytes"] == 15 * 1024 * 1024
        assert "en" in config["supported_languages"]

    def test_wakeword_toggle(self):
        vm = get_voice_manager()
        original = vm.wakeword_enabled
        try:
            status_disabled = vm.set_wakeword_enabled(False)
            assert status_disabled.enabled is False

            status_enabled = vm.set_wakeword_enabled(True)
            assert status_enabled.enabled is True
        finally:
            vm.set_wakeword_enabled(original)

    def test_execute_safe_voice_command(self):
        vm = get_voice_manager()
        # Non-destructive query
        res = vm.execute_voice_command(
            raw_text="Hey Fusion what is the system status",
            user_id="test_user_safe",
            language="en",
            generate_audio_reply=False,
        )
        assert isinstance(res, VoiceCommandResult)
        assert res.success is True
        assert res.requires_confirmation is False
        assert res.response_text != ""

    def test_execute_destructive_voice_command_requires_confirmation(self):
        """
        Critical security invariant: spoken destructive commands MUST NOT auto-execute.
        They must halt in confirmation or require explicit user token.
        """
        vm = get_voice_manager()
        # Destructive directive: deleting a file must halt for confirmation
        res = vm.execute_voice_command(
            raw_text="Hey Fusion delete file secret.txt",
            user_id="test_user_destruct",
            language="en",
            generate_audio_reply=False,
        )
        assert isinstance(res, VoiceCommandResult)
        # Must require confirmation or explicitly refuse unconfirmed execution
        assert res.requires_confirmation is True or "confirm" in res.response_text.lower() or "safety" in res.response_text.lower()

    def test_user_interaction_history_isolation(self):
        vm = get_voice_manager()
        user_alpha = "user_alpha_phase9"
        user_beta = "user_beta_phase9"

        # Log for alpha
        vm.execute_voice_command(
            raw_text="Hey Fusion report memory",
            user_id=user_alpha,
            language="en",
            generate_audio_reply=False,
        )

        history_alpha = vm.get_interaction_history(user_id=user_alpha)
        history_beta = vm.get_interaction_history(user_id=user_beta)

        assert any("memory" in log.get("transcript", "").lower() for log in history_alpha)
        # Beta must not see alpha's interactions
        assert not any(log.get("user_id") == user_alpha for log in history_beta)


# ============================================================================
# 6. VOICE REST API ENDPOINTS
# ============================================================================

class TestVoiceEndpoints:
    def test_get_voice_config_endpoint(self, client):
        res = client.get("/api/voice/config")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert "active_stt" in data
        assert "active_tts" in data
        assert "wakeword" in data
        assert data["max_audio_size_bytes"] == 15 * 1024 * 1024

    def test_wakeword_status_and_toggle_endpoints(self, client, auth_headers):
        # Get status
        res_get = client.get("/api/voice/wakeword/status")
        assert res_get.status_code == 200
        st = res_get.json()
        assert "enabled" in st
        assert "supported" in st

        # Toggle to True
        res_toggle = client.post(
            "/api/voice/wakeword/toggle",
            headers=auth_headers,
            json={"enabled": True, "sensitivity": 0.6},
        )
        assert res_toggle.status_code == 200
        assert res_toggle.json()["enabled"] is True

    def test_synthesize_endpoint_json(self, client):
        res = client.post(
            "/api/voice/synthesize",
            json={"text": "FUSION-AI acoustic synthesis verification.", "language": "en"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert len(data["audio_base64"]) > 0
        assert data["format"] in ["wav", "mp3"]

    def test_tts_binary_stream_endpoint(self, client):
        res = client.post(
            "/api/voice/tts",
            json={"text": "Binary stream verification.", "language": "en"},
        )
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("audio/")
        assert len(res.content) > 0

    def test_stt_transcribe_endpoint(self, client):
        wav_data = _generate_valid_wav()
        files = {"audio": ("test.wav", io.BytesIO(wav_data), "audio/wav")}
        data = {"language": "en"}

        res = client.post("/api/voice/stt", files=files, data=data)
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert "transcript" in body
        assert "provider" in body

    def test_voice_command_endpoint_safe(self, client, auth_headers):
        res = client.post(
            "/api/voice/command",
            headers=auth_headers,
            json={
                "instruction": "Hey Fusion calculate 25 plus 17",
                "language": "en",
                "synthesize_response": False,
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert body["requires_confirmation"] is False
        assert len(body["response_text"]) > 0

    def test_voice_command_endpoint_confirmation_enforced(self, client, auth_headers):
        res = client.post(
            "/api/voice/command",
            headers=auth_headers,
            json={
                "instruction": "Hey Fusion delete file secret.txt",
                "language": "en",
                "synthesize_response": False,
            },
        )
        assert res.status_code == 200
        body = res.json()
        # Confirmation protocol or refusal must be active
        assert body["requires_confirmation"] is True or "confirm" in body["response_text"].lower() or "safety" in body["response_text"].lower()

    def test_voice_history_endpoint(self, client, auth_headers):
        res = client.get("/api/voice/history", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert isinstance(data["history"], list)
