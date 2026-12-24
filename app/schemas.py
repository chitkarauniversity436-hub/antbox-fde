"""Pydantic v2 API and canonical event schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CanonicalEvent(BaseModel):
    """Normalized internal representation of both v1 and v2 webhook events."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    schema_version: Literal[1, 2]
    raw_event_type: str
    event_type: str
    candidate_id: str
    account: str | None = None
    requirement_id: str | None = None
    occurred_at: datetime
    occurred_at_ms: int
    stage: str
    slot_start: datetime | None = None
    slot_timezone: str | None = None
    rescheduled: bool | None = None
    deployment_id: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    sprint_score: int | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class WebhookResponse(BaseModel):
    """Response returned by POST /webhooks/events."""

    status: Literal["accepted", "duplicate", "dead_lettered"]
    event_id: str | None = None
    schema_version: int | None = None
    error_code: str | None = None
    error_reason: str | None = None
    dead_letter_id: int | None = None
    stage_updated: bool | None = None


class HealthResponse(BaseModel):
    """Response returned by GET /health."""

    status: Literal["ok", "degraded"]
    database: Literal["connected", "error"]
    environment: str
    counts: dict[str, int]
    timestamp: datetime


class AccountMetricRow(BaseModel):
    account: str
    week_start: date
    week_end: date
    timezone: str
    numerator: int
    denominator: int
    pending: int = 0
    metric_name: str
    metric_pct: float | None = None
    target: str
    status: str
