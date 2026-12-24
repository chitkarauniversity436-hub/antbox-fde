"""FastAPI application for AntBox webhook ingestion, health checks, and analytics."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings, load_all_account_configs, validate_account_config
from app.database import get_db, init_db
from app.diagnostics import (
    analyze_agent_traces,
    analyze_alpha_timezone_impact,
    analyze_beta_sprint_backtest,
    analyze_gamma_reminders,
    detect_double_deployments,
)
from app.digest import build_digest_payload, render_deterministic_digest
from app.ingestion import ingest_raw_body
from app.logging_config import configure_logging
from app.metrics import compute_all_metrics
from app.models import CandidateCurrentStage, DeadLetterEvent
from app.repositories import get_table_counts
from app.schemas import HealthResponse, WebhookResponse

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logger.info("AntBox FDE API initialized")
    yield


app = FastAPI(
    title="AntBox FDE Pipeline API",
    description="Idempotent, out-of-order-safe webhook ingestion and contractual SLA monitoring service.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", response_model=HealthResponse, tags=["ops"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify service and database connectivity with live table counts."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        counts = get_table_counts(db)
        return HealthResponse(
            status="ok",
            database="connected",
            environment=settings.app_env,
            counts=counts,
            timestamp=datetime.now(timezone.utc),
        )
    except Exception as exc:
        logger.exception("Health check database failure: %s", exc)
        return HealthResponse(
            status="degraded",
            database="error",
            environment=settings.app_env,
            counts={},
            timestamp=datetime.now(timezone.utc),
        )


@app.post("/webhooks/events", response_model=WebhookResponse, tags=["webhooks"])
async def receive_webhook_event(
    request: Request,
    db: Session = Depends(get_db),
    x_source_file: str | None = Header(default=None, alias="X-Source-File"),
    x_ingestion_run_id: int | None = Header(default=None, alias="X-Ingestion-Run-Id"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> WebhookResponse:
    """Ingest a single webhook event (schema v1 or v2) with idempotency and dead-lettering."""
    expected_key = get_settings().webhook_api_key
    if expected_key and x_api_key != expected_key:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header")

    raw_body = await request.body()
    return ingest_raw_body(
        db,
        raw_body,
        source_file=x_source_file,
        ingestion_run_id=x_ingestion_run_id,
    )


@app.get("/metrics", tags=["analytics"])
def get_weekly_metrics(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return 8-week contractual metrics for ALPHA, BETA, and GAMMA."""
    data = compute_all_metrics(db)
    return {
        "ALPHA": data["ALPHA"],
        "BETA": data["BETA"],
        "GAMMA": data["GAMMA"],
    }


@app.get("/dead-letters", tags=["ops"])
def list_dead_letters(
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Inspect quarantined dead-letter events."""
    rows = (
        db.query(DeadLetterEvent)
        .order_by(DeadLetterEvent.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "error_code": r.error_code,
            "error_reason": r.error_reason,
            "source_file": r.source_file,
            "received_at": r.received_at.isoformat(),
            "status": r.status,
            "raw_payload": r.raw_payload,
        }
        for r in rows
    ]


@app.get("/pipeline/candidates", tags=["analytics"])
def list_candidates(
    stage: str | None = None,
    account: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List current candidate stages computed from event occurrence timestamps."""
    q = db.query(CandidateCurrentStage)
    if stage:
        q = q.filter(CandidateCurrentStage.current_stage == stage)
    if account:
        q = q.filter(CandidateCurrentStage.last_account == account.upper())
    rows = q.order_by(CandidateCurrentStage.last_occurred_at.desc()).limit(limit).all()
    return [
        {
            "candidate_id": r.candidate_id,
            "current_stage": r.current_stage,
            "last_event_id": r.last_event_id,
            "last_event_type": r.last_event_type,
            "last_occurred_at": r.last_occurred_at.isoformat(),
            "last_account": r.last_account,
            "last_requirement_id": r.last_requirement_id,
            "latest_sprint_score": r.latest_sprint_score,
        }
        for r in rows
    ]


@app.get("/diagnostics", tags=["analytics"])
def get_diagnostics(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return read-only root-cause diagnostic summaries and config validation."""
    cfgs = load_all_account_configs()
    cfg_issues = {acc: validate_account_config(c) for acc, c in cfgs.items()}
    return {
        "config_issues": cfg_issues,
        "alpha_timezone_impact": analyze_alpha_timezone_impact(db),
        "beta_sprint_backtest": analyze_beta_sprint_backtest(db),
        "gamma_reminders": analyze_gamma_reminders(db),
        "double_deployments_count": len(detect_double_deployments(db)),
        "agent_traces_summary": analyze_agent_traces(db),
    }


@app.get("/digest", tags=["ops"])
def get_daily_digest(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Generate deterministic daily operations digest directly from DB records."""
    payload = build_digest_payload(db)
    return {"summary": payload["summary"], "markdown": render_deterministic_digest(payload), "payload": payload}
