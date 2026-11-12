"""
FUSION-AI — API Endpoints & Route Handlers Verification Suite
Directly verifies endpoint responses, session cookies, input validation,
multi-agent dispatch in English & Marathi, and security controls.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock
from fastapi import HTTPException, Response

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.database import init_db, get_db
from backend.core.security.guardrails import reset_emergency_stop, is_emergency_stop_active
from backend.api.auth import (
    auth_status,
    guest_login,
    login,
    register,
    validate_origin,
    bootstrap_session,
    refresh_session,
    logout,
    get_current_user,
    auth_store,
    BootstrapRequest,
    LoginRequest,
    RegisterRequest,
)
from backend.api.agents import list_agents, chat, confirm_action, ChatRequest, ConfirmRequest
from backend.api.productivity import create_reminder, get_briefing, ReminderRequest
from backend.api.security import activate_emergency_stop, security_status
from backend.api.companion import generate_pairing_qr, PairRequest
from backend.api.conversations import create_conversation, list_conversations, delete_conversation, CreateConversationRequest
from backend.api.files import list_files, create_folder, delete_item, CreateFolderRequest, DeleteRequest
from backend.api.research import conduct_research, list_saved_research, ResearchQueryRequest
from backend.api.windows import get_windows_status, list_allowed_apps
from backend.api.settings import get_settings, update_settings, SettingsUpdateRequest
from backend.api.notifications import list_notifications, mark_all_read


class MockClient:
    def __init__(self, host: str = "127.0.0.1"):
        self.host = host


class MockRequest:
    def __init__(self, origin: str = "http://localhost:3000", cookies: dict = None, host: str = "127.0.0.1"):
        self.headers = {"origin": origin} if origin else {}
        self.cookies = cookies or {}
        self.client = MockClient(host)


class TestAPIRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def setUp(self):
        reset_emergency_stop()

    def test_01_auth_status_endpoint(self):
        """Verifies GET /api/auth/status handler reports truthful state and available bootstrap."""
        req = MockRequest()
        coro = auth_status(req)
        try:
            data = coro.send(None)
        except StopIteration as stop:
            data = stop.value

        self.assertTrue(data["configured"])
        self.assertFalse(data["authenticated"])
        self.assertTrue(data["bootstrap_available"])
        self.assertTrue(data["local_owner_configured"])

    def test_01b_unauthenticated_request_rejected(self):
        """Verifies that unauthenticated loopback requests fail closed with 401."""
        req = MockRequest()
        with self.assertRaises(HTTPException) as ctx:
            get_current_user(req)
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertIn("Authentication required", ctx.exception.detail)

    def test_01c_bootstrap_challenge_flow_and_replay_rejection(self):
        """Verifies single-use local bootstrap challenge, cookie issuance, and replay blocking."""
        # 1. Initialize fresh challenge
        challenge = auth_store.init_bootstrap_challenge()
        self.assertTrue(auth_store.is_bootstrap_available())

        # 2. Remote attempt is blocked with 403 Forbidden
        remote_req = MockRequest(host="192.168.1.150")
        resp_remote = Response()
        coro_remote = bootstrap_session(remote_req, resp_remote, BootstrapRequest(challenge=challenge))
        with self.assertRaises(HTTPException) as ctx_remote:
            coro_remote.send(None)
        self.assertEqual(ctx_remote.exception.status_code, 403)

        # 3. Valid local bootstrap succeeds and sets session cookie
        req = MockRequest(host="127.0.0.1")
        resp = Response()
        coro = bootstrap_session(req, resp, BootstrapRequest(challenge=challenge))
        try:
            res = coro.send(None)
        except StopIteration as stop:
            res = stop.value

        self.assertTrue(res["success"])
        self.assertEqual(res["user"]["role"], "admin")
        self.assertIn("fusion_session", resp.headers.get("set-cookie", ""))

        # 4. Challenge is now consumed; replay must fail with 401
        coro_replay = bootstrap_session(req, resp, BootstrapRequest(challenge=challenge))
        with self.assertRaises(HTTPException) as ctx_replay:
            coro_replay.send(None)
        self.assertEqual(ctx_replay.exception.status_code, 401)

    def test_01d_session_refresh_and_logout_revocation(self):
        """Verifies session renewal and logout revocation."""
        # 1. Generate active session
        owner_token = auth_store.issue_session("usr_commander_seed")
        req = MockRequest(cookies={"fusion_session": owner_token})
        user = get_current_user(req)
        self.assertEqual(user["id"], "usr_commander_seed")

        # 2. Refresh session
        resp_refresh = Response()
        coro_refresh = refresh_session(req, resp_refresh)
        try:
            res_ref = coro_refresh.send(None)
        except StopIteration as stop:
            res_ref = stop.value
        self.assertTrue(res_ref["success"])
        new_cookie = resp_refresh.headers.get("set-cookie", "")
        self.assertIn("fusion_session", new_cookie)

        # 3. Extract renewed token and verify old token was revoked
        with self.assertRaises(HTTPException):
            get_current_user(req)

        # 4. Logout revokes active session
        token_to_logout = auth_store.issue_session("usr_commander_seed")
        req_logout = MockRequest(cookies={"fusion_session": token_to_logout})
        resp_logout = Response()
        coro_logout = logout(req_logout, resp_logout)
        try:
            coro_logout.send(None)
        except StopIteration:
            pass

        with self.assertRaises(HTTPException) as ctx_logged_out:
            get_current_user(req_logout)
        self.assertEqual(ctx_logged_out.exception.status_code, 401)

    def test_01e_websocket_session_authentication(self):
        """Verifies that WebSocket connections without a valid session token are rejected."""
        from backend.api.websocket import ws_manager

        class MockWebSocket:
            def __init__(self, origin="http://localhost:3000", cookies=None, query_params=None):
                self.headers = {"origin": origin} if origin else {}
                self.cookies = cookies or {}
                self.query_params = query_params or {}
                self.closed_code = None
                self.accepted = False

            async def accept(self):
                self.accepted = True

            async def close(self, code=1000):
                self.closed_code = code

        # 1. Unauthenticated WebSocket rejected with code 1008
        ws_unauth = MockWebSocket(cookies={})
        coro_unauth = ws_manager.connect(ws_unauth)
        try:
            res_unauth = coro_unauth.send(None)
        except StopIteration as stop:
            res_unauth = stop.value

        self.assertFalse(res_unauth)
        self.assertEqual(ws_unauth.closed_code, 1008)
        self.assertFalse(ws_unauth.accepted)

        # 2. Authenticated WebSocket accepted
        valid_token = auth_store.issue_session("usr_commander_seed")
        ws_auth = MockWebSocket(cookies={"fusion_session": valid_token})
        coro_auth = ws_manager.connect(ws_auth)
        try:
            res_auth = coro_auth.send(None)
        except StopIteration as stop:
            res_auth = stop.value

        self.assertTrue(res_auth)
        self.assertTrue(ws_auth.accepted)
        ws_manager.disconnect(ws_auth)

    def test_02_guest_auth_and_cookie_generation(self):
        """Verifies POST /api/auth/guest sets session cookie and returns guest user."""
        req = MockRequest()
        resp = Response()
        coro = guest_login(req, resp)
        try:
            data = coro.send(None)
        except StopIteration as stop:
            data = stop.value

        self.assertTrue(data["success"])
        self.assertEqual(data["user"]["role"], "guest")
        self.assertIn("fusion_session", resp.headers.get("set-cookie", ""))

    def test_03_origin_validation_blocking(self):
        """Verifies that untrusted origins raise 403 Forbidden."""
        bad_req = MockRequest(origin="http://evil-untrusted-site.com")
        with self.assertRaises(HTTPException) as ctx:
            validate_origin(bad_req)
        self.assertEqual(ctx.exception.status_code, 403)

        # Trusted origins pass
        good_req = MockRequest(origin="http://localhost:3000")
        try:
            validate_origin(good_req)
        except HTTPException:
            self.fail("Trusted origin was incorrectly rejected.")

    def test_04_list_agents_endpoint(self):
        """Verifies GET /api/agents returns 6 executable specialists."""
        coro = list_agents()
        try:
            data = coro.send(None)
        except StopIteration as stop:
            data = stop.value

        self.assertEqual(data["total"], 6)
        self.assertEqual(data["active"], 6)

    def test_05_chat_dispatch_english_and_marathi(self):
        """Verifies POST /api/chat with English and Marathi instructions."""
        req = MockRequest()
        user = {"id": "usr_test_api", "role": "admin"}
        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("usr_test_api", "api_test@fusion.local", "dummy", "admin"),
            )

        # 1. English directive
        body_en = ChatRequest(prompt="Note: Complete Phase 1 implementation today", language="en")
        coro_en = chat(req, body_en, user)
        try:
            res_en = coro_en.send(None)
        except StopIteration as stop:
            res_en = stop.value

        self.assertEqual(res_en["status"], "completed")

        # 2. Marathi directive
        body_mr = ChatRequest(prompt="कॅल्क्युलेटर उघडा", language="mr")
        coro_mr = chat(req, body_mr, user)
        try:
            res_mr = coro_mr.send(None)
        except StopIteration as stop:
            res_mr = stop.value

        self.assertEqual(res_mr["status"], "completed")
        self.assertIn("कॅल्क्युलेटर", res_mr["response"])

    def test_06_productivity_reminders_and_briefing(self):
        """Verifies creating reminders and fetching daily briefing."""
        req = MockRequest()
        user = {"id": "usr_test_api", "role": "admin"}
        body = ReminderRequest(title="Team Standup", content="Sprint items review")

        coro_rem = create_reminder(req, body, user)
        try:
            res_rem = coro_rem.send(None)
        except StopIteration as stop:
            res_rem = stop.value
        self.assertTrue(res_rem["success"])

        coro_brf = get_briefing(user)
        try:
            res_brf = coro_brf.send(None)
        except StopIteration as stop:
            res_brf = stop.value
        self.assertTrue(res_brf["success"])
        self.assertTrue(res_brf["data"]["count"] >= 1)

    def test_07_emergency_stop_api(self):
        """Verifies activating emergency stop halts all tasks."""
        req = MockRequest()
        user = {"id": "usr_test_api", "role": "admin"}

        coro_stop = activate_emergency_stop(req, user)
        try:
            res_stop = coro_stop.send(None)
        except StopIteration as stop:
            res_stop = stop.value
        self.assertTrue(res_stop["emergency_stop_active"])
        self.assertTrue(is_emergency_stop_active())

    def test_08_android_pairing_qr_generation(self):
        """Verifies QR code payload generation for local Wi-Fi pairing."""
        req = MockRequest()
        user = {"id": "usr_test_api", "role": "admin"}
        body = PairRequest(device_name="Pixel 7", device_type="android")

        coro_qr = generate_pairing_qr(req, body, user)
        try:
            res_qr = coro_qr.send(None)
        except StopIteration as stop:
            res_qr = stop.value

        self.assertIn("qr_payload", res_qr)
        self.assertTrue(res_qr["qr_payload"].startswith("fusion://pair"))

    def test_09_conversations_api(self):
        """Verifies conversation thread creation and listing."""
        req = MockRequest()
        user = {"id": "usr_test_api", "role": "admin"}
        coro = create_conversation(req, CreateConversationRequest(title="Test Conversation"), user)
        try:
            res = coro.send(None)
        except StopIteration as stop:
            res = stop.value
        self.assertTrue(res["success"])
        conv_id = res["conversation"]["id"]

        coro_list = list_conversations(user)
        try:
            res_list = coro_list.send(None)
        except StopIteration as stop:
            res_list = stop.value
        self.assertTrue(any(c["id"] == conv_id for c in res_list["conversations"]))

        coro_del = delete_conversation(req, conv_id, user)
        try:
            res_del = coro_del.send(None)
        except StopIteration as stop:
            res_del = stop.value
        self.assertTrue(res_del["success"])

    def test_10_files_api(self):
        """Verifies sandboxed file manager listing and directory creation."""
        user = {"id": "usr_test_api", "role": "admin"}
        req = MockRequest()
        coro = list_files("", user)
        try:
            res = coro.send(None)
        except StopIteration as stop:
            res = stop.value
        self.assertIn("items", res)

        coro_mkdir = create_folder(req, CreateFolderRequest(path="", folder_name="api_test_dir"), user)
        try:
            res_mkdir = coro_mkdir.send(None)
        except StopIteration as stop:
            res_mkdir = stop.value
        self.assertTrue(res_mkdir["success"])

        coro_del = delete_item(req, DeleteRequest(path="api_test_dir"), user)
        try:
            res_del = coro_del.send(None)
        except StopIteration as stop:
            res_del = stop.value
        self.assertTrue(res_del["success"])

    def test_11_research_and_settings_api(self):
        """Verifies research query execution and settings updating."""
        req = MockRequest()
        user = {"id": "usr_test_api", "role": "admin"}

        # Research
        coro_res = conduct_research(req, ResearchQueryRequest(topic="Local AI Models", mode="offline"), user)
        try:
            res_r = coro_res.send(None)
        except StopIteration as stop:
            res_r = stop.value
        self.assertTrue(res_r["success"])
        self.assertIn("findings", res_r)

        # Settings
        coro_sett = update_settings(req, SettingsUpdateRequest(theme="dark", language="en"), user)
        try:
            res_s = coro_sett.send(None)
        except StopIteration as stop:
            res_s = stop.value
        self.assertTrue(res_s["success"])

        # Windows Status
        coro_win = get_windows_status(user)
        try:
            res_w = coro_win.send(None)
        except StopIteration as stop:
            res_w = stop.value
        self.assertIn("cpu", res_w)
        self.assertIn("memory", res_w)

        # Notifications
        coro_notif = list_notifications(False, 20, user)
        try:
            res_n = coro_notif.send(None)
        except StopIteration as stop:
            res_n = stop.value
        self.assertIn("notifications", res_n)


if __name__ == "__main__":
    unittest.main()
