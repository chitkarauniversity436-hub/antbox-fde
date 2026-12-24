"""Shared pytest fixtures using an isolated temporary SQLite database."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import configure_database, get_session_factory, init_db
from app.main import app


@pytest.fixture()
def db_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    url = f"sqlite:///{tmp_path / 'test_antbox.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("WEBHOOK_API_KEY", "")
    eng = configure_database(url)
    init_db(eng)
    return url


@pytest.fixture()
def db_session(db_url: str):
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        yield db


@pytest.fixture()
def client(db_url: str):
    with TestClient(app) as tc:
        yield tc
