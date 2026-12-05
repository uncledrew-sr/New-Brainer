import os
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["AGENT_MODE"] = "sample"
os.environ["ALLOW_DEMO_AUTH"] = "true"

from fastapi.testclient import TestClient

from app.main import app
from app.models import Base, engine
Base.metadata.create_all(engine)


client = TestClient(app)


def test_research_save_and_idempotency():
    headers = {"X-Demo-User": "alice", "Idempotency-Key": "run-1"}
    payload = {"goal": "관심 SDK의 변경을 확인해 줘", "intent": "research"}
    first = client.post("/v1/runs", headers=headers, json=payload)
    assert first.status_code == 201
    assert first.json()["state"] == "succeeded"
    assert first.json()["memory_refs"]
    replay = client.post("/v1/runs", headers=headers, json=payload)
    assert replay.status_code == 200
    assert replay.json()["run_id"] == first.json()["run_id"]
    second = client.post("/v1/runs", headers={**headers, "Idempotency-Key": "run-2"}, json=payload)
    assert second.status_code == 201
    assert second.json()["result"]["decision"] == "excluded"


def test_idempotency_conflict_and_owner_boundary():
    headers = {"X-Demo-User": "bob", "Idempotency-Key": "run-bob"}
    client.post("/v1/runs", headers=headers, json={"goal": "SDK 변경 확인", "intent": "research"})
    conflict = client.post("/v1/runs", headers=headers, json={"goal": "다른 목표", "intent": "research"})
    assert conflict.status_code == 409
    assert client.get("/v1/memories", headers={"X-Demo-User": "bob"}).json()["items"]


def test_save_disabled_returns_held_without_memory_write():
    user = {"X-Demo-User": "no-save"}
    settings = client.patch("/v1/settings", headers=user, json={"allow_save": False})
    assert settings.status_code == 200
    result = client.post("/v1/runs", headers={**user, "Idempotency-Key": "no-save-1"}, json={"goal": "저장하지 않고 조사", "intent": "research"})
    assert result.status_code == 201
    assert result.json()["result"]["decision"] == "held"
    assert client.get("/v1/memories", headers=user).json()["items"] == []


def test_detail_and_run_are_owner_scoped():
    user = {"X-Demo-User": "detail-owner"}
    result = client.post("/v1/runs", headers={**user, "Idempotency-Key": "detail-1"}, json={"goal": "공식 패키지 버전 확인"}).json()
    memory_id = result["memory_refs"][0]["id"]
    detail = client.get(f"/v1/memories/{memory_id}", headers=user).json()
    assert detail["evidence"] and detail["save_reason"]
    assert client.get(f"/v1/memories/{memory_id}", headers={"X-Demo-User": "other"}).status_code == 404
    assert client.get(f"/v1/runs/{result['run_id']}", headers={"X-Demo-User": "other"}).status_code == 404

    # Test delete memory
    delete_res = client.delete(f"/v1/memories/{memory_id}", headers=user)
    assert delete_res.status_code == 200
    assert delete_res.json()["deleted"] is True
    assert client.get(f"/v1/memories/{memory_id}", headers=user).status_code == 404



def test_compare_does_not_save_and_replay_keeps_references():
    user = {"X-Demo-User": "compare-owner"}
    headers = {**user, "Idempotency-Key": "compare-1"}
    payload = {"goal": "현재 버전과 비교", "intent": "compare"}
    result = client.post("/v1/runs", headers=headers, json=payload).json()
    assert result["result"]["decision"] == "recalled"
    assert client.get("/v1/memories", headers=user).json()["items"] == []
    replay = client.post("/v1/runs", headers=headers, json=payload)
    assert replay.status_code == 200
    assert replay.json()["evidence_refs"] == result["evidence_refs"]


