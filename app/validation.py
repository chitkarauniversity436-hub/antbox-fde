"""Event validation helpers and structured error types."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from app.config import VALID_ACCOUNTS

VALID_V1_EVENT_TYPES: dict[str, str] = {
    "application_received": "application_received",
    "sprint_submitted": "sprint_submitted",
    "shortlisted": "shortlisted",
    "interview_scheduled": "interview_scheduled",
    "interview_attended": "interview_attended",
    "offer_sent": "offer_sent",
    "deployed": "deployed",
    "offboarded": "offboarded",
}

VALID_V2_EVENT_TYPES: dict[str, str] = {
    "application.received": "application_received",
    "sprint.submitted": "sprint_submitted",
    "candidate.shortlisted": "shortlisted",
    "interview.scheduled": "interview_scheduled",
    "interview.completed": "interview_attended",
    "offer.sent": "offer_sent",
    "placement.confirmed": "deployed",
    "placement.ended": "offboarded",
}

# Canonical stage resulting from each canonical event type
EVENT_TO_STAGE: dict[str, str] = {
    "application_received": "applied",
    "sprint_submitted": "sprint_submitted",
    "shortlisted": "shortlisted",
    "interview_scheduled": "interview_scheduled",
    "interview_attended": "interview_attended",
    "offer_sent": "offer_sent",
    "deployed": "deployed",
    "offboarded": "offboarded",
}

# Lifecycle rank used ONLY as part of deterministic tie-breaking when occurred_at_ms ties
STAGE_TIE_RANK: dict[str, int] = {
    "applied": 1,
    "sprint_submitted": 2,
    "shortlisted": 3,
    "interview_scheduled": 4,
    "interview_attended": 5,
    "offer_sent": 6,
    "deployed": 7,
    "offboarded": 8,
}

# Events that must reference an account code
ACCOUNT_REQUIRED_EVENTS: frozenset[str] = frozenset(
    {
        "shortlisted",
        "interview_scheduled",
        "interview_attended",
        "offer_sent",
        "deployed",
        "offboarded",
    }
)


class EventValidationError(ValueError):
    """Raised when an incoming webhook payload fails validation or normalization."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.reason = reason


def parse_iso_timestamp(value: Any, field_name: str = "ts") -> tuple[datetime, int]:
    """Parse an ISO 8601 timestamp string into UTC datetime + epoch milliseconds."""
    if not isinstance(value, str) or not value.strip():
        raise EventValidationError("invalid_timestamp", f"{field_name} must be a non-empty ISO 8601 string")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise EventValidationError("invalid_timestamp", f"Invalid ISO 8601 {field_name}: {value!r} ({exc})") from exc
    if dt.tzinfo is None:
        raise EventValidationError("invalid_timestamp", f"{field_name} missing timezone offset: {value!r}")
    dt_utc = dt.astimezone(timezone.utc)
    ms = int(round(dt_utc.timestamp() * 1000))
    return dt_utc, ms


def parse_epoch_ms(value: Any, field_name: str = "occurred_at") -> tuple[datetime, int]:
    """Parse integer epoch milliseconds into UTC datetime + epoch milliseconds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EventValidationError("invalid_timestamp", f"{field_name} must be numeric epoch milliseconds, got {value!r}")
    ms = int(value)
    # Sanity window: 2000-01-01 .. 2100-01-01 in epoch ms
    if ms < 946_684_800_000 or ms > 4_102_444_800_000:
        raise EventValidationError("invalid_timestamp", f"{field_name} out of valid epoch-ms range: {value!r}")
    dt_utc = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
    return dt_utc, ms


def parse_optional_date(value: Any, field_name: str) -> date | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise EventValidationError("invalid_date", f"{field_name} must be YYYY-MM-DD string, got {value!r}")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise EventValidationError("invalid_date", f"Invalid {field_name}: {value!r} ({exc})") from exc


def validate_account(value: Any, required: bool = False) -> str | None:
    """Validate and normalize account code (v2 sends lowercase alpha/beta/gamma)."""
    if value is None:
        if required:
            raise EventValidationError("missing_account", "account is required for this event type")
        return None
    if not isinstance(value, str) or not value.strip():
        raise EventValidationError("invalid_account", f"Invalid account value: {value!r}")
    norm = value.strip().upper()
    if norm not in VALID_ACCOUNTS:
        raise EventValidationError(
            "invalid_account",
            f"Unknown account code {value!r}; expected one of {list(VALID_ACCOUNTS)}",
        )
    return norm
