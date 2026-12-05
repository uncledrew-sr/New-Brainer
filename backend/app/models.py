from __future__ import annotations
import os
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./new_brainer.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine_kwargs = {"connect_args": connect_args}
if DATABASE_URL in {"sqlite://", "sqlite:///:memory:"}:
    engine_kwargs["poolclass"] = StaticPool
engine = create_engine(DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Profile(Base):
    __tablename__ = "profiles"
    owner_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    goal: Mapped[str] = mapped_column(Text, default="")
    domains: Mapped[str] = mapped_column(Text, default='["tech"]')
    allow_save: Mapped[bool] = mapped_column(Boolean, default=True)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Seoul")


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("profiles.owner_id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    domain: Mapped[str] = mapped_column(String(200))
    base_url: Mapped[str] = mapped_column(Text)
    rights_state: Mapped[str] = mapped_column(String(32), default="verified")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (UniqueConstraint("owner_id", "id"),)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(128))
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"), index=True)
    canonical_url: Mapped[str] = mapped_column(Text)
    version_key: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(Text)
    published_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    permitted_summary: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("source_id", "canonical_url", "version_key"), UniqueConstraint("owner_id", "id"), ForeignKeyConstraint(["owner_id", "source_id"], ["sources.owner_id", "sources.id"]))


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("profiles.owner_id"), index=True)
    trigger: Mapped[str] = mapped_column(String(32), default="user")
    request_key: Mapped[str] = mapped_column(String(200))
    input_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(32), default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    __table_args__ = (UniqueConstraint("owner_id", "request_key"), UniqueConstraint("owner_id", "id"))


class RunEvent(Base):
    __tablename__ = "run_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[str] = mapped_column(String(128))
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    parent_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    actor: Mapped[str] = mapped_column(String(64))
    tool: Mapped[str | None] = mapped_column(String(128), nullable=True)
    outcome: Mapped[str] = mapped_column(String(32))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("run_id", "seq"), ForeignKeyConstraint(["owner_id", "run_id"], ["runs.owner_id", "runs.id"]))


class Memory(Base):
    __tablename__ = "memories"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("profiles.owner_id"), index=True)
    topic_key: Mapped[str] = mapped_column(String(200))
    version_key: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    save_reason: Mapped[str] = mapped_column(Text)
    origin_run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("owner_id", "topic_key", "version_key"), UniqueConstraint("owner_id", "id"), ForeignKeyConstraint(["owner_id", "origin_run_id"], ["runs.owner_id", "runs.id"]))


class MemoryEvidence(Base):
    __tablename__ = "memory_evidence"
    memory_id: Mapped[str] = mapped_column(ForeignKey("memories.id"), primary_key=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(128))
    __table_args__ = (ForeignKeyConstraint(["owner_id", "memory_id"], ["memories.owner_id", "memories.id"]), ForeignKeyConstraint(["owner_id", "evidence_id"], ["evidence.owner_id", "evidence.id"]))


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[str] = mapped_column(String(128))
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"))
    outcome: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text)
    memory_id: Mapped[str | None] = mapped_column(ForeignKey("memories.id"), nullable=True)
    __table_args__ = (ForeignKeyConstraint(["owner_id", "run_id"], ["runs.owner_id", "runs.id"]), ForeignKeyConstraint(["owner_id", "evidence_id"], ["evidence.owner_id", "evidence.id"]), ForeignKeyConstraint(["owner_id", "memory_id"], ["memories.owner_id", "memories.id"]))


class UserSession(Base):
    __tablename__ = "user_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("profiles.owner_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    user_agent: Mapped[str | None] = mapped_column(String(256), nullable=True)
    __table_args__ = (ForeignKeyConstraint(["owner_id"], ["profiles.owner_id"]),)


if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