def test_recall_works_without_sources_and_matches_only_owner():
    user = {"X-Demo-User": "recall-only"}
    created = client.post("/v1/runs", headers={**user, "Idempotency-Key": "seed"}, json={"question": "SDK 변경 확인"}).json()
    source = client.get("/v1/sources", headers=user).json()["items"][0]
    client.patch(f"/v1/sources/{source['id']}", headers=user, json={"enabled": False})
    result = client.post("/v1/runs", headers={**user, "Idempotency-Key": "recall"}, json={"question": "SDK", "intent": "recall"})
    assert result.status_code == 201
    assert result.json()["memory_refs"][0]["id"] == created["memory_refs"][0]["id"]
    assert result.json()["evidence_refs"] == []
    assert len(client.get("/v1/memories", headers=user).json()["items"]) == 1
    conflict = client.post("/v1/runs", headers={**user, "Idempotency-Key": "bad"}, json={"question": "SDK", "goal": "different"})
    assert conflict.status_code == 422


def test_demo_auth_requires_explicit_configuration(monkeypatch):
    monkeypatch.delenv("ALLOW_DEMO_AUTH")
    assert client.get("/v1/settings", headers={"X-Demo-User": "spoof"}).status_code == 401


def test_live_failure_preserves_actual_tool_activity(monkeypatch):
    from app import agents
    user = {"X-Demo-User": "failure-history"}
    monkeypatch.setenv("AGENT_MODE", "live")
    monkeypatch.setenv("TECH_SOURCE_APPROVED", "true")
    client.get("/v1/settings", headers=user)

    async def fail(question, search, record, **kwargs):
        record("tech", "started", "공식 출처 조회 시작", "search_sources")
        raise ValueError("simulated source failure")

    monkeypatch.setattr(agents, "investigate", fail)
    response = client.post("/v1/runs", headers={**user, "Idempotency-Key": "failed"}, json={"question": "SDK 변경 확인", "intent": "research"})
    assert response.status_code == 503
    run_id = response.json()["detail"]["run_id"]
    detail = client.get(f"/v1/runs/{run_id}", headers=user).json()
    assert detail["state"] == "failed"
    assert detail["activities"][0]["tool"] == "search_sources"
    assert client.get("/v1/memories", headers=user).json()["items"] == []


def test_storage_only_retry_preserves_candidate_and_is_idempotent(monkeypatch):
    import app.main as main
    user = {"X-Demo-User": "retry-storage"}
    original = main.persist_result
    def fail(*args, **kwargs):
        raise RuntimeError("simulated storage fault")
    monkeypatch.setattr(main, "persist_result", fail)
    response = client.post("/v1/runs", headers={**user, "Idempotency-Key": "retry"}, json={"question": "SDK storage retry"})
    assert response.status_code == 201
    run_id = response.json()["run_id"]
    assert response.json()["state"] == "partial"
    assert "prepared" not in client.get(f"/v1/runs/{run_id}", headers=user).json()["result"]
    assert client.get("/v1/memories", headers=user).json()["items"] == []
    monkeypatch.setattr(main, "persist_result", original)
    retried = client.post(f"/v1/runs/{run_id}/retry-save", headers=user)
    assert retried.json()["result"]["decision"] == "saved"
    replay = client.post(f"/v1/runs/{run_id}/retry-save", headers=user)
    assert replay.json()["memory_refs"] == retried.json()["memory_refs"]
    assert len(client.get("/v1/memories", headers=user).json()["items"]) == 1


def test_composite_foreign_key_rejects_cross_owner_decision():
    import pytest
    from sqlalchemy.exc import IntegrityError
    from app.models import SessionLocal, Decision
    results = []
    for owner in ("fk-owner-a", "fk-owner-b"):
        results.append(client.post("/v1/runs", headers={"X-Demo-User": owner, "Idempotency-Key": "seed"}, json={"question": "SDK FK verification"}).json())
    with SessionLocal() as session:
        session.add(Decision(owner_id="fk-owner-b", run_id=results[0]["run_id"], evidence_id=results[0]["evidence_refs"][0]["id"], outcome="held", reason="cross-owner test"))
        with pytest.raises(IntegrityError):
            session.commit()


