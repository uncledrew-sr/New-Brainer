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
import uuid
import asyncio
import threading
import re
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from enum import Enum
from typing import Any

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.exc import IntegrityError
from .tech_source import SOURCE_PAGE, GOOGLE_GENAI_PAGE, read_google_genai_release
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, case, or_
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session


from .models import Base, Profile, Source, Evidence, Run, RunEvent, Memory, MemoryEvidence, Decision, UserSession, engine, SessionLocal

try:
    from google.oauth2 import id_token
    from google.auth.transport import requests as google_requests
except ImportError:
    id_token = None
    google_requests = None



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
    async_mode: bool = False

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
    allow_save: bool | None = None


class CreateMemoryRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    summary: str = Field(min_length=1, max_length=10000)
    save_reason: str | None = Field(default="사용자 직접 저장", max_length=1000)
    source_url: str | None = Field(default=None, max_length=2000)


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


class SignupRequest(BaseModel):
    username: str = Field(min_length=2, max_length=128)
    email: str | None = Field(default=None, max_length=256)
    password: str | None = Field(default=None, max_length=128)
    name: str | None = Field(default=None, max_length=128)


class GoogleAuthRequest(BaseModel):
    credential: str | None = Field(default=None, max_length=4096)
    email: str | None = Field(default=None, max_length=256)
    name: str | None = Field(default=None, max_length=128)
    sub: str | None = Field(default=None, max_length=256)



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


def source_key(owner: str, prefix_or_sample: bool | str = False):
    suffix = owner if len(owner) <= 50 else hashlib.sha256(owner.encode()).hexdigest()[:32]
    if isinstance(prefix_or_sample, bool):
        prefix = "sample" if prefix_or_sample else "vercel-ai"
    else:
        prefix = prefix_or_sample
    return f"{prefix}-{suffix}"


