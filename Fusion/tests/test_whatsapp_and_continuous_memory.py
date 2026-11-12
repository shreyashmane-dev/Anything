"""Tests for WhatsApp formal AI messaging and continuous memory storage."""

from backend.core.commander.commander import MasterAICommander
from backend.core.database import init_db
from backend.core.device.whatsapp_messenger import WhatsAppMessenger
from backend.core.memory.service import get_memory_service
from backend.core.nlp.resolver import IntentResolver


def test_whatsapp_intent_and_immediate_send_pipeline():
    init_db()
    user_id = "usr_whatsapp_test"
    resolver = IntentResolver()

    r1 = resolver.resolve("send message to Rahul saying I will be late by 15 minutes")
    assert r1.intent_id == "messaging.whatsapp_send"
    assert r1.suggested_action == "send_whatsapp"
    assert r1.slots["recipient"] == "Rahul"
    assert "late by 15 minutes" in r1.slots["message"]

    r2 = resolver.resolve("message Priya on whatsapp about tomorrow's meeting")
    assert r2.intent_id == "messaging.whatsapp_send"
    assert r2.slots["recipient"] == "Priya"

    # Clarification when recipient given without message body
    r_missing = resolver.resolve("send whatsapp message to Rahul")
    assert r_missing.requires_clarification is True
    assert "Rahul" in (r_missing.clarification_question or "")

    # End-to-end execution sends immediately (no confirmation stall) and stores memory
    cmd = MasterAICommander()
    res = cmd.process_request(
        prompt="send a whatsapp message to Rahul saying I will be late by 15 minutes",
        user_id=user_id,
        language="en",
    )
    assert res.status == "completed"
    assert res.step_results
    wa_step = res.step_results[0]
    assert wa_step["action"] == "send_whatsapp"
    assert wa_step["success"] is True
    data = wa_step["data"]
    assert data["recipient"] == "Rahul"
    assert data["status"] == "SENT"
    assert "Hello Rahul" in data["formatted_message"]
    assert data.get("memory_id")

    # Verify WhatsApp history is persisted and searchable in Continuous Memory
    mem = get_memory_service()
    hits = mem.search_memories(user_id=user_id, query="Rahul", limit=5)
    assert any("WhatsApp" in h.title and "Rahul" in h.content for h in hits)


def test_continuous_memory_contact_extraction_and_privacy_guard():
    init_db()
    user_id = "usr_cont_mem_test"
    mem = get_memory_service()
    cmd = MasterAICommander()

    # Store contact phone continuously via normal interaction
    mem.record_continuous_interaction(
        user_id=user_id,
        prompt="Remember Amit's WhatsApp number is +91 9876543210",
        response_text="Got it, saved Amit's number.",
    )
    messenger = WhatsAppMessenger()
    assert messenger.lookup_contact_phone("Amit", user_id=user_id) == "919876543210"

    # Substantive conversational fact is recorded
    cmd.process_request(
        prompt="Hello! My name is Aarav and I live in Pune.",
        user_id=user_id,
        language="en",
    )
    facts = mem.search_memories(user_id=user_id, query="Pune", limit=5)
    assert any("Pune" in f.content for f in facts)

    # Privacy directive suppresses persistence
    cmd.process_request(
        prompt="Don't remember that my locker code is 4455",
        user_id=user_id,
        language="en",
    )
    leaks = mem.search_memories(user_id=user_id, query="4455", limit=5)
    assert len(leaks) == 0


def test_save_contact_name_and_number_phrasing_and_whatsapp_lookup():
    init_db()
    user_id = "usr_contact_me_test"
    resolver = IntentResolver()
    cmd = MasterAICommander()
    messenger = WhatsAppMessenger()

    for phrase in (
        "save contact name is me and no. is 91 91465 27077",
        "remember me number is 91 91465 27077",
    ):
        intent = resolver.resolve(phrase)
        assert intent.intent_id == "memory.remember"
        assert intent.suggested_action == "create_memory"

    res_save = cmd.process_request(
        prompt="save contact name is me and no. is 91 91465 27077",
        user_id=user_id,
        language="en",
    )
    assert res_save.status == "completed"
    assert messenger.lookup_contact_phone("me", user_id=user_id) == "919146527077"

    res_send = cmd.process_request(
        prompt="send message to me saying hi this is a test",
        user_id=user_id,
        language="en",
    )
    assert res_send.status == "completed"
    assert res_send.step_results
    wa_data = res_send.step_results[0]["data"]
    assert wa_data["recipient"] == "me"
    assert wa_data["phone"] == "919146527077"
    assert wa_data["status"] == "SENT"


