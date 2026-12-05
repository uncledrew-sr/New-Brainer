import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["AGENT_MODE"] = "sample"
os.environ["ALLOW_DEMO_AUTH"] = "true"
os.environ["TECH_SOURCE_APPROVED"] = "true"

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.models import Base, engine

Base.metadata.create_all(engine)

client = TestClient(app)

def test_sources_multi_registry_and_unverified_protection():
    user = {"X-Demo-User": "test-sources-user"}
    res = client.get("/v1/sources", headers=user)
    assert res.status_code == 200
    items = res.json()["items"]
    # Should have 5 sources registered
    assert len(items) == 5
    domains = {s["domain"] for s in items}
    assert "github.com" in domains
    assert "work24.go.kr · alio.go.kr" in domains
    assert "youthcenter.go.kr · gov.kr" in domains
    assert "tossinvest.com" in domains

    # Find unverified source (e.g. career-alio)
    unverified = next(s for s in items if s["rights_state"] == "unverified")
    assert unverified["enabled"] is False

    # Attempting to enable an unverified source without rights must return 403
    patch_res = client.patch(f"/v1/sources/{unverified['id']}", headers=user, json={"enabled": True})
    assert patch_res.status_code == 403
    assert patch_res.json()["detail"]["code"] == "source_not_verified"


def test_memory_export_and_deletion():
    user = {"X-Demo-User": "test-export-user"}
    # Create a test memory by running a sample research
    import uuid
    seed_key = f"export-seed-{uuid.uuid4().hex[:8]}"
    run_res = client.post("/v1/runs", headers={**user, "Idempotency-Key": seed_key}, json={"question": "관심 SDK 변경사항 확인", "intent": "research"})
    assert run_res.status_code == 201

    memories = client.get("/v1/memories", headers=user).json()["items"]
    assert len(memories) >= 1
    mem_id = memories[0]["id"]

    # 1. Export as JSON
    json_export = client.get("/v1/memories/export?format=json", headers=user)
    assert json_export.status_code == 200
    data = json_export.json()
    assert data["owner_id"] == "test-export-user"
    assert len(data["memories"]) >= 1

    # 2. Export as Markdown
    md_export = client.get("/v1/memories/export?format=markdown", headers=user)
    assert md_export.status_code == 200
    assert "text/markdown" in md_export.headers["content-type"]
    assert "# New Brainer - Saved Knowledge Export" in md_export.text

    # 3. Delete memory
    del_res = client.delete(f"/v1/memories/{mem_id}", headers=user)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "deleted"

    # Verify deleted from list
    memories_after = client.get("/v1/memories", headers=user).json()["items"]
    assert all(m["id"] != mem_id for m in memories_after)


def test_daily_scheduler_endpoint():
    user = {"X-Demo-User": "test-scheduler-user"}
    # Trigger scheduler for today
    sched_res = client.post("/v1/scheduler/run-daily?date_str=2026-12-05", headers=user)
    assert sched_res.status_code == 200
    data = sched_res.json()
    assert data["date"] == "2026-12-05"
    assert data["processed_count"] >= 1
    assert data["results"][0]["status"] in {"succeeded", "already_executed"}

    # Second call for the same date must be idempotent
    sched_res2 = client.post("/v1/scheduler/run-daily?date_str=2026-12-05", headers=user)
    assert sched_res2.status_code == 200
    assert sched_res2.json()["results"][0]["status"] == "already_executed"


def test_direct_memory_creation_and_listing():
    user = {"X-Demo-User": "test-direct-user"}
    payload = {
        "title": "Directly Saved Note",
        "summary": "This note was saved directly by the user via Quick Brain.",
        "save_reason": "핵심 기술 스펙 기록",
        "source_url": "https://github.com/vercel/ai"
    }
    create_res = client.post("/v1/memories", headers=user, json=payload)
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["title"] == payload["title"]
    assert created["summary"] == payload["summary"]
    assert len(created["evidence"]) == 1
    assert created["evidence"][0]["url"] == payload["source_url"]

    # Retrieve memory by ID
    mem_id = created["id"]
    get_res = client.get(f"/v1/memories/{mem_id}", headers=user)
    assert get_res.status_code == 200
    assert get_res.json()["title"] == payload["title"]

    # Delete memory
    del_res = client.delete(f"/v1/memories/{mem_id}", headers=user)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "deleted"

    # Verify deleted
    get_res404 = client.get(f"/v1/memories/{mem_id}", headers=user)
    assert get_res404.status_code == 404