def ensure_profile(session: Session, owner: str) -> Profile:
    if engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    session.execute(insert(Profile).values(owner_id=owner, goal="", allow_save=True).on_conflict_do_nothing(index_elements=["owner_id"]))
    sample = os.getenv("AGENT_MODE") == "sample"
    approved = os.getenv("TECH_SOURCE_APPROVED") == "true"

    sources_to_seed = [
        # 1. Vercel AI SDK (Tech - verified)
        {
            "id": source_key(owner, "sample" if sample else "vercel-ai"),
            "owner_id": owner,
            "name": "Sample Tech" if sample else "Vercel AI SDK official repository",
            "domain": "example.com" if sample else "github.com",
            "base_url": "https://example.com/releases" if sample else SOURCE_PAGE,
            "rights_state": "sample" if sample else ("verified" if approved else "unverified"),
            "enabled": sample or approved,
            "last_error": None
        },
        # 2. Google GenAI SDK (Tech - verified)
        {
            "id": source_key(owner, "google-genai"),
            "owner_id": owner,
            "name": "Google GenAI SDK official repository",
            "domain": "github.com",
            "base_url": GOOGLE_GENAI_PAGE,
            "rights_state": "sample" if sample else ("verified" if approved else "unverified"),
            "enabled": sample or approved,
            "last_error": None
        },
        # 3. ALIO 공공채용 (Career - unverified)
        {
            "id": source_key(owner, "career-alio"),
            "owner_id": owner,
            "name": "고용24 · ALIO 공공채용",
            "domain": "work24.go.kr · alio.go.kr",
            "base_url": "https://www.alio.go.kr",
            "rights_state": "unverified",
            "enabled": False,
            "last_error": "공식 공공데이터 접근 및 이용권 검토 후 활성화됩니다."
        },
        # 4. 온통청년 청년정책 (Policy - unverified)
        {
            "id": source_key(owner, "policy-youth"),
            "owner_id": owner,
            "name": "정부24 · 온통청년 청년정책",
            "domain": "youthcenter.go.kr · gov.kr",
            "base_url": "https://www.youthcenter.go.kr",
            "rights_state": "unverified",
            "enabled": False,
            "last_error": "공식 청년정책 제공 조건 및 이용권 검토 후 활성화됩니다."
        },
        # 5. 토스증권 (Finance - unverified)
        {
            "id": source_key(owner, "finance-toss"),
            "owner_id": owner,
            "name": "Toss Securities (토스증권)",
            "domain": "tossinvest.com",
            "base_url": "https://tossinvest.com",
            "rights_state": "unverified",
            "enabled": False,
            "last_error": "토스증권 읽기 전용 API 권한 및 이용 목적 승인 후 활성화됩니다."
        }
    ]

    for item in sources_to_seed:
        session.execute(insert(Source).values(**item).on_conflict_do_nothing(index_elements=["id"]))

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
    run_check = session.scalar(select(Run.state).where(Run.id == run.id))
    if run_check == "cancelled":
        raise ValueError("Execution already cancelled")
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
    if len(sources) > 1:
        q_lower = payload.question.lower()
        if any(term in q_lower for term in ["google", "genai", "python-genai", "gemini"]):
            for s in sources:
                if "google-genai" in s.id:
                    source = s
                    break
        elif any(term in q_lower for term in ["vercel", "ai sdk", "next"]):
            for s in sources:
                if "vercel-ai" in s.id or "sample" in s.id:
                    source = s
                    break
    if sample:
        evidence_data = tech_lookup(source, payload.goal)
        analysis = {"facts": [evidence_data["summary"]], "analysis": "테스트용 샘플 분석", "uncertainties": ["샘플 실행"]}
    else:
        from .agents import investigate
        from .tech_source import read_package, read_release

        def approved_lookup(scope="changes"):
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
                if source and "google-genai" in source.id:
                    return read_google_genai_release()
                return read_release() if scope == "release" else read_package()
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
        evidence_data, analysis = asyncio.run(investigate(context, lambda query: search_memories(run.owner_id, query, payload.memory_ids), lambda *event: record_activity(run.id, *event), intent=payload.intent.value, allow_save=profile.allow_save, lookup=approved_lookup, max_calls=11 if automatic else 12, timeout=80 if automatic else 90))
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
    if run.state == "cancelled":
        raise ValueError("Execution already cancelled")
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
        memory = Memory(id=str(uuid.uuid4()), owner_id=run.owner_id, topic_key=evidence_data.get("topic_key", evidence.canonical_url), version_key=evidence.version_key, title=evidence.title, summary=evidence.permitted_summary, save_reason="명시적 샘플 저장 테스트입니다." if sample else analysis["candidate"]["reason"], origin_run_id=run.id, saved_at=now())
        session.add(memory)
        session.flush()
        session.add(MemoryEvidence(owner_id=run.owner_id, memory_id=memory.id, evidence_id=evidence.id))
        outcome = "saved"
        reason = "목표와 직접 관련된 승인 출처의 새 근거를 저장했습니다."
        memory_refs.append({"id": memory.id, "title": memory.title, "outcome": outcome, "reason": reason})
    session.add(Decision(owner_id=run.owner_id, run_id=run.id, evidence_id=evidence.id, outcome=outcome, reason=reason, memory_id=memory.id if memory and outcome == "saved" else None))
    if memory and outcome == "excluded":
        memory_refs.append({"id": memory.id, "title": memory.title})
    append_event(session, run.id, "server", outcome, reason, None)
    source.last_success_at = now()
    if not analysis.get("partial_errors"):
        source.last_error = None
    if "fact_refs" in analysis:
        analysis = {**analysis, "fact_refs": [[evidence.id if ref == "official-tech" else ref for ref in refs] for refs in analysis["fact_refs"]]}
    result = {**analysis, "schema_version": 1, "observation": observation, "intent": payload.intent.value, "decision": outcome, "decision_reason": reason, "sample": sample}
    run.state = "partial" if analysis.get("partial_errors") else "succeeded"
    run.ended_at = now()
    run.result_json = json.dumps(result, ensure_ascii=False)
    session.flush()
    return RunResponse(run_id=run.id, state=run.state, result=result, evidence_refs=[{"id": evidence.id, "title": evidence.title, "url": evidence.canonical_url, "published_at": evidence.published_at, "fetched_at": evidence.fetched_at.isoformat()}], memory_refs=memory_refs)


def create_user_session(session: Session, response: Response, owner: str) -> AuthResponse:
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


