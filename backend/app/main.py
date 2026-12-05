from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.is_file():
    load_dotenv(env_path)
if os.getenv("GOOGLE_API_KEY") and not os.getenv("GEMINI_API_KEY"):
    os.environ["GEMINI_API_KEY"] = os.environ["GOOGLE_API_KEY"]

import hashlib
import json
import os
import secrets
import threading
import uuid
import asyncio
import re
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from enum import Enum
from typing import Any, Literal

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.exc import IntegrityError
from .tech_source import SOURCE_PAGE
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, case, or_, delete, update
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session


from .models import Base, Profile, Source, Evidence, Run, RunEvent, Memory, MemoryEvidence, Decision, UserSession, engine, SessionLocal


class Intent(str, Enum):
    research = "research"
    recall = "recall"
    compare = "compare"


class RunRequest(BaseModel):
    goal: str | None = Field(default=None, min_length=3, max_length=1000)
    question: str | None = Field(default=None, min_length=3, max_length=1000)
    intent: Intent | None = None
    source_ids: list[str] = Field(default_factory=list)
    parent_run_id: str | None = None
    memory_ids: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def normalize_question(self):
        if not (self.question or self.goal) or (self.question and self.goal and self.question != self.goal):
            raise ValueError("Supply question or the matching legacy goal")
        self.question = self.goal = self.question or self.goal
        self.source_ids = sorted(set(self.source_ids))
        self.memory_ids = sorted(set(self.memory_ids))
        return self


class SettingsPatch(BaseModel):
    goal: str | None = Field(default=None, max_length=1000)
    domains: list[Literal["tech", "finance", "career"]] | None = None
    allow_save: bool | None = None


def _parse_domains(profile: Profile) -> list[str]:
    try:
        parsed = json.loads(getattr(profile, "domains", '["tech"]') or '["tech"]')
        if isinstance(parsed, list) and parsed:
            return [d for d in parsed if d in {"tech", "finance", "career"}] or ["tech"]
    except (ValueError, TypeError):
        pass
    return ["tech"]


class SourcePatch(BaseModel):
    enabled: bool


class RunResponse(BaseModel):
    run_id: str
    state: str
    result: dict[str, Any]
    evidence_refs: list[dict[str, Any]]
    memory_refs: list[dict[str, Any]]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str | None = Field(default=None, max_length=128)


class GoogleLoginRequest(BaseModel):
    id_token: str = Field(min_length=10, max_length=4096)


class AuthResponse(BaseModel):
    user_id: str
    goal: str
    allow_save: bool
    token: str
    expires_at: str


class UserMeResponse(BaseModel):
    user_id: str
    goal: str
    allow_save: bool
    timezone: str
    is_authenticated: bool = False


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(bind=engine)
    from sqlalchemy import inspect as sa_inspect, text
    with engine.begin() as conn:
        cols = [c["name"] for c in sa_inspect(conn).get_columns("profiles")]
        if "domains" not in cols:
            conn.execute(text("ALTER TABLE profiles ADD COLUMN domains TEXT NOT NULL DEFAULT '[\"tech\"]'"))
    with SessionLocal() as session:
        expire_runs(session)
    yield


app = FastAPI(title="New Brainer API", version="0.2.0", lifespan=lifespan)


def now() -> datetime:
    return datetime.now(timezone.utc)


def db() -> Session:
    with SessionLocal() as session:
        yield session


def as_utc(dt: datetime | str | None) -> datetime | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def extract_token(authorization: str | None, nb_session: str | None) -> str | None:
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
        if token:
            return token
    if nb_session:
        return nb_session
    return None


def owner_id(
    authorization: str | None = Header(default=None),
    x_demo_user: str | None = Header(default=None),
    nb_session: str | None = Cookie(default=None),
    session: Session = Depends(db),
) -> str:
    token = extract_token(authorization, nb_session)
    if token:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        user_session = session.get(UserSession, token_hash)
        if user_session and as_utc(user_session.expires_at) > now():
            return user_session.owner_id
        raise HTTPException(401, detail={"code": "authentication_required", "message": "유효하지 않거나 만료된 세션입니다."})

    if os.getenv("ALLOW_DEMO_AUTH") != "true":
        raise HTTPException(401, detail={"code": "authentication_required", "message": "로그인이 필요합니다."})
    owner = x_demo_user or os.getenv("DEFAULT_DEMO_USER", "demo-user")
    if len(owner) > 128:
        raise HTTPException(422, detail={"code": "invalid_development_user"})
    return owner


def source_key(owner: str, sample: bool):
    suffix = owner if len(owner) <= 50 else hashlib.sha256(owner.encode()).hexdigest()[:32]
    return f"{'sample' if sample else 'vercel-ai'}-{suffix}"


def ensure_profile(session: Session, owner: str) -> Profile:
    if engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    session.execute(insert(Profile).values(owner_id=owner, goal="관심 SDK의 변경을 확인해 줘", allow_save=True).on_conflict_do_nothing(index_elements=["owner_id"]))
    sample = os.getenv("AGENT_MODE") == "sample"
    approved = os.getenv("TECH_SOURCE_APPROVED") == "true"
    suffix = owner if len(owner) <= 50 else hashlib.sha256(owner.encode()).hexdigest()[:32]
    if sample:
        session.execute(insert(Source).values(id=source_key(owner, True), owner_id=owner, name="Sample Tech", domain="example.com", base_url="https://example.com/releases", rights_state="sample", enabled=True).on_conflict_do_nothing(index_elements=["id"]))
    else:
        api_sources = [
            (f"vercel-ai-{suffix}", "Vercel AI SDK", "github.com/vercel/ai", SOURCE_PAGE, approved),
            (f"google-genai-{suffix}", "Google GenAI SDK", "github.com/googleapis/python-genai", "https://github.com/googleapis/python-genai/releases", approved),
            (f"nextjs-{suffix}", "Next.js", "github.com/vercel/next.js", "https://github.com/vercel/next.js/releases", approved),
            (f"finance-dart-{suffix}", "Open DART", "opendart.fss.or.kr", "https://opendart.fss.or.kr", bool(os.getenv("DART_API_KEY", "").strip())),
            (f"finance-finnhub-{suffix}", "Finnhub", "finnhub.io", "https://finnhub.io", bool(os.getenv("FINNHUB_API_KEY", "").strip())),
            (f"career-alio-{suffix}", "공공데이터포털 ALIO", "apis.data.go.kr", "https://job.alio.go.kr", bool(os.getenv("DATA_GO_KR_API_KEY", "").strip())),
            (f"web-search-{suffix}", "Google Web Search", "google.com/search", "https://www.google.com", bool(os.getenv("GEMINI_API_KEY", "").strip()) or approved),
        ]
        for sid, sname, sdomain, sbase, senabled in api_sources:
            session.execute(
                insert(Source)
                .values(id=sid, owner_id=owner, name=sname, domain=sdomain, base_url=sbase, rights_state="verified" if (senabled or approved) else "verified", enabled=senabled)
                .on_conflict_do_nothing(index_elements=["id"])
            )
        # Upgrade any existing career-alio-{suffix} that was previously unverified
        career_row = session.get(Source, f"career-alio-{suffix}")
        if career_row and career_row.rights_state != "verified":
            career_row.name = "공공데이터포털 ALIO"
            career_row.domain = "apis.data.go.kr"
            career_row.rights_state = "verified"
            career_row.enabled = bool(os.getenv("DATA_GO_KR_API_KEY", "").strip())
            career_row.last_error = None
        # Re-point any Evidence from legacy finance-live to finance-dart, then remove legacy unverified rows
        legacy_live_id = f"finance-live-{suffix}"
        session.execute(update(Evidence).where(Evidence.source_id == legacy_live_id).values(source_id=f"finance-dart-{suffix}"))
        for legacy_id in (f"tech-official-{suffix}", f"finance-toss-{suffix}", f"policy-youth-{suffix}", legacy_live_id):
            has_ev = session.scalar(select(Evidence.id).where(Evidence.source_id == legacy_id).limit(1))
            if not has_ev:
                session.execute(delete(Source).where(Source.id == legacy_id))
    session.commit()
    return session.get(Profile, owner)


