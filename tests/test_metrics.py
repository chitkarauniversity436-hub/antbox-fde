"""Tests 16, 17, 18, 19, 20: Contractual metrics, rescheduling, pending SLA, and double-deployment."""

from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.diagnostics import detect_double_deployments
from app.ingestion import ingest_event_dict
from app.metrics import compute_alpha_metrics, compute_beta_metrics, compute_gamma_metrics
from app.models import Deployment, Requirement


def test_alpha_metrics_met_pending_and_double_deployed_exclusion(db_session: Session) -> None:
    # Raised Mon 2026-10-05 10:00 PDT
    db_session.add(
        Requirement(
            requirement_id="R-ALPHA-101",
            account="ALPHA",
            role="Backend Engineer Intern",
            headcount=1,
            min_cgpa=7.5,
            raised_at=datetime(2026, 10, 5, 17, 0, tzinfo=timezone.utc),
            status="open",
        )
    )
    # Raised Mon 2026-11-23 10:00 PST (pending at cutoff 2026-11-25)
    db_session.add(
        Requirement(
            requirement_id="R-ALPHA-102",
            account="ALPHA",
            role="QA Engineer Intern",
            headcount=1,
            min_cgpa=7.5,
            raised_at=datetime(2026, 11, 23, 18, 0, tzinfo=timezone.utc),
            status="open",
        )
    )
    # C00003 is actively deployed at GAMMA -> must NOT count toward ALPHA
    db_session.add(
        Deployment(
            deployment_id="D9001",
            candidate_id="C00003",
            account="GAMMA",
            start_date=date(2026, 9, 1),
            end_date=None,
            sprint_score=80,
        )
    )
    db_session.commit()

    # Schedule 3 valid candidates + 1 double-deployed + 1 late cutoff event
    for i, cid in enumerate(("C00001", "C00002", "C00003", "C00004"), 1):
        ingest_event_dict(
            db_session,
            {
                "event_id": f"evt_a_{i}",
                "type": "interview_scheduled",
                "candidate_id": cid,
                "account": "ALPHA",
                "requirement_id": "R-ALPHA-101",
                "ts": f"2026-10-0{i + 5}T10:00:00-07:00",
                "payload": {"slot_start": "2026-10-12T10:00:00-07:00", "slot_timezone": "America/Los_Angeles"},
            },
        )
    # Push max event date to 2026-11-25 so R-ALPHA-102 deadline (2026-11-30) is PENDING
    ingest_event_dict(
        db_session,
        {
            "event_id": "evt_cutoff",
            "type": "application_received",
            "candidate_id": "C00099",
            "account": None,
            "requirement_id": None,
            "ts": "2026-11-25T10:00:00-08:00",
            "payload": {},
        },
    )

    rows, ev = compute_alpha_metrics(db_session)
    assert len(rows) == 8
    w1 = rows[0]
    assert w1["numerator"] == 1 and w1["denominator"] == 1 and w1["metric_pct"] == 100.0
    w8 = rows[7]
    assert w8["pending"] == 1 and w8["denominator"] == 0 and w8["metric_pct"] is None

    # Double-deployment detector catches C00003
    dd = detect_double_deployments(db_session)
    assert len(dd) == 1 and dd[0]["candidate_id"] == "C00003"
    # Evidence marks C00003 as double_deployed and non-qualifying
    c3 = next(x for x in ev if x["candidate_id"] == "C00003")
    assert c3["double_deployed"] is True and c3["qualifies"] is False


def test_beta_day_90_retention_uses_historical_status(db_session: Session) -> None:
    # start_date 2026-07-09 -> day 90 = 2026-10-07 (week 2026-10-05)
    db_session.add_all(
        [
            Deployment(deployment_id="DB1", candidate_id="C1", account="BETA", start_date=date(2026, 7, 9), end_date=None, sprint_score=80),
            # Ended AFTER day 90 -> STILL retained on day 90!
            Deployment(deployment_id="DB2", candidate_id="C2", account="BETA", start_date=date(2026, 7, 9), end_date=date(2026, 10, 8), sprint_score=75),
            # Ended ON day 90 -> NOT retained!
            Deployment(deployment_id="DB3", candidate_id="C3", account="BETA", start_date=date(2026, 7, 9), end_date=date(2026, 10, 7), sprint_score=48),
        ]
    )
    db_session.commit()
    rows, _ev = compute_beta_metrics(db_session)
    assert len(rows) == 8
    assert rows[0]["numerator"] == 2 and rows[0]["denominator"] == 3 and rows[0]["metric_pct"] == 66.7


def test_gamma_metrics_rescheduling_uses_latest_event_time(db_session: Session) -> None:
    # Original schedule in W1 (2026-10-06), rescheduled out-of-order to W2 (2026-10-13)
    # Feed rescheduled FIRST, original SECOND
    ingest_event_dict(
        db_session,
        {
            "event_id": "evt_g_resched",
            "type": "interview_scheduled",
            "candidate_id": "C00500",
            "account": "GAMMA",
            "requirement_id": "R-GAMMA-001",
            "ts": "2026-10-07T10:00:00+05:30",
            "payload": {"slot_start": "2026-10-13T11:00:00+05:30", "slot_timezone": "Asia/Kolkata", "rescheduled": True},
        },
    )
    ingest_event_dict(
        db_session,
        {
            "event_id": "evt_g_orig",
            "type": "interview_scheduled",
            "candidate_id": "C00500",
            "account": "GAMMA",
            "requirement_id": "R-GAMMA-001",
            "ts": "2026-10-05T10:00:00+05:30",
            "payload": {"slot_start": "2026-10-06T11:00:00+05:30", "slot_timezone": "Asia/Kolkata"},
        },
    )
    # No attended event -> no-show should count in W2 (2026-10-12), NOT W1!
    rows, _ev = compute_gamma_metrics(db_session)
    assert len(rows) == 8
    assert rows[0]["denominator"] == 0  # W1 empty
    assert rows[1]["numerator"] == 1 and rows[1]["denominator"] == 1 and rows[1]["metric_pct"] == 100.0
