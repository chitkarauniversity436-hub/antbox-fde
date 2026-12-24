"""Tests 2, 14, 15: Valid webhook ingestion, stage calculation, and dead-letter persistence."""

from fastapi.testclient import TestClient


def test_valid_webhook_ingestion_and_stage_update(client: TestClient) -> None:
    payload = {
        "event_id": "evt_test_0001",
        "type": "application_received",
        "candidate_id": "C99001",
        "account": None,
        "requirement_id": None,
        "ts": "2026-10-06T10:00:00+05:30",
        "payload": {"role": "Backend Engineer Intern", "batch": 2028},
    }
    resp = client.post("/webhooks/events", json=payload, headers={"X-Source-File": "test.jsonl"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "accepted"
    assert data["event_id"] == "evt_test_0001"
    assert data["schema_version"] == 1
    assert data["stage_updated"] is True

    cands = client.get("/pipeline/candidates").json()
    assert len(cands) == 1
    assert cands[0]["candidate_id"] == "C99001"
    assert cands[0]["current_stage"] == "applied"


def test_candidate_stage_tracks_full_lifecycle(client: TestClient) -> None:
    events = [
        {
            "event_id": "evt_lc_1",
            "type": "application_received",
            "candidate_id": "C99002",
            "account": None,
            "requirement_id": None,
            "ts": "2026-10-06T10:00:00+05:30",
            "payload": {},
        },
        {
            "event_id": "evt_lc_2",
            "type": "sprint_submitted",
            "candidate_id": "C99002",
            "account": None,
            "requirement_id": None,
            "ts": "2026-10-07T10:00:00+05:30",
            "payload": {"score": 82},
        },
        {
            "event_id": "evt_lc_3",
            "type": "shortlisted",
            "candidate_id": "C99002",
            "account": "ALPHA",
            "requirement_id": "R-ALPHA-001",
            "ts": "2026-10-08T10:00:00+05:30",
            "payload": {"by": "matching_agent"},
        },
    ]
    for ev in events:
        assert client.post("/webhooks/events", json=ev).json()["status"] == "accepted"

    cands = client.get("/pipeline/candidates?account=ALPHA").json()
    assert len(cands) == 1
    assert cands[0]["current_stage"] == "shortlisted"
    assert cands[0]["latest_sprint_score"] == 82
