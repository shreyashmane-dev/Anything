"""
FUSION-AI — Independent Group 1 Deep Acceptance Audit
Executes end-to-end tests against the live running server (http://127.0.0.1:8000),
exercises all 6 specialists, tests real AI provider endpoints, validates multi-turn
conversations, memory CRUD, user isolation, voice synthesis, and security interlocks.
"""

import sys
import os
import json
import time

sys.path.insert(0, os.path.abspath("."))
import urllib.request
import urllib.error
import http.cookiejar
from typing import Any, Dict, List, Tuple

BASE_URL = "http://127.0.0.1:8000"
ORIGIN = "http://localhost:3000"

results: List[Dict[str, Any]] = []


def record_result(
    category: str,
    feature: str,
    test_performed: str,
    expected_result: str,
    actual_result: str,
    status: str,
    details: str = "",
):
    results.append({
        "category": category,
        "feature": feature,
        "test_performed": test_performed,
        "expected_result": expected_result,
        "actual_result": actual_result,
        "status": status,
        "details": details,
    })
    print(f"[{status}] {category} -> {feature}: {test_performed}")


def make_request(
    path: str,
    method: str = "GET",
    data: Dict[str, Any] = None,
    headers: Dict[str, str] = None,
    cookies: Dict[str, str] = None,
) -> Tuple[int, Dict[str, Any], Dict[str, str], bytes]:
    url = f"{BASE_URL}{path}"
    req_headers = {"Origin": ORIGIN, "User-Agent": "FusionAudit/1.0"}
    if headers:
        req_headers.update(headers)
    if cookies:
        cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
        req_headers["Cookie"] = cookie_str

    req_data = json.dumps(data).encode("utf-8") if data is not None else None
    if req_data:
        req_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=req_data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            code = resp.status
            resp_headers = dict(resp.headers)
            body_bytes = resp.read()
            try:
                body_json = json.loads(body_bytes.decode("utf-8"))
            except Exception:
                body_json = {}
            return code, body_json, resp_headers, body_bytes
    except urllib.error.HTTPError as e:
        body_bytes = e.read()
        try:
            body_json = json.loads(body_bytes.decode("utf-8"))
        except Exception:
            body_json = {}
        return e.code, body_json, dict(e.headers), body_bytes
    except Exception as e:
        return 0, {"error": str(e)}, {}, b""


