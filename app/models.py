"""SQLAlchemy 2.x ORM models for AntBox pipeline ingestion and analytics."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

JSONType = JSON().with_variant(JSONB, "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class IngestionRun(Base):
    """Audit log of replay or batch ingestion executions."""

    __tablename__ = "ingestion_runs"

    run_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(128), nullable=False)
    file_order: Mapped[str | None] = mapped_column(String(32), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accepted_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dead_letter_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)


class RawEvent(Base):
    """Immutable log of accepted valid webhook payloads keyed by unique event_id."""

    __tablename__ = "raw_events"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_raw_events_event_id"),
        Index("ix_raw_events_source_file", "source_file"),
        Index("ix_raw_events_received_at", "received_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    source_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ingestion_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("ingestion_runs.run_id", ondelete="SET NULL"), nullable=True
    )


class ProcessedEvent(Base):
    """Canonicalized, validated event records ordered by occurrence timestamp."""

    __tablename__ = "processed_events"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_processed_events_event_id"),
        Index("ix_processed_events_candidate_time", "candidate_id", "occurred_at"),
        Index("ix_processed_events_account_req", "account", "requirement_id"),
        Index("ix_processed_events_type", "event_type"),
    )

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    raw_event_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("raw_events.id", ondelete="CASCADE"), nullable=False
    )
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_id: Mapped[str] = mapped_column(String(32), nullable=False)
    account: Mapped[str | None] = mapped_column(String(16), nullable=True)
    requirement_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    occurred_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    slot_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    slot_timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rescheduled: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    deployment_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sprint_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CandidateCurrentStage(Base):
    """Latest known pipeline stage per candidate (event-time ordered with deterministic tie-breaking)."""

    __tablename__ = "candidate_current_stage"
    __table_args__ = (
        Index("ix_ccs_stage", "current_stage"),
        Index("ix_ccs_account", "last_account"),
    )

    candidate_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    current_stage: Mapped[str] = mapped_column(String(64), nullable=False)
    last_event_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("processed_events.event_id", ondelete="CASCADE"), nullable=False
    )
    last_event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    last_occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_occurred_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_account: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_requirement_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    latest_sprint_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class DeadLetterEvent(Base):
    """Invalid, truncated, or schema-rejected webhook payloads preserved for triage."""

    __tablename__ = "dead_letter_events"
    __table_args__ = (
        Index("ix_dle_status", "status"),
        Index("ix_dle_reason", "error_code"),
        Index("ix_dle_received_at", "received_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    raw_payload: Mapped[str] = mapped_column(Text, nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    error_reason: Mapped[str] = mapped_column(Text, nullable=False)
    source_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="quarantined", nullable=False)


class Requirement(Base):
    """Partner role requirements loaded from requirements.csv."""

    __tablename__ = "requirements"
    __table_args__ = (Index("ix_req_account_raised", "account", "raised_at"),)

    requirement_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    account: Mapped[str] = mapped_column(String(16), nullable=False)
    role: Mapped[str] = mapped_column(String(128), nullable=False)
    headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    min_cgpa: Mapped[float] = mapped_column(Float, nullable=False)
    raised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)


class Deployment(Base):
    """Initial snapshot (2026-10-04) from deployments.csv, augmented by deployment/offboarding events."""

    __tablename__ = "deployments"
    __table_args__ = (
        Index("ix_dep_account_start", "account", "start_date"),
        Index("ix_dep_candidate", "candidate_id"),
    )

    deployment_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String(32), nullable=False)
    account: Mapped[str] = mapped_column(String(16), nullable=False)
    role: Mapped[str | None] = mapped_column(String(128), nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sprint_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="csv", nullable=False)
    offboard_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)


class Message(Base):
    """Outbound candidate and partner messages loaded from messages.jsonl."""

    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_msg_account_sent", "account", "sent_at"),
        Index("ix_msg_template_status", "template", "delivery_status"),
    )

    message_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_type: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_id: Mapped[str] = mapped_column(String(64), nullable=False)
    account: Mapped[str] = mapped_column(String(16), nullable=False)
    requirement_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    template: Mapped[str] = mapped_column(String(64), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recipient_timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False)
    error: Mapped[str | None] = mapped_column(String(128), nullable=True)


class AgentTrace(Base):
    """Matching agent execution traces loaded from agent_traces.jsonl."""

    __tablename__ = "agent_traces"
    __table_args__ = (Index("ix_trace_account_req", "account", "requirement_id"),)

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    account: Mapped[str] = mapped_column(String(16), nullable=False)
    requirement_id: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    input_data: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    final_picks: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    tokens: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
