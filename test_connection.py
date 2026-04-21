"""
Diagnostic connection test for ServiceNow.
PASTE YOUR FRESH COOKIE + g_ck TOKEN BELOW, then run:  python3 test_connection.py
"""
import requests
from urllib.parse import unquote
import json

# ┌──────────────────────────────────────────────────────────────────┐
# │  PASTE YOUR FRESH COOKIE STRING BELOW (between the quotes)      │
# └──────────────────────────────────────────────────────────────────┘
COOKIE = "glide_sso_id=1065828fdbf1b700e45f838405961907; BAYEUX_BROWSER=15xcogkvrdo2m1o8; glide_language=en; BIGipServerpool_bayersi=9f03e3961d4fbf0a94dde02f3be999bb; glide_node_id_for_js=b383c7ee031535860f6db66ce60efaf9a3e330a8d164db20368d0ee94cf90e2b; glide_user_route=glide.9d49396fb27b47a73c9d5f1541814742; __CJ_g_startTime=%221775206690140%22; JSESSIONID=D0298FE428E9A118A4A8E36560D0695D; glide_user_activity=U0N2M18xOmdNZ01OdHpOdGl4NVlFWU1nR2pYYndzRituQXVUdkVxdzdIOWI0T2VONk09OjVQc2dyVk5ZOWNoUEYzVmtOdzlPMmlkZXNYZHpFQStLYUx3S1NtV1hHWE09; glide_session_store=953CE7012BC40390A7B5F692F291BFF8; UX-Token=%7B%22signature%22%3A%22MEQCIG7SRfT84BEuXJ6Wdoss_cp7OwJju8GiDwWUVTa0iEi7AiBjqJWfqqfWXQoFc5iLIQMtp612nmTkohJDhX8sjIIA6g%3D%3D%22%2C%22token%22%3A%22eyJhbGciOiJub25lIn0.eyJpbnN0YW5jZUlkIjoiZTM3YzJmY2JkYjcwZDAxNGUwM2FkN2M4ZjQ5NjE5MzAiLCJleHBpcnkiOjE3NzUyOTMxNTU3MzcsImluc3RhbmNlTmFtZSI6ImJheWVyc2kiLCJ1c2VySWQiOiI1MTMzMWIzZjU1ZjA4YzczZmYzYTA3Njk0NTA5ZjA1MzUxYzdkYjBhYWQyODUxODYzYmJkNWJkZWQxNGJkZWE1In0.%22%7D; VALK_SESSION_ID=022163B2F83C257CA8433AF5EBD7E908"

# ┌──────────────────────────────────────────────────────────────────┐
# │  PASTE YOUR g_ck TOKEN BELOW                                     │
# │  → In browser console run: window.g_ck                           │
# │  → Or: document.cookie.match(/ck=([^;]+)/)?.[1]                  │
# │  → Or: look in a request header for "X-UserToken"                │
# └──────────────────────────────────────────────────────────────────┘
G_CK = "d53ce7012bc40390a7b5f692f291bff89a30f4f408e7388cda39582f90f8251639b78d00"


BASE_URL = "https://bayersi.service-now.com"

# ── Step 0: Check cookie contents ────────────────────────────────
print("=" * 60)
print("COOKIE DIAGNOSTICS")
print("=" * 60)

cookie_parts = [c.strip().split("=", 1) for c in COOKIE.split(";") if "=" in c]
cookie_names = [c[0] for c in cookie_parts]
print(f"\nCookies found ({len(cookie_names)}):")
for name in cookie_names:
    print(f"  • {name}")

required = ["JSESSIONID", "glide_session_store", "glide_user_route"]
missing = [r for r in required if r not in cookie_names]
if missing:
    print(f"\n⚠️  MISSING critical cookies: {missing}")
else:
    print(f"\n✅ All critical cookies present")

# Check UX-Token expiry
for name, val in cookie_parts:
    if name == "UX-Token":
        try:
            decoded = unquote(val)
            token_data = json.loads(decoded)
            jwt_payload = token_data.get("token", "")
            # JWT is base64url.base64url.signature — decode the payload
            import base64
            parts = jwt_payload.split(".")
            if len(parts) >= 2:
                padded = parts[1] + "=" * (4 - len(parts[1]) % 4)
                payload = json.loads(base64.urlsafe_b64decode(padded))
                expiry_ms = payload.get("expiry", 0)
                import time
                now_ms = int(time.time() * 1000)
                remaining_hr = (expiry_ms - now_ms) / 3600000
                if remaining_hr > 0:
                    print(f"✅ UX-Token expires in {remaining_hr:.1f} hours")
                else:
                    print(f"❌ UX-Token EXPIRED {abs(remaining_hr):.1f} hours ago!")
        except Exception as e:
            print(f"Could not parse UX-Token: {e}")

# ── Step 1: Simple GET test ──────────────────────────────────────
print("\n" + "=" * 60)
print("TEST 1: GET /api/now/table/incident (limit 1)")
print("=" * 60)

r = requests.get(
    f"{BASE_URL}/api/now/table/incident",
    headers={"Accept": "application/json", "Cookie": COOKIE},
    params={"sysparm_limit": "1", "sysparm_fields": "number"},
    timeout=15,
    allow_redirects=False,  # important: don't follow SSO redirects
)

