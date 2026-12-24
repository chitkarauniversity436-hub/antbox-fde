"""Tests 5, 6, 7, 8: Schema v1/v2 normalization and ISO / epoch-ms timestamp parsing."""

from datetime import timezone

import pytest

from app.normalization import normalize_event
from app.validation import EventValidationError, parse_epoch_ms, parse_iso_timestamp


def test_schema_v1_normalization() -> None:
    raw = {
        "event_id": "evt_v1_test",
        "type": "interview_attended",
        "candidate_id": "C00123",
        "account": "GAMMA",
        "requirement_id": "R-GAMMA-002",
        "ts": "2026-10-12T15:30:00+05:30",
        "payload": {},
    }
    ev = normalize_event(raw)
    assert ev.schema_version == 1
    assert ev.event_type == "interview_attended"
    assert ev.account == "GAMMA"
    assert ev.occurred_at.tzinfo == timezone.utc
    assert ev.occurred_at.hour == 10 and ev.occurred_at.minute == 0


def test_schema_v2_normalization_lowercase_account() -> None:
    raw = {
        "schema_version": 2,
        "id": "evt_v2_test",
        "event_type": "interview.completed",
        "occurred_at": 1791799200000,
        "data": {"candidate": {"id": "C00123"}, "account_code": "alpha", "req_id": "R-ALPHA-002"},
    }
    ev = normalize_event(raw)
    assert ev.schema_version == 2
    assert ev.event_type == "interview_attended"
    assert ev.account == "ALPHA"
    assert ev.requirement_id == "R-ALPHA-002"
    assert ev.occurred_at_ms == 1791799200000


def test_iso_timestamp_parsing_with_offset() -> None:
    dt, ms = parse_iso_timestamp("2026-11-05T10:00:00-08:00")
    assert dt.hour == 18
    assert dt.tzinfo == timezone.utc
    assert ms == int(round(dt.timestamp() * 1000))


def test_epoch_ms_timestamp_parsing() -> None:
    dt, ms = parse_epoch_ms(1791266767693)
    assert dt.year == 2026
    assert ms == 1791266767693


def test_unknown_event_type_rejected() -> None:
    raw = {
        "schema_version": 2,
        "id": "evt_bad_type",
        "event_type": "interview.feedback_added",
        "occurred_at": 1791266767693,
        "data": {"candidate": {"id": "C00123"}, "account_code": None, "req_id": None},
    }
    with pytest.raises(EventValidationError) as exc:
        normalize_event(raw)
    assert exc.value.code == "unknown_event_type"
