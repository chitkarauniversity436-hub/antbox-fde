"""Test 1: Health endpoint."""

from fastapi.testclient import TestClient


def test_health_endpoint_ok(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert "raw_events" in body["counts"]
    assert "dead_letter_events" in body["counts"]
    assert body["counts"]["raw_events"] == 0
