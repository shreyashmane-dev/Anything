"""
FUSION-AI — Automated API Contract & Pydantic Validation Test Suite (Phase 1C)
Verifies:
1. Strict Pydantic model validation, field constraints, numeric bounds, and enum literals.
2. Automatic rejection of malformed, missing, or out-of-range payloads with ValidationError.
3. Successful endpoint handler execution for well-formed requests conforming to the contracts.
4. WebSocket message contract validation (audio levels bounded, types restricted).
"""

import asyncio
import pytest
from pydantic import ValidationError

from backend.api.contracts import (
    BaseContractModel,
    ChatDirectiveRequest,
    ConfirmActionRequest,
    CreateConversationRequest,
    SendMessageRequest,
    LoginRequest,
    RegisterRequest,
    BootstrapRequest,
    SettingsUpdateRequest,
    OpenAIAllowanceRequest,
    ProfileUpdateRequest,
    CreateProductivityItemRequest,
    UpdateProductivityItemRequest,
    ReminderRequest,
    NoteRequest,
    MemoryItemRequest,
    UpdateMemoryRequest,
    AppLaunchRequest,
    LaunchAppRequest,
    InstallPackageRequest,
    ScanRequest,
    PairRequest,
    VerifyPairRequest,
    DeviceActionRequest,
    SyncConfigRequest,
    TTSRequest,
    WebSocketIncomingMessage,
    ValidatePathRequest,
    RecordStartRequest,
    RetryTaskRequest,
)
from backend.api.agents import chat, confirm_action
from backend.api.productivity import create_item, list_items
from backend.api.settings import update_settings, get_settings
from backend.api.device_apps import launch_application
from backend.api.voice import text_to_speech
from backend.core.security.auth import AuthStore


class MockClient:
    def __init__(self, host: str = "127.0.0.1"):
        self.host = host


class MockRequest:
    def __init__(self, origin: str = "http://localhost:3000", cookies: dict = None, host: str = "127.0.0.1"):
        self.headers = {"origin": origin} if origin else {}
        self.cookies = cookies or {}
        self.client = MockClient(host)


MOCK_USER = {
    "id": "usr_contract_tester",
    "email": "tester@fusion.local",
    "role": "admin",
}


def run_coro(coro):
    try:
        return coro.send(None)
    except StopIteration as stop:
        return stop.value


# ── 1. Unit Tests: Contract Model Validations ─────────────────────────

def test_chat_directive_request_validation():
    # Valid model
    valid = ChatDirectiveRequest(prompt="Open Notepad", language="en")
    assert valid.prompt == "Open Notepad"
    assert valid.language == "en"

    # Whitespace stripping
    stripped = ChatDirectiveRequest(prompt="   Open Calculator   ", language="mr")
    assert stripped.prompt == "Open Calculator"

    # Empty prompt fails
    with pytest.raises(ValidationError):
        ChatDirectiveRequest(prompt="")

    with pytest.raises(ValidationError):
        ChatDirectiveRequest(prompt="   ")

    # Unsupported language fails
    with pytest.raises(ValidationError):
        ChatDirectiveRequest(prompt="Valid prompt", language="french")


def test_confirm_action_request_validation():
    # Valid
    req = ConfirmActionRequest(task_id="task_123", step_number=1, approved=True)
    assert req.task_id == "task_123"
    assert req.step_number == 1

    # Empty task_id fails
    with pytest.raises(ValidationError):
        ConfirmActionRequest(task_id="", step_number=1)

    # Negative or zero step_number fails
    with pytest.raises(ValidationError):
        ConfirmActionRequest(task_id="task_123", step_number=0)


def test_productivity_item_request_validation():
    # Valid types
    for ptype in ("task", "reminder", "note", "briefing"):
        req = CreateProductivityItemRequest(title="Finish sprint", type=ptype)
        assert req.type == ptype

    # Invalid type fails
    with pytest.raises(ValidationError):
        CreateProductivityItemRequest(title="Finish sprint", type="invalid_type")

    # Empty title fails
    with pytest.raises(ValidationError):
        CreateProductivityItemRequest(title="", type="task")