def test_expired_run_and_kst_briefing_boundary():
    from datetime import datetime, timezone
    from app.models import Run, SessionLocal
    import json
    user = {"X-Demo-User": "kst-owner"}
    client.get("/v1/settings", headers=user)
    with SessionLocal() as session:
        for key, hour, state in [("before-midnight", 14, "succeeded"), ("after-midnight", 15, "succeeded"), ("expired", 16, "running")]:
            session.add(Run(id=key, owner_id="kst-owner", request_key=key, input_hash=key, started_at=datetime(2026, 12, 3, hour, 59, tzinfo=timezone.utc), state=state, result_json=json.dumps({"sample": False, "intent": "research", "observation": "changed"})))
        session.commit()
    expired = client.get("/v1/runs/expired", headers=user).json()
    assert expired["state"] == "failed"
    assert expired["result"]["code"] == "execution_expired"
    first = client.get("/v1/briefings?date=2026-12-03", headers=user).json()
    second = client.get("/v1/briefings?date=2026-12-04", headers=user).json()
    assert [item["run_id"] for item in first["items"]] == ["before-midnight"]
    assert "after-midnight" in [item["run_id"] for item in second["items"]]


def test_async_briefing_run_and_saved_items_filter():
    import time
    user = {"X-Demo-User": "briefing-async-owner"}
    res = client.post("/v1/briefings/run", headers=user)
    assert res.status_code == 201
    run_id = res.json()["run_id"]
    assert res.json()["state"] == "running"
    time.sleep(0.25)
    for _ in range(100):
        detail = client.get(f"/v1/runs/{run_id}", headers=user).json()
        if detail["state"] != "running":
            break
        time.sleep(0.05)
    assert detail["state"] == "succeeded"
    assert detail["result"]["decision"] == "saved"
    today = __import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Seoul")).date().isoformat()
    briefing = client.get(f"/v1/briefings?date={today}", headers=user).json()
    assert "saved_items" in briefing
    assert any(item["run_id"] == run_id and item["result"]["decision"] == "saved" for item in briefing["items"])
    # Deleting the memory from Second Brain must also remove it from Home Briefing saved_items
    memories = client.get("/v1/memories", headers=user).json()["items"]
    assert memories
    deleted = client.delete(f"/v1/memories/{memories[0]['id']}", headers=user)
    assert deleted.status_code == 200
    after_delete = client.get(f"/v1/briefings?date={today}", headers=user).json()
    assert not any(item["run_id"] == run_id for item in after_delete["saved_items"])


def test_settings_domains_persistence():
    user = {"X-Demo-User": "domain-owner"}
    res = client.get("/v1/settings", headers=user)
    assert res.status_code == 200
    assert res.json()["domains"] == ["tech"]
    patched = client.patch("/v1/settings", headers=user, json={"domains": ["tech", "finance", "career"], "goal": "AI SDK 및 금융 동향 추적"})
    assert patched.status_code == 200
    assert patched.json()["domains"] == ["tech", "finance", "career"]
    assert patched.json()["goal"] == "AI SDK 및 금융 동향 추적"


def test_scheduler_briefing_auth_and_idempotency(monkeypatch):
    monkeypatch.setenv("SCHEDULER_TOKEN", "test-scheduler-secret")
    assert client.post("/v1/internal/scheduler/briefing").status_code == 401
    assert client.post("/v1/internal/scheduler/briefing", headers={"X-Scheduler-Token": "wrong"}).status_code == 401
    first = client.post("/v1/internal/scheduler/briefing", headers={"X-Scheduler-Token": "test-scheduler-secret"})
    assert first.status_code == 201
    run_id = first.json()["run_id"]
    second = client.post("/v1/internal/scheduler/briefing", headers={"X-Scheduler-Token": "test-scheduler-secret"})
    assert second.status_code == 200
    assert second.json()["run_id"] == run_id


def test_web_search_source_registered_and_toggleable(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "live")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    user = {"X-Demo-User": "web-source-owner"}
    res = client.get("/v1/sources", headers=user)
    assert res.status_code == 200
    items = res.json()["items"]
    web_src = next((s for s in items if s["id"].startswith("web-search-")), None)
    assert web_src is not None
    assert web_src["name"] == "Google Web Search"
    assert web_src["enabled"] is True
    toggled = client.patch(f"/v1/sources/{web_src['id']}", headers=user, json={"enabled": False})
    assert toggled.status_code == 200
    assert toggled.json()["enabled"] is False