def test_contacts_api_crud_dedup_and_user_isolation():
    from fastapi.testclient import TestClient
    from backend.server import app
    from backend.api.auth import get_current_user

    init_db()
    active_user = {"id": "usr_contacts_a", "role": "user", "username": "contacts_a"}
    app.dependency_overrides[get_current_user] = lambda: active_user
    client = TestClient(app)

    try:
        headers = {"Origin": "http://localhost:3000"}
        # Create contact
        r_create = client.post(
            "/api/memory/contacts",
            json={"name": "Riya", "phone": "+91 98220 11223", "notes": "Product team"},
            headers=headers,
        )
        assert r_create.status_code == 200
        created = r_create.json()["contact"]
        assert created["name"] == "Riya"
        assert created["phone"] == "919822011223"
        cid = created["id"]

        # Upsert deduplication by case-insensitive name
        r_upsert = client.post(
            "/api/memory/contacts",
            json={"name": "riya", "phone": "91 98220 99999", "notes": "Updated team"},
            headers=headers,
        )
        assert r_upsert.status_code == 200
        assert r_upsert.json()["contact"]["id"] == cid
        assert r_upsert.json()["contact"]["phone"] == "919822099999"

        # List with query
        r_list = client.get("/api/memory/contacts?query=riya")
        assert r_list.status_code == 200
        items = r_list.json()["contacts"]
        assert len(items) == 1
        assert items[0]["id"] == cid
        assert items[0]["notes"] == "Updated team"

        # Lookup via WhatsAppMessenger prioritizes structured Contact Book
        messenger = WhatsAppMessenger()
        assert messenger.lookup_contact_phone("Riya", user_id="usr_contacts_a") == "919822099999"

        # Update via PUT
        r_put = client.put(
            f"/api/memory/contacts/{cid}",
            json={"phone": "91 98220 55555", "notes": "Verified number"},
            headers=headers,
        )
        assert r_put.status_code == 200
        assert r_put.json()["contact"]["phone"] == "919822055555"

        # User isolation: another user cannot list or delete user A's contact
        active_user["id"] = "usr_contacts_b"
        assert client.get("/api/memory/contacts?query=riya").json()["contacts"] == []
        assert client.delete(f"/api/memory/contacts/{cid}", headers=headers).status_code == 404

        # Switch back to user A and delete cleanly
        active_user["id"] = "usr_contacts_a"
        r_del = client.delete(f"/api/memory/contacts/{cid}", headers=headers)
        assert r_del.status_code == 200
        assert r_del.json()["deleted_id"] == cid
        assert client.get("/api/memory/contacts?query=riya").json()["contacts"] == []
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_whatsapp_verifier_distinguishes_simulated_failed_and_verified_windows(monkeypatch):
    from backend.core.tools.verifier import ExecutionVerifier, VerificationStatus

    verifier = ExecutionVerifier()

    # 1. Simulated test dispatch stays VERIFIED
    sim_res = verifier._verify_whatsapp_send(
        {"recipient": "me"},
        {
            "success": True,
            "status": "SENT",
            "recipient": "me",
            "formatted_message": "Hello, this is a test.",
            "delivery_mode": "simulated_test",
        },
    )
    assert sim_res.status == VerificationStatus.VERIFIED

    # 2. Real dispatch with window_verified=False fails
    no_win_res = verifier._verify_whatsapp_send(
        {"recipient": "me"},
        {
            "success": True,
            "status": "SENT",
            "recipient": "me",
            "formatted_message": "Hello, this is a test.",
            "delivery_mode": "direct_phone_url",
            "hwnd": 12345,
            "window_verified": False,
            "foreground_confirmed": False,
            "window_title": "New Tab - Google Chrome",
        },
    )
    assert no_win_res.status == VerificationStatus.FAILED

    # 3. Interstitial or QR page in real dispatch fails
    interstitial_res = verifier._verify_whatsapp_send(
        {"recipient": "me"},
        {
            "success": True,
            "status": "SENT",
            "recipient": "me",
            "formatted_message": "Hello, this is a test.",
            "delivery_mode": "direct_phone_url",
            "hwnd": 12345,
            "window_verified": True,
            "foreground_confirmed": True,
            "window_title": "Share on WhatsApp - Google Chrome",
        },
    )
    assert interstitial_res.status == VerificationStatus.FAILED

    # Mock win32gui.IsWindow when running on Windows so fake HWND 99999 counts as alive
    try:
        import win32gui
        monkeypatch.setattr(win32gui, "IsWindow", lambda h: h == 99999)
    except ImportError:
        pass

    # 4. Open valid WhatsApp window without foreground focus -> UNVERIFIABLE
    unfocused_res = verifier._verify_whatsapp_send(
        {"recipient": "me"},
        {
            "success": True,
            "status": "SENT",
            "recipient": "me",
            "formatted_message": "Hello, this is a test.",
            "delivery_mode": "direct_phone_url",
            "hwnd": 99999,
            "window_verified": True,
            "foreground_confirmed": False,
            "window_title": "WhatsApp - Google Chrome",
        },
    )
    assert unfocused_res.status == VerificationStatus.UNVERIFIABLE

    # 5. Verified visible WhatsApp window + foreground focus -> VERIFIED
    ok_res = verifier._verify_whatsapp_send(
        {"recipient": "me"},
        {
            "success": True,
            "status": "SENT",
            "recipient": "me",
            "formatted_message": "Hello, this is a test.",
            "delivery_mode": "direct_phone_url",
            "hwnd": 99999,
            "window_verified": True,
            "foreground_confirmed": True,
            "window_title": "WhatsApp - Google Chrome",
        },
    )
    assert ok_res.status == VerificationStatus.VERIFIED


