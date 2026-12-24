"""Tests 21, 22, 23: Working hours calculation, daily digest, and LLM grounding validation."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.digest import (
    build_digest_payload,
    is_within_working_hours,
    render_deterministic_digest,
    validate_llm_grounding,
    working_hours_between,
)
from app.ingestion import ingest_event_dict
from app.models import Message


def test_working_hours_excludes_weekends() -> None:
    # Fri 2026-10-09 16:00 IST to Mon 2026-10-12 11:00 IST -> 2h Fri + 2h Mon = 4.0h
    s = datetime(2026, 10, 9, 10, 30, tzinfo=timezone.utc)
    e = datetime(2026, 10, 12, 5, 30, tzinfo=timezone.utc)
    assert working_hours_between(s, e, "Asia/Kolkata") == 4.0


def test_is_within_working_hours_timezone_aware() -> None:
    # 2026-10-27 03:30 UTC == 2026-10-26 20:30 PDT (off-hours) == 2026-10-27 09:00 IST (in-hours)
    dt = datetime(2026, 10, 27, 3, 30, tzinfo=timezone.utc)
    assert is_within_working_hours(dt, "America/Los_Angeles") is False
    assert is_within_working_hours(dt, "Asia/Kolkata") is True


def test_daily_digest_deterministic_and_grounded(db_session: Session) -> None:
    ingest_event_dict(
        db_session,
        {
            "event_id": "evt_dg_000000000001",
            "type": "shortlisted",
            "candidate_id": "C00888",
            "account": "ALPHA",
            "requirement_id": "R-ALPHA-001",
            "ts": "2026-10-05T10:00:00-07:00",
            "payload": {},
        },
    )
    db_session.add(
        Message(
            message_id="msg_dg_1",
            channel="email",
            recipient_type="partner_interviewer",
            recipient_id="alpha-hiring",
            account="ALPHA",
            requirement_id="R-ALPHA-001",
            template="partner_interview_notice",
            sent_at=datetime(2026, 10, 27, 3, 30, tzinfo=timezone.utc),  # 20:30 PDT
            recipient_timezone="America/Los_Angeles",
            delivery_status="delivered",
            error=None,
        )
    )
    db_session.commit()

    as_of = datetime(2026, 10, 15, 17, 0, tzinfo=timezone.utc)
    p1 = build_digest_payload(db_session, as_of=as_of)
    p2 = build_digest_payload(db_session, as_of=as_of)
    assert p1 == p2
    assert p1["summary"]["stuck_candidates_count"] == 1
    assert p1["summary"]["off_hours_messages_count"] == 1

    md = render_deterministic_digest(p1)
    assert validate_llm_grounding(md, p1) == []


def test_llm_grounding_validator_catches_hallucinations() -> None:
    payload = {
        "as_of_utc": "2026-11-29T16:28:53+00:00",
        "summary": {"stuck_candidates_count": 3, "dual_active_deployments_count": 0},
        "stuck_candidates": [{"candidate_id": "C00123", "account": "ALPHA", "last_event_id": "evt_111111111111"}],
    }
    good = "Summary on 2026-11-29: ALPHA has 3 stuck candidates including C00123 (evt_111111111111)."
    assert validate_llm_grounding(good, payload) == []

    bad = "Summary on 2026-11-30: DELTA has 99 stuck candidates including C00999 (evt_999999999999)."
    violations = validate_llm_grounding(bad, payload)
    assert len(violations) >= 4
    assert any("candidate_id" in v for v in violations)
    assert any("account" in v for v in violations)
    assert any("date" in v for v in violations)
    assert any("number" in v for v in violations)