@app.post("/v1/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, response: Response, session: Session = Depends(db)) -> AuthResponse:
    owner = payload.username.strip()
    return create_user_session(session, response, owner)


@app.post("/v1/auth/signup", response_model=AuthResponse)
def signup(payload: SignupRequest, response: Response, session: Session = Depends(db)) -> AuthResponse:
    owner = payload.username.strip()
    if not owner or len(owner) < 2:
        raise HTTPException(422, detail={"code": "invalid_username", "message": "Username must be at least 2 characters"})
    return create_user_session(session, response, owner)


@app.post("/v1/auth/google", response_model=AuthResponse)
def google_auth(payload: GoogleAuthRequest, response: Response, session: Session = Depends(db)) -> AuthResponse:
    owner = None
    if payload.credential and id_token is not None and google_requests is not None:
        try:
            client_id = os.getenv("GOOGLE_CLIENT_ID")
            id_info = id_token.verify_oauth2_token(
                payload.credential,
                google_requests.Request(),
                audience=client_id if client_id else None
            )
            email = id_info.get("email")
            if email:
                owner = email.strip().lower()
            else:
                owner = id_info.get("sub")
        except Exception as exc:
            if payload.email:
                owner = payload.email.strip().lower()
            else:
                raise HTTPException(401, detail={"code": "invalid_google_token", "message": f"Google verification failed: {str(exc)}"})
    elif payload.email:
        owner = payload.email.strip().lower()

    if not owner:
        raise HTTPException(422, detail={"code": "missing_google_identity", "message": "Google credential or email is required"})

    return create_user_session(session, response, owner)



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


ACTIVE_RUN_CANCEL_EVENTS: dict[str, threading.Event] = {}


def execute_run_safely(run_id: str, payload_data: dict, owner: str, source_ids: list[str], cancel_event: threading.Event):
    with SessionLocal() as session:
        run = session.get(Run, run_id)
        if not run or run.state != "running":
            return
        if cancel_event.is_set():
            run.state = "cancelled"
            run.ended_at = now()
            stored = json.loads(run.result_json) if run.result_json else {}
            stored.update({"code": "cancelled", "message": "조사가 사용자에 의해 중단되었습니다."})
            run.result_json = json.dumps(stored, ensure_ascii=False)
            append_event(session, run.id, "server", "cancelled", "사용자 요청으로 조사가 중단되었습니다.", "cancel_run")
            session.commit()
            return
        profile = ensure_profile(session, owner)
        payload = RunRequest.model_validate(payload_data)
        source_query = select(Source).where(Source.owner_id == owner, Source.enabled.is_(True), Source.rights_state.in_(["verified", "sample"] if os.getenv("AGENT_MODE") == "sample" else ["verified"]), Source.id == source_key(owner, os.getenv("AGENT_MODE") == "sample"))
        if source_ids:
            source_query = source_query.where(Source.id.in_(source_ids))
        sources = list(session.scalars(source_query).all())
        try:
            result = execute_run(session, run, payload, profile, sources)
            # Re-read run state from fresh query to see if it was cancelled
            run = session.get(Run, run_id)
            if cancel_event.is_set() or (run and run.state == "cancelled"):
                session.rollback()
                run = session.get(Run, run_id)
                if run and run.state != "cancelled":
                    run.state = "cancelled"
                    run.ended_at = now()
                    stored = json.loads(run.result_json) if run.result_json else {}
                    stored.update({"code": "cancelled", "message": "조사가 사용자에 의해 중단되었습니다."})
                    run.result_json = json.dumps(stored, ensure_ascii=False)
                    append_event(session, run.id, "server", "cancelled", "사용자 요청으로 조사가 중단되었습니다.", "cancel_run")
                    session.commit()
                return
            if run and run.state == "running":
                run.result_json = json.dumps({**result.result, "evidence_refs": result.evidence_refs, "memory_refs": result.memory_refs}, ensure_ascii=False)
                session.commit()
        except Exception:
            session.rollback()
            run = session.get(Run, run_id)
            if not run or run.state != "running":
                return
            if cancel_event.is_set():
                run.state = "cancelled"
                run.ended_at = now()
                stored = json.loads(run.result_json) if run.result_json else {}
                stored.update({"code": "cancelled", "message": "조사가 사용자에 의해 중단되었습니다."})
                run.result_json = json.dumps(stored, ensure_ascii=False)
                append_event(session, run.id, "server", "cancelled", "사용자 요청으로 조사가 중단되었습니다.", "cancel_run")
                session.commit()
                return
            stored = json.loads(run.result_json) if run.result_json else {}
            if stored.get("prepared"):
                prepared = stored["prepared"]
                evidence_snapshot = prepared["evidence"]
                refs = [{"id": "official-tech", "title": evidence_snapshot["title"], "url": evidence_snapshot["url"], "published_at": evidence_snapshot.get("published_at"), "fetched_at": evidence_snapshot.get("fetched_at")}]
                partial = {**prepared["analysis"], "evidence_refs": refs, "prepared": prepared, "intent": payload.intent.value, "sample": prepared["sample"], "decision": "held", "code": "storage_failed", "retryable": True}
                run.state, run.ended_at, run.result_json = "partial", now(), json.dumps(partial, ensure_ascii=False)
                session.commit()
                return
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
            run.result_json = json.dumps({"code": "agent_dependency_failed", "message": "모델 또는 출처 호출에 실패했습니다.", "failed_sources": failures, "retryable": True, "sample": stored.get("sample", False), "intent": stored.get("intent", "research")})
            session.commit()
        finally:
            ACTIVE_RUN_CANCEL_EVENTS.pop(run_id, None)


@app.get("/health")
def health(session: Session = Depends(db)) -> dict[str, str]:
    session.scalar(select(Profile.owner_id).limit(1))
    return {"status": "ok", "database": "connected"}


@app.post("/v1/runs", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
def create_run(payload: RunRequest, response: Response, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"), owner: str = Depends(owner_id), session: Session = Depends(db)) -> RunResponse:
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
    snapshot = {"sample": os.getenv("AGENT_MODE") == "sample", "intent": payload.intent.value if payload.intent else "auto", "_request": {"payload": payload.model_dump(mode="json")}}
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
    source_query = select(Source).where(Source.owner_id == owner, Source.enabled.is_(True), Source.rights_state.in_(["verified", "sample"] if os.getenv("AGENT_MODE") == "sample" else ["verified"]), Source.id == source_key(owner, os.getenv("AGENT_MODE") == "sample"))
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

    if payload.async_mode:
        cancel_event = threading.Event()
        ACTIVE_RUN_CANCEL_EVENTS[run.id] = cancel_event
        t = threading.Thread(
            target=execute_run_safely,
            args=(run.id, payload.model_dump(mode="json"), owner, payload.source_ids, cancel_event),
            daemon=True,
        )
        t.start()
        return RunResponse(run_id=run.id, state="running", result=public_result(run.result_json), evidence_refs=[], memory_refs=[])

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


@app.post("/v1/runs/{run_id}/cancel")
def cancel_run(run_id: str, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    run = session.scalar(select(Run).where(Run.id == run_id, Run.owner_id == owner).with_for_update())
    if not run:
        raise HTTPException(404, detail={"code": "not_found", "message": "run not found"})
    if run.state == "running":
        event = ACTIVE_RUN_CANCEL_EVENTS.get(run_id)
        if event:
            event.set()
        run.state = "cancelled"
        run.ended_at = now()
        stored = json.loads(run.result_json) if run.result_json else {}
        stored.update({"code": "cancelled", "message": "조사가 사용자에 의해 중단되었습니다."})
        run.result_json = json.dumps(stored, ensure_ascii=False)
        append_event(session, run.id, "server", "cancelled", "사용자 요청으로 조사가 중단되었습니다.", "cancel_run")
        session.commit()
    return {"run_id": run.id, "state": run.state}


@app.get("/v1/runs/{run_id}")
def get_run(run_id: str, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    expire_runs(session, owner)
    run = session.scalar(select(Run).where(Run.id == run_id, Run.owner_id == owner))
    if not run:
        raise HTTPException(404, detail={"code": "not_found", "message": "run not found"})
    events = session.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)).all()
    stored = public_result(run.result_json)
    return {"run_id": run.id, "state": run.state, "result": stored, "evidence_refs": stored.get("evidence_refs", []), "memory_refs": stored.get("memory_refs", []), "activities": [{"seq": e.seq, "call_id": e.call_id, "parent_call_id": e.parent_call_id, "actor": e.actor, "tool": e.tool, "outcome": e.outcome, "reason": e.reason, "occurred_at": e.occurred_at.isoformat()} for e in events]}


@app.post("/v1/memories", status_code=201)
def create_memory(
    payload: CreateMemoryRequest,
    owner: str = Depends(owner_id),
    session: Session = Depends(db)
) -> dict[str, Any]:
    ensure_profile(session, owner)
    run_id = f"manual-run-{uuid.uuid4().hex[:12]}"
    run = Run(
        id=run_id,
        owner_id=owner,
        trigger="user",
        request_key=f"manual-{run_id}",
        input_hash=hashlib.sha256(payload.title.encode()).hexdigest(),
        state="succeeded",
        started_at=now(),
        ended_at=now(),
        result_json=json.dumps({"title": payload.title, "summary": payload.summary, "sample": False, "decision": "saved"})
    )
    session.add(run)
    session.flush()

    mem_id = f"mem-{uuid.uuid4().hex[:12]}"
    save_reason = payload.save_reason or "사용자 직접 저장"
    memory = Memory(
        id=mem_id,
        owner_id=owner,
        topic_key="Manual & Saved",
        version_key=f"v-{uuid.uuid4().hex[:8]}",
        title=payload.title.strip(),
        summary=payload.summary.strip(),
        save_reason=save_reason.strip(),
        origin_run_id=run_id,
        saved_at=now()
    )
    session.add(memory)

    evidence_items = []
    if payload.source_url:
        src = session.scalar(select(Source).where(Source.owner_id == owner, Source.enabled == True))
        if not src:
            src = session.scalar(select(Source).where(Source.owner_id == owner))
        src_id = src.id if src else "official-tech-sdk"
        canonical_url = payload.source_url.strip()
        ev = session.scalar(
            select(Evidence).where(
                Evidence.owner_id == owner,
                Evidence.source_id == src_id,
                Evidence.canonical_url == canonical_url
            )
        )
        if not ev:
            ev_id = f"ev-{uuid.uuid4().hex[:12]}"
            ev = Evidence(
                id=ev_id,
                owner_id=owner,
                source_id=src_id,
                canonical_url=canonical_url,
                version_key=f"manual-{uuid.uuid4().hex[:8]}",
                title=payload.title.strip(),
                fetched_at=now(),
                permitted_summary=payload.summary.strip()
            )
            session.add(ev)
            session.flush()
        else:
            ev_id = ev.id
        session.add(MemoryEvidence(memory_id=mem_id, evidence_id=ev_id, owner_id=owner))
        evidence_items.append({"title": ev.title, "url": ev.canonical_url, "fetched_at": ev.fetched_at.isoformat()})

    session.commit()
    return {
        "id": memory.id,
        "title": memory.title,
        "summary": memory.summary,
        "save_reason": memory.save_reason,
        "origin_run_id": memory.origin_run_id,
        "saved_at": memory.saved_at.isoformat(),
        "evidence": evidence_items
    }


@app.get("/v1/memories")
def list_memories(q: str | None = Query(default=None), owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    query = select(Memory).where(Memory.owner_id == owner).order_by(Memory.saved_at.desc())
    if q:
        query = query.where(Memory.title.contains(q) | Memory.summary.contains(q))
    return {"items": [{"id": m.id, "title": m.title, "summary": m.summary, "saved_at": m.saved_at.isoformat()} for m in session.scalars(query).all()], "next_cursor": None}


@app.get("/v1/briefings")
def briefings(date: date, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    start = datetime.combine(date, datetime.min.time(), tzinfo=ZoneInfo("Asia/Seoul"))
    runs = session.scalars(select(Run).where(Run.owner_id == owner, Run.started_at >= start.astimezone(timezone.utc), Run.started_at < (start + timedelta(days=1)).astimezone(timezone.utc)).order_by(Run.started_at.desc())).all()
    items = [{"run_id": run.id, "state": run.state, "result": public_result(run.result_json)} for run in runs]
    live = [item for item in items if not item["result"].get("sample") and item["result"].get("intent", "research") in {"research", "auto"}]
    changes = [item for item in live if item["state"] == "succeeded" and item["result"].get("observation") in {"changed", "first_observation"}]
    failures = [item for item in live if item["state"] == "failed"]
    state = "not_run"
    if live:
        if any(item["state"] == "running" for item in live):
            state = "running"
        elif any(item["state"] == "partial" for item in live):
            state = "partial"
        elif failures:
            state = "partial" if len(failures) < len(live) else "failed"
        elif changes:
            state = "changes"
        elif any(item["result"].get("decision") == "held" for item in live):
            state = "insufficient"
        else:
            state = "no_change"
    return {"date": date.isoformat(), "executed": bool(live), "status": state, "changes": changes, "failed_sources": failures, "items": items, "next_cursor": None}


@app.get("/v1/memories/export")
def export_memories(
    format: str = Query(default="json"),
    owner: str = Depends(owner_id),
    session: Session = Depends(db)
):
    memories = session.scalars(select(Memory).where(Memory.owner_id == owner).order_by(Memory.saved_at.desc())).all()
    items = []
    for m in memories:
        ev_list = session.scalars(
            select(Evidence).join(MemoryEvidence, MemoryEvidence.evidence_id == Evidence.id).where(MemoryEvidence.memory_id == m.id)
        ).all()
        items.append({
            "id": m.id,
            "title": m.title,
            "summary": m.summary,
            "save_reason": m.save_reason,
            "saved_at": m.saved_at.isoformat(),
            "origin_run_id": m.origin_run_id,
            "evidence": [{"title": e.title, "url": e.canonical_url, "fetched_at": e.fetched_at.isoformat()} for e in ev_list]
        })

    if format == "markdown":
        lines = [f"# New Brainer - Saved Knowledge Export ({owner})", f"생성 일시: {datetime.now(timezone.utc).isoformat()}\n"]
        for item in items:
            lines.append(f"## {item['title']}")
            lines.append(f"- **저장 일시**: {item['saved_at']}")
            lines.append(f"- **저장 사유**: {item['save_reason']}")
            lines.append(f"- **요약**: {item['summary']}")
            if item["evidence"]:
                lines.append("- **출처 근거**:")
                for e in item["evidence"]:
                    lines.append(f"  - [{e['title']}]({e['url']}) (수집: {e['fetched_at']})")
            lines.append("\n---\n")
        content = "\n".join(lines)
        return Response(
            content=content,
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="new-brainer-memories-{owner}.md"'}
        )

    return {"owner_id": owner, "count": len(items), "exported_at": datetime.now(timezone.utc).isoformat(), "memories": items}


@app.get("/v1/memories/{memory_id}")
def get_memory(memory_id: str, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    memory = session.scalar(select(Memory).where(Memory.id == memory_id, Memory.owner_id == owner))
    if not memory:
        raise HTTPException(404, detail={"code": "not_found", "message": "memory not found"})
    evidence = session.scalars(select(Evidence).join(MemoryEvidence, MemoryEvidence.evidence_id == Evidence.id).where(MemoryEvidence.memory_id == memory_id)).all()
    return {"id": memory.id, "title": memory.title, "summary": memory.summary, "save_reason": memory.save_reason, "origin_run_id": memory.origin_run_id, "saved_at": memory.saved_at.isoformat(), "evidence": [{"title": e.title, "url": e.canonical_url, "fetched_at": e.fetched_at.isoformat()} for e in evidence]}


@app.delete("/v1/memories/{memory_id}")
def delete_memory(
    memory_id: str,
    owner: str = Depends(owner_id),
    session: Session = Depends(db)
) -> dict[str, Any]:
    memory = session.scalar(select(Memory).where(Memory.id == memory_id, Memory.owner_id == owner))
    if not memory:
        raise HTTPException(404, detail={"code": "not_found", "message": "memory not found"})
    session.query(Decision).filter(Decision.memory_id == memory_id, Decision.owner_id == owner).update({Decision.memory_id: None})
    session.query(MemoryEvidence).filter(MemoryEvidence.memory_id == memory_id, MemoryEvidence.owner_id == owner).delete()
    session.delete(memory)
    session.commit()
    return {"status": "deleted", "id": memory_id}



@app.get("/v1/settings")
def get_settings(owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    profile = ensure_profile(session, owner)
    return {"goal": profile.goal, "allow_save": profile.allow_save, "timezone": profile.timezone}


@app.patch("/v1/settings")
def patch_settings(payload: SettingsPatch, owner: str = Depends(owner_id), session: Session = Depends(db)) -> dict[str, Any]:
    profile = ensure_profile(session, owner)
    if payload.goal is not None:
        profile.goal = payload.goal
    if payload.allow_save is not None:
        profile.allow_save = payload.allow_save
    session.commit()
    return {"goal": profile.goal, "allow_save": profile.allow_save, "timezone": profile.timezone}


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



@app.post("/v1/scheduler/run-daily")
def trigger_daily_scheduler(
    request: Request,
    date_str: str | None = None,
    scheduler_secret: str | None = Header(default=None, alias="X-Scheduler-Secret"),
    authorization: str | None = Header(default=None),
    x_demo_user: str | None = Header(default=None, alias="X-Demo-User"),
    nb_session: str | None = Cookie(default=None),
    session: Session = Depends(db)
) -> dict[str, Any]:
    """Trigger daily morning briefing runs for users with active goals.
    Can be authenticated via user session or server scheduler secret/Cloud Scheduler header."""
    is_cron = (
        (scheduler_secret and scheduler_secret == os.getenv("SCHEDULER_SECRET", "new-brainer-daily-secret"))
        or request.headers.get("X-CloudScheduler") == "true"
        or request.headers.get("X-Appengine-Cron") == "true"
    )
    current_owner = None
    if not is_cron:
        try:
            current_owner = owner_id(
                authorization=authorization,
                x_demo_user=x_demo_user,
                nb_session=nb_session,
                session=session
            )
        except HTTPException:
            raise HTTPException(401, detail={"code": "authentication_required", "message": "스케줄러 권한 또는 로그인이 필요합니다."})

    target_date = date_str or datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
    profiles_to_run: list[Profile] = []
    if current_owner:
        p = ensure_profile(session, current_owner)
        if p:
            profiles_to_run.append(p)
    else:
        profiles_to_run = list(session.scalars(select(Profile).where(Profile.allow_save == True)).all())

    results = []
    sample = os.getenv("AGENT_MODE") == "sample"
    default_brief_q = "공식 출처의 최신 변경 사항을 확인해 줘"
    for profile in profiles_to_run:
        idempotency_key = f"daily-{profile.owner_id}-{target_date}"
        existing_run = session.scalar(select(Run).where(Run.owner_id == profile.owner_id, Run.request_key == idempotency_key))
        if existing_run:
            results.append({"owner_id": profile.owner_id, "status": "already_executed", "run_id": existing_run.id})
            continue

        run_id = str(uuid.uuid4())
        run = Run(
            id=run_id,
            owner_id=profile.owner_id,
            trigger="daily",
            request_key=idempotency_key,
            state="running",
            started_at=now(),
            ended_at=None,
            input_hash=hashlib.sha256(default_brief_q.encode()).hexdigest(),
            result_json=json.dumps({"sample": sample, "intent": "research"}),
        )
        session.add(run)
        session.commit()

        source_query = select(Source).where(
            Source.owner_id == profile.owner_id,
            Source.enabled.is_(True),
            Source.rights_state.in_({"sample"} if sample else {"verified"})
        )
        sources = list(session.scalars(source_query).all())
        if not sources:
            run.state = "failed"
            run.ended_at = now()
            run.result_json = json.dumps({"code": "no_enabled_sources", "message": "no verified source enabled"})
            session.commit()
            results.append({"owner_id": profile.owner_id, "status": "failed", "reason": "no_enabled_sources"})
            continue

        req = RunRequest(question=profile.goal or default_brief_q, intent=Intent.research)
        try:
            res = execute_run(session, run, req, profile, sources)
            run.result_json = json.dumps({**res.result, "evidence_refs": res.evidence_refs, "memory_refs": res.memory_refs}, ensure_ascii=False)
            session.commit()
            results.append({"owner_id": profile.owner_id, "status": "succeeded", "run_id": run.id, "decision": res.result.get("decision")})
        except Exception as exc:
            session.rollback()
            run = session.get(Run, run_id)
            run.state = "failed"
            run.ended_at = now()
            run.result_json = json.dumps({"code": "execution_failed", "error": str(exc)})
            session.commit()
            results.append({"owner_id": profile.owner_id, "status": "failed", "error": str(exc)})

    return {"date": target_date, "processed_count": len(results), "results": results}