def test_whatsapp_self_alias_requires_phone_in_non_test_and_retry_resolves(monkeypatch):
    from backend.core.device.whatsapp_messenger import WhatsAppMessenger

    init_db()
    messenger = WhatsAppMessenger()
    # Temporarily bypass PYTEST_CURRENT_TEST guard to check non-test missing-phone guard for 'me'
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    res_no_phone = messenger.send_message(
        recipient="me",
        raw_message="hello test",
        user_id="usr_isolated_empty_contacts",
    )
    assert res_no_phone["success"] is False
    assert res_no_phone["status"] == "CONTACT_PHONE_REQUIRED"
    assert res_no_phone["error"] == "WHATSAPP_PHONE_REQUIRED"

    # Follow-up non-delivery / retry complaint after send_whatsapp retries send_whatsapp instead of research_topic
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "active")
    user_id = "usr_retry_wa_test"
    cmd = MasterAICommander()
    first = cmd.process_request(
        prompt="Message Rahul saying I will be late by 15 minutes",
        user_id=user_id,
        language="en",
    )
    assert first.status == "completed"

    resolver = IntentResolver()
    retry_intent = resolver.resolve(
        "But I did not get the message.",
        user_id=user_id,
        conversation_context=[{"role": "assistant", "content": "I sent a WhatsApp message to Rahul."}],
    )
    assert retry_intent.suggested_action == "send_whatsapp"
    assert retry_intent.slots["recipient"] == "Rahul"
    assert "late by 15 minutes" in retry_intent.slots["message"]
    assert retry_intent.slots.get("is_retry") is True


def test_whatsapp_dispatch_compose_enter_uia_and_fallback(monkeypatch):
    from backend.core.device.whatsapp_messenger import WhatsAppMessenger, VK_RETURN

    messenger = WhatsAppMessenger()
    monkeypatch.setattr(messenger, "_activate_and_confirm_foreground", lambda hwnd, wait_s=1.0: True)

    # 1. When UIA invokes Send and confirms it cleared, no extra click/Enter needed
    monkeypatch.setattr(messenger, "_uia_probe_and_send", lambda hwnd, timeout_s=15.0, invoke_send=True: "SENT_UIA_VERIFIED")
    status_uia = messenger._dispatch_compose_enter(12345, wait_s=2.0)
    assert status_uia == "SENT_UIA_VERIFIED"

    # 2. When UIA returns TIMEOUT/NEEDS_ENTER first then verifies after compose click + VK_RETURN
    probe_calls = {"n": 0}
    clicks = []
    keys = []

    def _probe(hwnd, timeout_s=15.0, invoke_send=True):
        probe_calls["n"] += 1
        return "NEEDS_ENTER" if probe_calls["n"] == 1 else "SENT_UIA_VERIFIED"

    monkeypatch.setattr(messenger, "_uia_probe_and_send", _probe)
    monkeypatch.setattr(messenger, "_click_compose_area", lambda hwnd: clicks.append(hwnd) or True)
    monkeypatch.setattr(messenger, "_send_key_chord", lambda vk, modifiers=(): keys.append(vk))

    status_fb = messenger._dispatch_compose_enter(12345, wait_s=2.0)
    assert status_fb == "SENT_ENTER_AND_UIA_VERIFIED"
    assert clicks == [12345]
    assert keys == [VK_RETURN]