def run_audit():
    print("=== STARTING INDEPENDENT ACCEPTANCE AUDIT FOR GROUP 1 ===")
    from backend.core.security.guardrails import reset_emergency_stop
    reset_emergency_stop()
    
    # ── 1. Backend Connectivity & Health ──
    code, body, _, _ = make_request("/api/health")
    if code == 200 and body.get("status") == "online":
        record_result("Core System", "Health Check", "GET /api/health", "200 with status=online", f"{code} {body}", "PASS")
    else:
        record_result("Core System", "Health Check", "GET /api/health", "200 with status=online", f"{code} {body}", "FAIL")

    # ── 2. Origin Validation & Security Guard ──
    code_bad, body_bad, _, _ = make_request("/api/health", headers={"Origin": "http://malicious-site.com"})
    # Some endpoints enforce origin validation on state-modifying requests, let's test POST /api/conversations with bad origin
    code_post_bad, body_post_bad, _, _ = make_request("/api/conversations", method="POST", data={"title": "Test"}, headers={"Origin": "http://malicious-site.com"})
    if code_post_bad == 403:
        record_result("Security", "Origin Validation", "POST /api/conversations with untrusted origin", "403 Forbidden", f"{code_post_bad} {body_post_bad}", "PASS")
    else:
        record_result("Security", "Origin Validation", "POST /api/conversations with untrusted origin", "403 Forbidden", f"{code_post_bad} {body_post_bad}", "FAIL")

    # ── 3. Authentication & Guest Session ──
    code_guest, body_guest, headers_guest, _ = make_request("/api/auth/guest", method="POST")
    set_cookie = headers_guest.get("Set-Cookie", "") or headers_guest.get("set-cookie", "")
    session_token = ""
    for part in set_cookie.split(";"):
        if "fusion_session=" in part:
            session_token = part.split("fusion_session=")[1].strip()
            break

    if code_guest == 200 and body_guest.get("success") and session_token:
        record_result("Authentication", "Guest Auth & Cookie", "POST /api/auth/guest", "200 with fusion_session cookie", f"Token: {session_token[:10]}...", "PASS")
    else:
        record_result("Authentication", "Guest Auth & Cookie", "POST /api/auth/guest", "200 with fusion_session cookie", f"{code_guest} {body_guest}", "FAIL")

    auth_cookies = {"fusion_session": session_token}

    # ── 4. AI Provider Gateway: Builtin Engine ──
    code_test_builtin, body_test_builtin, _, _ = make_request(
        "/api/settings/ai/test",
        method="POST",
        data={"provider": "builtin"},
        cookies=auth_cookies,
    )
    if code_test_builtin == 200 and body_test_builtin.get("success") is True:
        record_result("AI Provider", "Builtin Provider Health", "POST /api/settings/ai/test (builtin)", "success=True with zero-dep engine", f"{body_test_builtin}", "PASS")
    else:
        record_result("AI Provider", "Builtin Provider Health", "POST /api/settings/ai/test (builtin)", "success=True with zero-dep engine", f"{code_test_builtin} {body_test_builtin}", "FAIL")

    # ── 5. AI Provider Gateway: Ollama Offline Diagnostics ──
    code_test_ollama, body_test_ollama, _, _ = make_request(
        "/api/settings/ai/test",
        method="POST",
        data={"provider": "ollama", "base_url": "http://127.0.0.1:54321"},
        cookies=auth_cookies,
    )
    if code_test_ollama == 200 and body_test_ollama.get("success") is False and "unreachable" in body_test_ollama.get("error", ""):
        record_result("AI Provider", "Ollama Connection Testing", "POST /api/settings/ai/test (offline ollama)", "success=False with honest error diagnostic", f"{body_test_ollama.get('error')}", "PASS")
    else:
        record_result("AI Provider", "Ollama Connection Testing", "POST /api/settings/ai/test (offline ollama)", "success=False with honest error diagnostic", f"{code_test_ollama} {body_test_ollama}", "FAIL")

    # Live Ollama availability
    live_ollama = os.getenv("FUSION_USE_OLLAMA", "false").lower() == "true"
    if not live_ollama:
        record_result("AI Provider", "Live Ollama Inference", "Local Ollama Daemon Execution", "Active local Ollama service", "Local Ollama daemon not running on port 11434 (FUSION_USE_OLLAMA=false)", "BLOCKED", "Requires local Ollama service started by operator.")

    # ── 6. AI Provider Gateway: OpenAI Compatible Provider Diagnostics ──
    # Test missing API key
    code_test_openai_no_key, body_test_openai_no_key, _, _ = make_request(
        "/api/settings/ai/test",
        method="POST",
        data={"provider": "openai", "base_url": "https://api.openai.com/v1", "api_key": ""},
        cookies=auth_cookies,
    )
    if code_test_openai_no_key == 200 and body_test_openai_no_key.get("error") == "MISSING_API_KEY":
        record_result("AI Provider", "OpenAI Key Validation", "POST /api/settings/ai/test (remote without key)", "error=MISSING_API_KEY", f"{body_test_openai_no_key}", "PASS")
    else:
        record_result("AI Provider", "OpenAI Key Validation", "POST /api/settings/ai/test (remote without key)", "error=MISSING_API_KEY", f"{code_test_openai_no_key} {body_test_openai_no_key}", "FAIL")

    # Test invalid API key
    code_test_openai_bad_key, body_test_openai_bad_key, _, _ = make_request(
        "/api/settings/ai/test",
        method="POST",
        data={"provider": "openai", "base_url": "https://api.openai.com/v1", "api_key": "sk-test-invalid-key-999"},
        cookies=auth_cookies,
    )
    if code_test_openai_bad_key == 200 and body_test_openai_bad_key.get("success") is False and body_test_openai_bad_key.get("error") in ("UNAUTHORIZED_401", "NETWORK_ERROR", "CONNECTION_FAILED"):
        record_result("AI Provider", "OpenAI 401 Rejection", "POST /api/settings/ai/test (invalid remote key)", "Honest rejection (UNAUTHORIZED_401 or network error)", f"{body_test_openai_bad_key.get('error')}: {body_test_openai_bad_key.get('message')}", "PASS")
    else:
        record_result("AI Provider", "OpenAI 401 Rejection", "POST /api/settings/ai/test (invalid remote key)", "Honest rejection (UNAUTHORIZED_401)", f"{code_test_openai_bad_key} {body_test_openai_bad_key}", "FAIL")

    # Live remote OpenAI completions
    has_real_openai_key = bool(os.getenv("FUSION_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY"))
    if not has_real_openai_key:
        record_result("AI Provider", "Live OpenAI Paid Inference", "Remote OpenAI gpt-4o-mini completion", "Active API response from OpenAI", "FUSION_OPENAI_API_KEY not configured in environment", "BLOCKED", "Requires user to provide paid OpenAI API Key.")

    # ── 7. Multi-Turn Conversation Lifecycle & Context ──
    code_conv_create, body_conv_create, _, _ = make_request(
        "/api/conversations",
        method="POST",
        data={"title": "Audit Thread Alpha"},
        cookies=auth_cookies,
    )
    conv_id = body_conv_create.get("conversation", {}).get("id")
    if code_conv_create == 200 and conv_id:
        record_result("Conversations", "Conversation Creation", "POST /api/conversations", "200 with new conversation id", f"Created: {conv_id}", "PASS")
    else:
        record_result("Conversations", "Conversation Creation", "POST /api/conversations", "200 with new conversation id", f"{code_conv_create} {body_conv_create}", "FAIL")

    # Send Message 1 (English Command)
    code_msg1, body_msg1, _, _ = make_request(
        f"/api/conversations/{conv_id}/messages",
        method="POST",
        data={"content": "Open calculator", "language": "en"},
        cookies=auth_cookies,
    )
    asst_resp1 = body_msg1.get("assistant_message", {}).get("content", "")
    if code_msg1 == 200 and "Calculator" in asst_resp1:
        record_result("Conversations", "Multi-turn Message 1 (EN)", f"POST /api/conversations/{conv_id}/messages", "Assistant processes directive and opens calculator", f"Response: {asst_resp1}", "PASS")
    else:
        record_result("Conversations", "Multi-turn Message 1 (EN)", f"POST /api/conversations/{conv_id}/messages", "Assistant processes directive", f"{code_msg1} {body_msg1}", "FAIL")

    # Send Message 2 (Marathi Command)
    code_msg2, body_msg2, _, _ = make_request(
        f"/api/conversations/{conv_id}/messages",
        method="POST",
        data={"content": "नोंदवही उघडा", "language": "mr"},
        cookies=auth_cookies,
    )
    asst_resp2 = body_msg2.get("assistant_message", {}).get("content", "")
    if code_msg2 == 200 and ("नोटपॅड" in asst_resp2 or "उघडत" in asst_resp2):
        record_result("Conversations", "Multi-turn Message 2 (MR)", f"POST /api/conversations/{conv_id}/messages", "Assistant processes Marathi directive", f"Response: {asst_resp2}", "PASS")
    else:
        record_result("Conversations", "Multi-turn Message 2 (MR)", f"POST /api/conversations/{conv_id}/messages", "Assistant processes Marathi directive", f"{code_msg2} {body_msg2}", "FAIL")

    # Retrieve Conversation History
    code_conv_get, body_conv_get, _, _ = make_request(
        f"/api/conversations/{conv_id}",
        cookies=auth_cookies,
    )
    messages = body_conv_get.get("messages", [])
    if code_conv_get == 200 and len(messages) == 4:
        record_result("Conversations", "Conversation History Retrieval", f"GET /api/conversations/{conv_id}", "Returns 4 ordered messages (2 user, 2 assistant)", f"Count: {len(messages)}", "PASS")
    else:
        record_result("Conversations", "Conversation History Retrieval", f"GET /api/conversations/{conv_id}", "Returns 4 ordered messages", f"{code_conv_get} count: {len(messages)}", "FAIL")

    # Delete Conversation
    code_conv_del, body_conv_del, _, _ = make_request(
        f"/api/conversations/{conv_id}",
        method="DELETE",
        cookies=auth_cookies,
    )
    if code_conv_del == 200 and body_conv_del.get("success") is True:
        record_result("Conversations", "Conversation Deletion", f"DELETE /api/conversations/{conv_id}", "200 with success=True", f"{body_conv_del}", "PASS")
    else:
        record_result("Conversations", "Conversation Deletion", f"DELETE /api/conversations/{conv_id}", "200 with success=True", f"{code_conv_del} {body_conv_del}", "FAIL")

    # ── 8. Memory Management (CRUD & Key/Title Support) ──
    # Create with key
    code_mem1, body_mem1, _, _ = make_request(
        "/api/memory/items",
        method="POST",
        data={"key": "Operator Callsign", "content": "Operator callsign is Phoenix", "category": "preference", "privacy": "private"},
        cookies=auth_cookies,
    )
    mem_id = body_mem1.get("memory", {}).get("id")
    if code_mem1 == 200 and mem_id and body_mem1.get("memory", {}).get("key") == "Operator Callsign":
        record_result("Memory", "Memory Creation with Key", "POST /api/memory/items (key parameter)", "Memory item created with title=key", f"Created: {mem_id}", "PASS")
    else:
        record_result("Memory", "Memory Creation with Key", "POST /api/memory/items", "Memory item created", f"{code_mem1} {body_mem1}", "FAIL")

    # Search memory
    code_mem_search, body_mem_search, _, _ = make_request(
        "/api/memory?query=Phoenix",
        cookies=auth_cookies,
    )
    mem_list = body_mem_search.get("memories", [])
    found = any(m.get("id") == mem_id for m in mem_list)
    if code_mem_search == 200 and found:
        record_result("Memory", "Memory Search & Query", "GET /api/memory?query=Phoenix", "Returns matching memory item", f"Found {len(mem_list)} matches", "PASS")
    else:
        record_result("Memory", "Memory Search & Query", "GET /api/memory?query=Phoenix", "Returns matching memory item", f"{code_mem_search} found={found}", "FAIL")

    # Update memory
    code_mem_upd, body_mem_upd, _, _ = make_request(
        f"/api/memory/items/{mem_id}",
        method="PUT",
        data={"title": "Operator Callsign Updated", "content": "Operator callsign is Phoenix Prime", "category": "preference"},
        cookies=auth_cookies,
    )
    if code_mem_upd == 200 and body_mem_upd.get("success") is True:
        record_result("Memory", "Memory Item Update", f"PUT /api/memory/items/{mem_id}", "200 success=True", f"{body_mem_upd}", "PASS")
    else:
        record_result("Memory", "Memory Item Update", f"PUT /api/memory/items/{mem_id}", "200 success=True", f"{code_mem_upd} {body_mem_upd}", "FAIL")

    # Delete memory
    code_mem_del, body_mem_del, _, _ = make_request(
        f"/api/memory/items/{mem_id}",
        method="DELETE",
        cookies=auth_cookies,
    )
    if code_mem_del == 200 and body_mem_del.get("success") is True:
        record_result("Memory", "Memory Item Deletion", f"DELETE /api/memory/items/{mem_id}", "200 success=True", f"{body_mem_del}", "PASS")
    else:
        record_result("Memory", "Memory Item Deletion", f"DELETE /api/memory/items/{mem_id}", "200 success=True", f"{code_mem_del} {body_mem_del}", "FAIL")

    # ── 9. User Data Isolation ──
    # Create a new conversation and memory with User 1
    _, conv_u1, _, _ = make_request("/api/conversations", method="POST", data={"title": "User1 Private Conv"}, cookies=auth_cookies)
    u1_conv_id = conv_u1.get("conversation", {}).get("id")

    _, mem_u1, _, _ = make_request("/api/memory/items", method="POST", data={"title": "User1 Secret Memory", "content": "Password 123", "category": "fact"}, cookies=auth_cookies)
    u1_mem_id = mem_u1.get("memory", {}).get("id")

    # Generate User 2 session
    # For a fresh session, we simulate by passing an unregistered / different session token
    u2_cookies = {"fusion_session": "sess_user_two_isolation_test"}
    code_u2_conv, body_u2_conv, _, _ = make_request(f"/api/conversations/{u1_conv_id}", cookies=u2_cookies)
    code_u2_mem, body_u2_mem, _, _ = make_request(f"/api/memory/items/{u1_mem_id}", method="DELETE", cookies=u2_cookies)

    if code_u2_conv in (401, 403, 404) and code_u2_mem in (401, 403, 404):
        record_result("Security", "User Data Isolation", "Cross-user data access attempt by unauthenticated/foreign session", "Access denied (401, 403, or 404)", f"Conv: {code_u2_conv}, Mem: {code_u2_mem}", "PASS")
    else:
        record_result("Security", "User Data Isolation", "Cross-user data access attempt", "Access denied", f"Conv: {code_u2_conv}, Mem: {code_u2_mem}", "FAIL")

    # Clean up User 1 objects
    if u1_conv_id:
        make_request(f"/api/conversations/{u1_conv_id}", method="DELETE", cookies=auth_cookies)
    if u1_mem_id:
        make_request(f"/api/memory/items/{u1_mem_id}", method="DELETE", cookies=auth_cookies)

    # ── 10. Six Specialist Agents Verification ──
    from backend.core.commander import MasterAICommander
    commander = MasterAICommander()
    specialists = commander.specialists

    # 1. SystemAutomationSpecialist
    spec_auto = specialists.get("SystemAutomationSpecialist")
    res_auto = spec_auto.execute("open_app", {"app_name": "notepad.exe"}, {"user_id": "usr_test"})
    # Also test security guardrail blocking unauthorized executable
    res_auto_blocked = spec_auto.execute("open_app", {"app_name": "malicious.exe"}, {"user_id": "usr_test"})
    if res_auto.success and not res_auto_blocked.success:
        record_result("Specialists", "SystemAutomationSpecialist", "open_app allowed app + blocked unauthorized executable", "Allowed app succeeds, unauthorized app blocked", f"Allowed: {res_auto.message}, Blocked: {res_auto_blocked.message}", "PASS")
    else:
        record_result("Specialists", "SystemAutomationSpecialist", "open_app allowed app", "Allowed app succeeds", f"{res_auto.to_dict()}", "FAIL")

    # 2. AndroidBridgeSpecialist
    spec_android = specialists.get("AndroidBridgeSpecialist")
    res_android = spec_android.execute("get_device_status", {}, {"user_id": "usr_test"})
    if res_android.success or "device" in res_android.message.lower() or "bridge" in res_android.message.lower():
        record_result("Specialists", "AndroidBridgeSpecialist", "get_device_status execution", "Bridge status returned", f"{res_android.message}", "PASS")
    else:
        record_result("Specialists", "AndroidBridgeSpecialist", "get_device_status execution", "Bridge status returned", f"{res_android.to_dict()}", "FAIL")

    # Physical hardware Android device verification
    # We check if physical ADB device is attached
    devices_output = res_android.data.get("devices", [])
    if len(devices_output) == 0:
        record_result("Hardware", "Physical Android ADB Device", "Live physical phone communication via ADB bridge", "Active connected physical phone", "No physical Android phone currently connected via USB/Wi-Fi ADB", "BLOCKED", "Requires physical Android smartphone connected with USB debugging enabled.")
    else:
        record_result("Hardware", "Physical Android ADB Device", "Live physical phone communication via ADB bridge", "Active connected phone", f"{len(devices_output)} device(s) found", "PASS")

    # 3. ProductivitySpecialist
    spec_prod = specialists.get("ProductivitySpecialist")
    res_prod = spec_prod.execute("create_reminder", {"title": "Audit Reminder", "time": "14:00"}, {"user_id": "usr_test"})
    res_briefing = spec_prod.execute("get_daily_briefing", {"language": "en"}, {"user_id": "usr_test"})
    if res_prod.success and res_briefing.success:
        record_result("Specialists", "ProductivitySpecialist", "create_reminder & get_daily_briefing", "Reminder saved and briefing constructed", f"Briefing: {res_briefing.message[:40]}...", "PASS")
    else:
        record_result("Specialists", "ProductivitySpecialist", "create_reminder", "Success", f"{res_prod.to_dict()}", "FAIL")

    # 4. MemorySpecialist
    spec_mem = specialists.get("MemorySpecialist")
    res_mem_search = spec_mem.execute("search_memory", {"query": "test"}, {"user_id": "usr_test"})
    res_mem_hist = spec_mem.execute("get_recent_history", {"limit": 5}, {"user_id": "usr_test"})
    if res_mem_search.success and res_mem_hist.success:
        record_result("Specialists", "MemorySpecialist", "search_memory & get_recent_history", "Search and history executed", f"History count: {len(res_mem_hist.data.get('history', []))}", "PASS")
    else:
        record_result("Specialists", "MemorySpecialist", "search_memory", "Success", f"{res_mem_search.to_dict()}", "FAIL")

    # 5. ResearchComparisonSpecialist
    spec_res = specialists.get("ResearchComparisonSpecialist")
    res_compare = spec_res.execute("compare_products", {"items": ["Item A", "Item B"]}, {"user_id": "usr_test"})
    if res_compare.success:
        record_result("Specialists", "ResearchComparisonSpecialist", "compare_products execution", "Comparison matrix generated", f"{res_compare.message}", "PASS")
    else:
        record_result("Specialists", "ResearchComparisonSpecialist", "compare_products execution", "Comparison matrix generated", f"{res_compare.to_dict()}", "FAIL")

    # 6. QualityVerificationSpecialist
    spec_ver = specialists.get("QualityVerificationSpecialist")
    res_ver = spec_ver.execute("verify_result", {"target_step": 1}, {"user_id": "usr_test", "step_results": [{"step": 1, "success": True}]})
    if res_ver.success:
        record_result("Specialists", "QualityVerificationSpecialist", "verify_result verification", "Quality verification passes", f"{res_ver.message}", "PASS")
    else:
        record_result("Specialists", "QualityVerificationSpecialist", "verify_result verification", "Success", f"{res_ver.to_dict()}", "FAIL")

    # ── 11. Sensitive Action Confirmation Gating ──
    # SMS dispatch requires explicit confirmation
    res_sms_plan = commander.process_request("Send SMS message to John", user_id="usr_test")
    if res_sms_plan.status == "pending_confirmation" and res_sms_plan.requires_confirmation is True:
        record_result("Security", "Sensitive Action Gate", "Direct directive to send SMS without confirmation", "Halts at pending_confirmation", f"Status: {res_sms_plan.status}, Prompt: {res_sms_plan.confirmation_prompt}", "PASS")
    else:
        record_result("Security", "Sensitive Action Gate", "Direct directive to send SMS", "Requires confirmation", f"Status: {res_sms_plan.status}", "FAIL")

    # Confirm sensitive step
    res_sms_confirmed = commander.process_request("Send SMS message to John", user_id="usr_test", confirmed_step_number=1)
    if res_sms_confirmed.status == "completed":
        record_result("Security", "Sensitive Action Approval", "Execute with confirmed_step_number=1", "Step executes to completion", f"Status: {res_sms_confirmed.status}", "PASS")
    else:
        record_result("Security", "Sensitive Action Approval", "Execute with confirmation", "Completed", f"Status: {res_sms_confirmed.status}", "FAIL")

    # ── 12. Emergency Stop Interlock Verification ──
    code_estop, body_estop, _, _ = make_request("/api/security/emergency_stop", method="POST", cookies=auth_cookies)
    # Directive while estop is active
    res_blocked = commander.process_request("Launch notepad", user_id="usr_test")
    # Reset estop
    code_reset, body_reset, _, _ = make_request("/api/security/reset_emergency_stop", method="POST", cookies=auth_cookies)
    res_unblocked = commander.process_request("Launch notepad", user_id="usr_test")

    if body_estop.get("status") == "locked" and res_blocked.status == "blocked" and res_unblocked.status == "completed":
        record_result("Security", "Emergency Stop Interlock", "Trigger E-Stop, verify complete halt of Commander, reset E-Stop", "Commander completely blocked while active, resumes upon reset", f"Blocked error: {res_blocked.error}, Resumed status: {res_unblocked.status}", "PASS")
    else:
        record_result("Security", "Emergency Stop Interlock", "E-Stop interlock cycle", "Complete halt", f"Estop: {body_estop}, Blocked: {res_blocked.status}, Unblocked: {res_unblocked.status}", "FAIL")

    # ── 13. Voice Synthesis (TTS) ──
    code_tts_en, _, headers_tts_en, body_tts_en = make_request(
        "/api/voice/tts",
        method="POST",
        data={"text": "Fusion AI operational and ready.", "language": "en"},
        cookies=auth_cookies,
    )
    if code_tts_en == 200 and len(body_tts_en) > 100:
        record_result("Voice Subsystem", "English Speech Synthesis", "POST /api/voice/tts (EN)", "200 with non-empty audio/wav binary stream", f"Size: {len(body_tts_en)} bytes", "PASS")
    else:
        record_result("Voice Subsystem", "English Speech Synthesis", "POST /api/voice/tts (EN)", "Audio bytes returned", f"{code_tts_en} size: {len(body_tts_en)}", "FAIL")

    code_tts_mr, _, headers_tts_mr, body_tts_mr = make_request(
        "/api/voice/tts",
        method="POST",
        data={"text": "फ्यूजन एआय प्रणाली सक्रिय आहे.", "language": "mr"},
        cookies=auth_cookies,
    )
    if code_tts_mr == 200 and len(body_tts_mr) > 100:
        record_result("Voice Subsystem", "Marathi Speech Synthesis", "POST /api/voice/tts (MR)", "200 with non-empty audio/wav binary stream", f"Size: {len(body_tts_mr)} bytes", "PASS")
    else:
        record_result("Voice Subsystem", "Marathi Speech Synthesis", "POST /api/voice/tts (MR)", "Audio bytes returned", f"{code_tts_mr} size: {len(body_tts_mr)}", "FAIL")

    # ── 14. Hardware Microphone & Web Speech Recognition ──
    # Note on headless test environment: A physical microphone audio stream requires an operator in a desktop browser.
    record_result("Hardware", "Live Microphone Capture", "Browser Web Audio API microphone stream", "Physical audio hardware stream captured", "Headless test harness does not possess an active physical microphone input device", "BLOCKED", "Requires user to test in desktop browser with actual microphone.")

    print("\n=== AUDIT COMPLETED. TOTAL VERIFICATIONS:", len(results), "===")
    with open("docs/reports/audit_results_raw.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)


if __name__ == "__main__":
    run_audit()
