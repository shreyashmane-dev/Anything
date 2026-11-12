"""
Comprehensive automated tests for Multilingual Voice Intelligence (English, Marathi, Hindi),
Voice & Speech Settings Persistence, and Factory Reset API.
"""

import pytest
from backend.core.database import init_db
from backend.core.llm.provider import BuiltinHeuristicEngine, LANG_EN, LANG_MR, LANG_HI
from backend.core.voice.stt import SpeechToTextManager, SUPPORTED_STT_LANGUAGES
from backend.core.voice.tts import TextToSpeechManager
from backend.api.settings import get_settings, update_settings, reset_settings, SettingsUpdateRequest
from backend.api.voice import voice_config, voice_synthesize, TTSRequest


class MockClient:
    def __init__(self, host: str = "127.0.0.1"):
        self.host = host


class MockRequest:
    def __init__(self, origin: str = "http://localhost:3000", cookies: dict = None, host: str = "127.0.0.1"):
        self.headers = {"origin": origin} if origin else {}
        self.cookies = cookies or {}
        self.client = MockClient(host)


MOCK_USER = {"id": "commander", "email": "commander@fusion.local", "role": "admin"}


def run_coro(coro):
    """Executes coroutine synchronously without event loop contention."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value


@pytest.fixture(autouse=True)
def setup_database():
    init_db()


def test_trilingual_language_detection():
    engine = BuiltinHeuristicEngine()

    # English samples
    assert engine.detect_language("Open Google Chrome and search for latest news") == LANG_EN
    assert engine.detect_language("Show me system status and memory") == LANG_EN

    # Marathi samples
    assert engine.detect_language("कॅल्क्युलेटर उघडा आणि हिशोब करा") == LANG_MR
    assert engine.detect_language("आजच्या काय काय बैठका आहेत?") == LANG_MR
    assert engine.detect_language("मला आठवण करून द्या उद्या सकाळी") == LANG_MR

    # Hindi samples
    assert engine.detect_language("कैलकुलेटर खोलो और हिसाब करो") == LANG_HI
    assert engine.detect_language("मुझे कल सुबह मीटिंग की याद दिलाना") == LANG_HI
    assert engine.detect_language("पेंट ऐप बंद करो") == LANG_HI
    assert engine.detect_language("मेरा आज का एजेंडा क्या है?") == LANG_HI


def test_hindi_intent_routing():
    engine = BuiltinHeuristicEngine()

    # Launch app in Hindi
    res = engine.classify_intent("कैलकुलेटर खोलो")
    assert res.specialist == "windows"
    assert res.action == "open_app"
    assert "calc" in res.parameters.get("app_name", "").lower()

    # Launch paint in Hindi
    res_paint = engine.classify_intent("पेंट खोलो")
    assert res_paint.specialist == "windows"
    assert res_paint.action == "open_app"

    # Close app in Hindi
    res_close = engine.classify_intent("कैलकुलेटर बंद करो")
    assert res_close.specialist == "windows"
    assert res_close.action == "close_app"

    # Reminders in Hindi
    res_rem = engine.classify_intent("मुझे शाम को डॉक्टर की याद दिलाना")
    assert res_rem.specialist == "productivity"
    assert res_rem.action == "create_reminder"

    # Agenda in Hindi
    res_agenda = engine.classify_intent("आज का एजेंडा दिखाओ")
    assert res_agenda.specialist == "productivity"
    assert res_agenda.action == "get_daily_briefing"


def test_stt_and_tts_languages():
    stt = SpeechToTextManager()
    tts = TextToSpeechManager()

    assert "hi" in SUPPORTED_STT_LANGUAGES
    assert "mr" in SUPPORTED_STT_LANGUAGES
    assert "en" in SUPPORTED_STT_LANGUAGES
    assert SUPPORTED_STT_LANGUAGES["hi"] == "hi-IN"

    assert "hi" in tts.supported_languages
    assert "mr" in tts.supported_languages
    assert "en" in tts.supported_languages


def test_settings_persistence_voice_and_multilingual():
    req = MockRequest()

    # 1. Update settings with multilingual voice configuration
    update_body = SettingsUpdateRequest(
        language="hi",
        output_language="hi",
        voice_activation_mode="continuous",
        voice_recognition_locale="hi-IN",
        wake_phrase="हेलो फ्यूजन",
        auto_interrupt=True,
        voice_rate=1.15,
        voice_pitch=1.05,
        ai_provider="offline_fallback",
        ai_model="heuristic-trilingual",
    )
    res_update = run_coro(update_settings(req, update_body, MOCK_USER))
    assert res_update["success"] is True

    # 2. Verify retrieval reflects updated configuration
    res_get = run_coro(get_settings(MOCK_USER))
    retrieved = res_get["settings"]
    assert retrieved["language"] == "hi"
    assert retrieved["output_language"] == "hi"
    assert retrieved["voice_activation_mode"] == "continuous"
    assert retrieved["voice_recognition_locale"] == "hi-IN"
    assert retrieved["wake_phrase"] == "हेलो फ्यूजन"
    assert bool(retrieved["auto_interrupt"]) is True
    assert abs(retrieved["voice_rate"] - 1.15) < 0.01


def test_settings_factory_reset():
    req = MockRequest()

    # Call reset
    res_reset = run_coro(reset_settings(req, MOCK_USER))
    assert res_reset["success"] is True

    # Verify defaults restored
    res_get = run_coro(get_settings(MOCK_USER))
    defaults = res_get["settings"]
    assert defaults["language"] == "en"
    assert defaults["voice_activation_mode"] == "ptt"
    assert defaults["wake_phrase"] == "Hey Fusion"
    assert defaults["voice_recognition_locale"] == "en-IN"


def test_voice_synthesis_api_trilingual(monkeypatch):
    # Verify voice configuration lists trilingual support
    cfg = run_coro(voice_config())
    assert "en" in cfg["supported_languages"]
    assert "mr" in cfg["supported_languages"]
    assert "hi" in cfg["supported_languages"]

    # Mock synthesize method to avoid network dependency in offline test runner
    from backend.api import voice
    monkeypatch.setattr(
        voice.tts_manager,
        "synthesize",
        lambda text, language="en": {"success": True, "audio_bytes": b"RIFFmockWAVdata", "mime_type": "audio/wav"},
    )

    for lang in ("en", "mr", "hi"):
        res = run_coro(voice_synthesize(TTSRequest(text="Test synthesis", language=lang)))
        assert "audio_base64" in res
        assert len(res["audio_base64"]) > 0


def test_settings_http_methods_put_patch_post_get():
    from backend.api.settings import router as settings_router

    # Verify that /api/settings route registers GET, POST, PUT, and PATCH methods
    settings_routes = [
        route for route in settings_router.routes if getattr(route, "path", "") == "/api/settings"
    ]
    all_methods = set()
    for r in settings_routes:
        all_methods.update(r.methods)

    assert "GET" in all_methods
    assert "POST" in all_methods
    assert "PUT" in all_methods
    assert "PATCH" in all_methods

