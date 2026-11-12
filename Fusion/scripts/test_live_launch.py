import urllib.request
import http.cookiejar
import json
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

base_url = "http://127.0.0.1:8000"

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# 1. Authenticate guest
req = urllib.request.Request(
    f"{base_url}/api/auth/guest",
    data=b"{}",
    headers={"Content-Type": "application/json", "Origin": "http://localhost:3000"},
    method="POST",
)
with opener.open(req) as res:
    auth_data = json.loads(res.read().decode())
    cookies = list(cj)
    print(f"[AUTH] Successfully established session: {[c.name for c in cookies]}")

headers = {
    "Content-Type": "application/json",
    "Origin": "http://localhost:3000",
}

# 2. Test Safe Launch of Notepad
print("\n[LAUNCH TEST] Launching Notepad via /api/device/apps/launch...")
launch_req = urllib.request.Request(
    f"{base_url}/api/device/apps/launch",
    data=json.dumps({"name": "Notepad"}).encode(),
    headers=headers,
    method="POST",
)
with opener.open(launch_req) as res:
    launch_res = json.loads(res.read().decode())
    print(f"[LAUNCH RESULT] Success: {launch_res['success']}, PID: {launch_res.get('pid')}, Message: {launch_res.get('message')}")

time.sleep(1)

# 3. Test Close of Notepad
print("\n[CLOSE TEST] Closing Notepad via taskkill...")
from backend.core.device.app_launcher import get_app_launcher
close_res = get_app_launcher().close_app("notepad.exe")
print(f"[CLOSE RESULT] Success: {close_res['success']}, Message: {close_res['message']}")

# 4. Test Missing Application Intelligence (proposes winget)
print("\n[MISSING APP TEST] Attempting launch of non-existent application...")
missing_req = urllib.request.Request(
    f"{base_url}/api/device/apps/launch",
    data=json.dumps({"name": "non_existent_creative_tool_404"}).encode(),
    headers=headers,
    method="POST",
)
with opener.open(missing_req) as res:
    missing_res = json.loads(res.read().decode())
    print(f"[MISSING APP RESULT] Success: {missing_res['success']}, Error: {missing_res.get('error')}")
    print(f"[PROPOSAL MESSAGE] {missing_res.get('message')}")
    if "proposal" in missing_res:
        print(f"[PROPOSAL DETAILS] Can install: {missing_res['proposal'].get('can_install')}, Requires confirmation: {missing_res['proposal'].get('requires_confirmation')}")
