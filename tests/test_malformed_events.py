"""Tests 9, 10, 11, 15: Malformed JSON, missing fields, invalid timestamps, and dead-lettering."""

from fastapi.testclient import TestClient


def test_malformed_json_dead_lettered(client: TestClient) -> None:
    resp = client.post(
        "/webhooks/events",
        content=b'{"event_id": "evt_trunc", "type": "sprint_su',
        headers={"Content-Type": "application/json", "X-Source-File": "bad.jsonl"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "dead_lettered"
    assert data["error_code"] == "invalid_json"
    dls = client.get("/dead-letters").json()
    assert len(dls) == 1
    assert dls[0]["source_file"] == "bad.jsonl"


def test_missing_candidate_id_dead_lettered(client: TestClient) -> None:
    payload = {
        "event_id": "evt_nocand",
        "type": "application_received",
        "candidate_id": None,
        "account": None,
        "requirement_id": None,
        "ts": "2026-10-08T10:00:00+05:30",
        "payload": {},
    }
    data = client.post("/webhooks/events", json=payload).json()
    assert data["status"] == "dead_lettered"
    assert data["error_code"] == "missing_candidate_id"


def test_invalid_timestamp_dead_lettered(client: TestClient) -> None:
    for bad_ts in ("", "yesterday", "2026-13-01T10:00:00", "32/10/2026 10:00"):
        payload = {
            "event_id": f"evt_badts_{bad_ts}",
            "type": "sprint_submitted",
            "candidate_id": "C00001",
            "account": None,
            "requirement_id": None,
            "ts": bad_ts,
            "payload": {"score": 50},
        }
        data = client.post("/webhooks/events", json=payload).json()
        assert data["status"] == "dead_lettered"
        assert data["error_code"] == "invalid_timestamp"


def test_invalid_account_typo_dead_lettered(client: TestClient) -> None:
    payload = {
        "event_id": "evt_badacc",
        "type": "shortlisted",
        "candidate_id": "C00001",
        "account": "gama",
        "requirement_id": "R-GAMMA-001",
        "ts": "2026-10-08T10:00:00+05:30",
        "payload": {},
    }
    data = client.post("/webhooks/events", json=payload).json()
    assert data["status"] == "dead_lettered"
    assert data["error_code"] == "invalid_account"
