"""Tests 12 & 13: Out-of-order events and deterministic equal-timestamp tie-breaking."""

from fastapi.testclient import TestClient


def test_out_of_order_event_does_not_overwrite_newer_stage(client: TestClient) -> None:
    newer = {
        "schema_version": 2,
        "id": "evt_ooo_new",
        "event_type": "interview.scheduled",
        "occurred_at": 1792000000000,
        "data": {
            "candidate": {"id": "C99020"},
            "account_code": "gamma",
            "req_id": "R-GAMMA-001",
            "slot_start": "2026-10-16T14:00:00+05:30",
            "slot_timezone": "Asia/Kolkata",
        },
    }
    older = {
        "event_id": "evt_ooo_old",
        "type": "sprint_submitted",
        "candidate_id": "C99020",
        "account": None,
        "requirement_id": None,
        "ts": "2026-10-10T09:00:00+05:30",
        "payload": {"score": 91},
    }
    r_new = client.post("/webhooks/events", json=newer).json()
    r_old = client.post("/webhooks/events", json=older).json()
    assert r_new["status"] == "accepted" and r_new["stage_updated"] is True
    assert r_old["status"] == "accepted" and r_old["stage_updated"] is False

    cand = client.get("/pipeline/candidates").json()[0]
    assert cand["current_stage"] == "interview_scheduled"
    assert cand["last_event_id"] == "evt_ooo_new"
    # Backfilled sprint score must still be preserved!
    assert cand["latest_sprint_score"] == 91


def test_equal_timestamp_tie_breaking_deterministic(client: TestClient) -> None:
    ts_ms = 1792005000000
    ev_short = {
        "schema_version": 2,
        "id": "evt_tie_a",
        "event_type": "candidate.shortlisted",
        "occurred_at": ts_ms,
        "data": {"candidate": {"id": "C99021"}, "account_code": "alpha", "req_id": "R-ALPHA-001"},
    }
    ev_sched = {
        "schema_version": 2,
        "id": "evt_tie_b",
        "event_type": "interview.scheduled",
        "occurred_at": ts_ms,
        "data": {
            "candidate": {"id": "C99021"},
            "account_code": "alpha",
            "req_id": "R-ALPHA-001",
            "slot_start": "2026-10-16T10:00:00-07:00",
            "slot_timezone": "America/Los_Angeles",
        },
    }
    # Even when scheduled arrives first, shortlisted cannot overwrite it
    assert client.post("/webhooks/events", json=ev_sched).json()["stage_updated"] is True
    assert client.post("/webhooks/events", json=ev_short).json()["stage_updated"] is False
    assert client.get("/pipeline/candidates").json()[0]["current_stage"] == "interview_scheduled"