def test_whatsapp_multi_recipient_resolution_and_e2e():
    init_db()
    resolver = IntentResolver()

    resolved_multi = resolver.resolve(
        "Send WhatsApp message to Rahul, Priya and +919876543210 saying meeting is at 4 PM",
        user_id="usr_multi_wa_test",
    )
    assert resolved_multi.suggested_action == "send_whatsapp"
    assert resolved_multi.slots["recipients"] == ["Rahul", "Priya", "+919876543210"]

    resolved_full = resolver.resolve(
        "Message Rahul Sharma saying see you soon",
        user_id="usr_multi_wa_test",
    )
    assert resolved_full.suggested_action == "send_whatsapp"
    assert resolved_full.slots["recipients"] == ["Rahul Sharma"]

    resolved_typo = resolver.resolve(
        "Send message to sankar dhat aand me saying hello",
        user_id="usr_multi_wa_test",
    )
    assert resolved_typo.suggested_action == "send_whatsapp"
    assert resolved_typo.slots["recipients"] == ["sankar dhat", "me"]

    cmd = MasterAICommander()
    out = cmd.process_request(
        prompt="Message Rahul and Priya that I will be 10 minutes late",
        user_id="usr_multi_wa_test",
        language="en",
    )
    assert out.status == "completed"
    assert out.step_results
    step_data = out.step_results[0]["data"]
    assert step_data.get("multi_recipient") is True
    assert step_data.get("sent_recipients") == ["Rahul", "Priya"]
    assert "Rahul" in out.response_text and "Priya" in out.response_text


def test_whatsapp_direct_phone_and_unknown_name_search(monkeypatch):
    import backend.core.device.whatsapp_messenger as wa_mod
    from backend.core.device.whatsapp_messenger import WhatsAppMessenger

    init_db()
    messenger = WhatsAppMessenger()
    assert messenger.lookup_contact_phone("+91 98765-43210", user_id="usr_empty") == "919876543210"

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr(wa_mod, "IS_WINDOWS", True)
    monkeypatch.setattr(messenger, "lookup_contact_phone", lambda recipient, user_id="usr_local": None)
    monkeypatch.setattr(messenger, "_focus_whatsapp_window", lambda timeout_s=10.0: (True, 99999))
    monkeypatch.setattr(
        messenger,
        "_inspect_whatsapp_window_state",
        lambda hwnd: {
            "hwnd": hwnd,
            "is_valid": True,
            "is_visible": True,
            "title": "WhatsApp - Google Chrome",
            "foreground_confirmed": True,
            "is_whatsapp_title": True,
            "interstitial_reason": None,
            "window_verified": True,
            "cdp_state": {"available": False},
        },
    )
    monkeypatch.setattr(messenger, "_activate_and_confirm_foreground", lambda hwnd, wait_s=1.0: True)
    monkeypatch.setattr(messenger, "_get_clipboard_text", lambda: "")
    monkeypatch.setattr(messenger, "_set_clipboard_text", lambda text: True)
    pasted = []
    monkeypatch.setattr(messenger, "_paste_text", lambda text: pasted.append(text))
    monkeypatch.setattr(messenger, "_send_key_chord", lambda vk, modifiers=(): None)
    monkeypatch.setattr(messenger, "_click_compose_area", lambda hwnd: True)
    monkeypatch.setattr(messenger, "_uia_wait_and_focus_search", lambda hwnd, timeout_s=10.0: "FOCUSED")

    # 1. Explicit CONTACT_NOT_FOUND must abort cleanly and NOT call _dispatch_compose_enter
    dispatched = []
    monkeypatch.setattr(messenger, "_uia_resolve_searched_chat", lambda hwnd, name, timeout_s=4.5: "CONTACT_NOT_FOUND")
    monkeypatch.setattr(messenger, "_dispatch_compose_enter", lambda hwnd, wait_s=5.0: dispatched.append(hwnd) or "SENT_UIA_VERIFIED")
    monkeypatch.setattr("time.sleep", lambda _s: None)

    res_not_found = messenger.send_message(
        recipient="Unknown Person",
        raw_message="hello there",
        user_id="usr_unknown_test",
    )
    assert res_not_found["success"] is False
    assert res_not_found["status"] == "CONTACT_NOT_FOUND"
    assert res_not_found["error"] == "WHATSAPP_CONTACT_NOT_FOUND"
    assert dispatched == []

    # 2. When UIA locates & opens the unknown person's chat, it drafts & dispatches Enter/Send
    pasted.clear()
    monkeypatch.setattr(messenger, "_uia_resolve_searched_chat", lambda hwnd, name, timeout_s=4.5: "OPENED")
    res_found = messenger.send_message(
        recipient="Unknown Person",
        raw_message="hello there",
        user_id="usr_unknown_test",
    )
    assert res_found["success"] is True
    assert res_found["delivery_mode"] == "window_search_and_send"
    assert dispatched == [99999]
    assert pasted[0] == "Unknown Person"





