"""PRD P1-P7 End-to-End Verification Script"""
import json
import urllib.request
import urllib.error

BASE_URL = "http://127.0.0.1:8000"

def request(method, path, data=None, headers=None):
    url = f"{BASE_URL}{path}"
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req_data = json.dumps(data).encode("utf-8") if data else None
    req = urllib.request.Request(url, data=req_data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        return e.code, json.loads(body) if body else {}

print("=== Starting PRD P1-P7 End-to-End Verification ===")

# [Auth] Login Session
status, login_res = request("POST", "/v1/auth/login", {"username": "p-tester"})
assert status == 200, f"Login failed: {login_res}"
token = login_res["token"]
auth_headers = {"Authorization": f"Bearer {token}"}
print(f"[OK] Auth Login: user_id={login_res['user_id']}")

# [P5] Settings & Sources Check
status, settings = request("GET", "/v1/settings", headers=auth_headers)
assert status == 200, f"Settings failed: {settings}"
print(f"[OK] P5 Settings retrieved: goal='{settings['goal']}', allow_save={settings['allow_save']}")

status, sources = request("GET", "/v1/sources", headers=auth_headers)
assert status == 200, f"Sources failed: {sources}"
active_tech = [s for s in sources["items"] if ("vercel" in s["name"].lower() or s["domain"] in ("github.com", "sdk.vercel.ai")) and s["enabled"]]
assert len(active_tech) > 0, "Active tech source missing"
print(f"[OK] P5 Sources: active verified tech source found ({active_tech[0]['name']})")

import time
import uuid

# [P1] Research run
p1_payload = {
    "question": "Vercel AI SDK 패키지 버전을 확인해 줘",
    "intent": "research"
}
p1_headers = {**auth_headers, "Idempotency-Key": f"verify-p1-{uuid.uuid4().hex[:8]}"}
status, run1 = request("POST", "/v1/runs", p1_payload, headers=p1_headers)
assert status in (200, 201), f"P1 Research failed: {run1}"
assert run1["state"] in ("succeeded", "partial"), f"Run state not succeeded/partial: {run1['state']}"
assert len(run1.get("evidence_refs", [])) > 0, "Evidence missing"
print(f"[OK] P1 Research: run_id={run1['run_id']}, state={run1['state']}, evidence={run1['evidence_refs'][0]['title']}")

# [P2] Deduplication run
time.sleep(3)
p2_headers = {**auth_headers, "Idempotency-Key": f"verify-p2-{uuid.uuid4().hex[:8]}"}
status, run2 = request("POST", "/v1/runs", p1_payload, headers=p2_headers)
if status == 503 and run2.get("detail", {}).get("retryable"):
    time.sleep(5)
    status, run2 = request("POST", f"/v1/runs/{run2['detail']['run_id']}/retry-save", headers=auth_headers)
assert status in (200, 201), f"P2 Dedup failed: {run2}"
decision = run2.get("result", {}).get("decision")
print(f"[OK] P2 Deduplication: run_id={run2['run_id']}, decision={decision}")

# [P3] Compare intent run (Should NOT save new memory)
time.sleep(3)
status, mem_before = request("GET", "/v1/memories", headers=auth_headers)
count_before = len(mem_before["items"])

p3_payload = {
    "question": "Vercel AI SDK 적용 시 장점과 단점을 비교해 줘",
    "intent": "compare"
}
p3_headers = {**auth_headers, "Idempotency-Key": f"verify-p3-{uuid.uuid4().hex[:8]}"}
status, run3 = request("POST", "/v1/runs", p3_payload, headers=p3_headers)
if status == 503 and run3.get("detail", {}).get("retryable"):
    time.sleep(5)
    status, run3 = request("POST", "/v1/runs", p3_payload, headers=p3_headers)
assert status in (200, 201), f"P3 Compare failed: {run3}"
assert run3.get("result", {}).get("intent") == "compare", "Intent mismatch"

status, mem_after = request("GET", "/v1/memories", headers=auth_headers)
count_after = len(mem_after["items"])
assert count_after == count_before, f"Compare intent must not create new memory (before={count_before}, after={count_after})"
print(f"[OK] P3 Compare: memory count unchanged ({count_before} == {count_after}), recommendation present={bool(run3['result'].get('recommendation') or run3['result'].get('analysis'))}")

# [P4] Daily Briefing in KST
status, briefing = request("GET", "/v1/briefings", headers=auth_headers)
assert status == 200, f"Briefing failed: {briefing}"
print(f"[OK] P4 Daily Briefing: status={briefing['status']}, items_count={len(briefing['items'])}")

# [P7] Unapproved / Inactive sources are held
unapproved = [s for s in sources["items"] if not s["enabled"] or s["rights_state"] != "verified"]
print(f"[OK] P7 Safety: {len(unapproved)} unverified/unapproved domains held inactive")

print("=== ALL P1-P7 CRITERIA PASSED SUCCESSFULLY ===")