def test_memory_item_request_validation():
    # Valid category and privacy
    mem = MemoryItemRequest(content="My name is Alex", category="personal", privacy="private")
    assert mem.content == "My name is Alex"
    assert mem.category == "personal"

    # Category trimmed and stored
    mem2 = MemoryItemRequest(content="Some context", category="  fact  ")
    assert mem2.category == "fact"

    # Empty content fails
    with pytest.raises(ValidationError):
        MemoryItemRequest(content="")


def test_settings_update_request_validation():
    # Valid bounds
    sett = SettingsUpdateRequest(
        voice_rate=1.2,
        voice_pitch=1.0,
        language="hi",
        voice_activation_mode="ptt",
        openai_monthly_allowance_inr=500.0,
    )
    assert sett.voice_rate == 1.2
    assert sett.language == "hi"

    # voice_rate < 0.25 fails
    with pytest.raises(ValidationError):
        SettingsUpdateRequest(voice_rate=0.1)

    # voice_rate > 4.0 fails
    with pytest.raises(ValidationError):
        SettingsUpdateRequest(voice_rate=5.5)

    # Unsupported language fails
    with pytest.raises(ValidationError):
        SettingsUpdateRequest(language="es")

    # Unsupported activation mode fails
    with pytest.raises(ValidationError):
        SettingsUpdateRequest(voice_activation_mode="always_listening")

    # Negative allowance fails
    with pytest.raises(ValidationError):
        SettingsUpdateRequest(openai_monthly_allowance_inr=-10.0)


def test_app_launch_request_validation():
    # Valid when one identifier is provided
    assert AppLaunchRequest(application="calc.exe").application == "calc.exe"
    assert AppLaunchRequest(name="Notepad").name == "Notepad"
    assert AppLaunchRequest(app_id="app_123").app_id == "app_123"

    # Fails when all are missing
    with pytest.raises(ValidationError):
        AppLaunchRequest()

    with pytest.raises(ValidationError):
        AppLaunchRequest(application="", name="", app_id="")


def test_tts_request_validation():
    # Valid
    tts = TTSRequest(text="Hello world", language="en")
    assert tts.text == "Hello world"
    assert tts.language == "en"

    # Empty text fails
    with pytest.raises(ValidationError):
        TTSRequest(text="")

    # Invalid language fails
    with pytest.raises(ValidationError):
        TTSRequest(text="Hello", language="de")


def test_websocket_message_validation():
    # Valid ping
    msg1 = WebSocketIncomingMessage(type="ping")
    assert msg1.type == "ping"

    # Valid audio_level with bounded level
    msg2 = WebSocketIncomingMessage(type="audio_level", level=0.75)
    assert msg2.level == 0.75

    # Out of bounds audio level (< 0.0 or > 1.0) fails
    with pytest.raises(ValidationError):
        WebSocketIncomingMessage(type="audio_level", level=1.5)

    with pytest.raises(ValidationError):
        WebSocketIncomingMessage(type="audio_level", level=-0.1)

    # Invalid message type fails
    with pytest.raises(ValidationError):
        WebSocketIncomingMessage(type="arbitrary_event")


def test_conversations_request_validation():
    # Valid conversation creation
    c_req = CreateConversationRequest(title="  New Thread  ")
    assert c_req.title == "New Thread"

    # Valid message
    msg = SendMessageRequest(content="  Hello Fusion  ", language="mr")
    assert msg.content == "Hello Fusion"
    assert msg.language == "mr"

    # Empty content fails
    with pytest.raises(ValidationError):
        SendMessageRequest(content="")

    # Unsupported language fails
    with pytest.raises(ValidationError):
        SendMessageRequest(content="Hello", language="es")


def test_auth_request_validation():
    # Valid login
    log_req = LoginRequest(email="admin@fusion.local", password="secret_password_123")
    assert log_req.email == "admin@fusion.local"

    # Too short email (< 3 chars) fails
    with pytest.raises(ValidationError):
        LoginRequest(email="a", password="password")

    # Empty password fails
    with pytest.raises(ValidationError):
        LoginRequest(email="user@test.com", password="")

    # Valid register
    reg_req = RegisterRequest(email="new@fusion.local", password="long_enough_pwd")
    assert reg_req.email == "new@fusion.local"

    # Password < 6 chars fails
    with pytest.raises(ValidationError):
        RegisterRequest(email="new@fusion.local", password="123")

    # Bootstrap challenge too short (< 16 chars) fails
    with pytest.raises(ValidationError):
        BootstrapRequest(challenge="short_token")

    # Valid bootstrap challenge (>= 16 chars)
    valid_b = BootstrapRequest(challenge="a" * 32)
    assert len(valid_b.challenge) == 32


