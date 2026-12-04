import os
import concurrent.futures
import subprocess
import sys
import uuid
import pytest
from sqlalchemy import create_engine, select, text
from fastapi.testclient import TestClient

PG_URL = os.getenv("PG_TEST_URL", "postgresql+psycopg:///new_brainer")

def is_pg_available():
    try:
        engine = create_engine(PG_URL)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False

@pytest.mark.skipif(not is_pg_available(), reason="PostgreSQL new_brainer DB not accessible")
def test_postgres_concurrent_insert_and_idempotency_recovery(monkeypatch):
    """PostgreSQL 동시 삽입 충돌 시 on_conflict_do_nothing 및 idempotency 복구 검증"""
    monkeypatch.setenv("DATABASE_URL", PG_URL)
    monkeypatch.setenv("AGENT_MODE", "sample")
    monkeypatch.setenv("ALLOW_DEMO_AUTH", "true")

    # Reload models and app with PostgreSQL DATABASE_URL
    import app.models as models
    from importlib import reload
    reload(models)
    import app.main as main
    reload(main)

    test_user = f"pg-test-{uuid.uuid4().hex[:8]}"
    headers = {"X-Demo-User": test_user, "Idempotency-Key": f"idem-{uuid.uuid4().hex[:8]}"}
    payload = {"goal": "SDK 버전 동시성 테스트", "intent": "research"}

    # Run 5 concurrent requests with identical Idempotency-Key
    client = TestClient(main.app)
    def send_request():
        return client.post("/v1/runs", headers=headers, json=payload)

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(send_request) for _ in range(5)]
        results = [f.result() for f in futures]

    statuses = [r.status_code for r in results]
    assert 201 in statuses
    # The others should be 200 (idempotent replay) or 201 (if one completed first)
    assert all(s in {200, 201} for s in statuses)

    # All should return the exact same run_id
    run_ids = {r.json()["run_id"] for r in results}
    assert len(run_ids) == 1


@pytest.mark.skipif(not is_pg_available(), reason="PostgreSQL new_brainer DB not accessible")
def test_postgres_independent_process_restart_verification(monkeypatch):
    """독립 프로세스에서 저장 후 완전히 새로운 독립 프로세스에서 재조회 검증"""
    test_user = f"restart-user-{uuid.uuid4().hex[:8]}"
    idem_key = f"key-{uuid.uuid4().hex[:8]}"

    # Step 1: Run process 1 to insert data
    code_step1 = f"""
import os
os.environ["DATABASE_URL"] = "{PG_URL}"
os.environ["AGENT_MODE"] = "sample"
os.environ["ALLOW_DEMO_AUTH"] = "true"
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
res = client.post("/v1/runs", headers={{"X-Demo-User": "{test_user}", "Idempotency-Key": "{idem_key}"}}, json={{"goal": "프로세스 재시작 영속성 검증", "intent": "research"}})
assert res.status_code == 201, f"Failed step 1: {{res.status_code}} {{res.text}}"
data = res.json()
print(f"RUN_ID:{{data['run_id']}}")
print(f"MEMORY_ID:{{data['memory_refs'][0]['id']}}")
"""
    proc1 = subprocess.run(
        [sys.executable, "-c", code_step1],
        cwd=os.path.abspath("backend"),
        capture_output=True,
        text=True,
        check=True
    )
    lines = proc1.stdout.strip().splitlines()
    run_id = next(l.split("RUN_ID:")[1] for l in lines if l.startswith("RUN_ID:"))
    memory_id = next(l.split("MEMORY_ID:")[1] for l in lines if l.startswith("MEMORY_ID:"))

    # Step 2: Run a completely separate, independent process to query and verify
    code_step2 = f"""
import os
os.environ["DATABASE_URL"] = "{PG_URL}"
os.environ["AGENT_MODE"] = "sample"
os.environ["ALLOW_DEMO_AUTH"] = "true"
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
# Verify memory retrieval in fresh process
mem_res = client.get(f"/v1/memories/{memory_id}", headers={{"X-Demo-User": "{test_user}"}})
assert mem_res.status_code == 200, f"Memory read failed: {{mem_res.status_code}}"
mem_data = mem_res.json()
assert mem_data["id"] == "{memory_id}"
assert len(mem_data["evidence"]) >= 1

# Verify run retrieval in fresh process
run_res = client.get(f"/v1/runs/{run_id}", headers={{"X-Demo-User": "{test_user}"}})
assert run_res.status_code == 200, f"Run read failed: {{run_res.status_code}}"
assert run_res.json()["state"] == "succeeded"

# Verify briefing in fresh process
brief_res = client.get("/v1/briefings?date=2026-12-04", headers={{"X-Demo-User": "{test_user}"}})
assert brief_res.status_code == 200
print("PROCESS_2_VERIFIED_SUCCESS")
"""
    proc2 = subprocess.run(
        [sys.executable, "-c", code_step2],
        cwd=os.path.abspath("backend"),
        capture_output=True,
        text=True,
        check=True
    )
    assert "PROCESS_2_VERIFIED_SUCCESS" in proc2.stdout
