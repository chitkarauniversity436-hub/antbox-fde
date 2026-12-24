"""Tests 3 & 4: Duplicate event handling and full subset double-replay idempotency."""

from fastapi.testclient import TestClient


def test_duplicate_event_ingestion(client: TestClient) -> None:
    payload = {
        "event_id": "evt_dup_0001",
        "type": "sprint_submitted",
        "candidate_id": "C99010",
        "account": None,
        "requirement_id": None,
        "ts": "2026-10-10T12:00:00+05:30",
        "payload": {"score": 77},
    }
    r1 = client.post("/webhooks/events", json=payload).json()
    r2 = client.post("/webhooks/events", json=payload).json()
    assert r1["status"] == "accepted"
    assert r2["status"] == "duplicate"
    assert r2["stage_updated"] is False

    counts = client.get("/health").json()["counts"]
    assert counts["raw_events"] == 1
    assert counts["processed_events"] == 1


def test_replay_batch_twice_produces_identical_state(client: TestClient) -> None:
    batch = [
        {
            "event_id": "evt_rep_1",
            "type": "application_received",
            "candidate_id": "C99011",
            "account": None,
            "requirement_id": None,
            "ts": "2026-10-05T09:00:00+05:30",
            "payload": {},
        },
        {
            "schema_version": 2,
            "id": "evt_rep_2",
            "event_type": "sprint.submitted",
            "occurred_at": 1791266767000,
            "data": {"candidate": {"id": "C99011"}, "account_code": None, "req_id": None, "score": 88},
        },
        {
            "schema_version": 2,
            "id": "evt_rep_3",
            "event_type": "candidate.shortlisted",
            "occurred_at": 1791353167000,
            "data": {"candidate": {"id": "C99011"}, "account_code": "beta", "req_id": "R-BETA-001"},
        },
    ]
    for ev in batch:
        assert client.post("/webhooks/events", json=ev).json()["status"] == "accepted"
    c1 = client.get("/health").json()["counts"]
    p1 = client.get("/pipeline/candidates").json()

    # Replay reversed
    for ev in reversed(batch):
        assert client.post("/webhooks/events", json=ev).json()["status"] == "duplicate"
    c2 = client.get("/health").json()["counts"]
    p2 = client.get("/pipeline/candidates").json()

    assert c1 == c2
    assert p1 == p2