def test_companion_contracts_validation():
    # Pair request
    pair = PairRequest(device_name="Pixel 9 Pro")
    assert pair.device_name == "Pixel 9 Pro"
    assert pair.device_type == "android"

    with pytest.raises(ValidationError):
        PairRequest(device_name="")

    # Verify pair request (< 4 chars fails)
    with pytest.raises(ValidationError):
        VerifyPairRequest(pairing_code="12")

    valid_vp = VerifyPairRequest(pairing_code="123456")
    assert valid_vp.pairing_code == "123456"

    # Device action
    action = DeviceActionRequest(action="ring", device_id="dev_1")
    assert action.action == "ring"

    with pytest.raises(ValidationError):
        DeviceActionRequest(action="")


def test_storage_and_research_contracts_validation():
    # Storage validate path
    sp = ValidatePathRequest(path="D:/Storage")
    assert sp.path == "D:/Storage"

    with pytest.raises(ValidationError):
        ValidatePathRequest(path="")

    # Automation record start
    rec = RecordStartRequest(name="Auto backup")
    assert rec.name == "Auto backup"

    with pytest.raises(ValidationError):
        RecordStartRequest(name="")

    # Tasks retry
    task_ret = RetryTaskRequest(task_id="tsk_100")
    assert task_ret.task_id == "tsk_100"

    with pytest.raises(ValidationError):
        RetryTaskRequest(task_id="")


# ── 2. Integration Tests: Endpoint Handlers with Validated Models ────

def test_endpoint_chat_directive_execution():
    req = MockRequest()
    valid_body = ChatDirectiveRequest(prompt="Open Notepad", language="en")
    res = run_coro(chat(request=req, body=valid_body, user=MOCK_USER))
    assert res is not None
    assert "response" in res
    assert res["status"] in ("completed", "requires_confirmation", "failed")


def test_endpoint_confirm_action_execution():
    req = MockRequest()
    valid_body = ConfirmActionRequest(task_id="tsk_test_99", step_number=1, approved=True)
    res = run_coro(confirm_action(request=req, body=valid_body, user=MOCK_USER))
    assert res["success"] is True
    assert res["status"] == "confirmed"


def test_endpoint_productivity_create_item_execution():
    req = MockRequest()
    valid_body = CreateProductivityItemRequest(title="Contract Test Item", type="task", content="Verified")
    res = run_coro(create_item(request=req, body=valid_body, user=MOCK_USER))
    assert res["success"] is True
    assert res["item"]["title"] == "Contract Test Item"
    assert res["item"]["type"] == "task"


def test_endpoint_settings_update_execution():
    req = MockRequest()
    valid_body = SettingsUpdateRequest(theme="dark", language="mr", voice_rate=1.1)
    res = run_coro(update_settings(request=req, body=valid_body, user=MOCK_USER))
    assert res["success"] is True

    # Verify retrieval
    res_get = run_coro(get_settings(user=MOCK_USER))
    assert res_get["settings"]["language"] == "mr"
    assert res_get["settings"]["voice_rate"] == 1.1


def test_endpoint_device_apps_launch_execution():
    req = MockRequest()
    valid_body = AppLaunchRequest(application="non_existent_tool_xyz_999")
    res = run_coro(launch_application(request=req, body=valid_body, user=MOCK_USER))
    assert res["success"] is False
    assert res["error"] == "NOT_INSTALLED"


def test_settings_update_accepts_match_input_and_wakeword():
    req = MockRequest()
    body = SettingsUpdateRequest(
        output_language="match_input",
        voice_activation_mode="wakeword",
        language="en",
    )
    assert body.output_language == "match_input"
    assert body.voice_activation_mode == "wake_word"

    res = run_coro(update_settings(request=req, body=body, user=MOCK_USER))
    assert res["success"] is True

    res_get = run_coro(get_settings(user=MOCK_USER))
    assert res_get["settings"]["output_language"] == "match_input"
    assert res_get["settings"]["voice_activation_mode"] == "wake_word"
