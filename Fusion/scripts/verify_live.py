import urllib.request
import json

urls = [
    ("http://127.0.0.1:8000/health", "Backend Health"),
    ("http://127.0.0.1:8000/api/device/apps", "Discovered Apps Inventory"),
    ("http://127.0.0.1:8000/api/device/apps/search?q=calc", "Search Apps ('calc')"),
    ("http://127.0.0.1:8000/api/device/apps/scan/status", "Scan Telemetry Status"),
    ("http://127.0.0.1:3000/favicon.ico", "Favicon 200 Verification"),
    ("http://127.0.0.1:3000", "Frontend Interface 2 Cockpit"),
]

print("=" * 60)
print("FUSION-AI — LIVE RUNTIME VERIFICATION")
print("=" * 60)

all_passed = True
for url, name in urls:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        with urllib.request.urlopen(req, timeout=5) as res:
            ct = res.headers.get("content-type", "")
            print(f"[PASS] {name:<35} HTTP {res.status} ({ct.split(';')[0]})")
            if "json" in ct:
                data = json.loads(res.read().decode())
                if "total_count" in data:
                    print(f"       -> Indexed count: {data['total_count']} applications")
                elif "count" in data:
                    print(f"       -> Match count: {data['count']} items found")
                elif "apps_count" in data:
                    print(f"       -> Scanner count: {data['apps_count']} apps (Status: {data.get('status')})")
    except Exception as e:
        print(f"[FAIL] {name:<35} ERROR: {e}")
        all_passed = False

print("=" * 60)
print(f"Live verification: {'ALL SYSTEMS OPERATIONAL' if all_passed else 'SOME CHECKS FAILED'}")
print("=" * 60)