print(f"Status: {r.status_code}")
print(f"Content-Type: {r.headers.get('Content-Type', 'N/A')}")

if r.status_code == 200:
    results = r.json().get("result", [])
    print(f"✅ SUCCESS — got {len(results)} incident(s)")
    if results:
        print(f"   Example: {results[0]}")
elif r.status_code == 302:
    print(f"🔄 REDIRECT to: {r.headers.get('Location', 'N/A')}")
    print("   → This means SSO is intercepting. The cookies may not include the SSO session.")
elif r.status_code == 401:
    print(f"❌ 401 Unauthorized")
    print(f"Response: {r.text[:500]}")
    print(f"\nResponse headers:")
    for k, v in r.headers.items():
        if k.lower() in ("www-authenticate", "x-is-logged-in", "set-cookie", "location"):
            print(f"  {k}: {v}")
else:
    print(f"Response: {r.text[:500]}")

# ── Step 2: Test with allow_redirects=True ───────────────────────
print("\n" + "=" * 60)
print("TEST 2: Same request WITH redirect following")
print("=" * 60)

r2 = requests.get(
    f"{BASE_URL}/api/now/table/incident",
    headers={"Accept": "application/json", "Cookie": COOKIE},
    params={"sysparm_limit": "1", "sysparm_fields": "number"},
    timeout=15,
    allow_redirects=True,
)

print(f"Final URL: {r2.url}")
print(f"Status: {r2.status_code}")
print(f"Redirected: {len(r2.history)} hop(s)")
if r2.history:
    for h in r2.history:
        print(f"  → {h.status_code} {h.headers.get('Location', '')[:100]}")

if r2.status_code == 200 and "application/json" in r2.headers.get("Content-Type", ""):
    print(f"✅ SUCCESS after redirects")
else:
    print(f"Content-Type: {r2.headers.get('Content-Type', 'N/A')}")
    # If HTML came back, it's probably an SSO login page
    if "text/html" in r2.headers.get("Content-Type", ""):
        print("❌ Got HTML (SSO login page) — cookies are not authenticating the API session")
    print(f"Body preview: {r2.text[:300]}")

# ── Step 3: Test WITH X-UserToken (g_ck) ─────────────────────────
print("\n" + "=" * 60)
print("TEST 3: GET with Cookie + X-UserToken (g_ck)")
print("=" * 60)

instance = BASE_URL.replace("https://", "").replace(".service-now.com", "")

if G_CK == "PASTE_YOUR_GCK_TOKEN_HERE" or not G_CK.strip():
    print("⏭  Skipped — paste your g_ck token in the G_CK variable")
    print("   → In browser console: window.g_ck")
    print("   → Or in DevTools Network tab, find any XHR request")
    print("     and look for X-UserToken in the request headers")
    r3_status = "skipped"
else:
    r3 = requests.get(
        f"{BASE_URL}/api/now/table/incident",
        headers={
            "Accept": "application/json",
            "Cookie": COOKIE,
            "X-UserToken": G_CK,
        },
        params={"sysparm_limit": "1", "sysparm_fields": "number,short_description"},
        timeout=15,
        allow_redirects=False,
    )
    print(f"Status: {r3.status_code}")
    r3_status = r3.status_code
    if r3.status_code == 200:
        results = r3.json().get("result", [])
        print(f"✅ SUCCESS with X-UserToken! Got {len(results)} incident(s)")
        if results:
            print(f"   {results[0]}")
    else:
        print(f"❌ Still failing: {r3.text[:300]}")

# ── Step 4: Test with requests.Session (cookie jar) ─────────────
print("\n" + "=" * 60)
print("TEST 4: Using requests.Session with cookie jar")
print("=" * 60)

session = requests.Session()
for pair in COOKIE.split(";"):
    pair = pair.strip()
    if "=" in pair:
        name, value = pair.split("=", 1)
        session.cookies.set(name.strip(), value.strip(), domain=f"{instance}.service-now.com")

session.headers.update({"Accept": "application/json"})
if G_CK and G_CK != "PASTE_YOUR_GCK_TOKEN_HERE":
    session.headers.update({"X-UserToken": G_CK})

r4 = session.get(
    f"{BASE_URL}/api/now/table/incident",
    params={"sysparm_limit": "1", "sysparm_fields": "number,short_description"},
    timeout=15,
    allow_redirects=False,
)
print(f"Status: {r4.status_code}")
if r4.status_code == 200:
    results = r4.json().get("result", [])
    print(f"✅ SUCCESS with Session! Got {len(results)} incident(s)")
    if results:
        print(f"   {results[0]}")
else:
    print(f"❌ {r4.text[:300]}")

# ── Summary ──────────────────────────────────────────────────────
print("\n" + "=" * 60)
print("SUMMARY")
print("=" * 60)
print(f"  Test 1 (Cookie only, no redirect):    {r.status_code}")
print(f"  Test 2 (Cookie only, with redirect):  {r2.status_code}")
print(f"  Test 3 (Cookie + X-UserToken):         {r3_status}")
print(f"  Test 4 (Session cookie jar):           {r4.status_code}")