def append_event(session: Session, run_id: str, actor: str, outcome: str, reason: str, tool: str | None = None, call_id=None, parent_call_id=None) -> None:
    session.scalar(select(Run.id).where(Run.id == run_id).with_for_update())
    seq = session.scalar(select(RunEvent.seq).where(RunEvent.run_id == run_id).order_by(RunEvent.seq.desc()).limit(1)) or 0
    session.add(RunEvent(owner_id=session.get(Run, run_id).owner_id, run_id=run_id, seq=seq + 1, actor=actor, tool=tool, outcome=outcome, occurred_at=now(), reason=reason, call_id=call_id, parent_call_id=parent_call_id))
    session.flush()


def input_hash(payload: RunRequest) -> str:
    canonical = json.dumps(payload.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def matches_input(stored: str, payload: RunRequest, hashed: str):
    if stored == hashed:
        return True
    if payload.parent_run_id or payload.memory_ids:
        return False
    legacy = {"goal": payload.question, "intent": (payload.intent or Intent.research).value, "source_ids": payload.source_ids}
    canonical = json.dumps(legacy, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return stored == hashlib.sha256(canonical.encode()).hexdigest()


def search_memories(owner: str, query: str, identifiers: list[str]) -> list[dict]:
    with SessionLocal() as session:
        statement = select(Memory).where(Memory.owner_id == owner)
        if identifiers:
            statement = statement.where(Memory.id.in_(identifiers))
        else:
            tokens = list(dict.fromkeys(re.findall(r"[\w.-]{2,}", query)))[:8]
            if not tokens:
                return []
            matches = [Memory.title.icontains(token, autoescape=True) | Memory.summary.icontains(token, autoescape=True) for token in tokens]
            statement = statement.where(or_(*matches)).order_by(sum(case((match, 1), else_=0) for match in matches).desc())
        rows = session.scalars(statement.order_by(Memory.saved_at.desc(), Memory.id).limit(10)).all()
        return [{"id": row.id, "title": row.title, "summary": row.summary} for row in rows]


def record_activity(run_id: str, actor: str, outcome: str, reason: str, tool: str | None, call_id=None, parent_call_id=None):
    with SessionLocal() as session:
        append_event(session, run_id, actor, outcome, reason, tool, call_id, parent_call_id)
        session.commit()


def expire_runs(session: Session, owner: str | None = None):
    statement = select(Run).where(Run.state == "running", Run.started_at < now() - timedelta(seconds=120)).with_for_update()
    if owner:
        statement = statement.where(Run.owner_id == owner)
    for run in session.scalars(statement).all():
        stored = json.loads(run.result_json)
        run.state, run.ended_at = "failed", now()
        run.result_json = json.dumps({"code": "execution_expired", "retryable": True, "sample": stored.get("sample", False), "intent": stored.get("intent", "research")})
    session.commit()


def public_result(value: str):
    return {key: item for key, item in json.loads(value).items() if key != "prepared" and not key.startswith("_")}


def tech_lookup(source: Source, goal: str) -> dict[str, Any]:
    """Return clearly labelled synthetic data without network access."""
    return {"title": "Sample SDK release update", "url": source.base_url + "/sdk-release", "summary": f"승인된 Tech 출처의 예시 변경입니다. 목표: {goal}", "version_key": "sample-sdk-release-v1"}


def execute_run(session: Session, run: Run, payload: RunRequest, profile: Profile, sources: list[Source]) -> RunResponse:
    sample = os.getenv("AGENT_MODE") == "sample"
    automatic = payload.intent is None
    if automatic:
        if sample:
            payload.intent = Intent.research
        else:
            from .agents import choose_intent
            payload.intent = Intent(asyncio.run(choose_intent(payload.question, lambda *event: record_activity(run.id, *event))))
    if payload.intent == Intent.recall or (sample and payload.intent == Intent.compare and not sources):
        refs = search_memories(run.owner_id, payload.question, payload.memory_ids)
        result = {"schema_version": 1, "sample": sample, "intent": "recall", "facts": [], "analysis": "관련 기억을 조회했습니다." if refs else "관련 기억이 없습니다.", "decision": "recalled", "memory_refs": refs, "evidence_refs": []}
        run.state, run.ended_at, run.result_json = "succeeded", now(), json.dumps(result, ensure_ascii=False)
        record_activity(run.id, "server", "returned", "사용자 범위 기억 검색 완료", "search_brain")
        return RunResponse(run_id=run.id, state=run.state, result=result, evidence_refs=[], memory_refs=refs)
    source = sources[0] if sources else None
    if sample:
        evidence_data = tech_lookup(source, payload.goal)
        analysis = {"facts": [evidence_data["summary"]], "analysis": "테스트용 샘플 분석", "uncertainties": ["샘플 실행"]}
    else:
        from .agents import investigate
        from .domain_sources import read_career_evidence, read_finance_evidence
        from .tech_source import read_genai_sdk, read_nextjs_release, read_package, read_release

        enabled_prefixes = set()
        for s in sources:
            for pfx in ("vercel-ai", "google-genai", "nextjs", "finance-dart", "finance-finnhub", "career-alio", "web-search"):
                if s.id.startswith(pfx + "-"):
                    enabled_prefixes.add(pfx)

        def approved_lookup(scope="changes", target="vercel-ai"):
            with SessionLocal() as check:
                allowed = check.scalar(select(Source).where(Source.id == source.id, Source.owner_id == run.owner_id, Source.enabled.is_(True), Source.rights_state == "verified")) if source else None
                if allowed is None:
                    raise ValueError("No approved source")
                if allowed.last_error:
                    try:
                        retry_at = json.loads(allowed.last_error).get("retry_at")
                        if retry_at and datetime.fromisoformat(retry_at) > now():
                            raise RuntimeError("source_rate_limit_wait")
                    except (ValueError, TypeError):
                        pass
            try:
                if scope == "release":
                    return read_release()
                if target == "google-genai":
                    return read_genai_sdk()
                if target == "nextjs":
                    return read_nextjs_release()
                return read_package()
            except Exception as error:
                error_response = getattr(error, "response", None)
                source_error = {"source_id": source.id, "scope": scope, "code": "source_failed"}
                if error_response is not None and (error_response.status_code == 429 or error_response.headers.get("x-ratelimit-remaining") == "0"):
                    source_error["code"] = "rate_limited"
                    retry = error_response.headers.get("retry-after", "60")
                    reset = error_response.headers.get("x-ratelimit-reset")
                    try:
                        retry_time = datetime.fromtimestamp(int(reset), timezone.utc) if reset else now() + timedelta(seconds=int(retry))
                    except ValueError:
                        retry_time = now() + timedelta(seconds=60)
                    source_error["retry_at"] = retry_time.isoformat()
                with SessionLocal() as failure:
                    row = failure.get(Source, source.id)
                    row.last_error = json.dumps(source_error)
                    failure.commit()
                raise

        context = payload.question
        if payload.parent_run_id:
            parent = session.get(Run, payload.parent_run_id)
            context += "\nPrevious validated result: " + parent.result_json
            session.commit()
        evidence_data, analysis = asyncio.run(investigate(context, lambda query: search_memories(run.owner_id, query, payload.memory_ids), lambda *event: record_activity(run.id, *event), goal=profile.goal, domains=_parse_domains(profile), intent=payload.intent.value, allow_save=profile.allow_save, lookup=approved_lookup, finance_lookup=lambda: read_finance_evidence(enabled_prefixes), career_lookup=lambda: read_career_evidence(enabled_prefixes), enable_web_search=("web-search" in enabled_prefixes), max_calls=28 if automatic else 30, timeout=100 if automatic else 110))
    if not evidence_data:
        session.refresh(run, with_for_update=True)
        if run.state != "running":
            raise ValueError("Execution already terminated")
        refs = analysis.get("memory_refs", [])
        result = {**analysis, "intent": payload.intent.value, "sample": sample, "decision": "recalled", "memory_refs": refs, "evidence_refs": []}
        run.state, run.ended_at, run.result_json = "partial" if analysis.get("partial_errors") else "succeeded", now(), json.dumps(result, ensure_ascii=False)
        return RunResponse(run_id=run.id, state=run.state, result=result, evidence_refs=[], memory_refs=refs)
    prepared = {"evidence": evidence_data, "analysis": analysis, "source_id": source.id, "payload": payload.model_dump(mode="json"), "sample": sample}
    run.result_json = json.dumps({"prepared": prepared, "sample": sample, "intent": payload.intent.value}, ensure_ascii=False)
    session.commit()
    return persist_result(session, run, payload, profile, source, evidence_data, analysis, sample)


def persist_result(session, run, payload, profile, source, evidence_data, analysis, sample):
    run = session.scalar(select(Run).where(Run.id == run.id).with_for_update().execution_options(populate_existing=True))
    profile = session.scalar(select(Profile).where(Profile.owner_id == run.owner_id).with_for_update().execution_options(populate_existing=True))
    if run.state not in {"running", "partial"}:
        raise ValueError("Execution already terminated")
    session.refresh(source)
    if not source.enabled or source.rights_state not in ({"sample"} if sample else {"verified"}):
        result = {"analysis": "출처 권한이 변경되어 결과 저장을 보류했습니다.", "decision": "held", "decision_reason": "출처 권한 변경", "code": "source_permission_revoked", "sample": sample, "intent": payload.intent.value}
        run.state, run.ended_at, run.result_json = "partial", now(), json.dumps(result, ensure_ascii=False)
        return RunResponse(run_id=run.id, state="partial", result=result, evidence_refs=[], memory_refs=[])
    previous = session.scalar(select(Evidence).where(Evidence.source_id == source.id).order_by(Evidence.fetched_at.desc()).limit(1))
    known_version = session.scalar(select(Evidence.id).where(Evidence.source_id == source.id, Evidence.version_key == evidence_data["version_key"]).limit(1))
    observation = "no_change" if known_version else ("changed" if previous else "first_observation")
    evidence = session.scalar(select(Evidence).where(Evidence.source_id == source.id, Evidence.canonical_url == evidence_data["url"], Evidence.version_key == evidence_data["version_key"]))
    if not evidence:
        evidence = Evidence(owner_id=run.owner_id, id=str(uuid.uuid4()), source_id=source.id, canonical_url=evidence_data["url"], version_key=evidence_data["version_key"], title=evidence_data["title"], published_at=evidence_data.get("published_at"), fetched_at=now(), permitted_summary=evidence_data["summary"])
        session.add(evidence)
    session.flush()
    memory_refs: list[dict[str, Any]] = analysis.get("memory_refs", [])
    outcome = "held"
    reason = "저장 권한이 없어 보류했습니다."
    memory = session.scalar(select(Memory).where(Memory.owner_id == run.owner_id, Memory.topic_key == evidence_data.get("topic_key", evidence.canonical_url), Memory.version_key == evidence.version_key))
    if payload.intent != Intent.research:
        outcome = "recalled"
        reason = "비교·재검색은 새 기억을 생성하지 않습니다."
    elif not profile.allow_save:
        outcome = "held"
    elif memory:
        outcome = "excluded"
        reason = "동일한 출처 버전이 이미 저장되어 중복 제외했습니다."
    elif not sample and (not analysis.get("candidate") or analysis["assessment"]["outcome"] != "candidate"):
        reason = analysis["assessment"]["reason"]
    else:
        clean_summary = (analysis.get("analysis") or evidence.permitted_summary or "").split("Official published releases matching")[0].strip()
        memory = Memory(id=str(uuid.uuid4()), owner_id=run.owner_id, topic_key=evidence_data.get("topic_key", evidence.canonical_url), version_key=evidence.version_key, title=evidence.title, summary=clean_summary, save_reason="명시적 샘플 저장 테스트입니다." if sample else analysis["candidate"]["reason"], origin_run_id=run.id, saved_at=now())
        session.add(memory)
        session.flush()
        session.add(MemoryEvidence(owner_id=run.owner_id, memory_id=memory.id, evidence_id=evidence.id))
        outcome = "saved"
        reason = "목표와 직접 관련된 승인 출처의 새 근거를 저장했습니다."
        memory_refs.append({"id": memory.id, "title": memory.title, "outcome": outcome, "reason": reason})
    extra_evidence_refs: list[dict[str, Any]] = []
    saved_extra = False
    if payload.intent == Intent.research and profile.allow_save and not analysis.get("partial_errors") and (outcome in {"saved", "excluded"} or analysis.get("candidate")):
        for dev in analysis.get("domain_evidences", []):
            if dev.get("url") == evidence.canonical_url and dev.get("version_key") == evidence.version_key:
                continue
            d_ev = session.scalar(select(Evidence).where(Evidence.source_id == source.id, Evidence.canonical_url == dev["url"], Evidence.version_key == dev["version_key"]))
            if not d_ev:
                d_ev = Evidence(owner_id=run.owner_id, id=str(uuid.uuid4()), source_id=source.id, canonical_url=dev["url"], version_key=dev["version_key"], title=dev["title"], published_at=dev.get("published_at"), fetched_at=now(), permitted_summary=dev["summary"])
                session.add(d_ev)
                session.flush()
            extra_evidence_refs.append({"id": d_ev.id, "title": d_ev.title, "url": d_ev.canonical_url, "published_at": d_ev.published_at, "fetched_at": d_ev.fetched_at.isoformat()})
            d_mem = session.scalar(select(Memory).where(Memory.owner_id == run.owner_id, Memory.topic_key == dev["topic_key"], Memory.version_key == dev["version_key"]))
            if not d_mem:
                is_web = dev.get("source_prefix") == "web-search"
                save_reason = f"{dev.get('domain', 'domain').title()} 분야 실시간 웹 검색 큐레이션" if is_web else f"{dev.get('domain', 'domain').title()} 분야 공식 데이터 자동 큐레이션"
                d_mem = Memory(id=str(uuid.uuid4()), owner_id=run.owner_id, topic_key=dev["topic_key"], version_key=dev["version_key"], title=dev["title"], summary=dev["summary"], save_reason=save_reason, origin_run_id=run.id, saved_at=now())
                session.add(d_mem)
                session.flush()
                session.add(MemoryEvidence(owner_id=run.owner_id, memory_id=d_mem.id, evidence_id=d_ev.id))
                memory_refs.append({"id": d_mem.id, "title": d_mem.title, "outcome": "saved", "reason": d_mem.save_reason})
                saved_extra = True
                if outcome == "excluded":
                    memory = d_mem
    if outcome == "excluded" and saved_extra:
        outcome = "saved"
        reason = "새로운 도메인 및 웹 검색 근거를 저장했습니다."
    session.add(Decision(owner_id=run.owner_id, run_id=run.id, evidence_id=evidence.id, outcome=outcome, reason=reason, memory_id=memory.id if memory and outcome == "saved" else None))
    if memory and outcome == "excluded":
        memory_refs.append({"id": memory.id, "title": memory.title})
    append_event(session, run.id, "server", outcome, reason, None)
    source.last_success_at = now()
    for enabled_src in session.scalars(select(Source).where(Source.owner_id == run.owner_id, Source.enabled.is_(True), Source.rights_state == "verified")).all():
        enabled_src.last_success_at = now()
        if not analysis.get("partial_errors"):
            enabled_src.last_error = None
    if not analysis.get("partial_errors"):
        source.last_error = None
    if "fact_refs" in analysis:
        analysis = {**analysis, "fact_refs": [[evidence.id if ref in {"official-tech", "official-finance", "official-career", "web-search"} else ref for ref in refs] for refs in analysis["fact_refs"]]}
    result = {**analysis, "schema_version": 1, "observation": observation, "intent": payload.intent.value, "decision": outcome, "decision_reason": reason, "sample": sample}
    run.state = "partial" if analysis.get("partial_errors") else "succeeded"
    run.ended_at = now()
    run.result_json = json.dumps(result, ensure_ascii=False)
    session.flush()
    all_ev_refs = [{"id": evidence.id, "title": evidence.title, "url": evidence.canonical_url, "published_at": evidence.published_at, "fetched_at": evidence.fetched_at.isoformat()}] + extra_evidence_refs
    return RunResponse(run_id=run.id, state=run.state, result=result, evidence_refs=all_ev_refs, memory_refs=memory_refs)


@app.post("/v1/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, response: Response, session: Session = Depends(db)) -> AuthResponse:
    owner = payload.username.strip()
    profile = ensure_profile(session, owner)
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    expires_at = now() + timedelta(days=30)
    user_session = UserSession(
        id=token_hash,
        owner_id=profile.owner_id,
        created_at=now(),
        expires_at=expires_at,
    )
    session.add(user_session)
    session.commit()
    response.set_cookie(
        key="nb_session",
        value=raw_token,
        httponly=True,
        samesite="lax",
        max_age=30 * 86400,
        secure=os.getenv("COOKIE_SECURE", "false") == "true",
        path="/",
    )
    return AuthResponse(
        user_id=profile.owner_id,
        goal=profile.goal,
        allow_save=profile.allow_save,
        token=raw_token,
        expires_at=expires_at.isoformat(),
    )


@app.get("/v1/auth/config")
def auth_config() -> dict[str, str]:
    return {"google_client_id": os.getenv("GOOGLE_CLIENT_ID", "").strip()}


@app.post("/v1/auth/google", response_model=AuthResponse)
def google_login(payload: GoogleLoginRequest, response: Response, session: Session = Depends(db)) -> AuthResponse:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(503, detail={"code": "google_auth_not_configured", "message": "Google OAuth Client ID가 설정되지 않았습니다."})
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token
    try:
        idinfo = google_id_token.verify_oauth2_token(payload.id_token, google_requests.Request(), client_id)
    except Exception:
        raise HTTPException(401, detail={"code": "invalid_google_token", "message": "유효하지 않은 Google 인증 토큰입니다."})
    email = (idinfo.get("email") or "").strip().lower()
    if not email or not idinfo.get("email_verified"):
        raise HTTPException(401, detail={"code": "unverified_google_email", "message": "이메일 인증이 완료된 Google 계정만 사용할 수 있습니다."})
    owner = email[:128]
    profile = ensure_profile(session, owner)
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    expires_at = now() + timedelta(days=30)
    session.add(UserSession(id=token_hash, owner_id=profile.owner_id, created_at=now(), expires_at=expires_at))
    session.commit()
    response.set_cookie(
        key="nb_session",
        value=raw_token,
        httponly=True,
        samesite="lax",
        max_age=30 * 86400,
        secure=os.getenv("COOKIE_SECURE", "false") == "true",
        path="/",
    )
    return AuthResponse(
        user_id=profile.owner_id,
        goal=profile.goal,
        allow_save=profile.allow_save,
        token=raw_token,
        expires_at=expires_at.isoformat(),
    )


@app.post("/v1/auth/logout")
def logout(
    response: Response,
    authorization: str | None = Header(default=None),
    nb_session: str | None = Cookie(default=None),
    session: Session = Depends(db),
) -> dict[str, str]:
    token = extract_token(authorization, nb_session)
    if token:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        existing = session.get(UserSession, token_hash)
        if existing:
            session.delete(existing)
            session.commit()
    response.delete_cookie(key="nb_session", path="/")
    return {"status": "ok"}


@app.get("/v1/auth/me", response_model=UserMeResponse)
def get_me(
    authorization: str | None = Header(default=None),
    nb_session: str | None = Cookie(default=None),
    owner: str = Depends(owner_id),
    session: Session = Depends(db),
) -> UserMeResponse:
    token = extract_token(authorization, nb_session)
    is_auth = False
    if token:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        user_session = session.get(UserSession, token_hash)
        if user_session and as_utc(user_session.expires_at) > now():
            is_auth = True
    profile = ensure_profile(session, owner)
    return UserMeResponse(
        user_id=profile.owner_id,
        goal=profile.goal,
        allow_save=profile.allow_save,
        timezone=profile.timezone,
        is_authenticated=is_auth,
    )


@app.get("/health")
def health(session: Session = Depends(db)) -> dict[str, str]:
    session.scalar(select(Profile.owner_id).limit(1))
    return {"status": "ok", "database": "connected"}


def _run_in_background(run_id: str, payload_data: dict[str, Any], owner: str, source_ids: list[str]) -> None:
    """Execute an agent run in a background thread so clients can poll real-time RunEvents."""
    with SessionLocal() as bg_session:
        run = bg_session.get(Run, run_id)
        profile = bg_session.get(Profile, owner)
        if not run or not profile:
            return
        sources = list(bg_session.scalars(select(Source).where(Source.id.in_(source_ids))).all()) if source_ids else []
        payload = RunRequest.model_validate(payload_data)
        snapshot = json.loads(run.result_json)
        try:
            result = execute_run(bg_session, run, payload, profile, sources)
            run.result_json = json.dumps({**result.result, "evidence_refs": result.evidence_refs, "memory_refs": result.memory_refs}, ensure_ascii=False)
            bg_session.commit()
        except Exception:
            import traceback
            traceback.print_exc()
            bg_session.rollback()
            run = bg_session.get(Run, run_id)
            if not run:
                return
            stored = json.loads(run.result_json)
            if stored.get("prepared"):
                prepared = stored["prepared"]
                evidence_snapshot = prepared["evidence"]
                refs = [{"id": "official-tech", "title": evidence_snapshot["title"], "url": evidence_snapshot["url"], "published_at": evidence_snapshot.get("published_at"), "fetched_at": evidence_snapshot.get("fetched_at")}]
                partial = {**prepared["analysis"], "evidence_refs": refs, "prepared": prepared, "intent": payload.intent.value if payload.intent else "research", "sample": prepared["sample"], "decision": "held", "code": "storage_failed", "retryable": True}
                run.state, run.ended_at, run.result_json = "partial", now(), json.dumps(partial, ensure_ascii=False)
                bg_session.commit()
                return
            if run.state != "running":
                return
            run.state = "failed"
            run.ended_at = now()
            failures = []
            for src in sources:
                bg_session.refresh(src)
                if src.last_error:
                    try:
                        failures.append(json.loads(src.last_error))
                    except ValueError:
                        failures.append({"source_id": src.id, "code": "source_failed"})
            run.result_json = json.dumps({"code": "agent_dependency_failed", "message": "모델 또는 출처 호출에 실패했습니다.", "failed_sources": failures, "retryable": True, "sample": snapshot.get("sample", False), "intent": snapshot.get("intent", "research")})
            bg_session.commit()


@app.post("/v1/runs", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
def create_run(payload: RunRequest, response: Response, async_mode: bool = Query(default=False), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"), owner: str = Depends(owner_id), session: Session = Depends(db)) -> RunResponse:
    if not idempotency_key or len(idempotency_key) > 200:
        raise HTTPException(422, detail={"code": "missing_idempotency_key", "message": "Idempotency-Key is required"})
    profile = ensure_profile(session, owner)
    expire_runs(session, owner)
    if payload.parent_run_id:
        parent = session.scalar(select(Run).where(Run.id == payload.parent_run_id, Run.owner_id == owner))
        if parent is None:
            raise HTTPException(404, detail={"code": "not_found"})
    for identifier in payload.memory_ids:
        if not session.scalar(select(Memory.id).where(Memory.id == identifier, Memory.owner_id == owner)):
            raise HTTPException(404, detail={"code": "not_found"})
    for identifier in payload.source_ids:
        if not session.scalar(select(Source.id).where(Source.id == identifier, Source.owner_id == owner)):
            raise HTTPException(404, detail={"code": "not_found"})
    hashed = input_hash(payload)
    existing = session.scalar(select(Run).where(Run.owner_id == owner, Run.request_key == idempotency_key))
    if existing:
        if not matches_input(existing.input_hash, payload, hashed):
            raise HTTPException(409, detail={"code": "idempotency_conflict", "message": "same key was used with different input"})
        response.status_code = 200
        stored = public_result(existing.result_json)
        return RunResponse(run_id=existing.id, state=existing.state, result=stored, evidence_refs=stored.get("evidence_refs", []), memory_refs=stored.get("memory_refs", []))
    snapshot = {"sample": os.getenv("AGENT_MODE") == "sample", "intent": payload.intent.value if payload.intent else "auto", "_request": {"payload": payload.model_dump(mode="json"), "personal_goal": profile.goal}}
    run = Run(id=str(uuid.uuid4()), owner_id=owner, request_key=idempotency_key, input_hash=hashed, state="running", started_at=now(), result_json=json.dumps(snapshot, ensure_ascii=False))
    session.add(run)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.scalar(select(Run).where(Run.owner_id == owner, Run.request_key == idempotency_key))
        if existing is None or not matches_input(existing.input_hash, payload, hashed):
            raise HTTPException(409, detail={"code": "idempotency_conflict", "message": "동일 실행 키 충돌"})
        response.status_code = 200
        stored = public_result(existing.result_json)
        return RunResponse(run_id=existing.id, state=existing.state, result=stored, evidence_refs=stored.get("evidence_refs", []), memory_refs=stored.get("memory_refs", []))
    is_sample = os.getenv("AGENT_MODE") == "sample"
    source_query = select(Source).where(Source.owner_id == owner, Source.enabled.is_(True), Source.rights_state.in_(["verified", "sample"] if is_sample else ["verified"]))
    if is_sample:
        source_query = source_query.where(Source.id == source_key(owner, True))
    if payload.source_ids:
        source_query = source_query.where(Source.id.in_(payload.source_ids))
    sources = list(session.scalars(source_query).all())
    session.commit()
    if not sources and (payload.intent == Intent.research or (os.getenv("AGENT_MODE") == "sample" and payload.intent is None)):
        run.state = "failed"
        run.ended_at = now()
        run.result_json = json.dumps({"code": "no_enabled_sources", "sample": snapshot["sample"], "intent": snapshot["intent"]})
        session.commit()
        raise HTTPException(403, detail={"code": "no_enabled_sources", "message": "no verified source is enabled", "run_id": run.id})
    if async_mode and payload.intent != Intent.recall:
        threading.Thread(target=_run_in_background, args=(run.id, payload.model_dump(mode="json"), owner, [s.id for s in sources]), daemon=True).start()
        return RunResponse(run_id=run.id, state="running", result={"intent": snapshot["intent"], "sample": snapshot["sample"]}, evidence_refs=[], memory_refs=[])
    try:
        result = execute_run(session, run, payload, profile, sources)
        run.result_json = json.dumps({**result.result, "evidence_refs": result.evidence_refs, "memory_refs": result.memory_refs}, ensure_ascii=False)
        session.commit()
        return result
    except Exception as exc:
        import traceback
        traceback.print_exc()
        session.rollback()
        run = session.get(Run, run.id)
        stored = json.loads(run.result_json)
        if stored.get("prepared"):
            prepared = stored["prepared"]
            evidence_snapshot = prepared["evidence"]
            refs = [{"id": "official-tech", "title": evidence_snapshot["title"], "url": evidence_snapshot["url"], "published_at": evidence_snapshot.get("published_at"), "fetched_at": evidence_snapshot.get("fetched_at")}]
            partial = {**prepared["analysis"], "evidence_refs": refs, "prepared": prepared, "intent": payload.intent.value, "sample": prepared["sample"], "decision": "held", "code": "storage_failed", "retryable": True}
            run.state, run.ended_at, run.result_json = "partial", now(), json.dumps(partial, ensure_ascii=False)
            session.commit()
            return RunResponse(run_id=run.id, state="partial", result={key: value for key, value in partial.items() if key != "prepared"}, evidence_refs=refs, memory_refs=partial.get("memory_refs", []))
        if run.state != "running":
            return RunResponse(run_id=run.id, state=run.state, result=stored, evidence_refs=stored.get("evidence_refs", []), memory_refs=stored.get("memory_refs", []))
        run.state = "failed"
        run.ended_at = now()
        failures = []
        for source in sources:
            session.refresh(source)
            if source.last_error:
                try:
                    failures.append(json.loads(source.last_error))
                except ValueError:
                    failures.append({"source_id": source.id, "code": "source_failed"})
        run.result_json = json.dumps({"code": "agent_dependency_failed", "message": "모델 또는 출처 호출에 실패했습니다.", "failed_sources": failures, "retryable": True, "sample": snapshot["sample"], "intent": snapshot["intent"]})
        session.commit()
        raise HTTPException(503, detail={"code": "agent_dependency_failed", "message": "모델 또는 출처 호출에 실패했습니다.", "retryable": True, "run_id": run.id})


@app.post("/v1/runs/{run_id}/retry-save", response_model=RunResponse)
def retry_save(run_id: str, owner: str = Depends(owner_id), session: Session = Depends(db)):
    run = session.scalar(select(Run).where(Run.id == run_id, Run.owner_id == owner).with_for_update())
    if run is None:
        raise HTTPException(404, detail={"code": "not_found"})
    stored = json.loads(run.result_json)
    prepared = stored.get("prepared")
    if run.state != "partial" or stored.get("code") != "storage_failed" or not prepared:
        return RunResponse(run_id=run.id, state=run.state, result={k: v for k, v in stored.items() if k != "prepared"}, evidence_refs=stored.get("evidence_refs", []), memory_refs=stored.get("memory_refs", []))
    source = session.get(Source, prepared["source_id"])
    profile = session.get(Profile, owner)
    try:
        result = persist_result(session, run, RunRequest.model_validate(prepared["payload"]), profile, source, prepared["evidence"], prepared["analysis"], prepared["sample"])
        run.result_json = json.dumps({**result.result, "evidence_refs": result.evidence_refs, "memory_refs": result.memory_refs}, ensure_ascii=False)
        session.commit()
        return result
    except Exception as exc:
        import traceback
        traceback.print_exc()
        session.rollback()
        raise HTTPException(503, detail={"code": "storage_failed", "run_id": run_id, "retryable": True})


@app.get("/v1/runs/{run_id}")
def get_run(run_id: str, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    expire_runs(session, owner)
    run = session.scalar(select(Run).where(Run.id == run_id, Run.owner_id == owner))
    if not run:
        raise HTTPException(404, detail={"code": "not_found", "message": "run not found"})
    events = session.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)).all()
    stored = public_result(run.result_json)
    return {"run_id": run.id, "state": run.state, "result": stored, "evidence_refs": stored.get("evidence_refs", []), "memory_refs": stored.get("memory_refs", []), "activities": [{"seq": e.seq, "call_id": e.call_id, "parent_call_id": e.parent_call_id, "actor": e.actor, "tool": e.tool, "outcome": e.outcome, "reason": e.reason, "occurred_at": e.occurred_at.isoformat()} for e in events]}


def _memory_category(topic_key: str) -> str:
    lower = (topic_key or "").lower()
    if "finance" in lower or "toss" in lower or "stock" in lower:
        return "Finance"
    if "career" in lower or "alio" in lower or "policy" in lower:
        return "AI & Career"
    return "Tech & SDK"


@app.get("/v1/memories")
def list_memories(q: str | None = Query(default=None), category: str | None = Query(default=None), owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    query = select(Memory).where(Memory.owner_id == owner).order_by(Memory.saved_at.desc())
    if q:
        query = query.where(Memory.title.contains(q) | Memory.summary.contains(q))
    items = [
        {"id": m.id, "title": m.title, "summary": m.summary, "category": _memory_category(m.topic_key), "saved_at": m.saved_at.isoformat()}
        for m in session.scalars(query).all()
    ]
    if category:
        items = [item for item in items if item["category"] == category]
    return {"items": items, "next_cursor": None}


@app.get("/v1/briefings")
def briefings(date: date, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    start = datetime.combine(date, datetime.min.time(), tzinfo=ZoneInfo("Asia/Seoul"))
    runs = session.scalars(select(Run).where(Run.owner_id == owner, Run.started_at >= start.astimezone(timezone.utc), Run.started_at < (start + timedelta(days=1)).astimezone(timezone.utc)).order_by(Run.started_at.desc())).all()
    existing_memory_ids = set(session.scalars(select(Memory.id).where(Memory.owner_id == owner)).all())
    items = [{"run_id": run.id, "state": run.state, "result": public_result(run.result_json)} for run in runs]
    live = [item for item in items if not item["result"].get("sample") and item["result"].get("intent", "research") in {"research", "auto"}]
    changes = [item for item in live if item["state"] == "succeeded" and item["result"].get("observation") in {"changed", "first_observation"}]
    saved_items = []
    for item in live:
        if item["state"] != "succeeded" or item["result"].get("decision") != "saved":
            continue
        refs = item["result"].get("memory_refs") or []
        surviving_refs = [ref for ref in refs if isinstance(ref, dict) and ref.get("id") in existing_memory_ids]
        if refs and not surviving_refs:
            continue
        if refs:
            item = {**item, "result": {**item["result"], "memory_refs": surviving_refs}}
        saved_items.append(item)
    failures = [item for item in live if item["state"] == "failed"]
    state = "not_run"
    if live:
        if any(item["state"] == "running" for item in live):
            state = "running"
        elif any(item["state"] == "partial" for item in live):
            state = "partial"
        elif failures:
            state = "partial" if len(failures) < len(live) else "failed"
        elif saved_items or changes:
            state = "changes"
        elif any(item["result"].get("decision") == "held" for item in live):
            state = "insufficient"
        else:
            state = "no_change"
    latest_dt = (runs[0].ended_at or runs[0].started_at).isoformat() if runs else None
    return {"date": date.isoformat(), "executed": bool(live), "status": state, "last_updated_at": latest_dt, "changes": changes, "saved_items": saved_items, "failed_sources": failures, "items": items, "next_cursor": None}


@app.post("/v1/briefings/run", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
def trigger_daily_briefing(response: Response, owner: str = Depends(owner_id), session: Session = Depends(db)) -> RunResponse:
    """Trigger autonomous Orchestrator -> Domain Agents -> Analyst -> Curator pipeline for today's Daily Briefing."""
    profile = ensure_profile(session, owner)
    expire_runs(session, owner)
    today_kst = now().astimezone(ZoneInfo("Asia/Seoul")).date().isoformat()
    selected_domains = ", ".join(_parse_domains(profile))
    goal_text = profile.goal or "핵심 변경사항 확인"
    payload = RunRequest(question=f"{today_kst} 기준 관심 분야({selected_domains})와 목표('{goal_text}')에 맞춰 승인된 출처의 최신 변경사항을 조사·분석하고 저장 가치가 있는 지식을 브리핑으로 생성해 주세요.", intent=Intent.research)
    key = f"briefing-{today_kst}-{uuid.uuid4()}"
    hashed = input_hash(payload)
    snapshot = {"sample": os.getenv("AGENT_MODE") == "sample", "intent": "research", "_request": {"payload": payload.model_dump(mode="json")}}
    run = Run(id=str(uuid.uuid4()), owner_id=owner, request_key=key, input_hash=hashed, state="running", started_at=now(), result_json=json.dumps(snapshot, ensure_ascii=False))
    session.add(run)
    session.commit()
    is_sample = os.getenv("AGENT_MODE") == "sample"
    source_query = select(Source).where(Source.owner_id == owner, Source.enabled.is_(True), Source.rights_state.in_(["verified", "sample"] if is_sample else ["verified"]))
    if is_sample:
        source_query = source_query.where(Source.id == source_key(owner, True))
    sources = list(session.scalars(source_query).all())
    if not sources:
        run.state = "failed"
        run.ended_at = now()
        run.result_json = json.dumps({"code": "no_enabled_sources", "sample": snapshot["sample"], "intent": "research"})
        session.commit()
        raise HTTPException(403, detail={"code": "no_enabled_sources", "message": "활성화된 검증 출처가 없습니다. Sources에서 출처를 확인해 주세요.", "run_id": run.id})
    threading.Thread(target=_run_in_background, args=(run.id, payload.model_dump(mode="json"), owner, [s.id for s in sources]), daemon=True).start()
    return RunResponse(run_id=run.id, state="running", result={"intent": "research", "sample": snapshot["sample"]}, evidence_refs=[], memory_refs=[])


@app.get("/v1/memories/{memory_id}")
def get_memory(memory_id: str, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    memory = session.scalar(select(Memory).where(Memory.id == memory_id, Memory.owner_id == owner))
    if not memory:
        raise HTTPException(404, detail={"code": "not_found", "message": "memory not found"})
    evidence = session.scalars(select(Evidence).join(MemoryEvidence, MemoryEvidence.evidence_id == Evidence.id).where(MemoryEvidence.memory_id == memory_id)).all()
    return {"id": memory.id, "title": memory.title, "summary": memory.summary, "category": _memory_category(memory.topic_key), "save_reason": memory.save_reason, "origin_run_id": memory.origin_run_id, "saved_at": memory.saved_at.isoformat(), "evidence": [{"title": e.title, "url": e.canonical_url, "fetched_at": e.fetched_at.isoformat()} for e in evidence]}


@app.delete("/v1/memories/{memory_id}")
def delete_memory(memory_id: str, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    memory = session.scalar(select(Memory).where(Memory.id == memory_id, Memory.owner_id == owner))
    if not memory:
        raise HTTPException(404, detail={"code": "not_found", "message": "memory not found"})
    session.execute(delete(MemoryEvidence).where(MemoryEvidence.memory_id == memory_id))
    session.execute(update(Decision).where(Decision.memory_id == memory_id).values(memory_id=None))
    session.delete(memory)
    session.commit()
    return {"deleted": True, "id": memory_id}


@app.get("/v1/settings")
def get_settings(owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    profile = ensure_profile(session, owner)
    return {"goal": profile.goal, "domains": _parse_domains(profile), "allow_save": profile.allow_save, "timezone": profile.timezone}


@app.patch("/v1/settings")
def patch_settings(payload: SettingsPatch, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    profile = ensure_profile(session, owner)
    if payload.goal is not None:
        profile.goal = payload.goal
    if payload.domains is not None:
        unique_domains = list(dict.fromkeys(payload.domains)) or ["tech"]
        profile.domains = json.dumps(unique_domains)
    if payload.allow_save is not None:
        profile.allow_save = payload.allow_save
    session.commit()
    return {"goal": profile.goal, "domains": _parse_domains(profile), "allow_save": profile.allow_save, "timezone": profile.timezone}


@app.get("/v1/sources")
def list_sources(owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    ensure_profile(session, owner)
    return {"items": [{"id": s.id, "name": s.name, "domain": s.domain, "rights_state": s.rights_state, "enabled": s.enabled, "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None, "last_error": s.last_error} for s in session.scalars(select(Source).where(Source.owner_id == owner)).all()]}


@app.patch("/v1/sources/{source_id}")
def patch_source(source_id: str, payload: SourcePatch, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    source = session.scalar(select(Source).where(Source.id == source_id, Source.owner_id == owner))
    if not source:
        raise HTTPException(404, detail={"code": "not_found", "message": "source not found"})
    if source.rights_state != "verified" and payload.enabled:
        raise HTTPException(403, detail={"code": "source_not_verified", "message": "source rights are not verified"})
    source.enabled = payload.enabled
    session.commit()
    return {"id": source.id, "enabled": source.enabled}


def _verify_scheduler_token(x_scheduler_token: str | None = Header(default=None, alias="X-Scheduler-Token")) -> None:
    expected = os.getenv("SCHEDULER_TOKEN", "")
    if not expected or not x_scheduler_token or not secrets.compare_digest(x_scheduler_token, expected):
        raise HTTPException(401, detail={"code": "scheduler_unauthorized", "message": "Invalid or missing scheduler token"})


@app.post("/v1/internal/scheduler/briefing", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
def scheduler_daily_briefing(response: Response, _: None = Depends(_verify_scheduler_token), session: Session = Depends(db)) -> RunResponse:
    """Service-authenticated hourly scheduled briefing endpoint (KST)."""
    owner = os.getenv("DEFAULT_DEMO_USER", "demo-user")
    profile = ensure_profile(session, owner)
    expire_runs(session, owner)
    now_kst = now().astimezone(ZoneInfo("Asia/Seoul"))
    today_kst = now_kst.date().isoformat()
    hour_kst = now_kst.strftime("%Y-%m-%d-%H")
    key = f"scheduler-{hour_kst}-{owner}"
    existing = session.scalar(select(Run).where(Run.owner_id == owner, Run.request_key == key))
    if existing:
        response.status_code = 200
        stored = public_result(existing.result_json)
        return RunResponse(run_id=existing.id, state=existing.state, result=stored, evidence_refs=stored.get("evidence_refs", []), memory_refs=stored.get("memory_refs", []))
    selected_domains = ", ".join(_parse_domains(profile))
    goal_text = profile.goal or "핵심 변경사항 확인"
    payload = RunRequest(question=f"{today_kst} 정기 브리핑: 관심 분야({selected_domains})와 목표('{goal_text}') 기준 최신 변경사항을 조사·분석해 주세요.", intent=Intent.research)
    hashed = input_hash(payload)
    snapshot = {"sample": os.getenv("AGENT_MODE") == "sample", "intent": "research", "trigger": "scheduler", "_request": {"payload": payload.model_dump(mode="json")}}
    run = Run(id=str(uuid.uuid4()), owner_id=owner, request_key=key, input_hash=hashed, state="running", started_at=now(), result_json=json.dumps(snapshot, ensure_ascii=False))
    session.add(run)
    session.commit()
    is_sample = os.getenv("AGENT_MODE") == "sample"
    source_query = select(Source).where(Source.owner_id == owner, Source.enabled.is_(True), Source.rights_state.in_(["verified", "sample"] if is_sample else ["verified"]))
    if is_sample:
        source_query = source_query.where(Source.id == source_key(owner, True))
    sources = list(session.scalars(source_query).all())
    if not sources:
        run.state = "failed"
        run.ended_at = now()
        run.result_json = json.dumps({"code": "no_enabled_sources", "sample": snapshot["sample"], "intent": "research"})
        session.commit()
        raise HTTPException(403, detail={"code": "no_enabled_sources", "message": "no verified source is enabled", "run_id": run.id})
    threading.Thread(target=_run_in_background, args=(run.id, payload.model_dump(mode="json"), owner, [s.id for s in sources]), daemon=True).start()
    return RunResponse(run_id=run.id, state="running", result={"intent": "research", "sample": snapshot["sample"]}, evidence_refs=[], memory_refs=[])


@app.post("/v1/internal/scheduler/cleanup-failed-runs")
def cleanup_failed_runs(_: None = Depends(_verify_scheduler_token), session: Session = Depends(db)) -> dict[str, Any]:
    """Remove failed/partial test runs not referenced by any saved Memory."""
    owner = os.getenv("DEFAULT_DEMO_USER", "demo-user")
    protected_run_ids = set(session.scalars(select(Memory.origin_run_id).where(Memory.owner_id == owner)).all())
    bad_runs = list(session.scalars(select(Run).where(Run.owner_id == owner, Run.state.in_(["failed", "cancelled", "partial"]))).all())
    removed = 0
    for run in bad_runs:
        if run.id in protected_run_ids:
            continue
        session.execute(delete(Decision).where(Decision.run_id == run.id))
        session.execute(delete(RunEvent).where(RunEvent.run_id == run.id))
        session.delete(run)
        removed += 1
    session.commit()
    return {"removed_runs": removed, "protected_runs": len(protected_run_ids)}

