"""Repository helpers for loading reference data and syncing deployments."""

from __future__ import annotations

import csv
import json
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AgentTrace,
    CandidateCurrentStage,
    DeadLetterEvent,
    Deployment,
    IngestionRun,
    Message,
    ProcessedEvent,
    RawEvent,
    Requirement,
)
from app.schemas import CanonicalEvent


def sync_deployment_from_event(db: Session, event: CanonicalEvent) -> None:
    """Apply deployed / offboarded event updates onto the deployments table idempotently."""
    if event.event_type == "deployed" and event.deployment_id and event.start_date:
        existing = db.get(Deployment, event.deployment_id)
        if existing is None:
            sprint_score = None
            ccs = db.get(CandidateCurrentStage, event.candidate_id)
            if ccs and ccs.latest_sprint_score is not None:
                sprint_score = ccs.latest_sprint_score
            db.add(
                Deployment(
                    deployment_id=event.deployment_id,
                    candidate_id=event.candidate_id,
                    account=event.account or "UNKNOWN",
                    role=None,
                    start_date=event.start_date,
                    end_date=None,
                    sprint_score=sprint_score,
                    source="event",
                )
            )
    elif event.event_type == "offboarded" and event.deployment_id and event.end_date:
        existing = db.get(Deployment, event.deployment_id)
        if existing is not None:
            if existing.end_date is None or event.end_date < existing.end_date:
                existing.end_date = event.end_date
            reason = event.payload.get("reason")
            if isinstance(reason, str):
                existing.offboard_reason = reason
        else:
            # Handle out-of-order offboarded arriving before its deployed event
            db.add(
                Deployment(
                    deployment_id=event.deployment_id,
                    candidate_id=event.candidate_id,
                    account=event.account or "UNKNOWN",
                    role=None,
                    start_date=event.end_date,  # placeholder until deployed event arrives
                    end_date=event.end_date,
                    source="event_offboard_first",
                    offboard_reason=str(event.payload.get("reason") or ""),
                )
            )


def _fix_offboard_first_start_date(db: Session, event: CanonicalEvent) -> None:
    if event.event_type == "deployed" and event.deployment_id and event.start_date:
        existing = db.get(Deployment, event.deployment_id)
        if existing is not None and existing.source == "event_offboard_first":
            existing.start_date = event.start_date
            existing.source = "event"
            if event.account:
                existing.account = event.account


def apply_deployment_event(db: Session, event: CanonicalEvent) -> None:
    _fix_offboard_first_start_date(db, event)
    sync_deployment_from_event(db, event)


def backfill_deployment_sprint_scores(db: Session) -> int:
    """Populate missing sprint_score on event-sourced deployments from processed sprint_submitted events."""
    scores = dict(
        db.execute(
            select(ProcessedEvent.candidate_id, ProcessedEvent.sprint_score).where(
                ProcessedEvent.event_type == "sprint_submitted",
                ProcessedEvent.sprint_score.is_not(None),
            )
        ).all()
    )
    updated = 0
    for dep in db.scalars(select(Deployment).where(Deployment.sprint_score.is_(None))).all():
        if dep.candidate_id in scores:
            dep.sprint_score = scores[dep.candidate_id]
            updated += 1
    db.commit()
    return updated


def load_reference_data(db: Session, data_pack_dir: Path) -> dict[str, int]:
    """Load requirements.csv, deployments.csv, messages.jsonl, and agent_traces.jsonl idempotently."""
    counts = {"requirements": 0, "deployments_csv": 0, "messages": 0, "agent_traces": 0}

    req_path = data_pack_dir / "requirements.csv"
    with req_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if db.get(Requirement, row["requirement_id"]) is None:
                dt = datetime.fromisoformat(row["raised_at"].replace("Z", "+00:00")).astimezone(timezone.utc)
                db.add(
                    Requirement(
                        requirement_id=row["requirement_id"],
                        account=row["account"],
                        role=row["role"],
                        headcount=int(row["headcount"]),
                        min_cgpa=float(row["min_cgpa"]),
                        raised_at=dt,
                        status=row["status"],
                    )
                )
                counts["requirements"] += 1

    dep_path = data_pack_dir / "deployments.csv"
    with dep_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            existing = db.get(Deployment, row["deployment_id"])
            csv_start = date.fromisoformat(row["start_date"])
            csv_end = date.fromisoformat(row["end_date"]) if row["end_date"] else None
            csv_score = int(row["sprint_score"]) if row["sprint_score"] else None
            if existing is None:
                db.add(
                    Deployment(
                        deployment_id=row["deployment_id"],
                        candidate_id=row["candidate_id"],
                        account=row["account"],
                        role=row["role"],
                        start_date=csv_start,
                        end_date=csv_end,
                        sprint_score=csv_score,
                        source="csv",
                    )
                )
                counts["deployments_csv"] += 1
            elif existing.source == "event_offboard_first":
                existing.candidate_id = row["candidate_id"]
                existing.account = row["account"]
                existing.role = row["role"]
                existing.start_date = csv_start
                existing.sprint_score = csv_score
                if csv_end is not None and (existing.end_date is None or csv_end < existing.end_date):
                    existing.end_date = csv_end
                existing.source = "csv"
                counts["deployments_csv"] += 1

    msg_path = data_pack_dir / "messages.jsonl"
    with msg_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            m = json.loads(line)
            if db.get(Message, m["message_id"]) is None:
                db.add(
                    Message(
                        message_id=m["message_id"],
                        channel=m["channel"],
                        recipient_type=m["recipient_type"],
                        recipient_id=m["recipient_id"],
                        account=m["account"],
                        requirement_id=m.get("requirement_id"),
                        template=m["template"],
                        sent_at=datetime.fromisoformat(m["sent_at"].replace("Z", "+00:00")).astimezone(timezone.utc),
                        recipient_timezone=m["recipient_timezone"],
                        delivery_status=m["delivery_status"],
                        error=m.get("error"),
                    )
                )
                counts["messages"] += 1

    trace_path = data_pack_dir / "agent_traces.jsonl"
    with trace_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            t = json.loads(line)
            if db.get(AgentTrace, t["run_id"]) is None:
                db.add(
                    AgentTrace(
                        run_id=t["run_id"],
                        started_at=datetime.fromisoformat(t["started_at"].replace("Z", "+00:00")).astimezone(timezone.utc),
                        account=t["account"],
                        requirement_id=t["requirement_id"],
                        model=t["model"],
                        input_data=t["input"],
                        tool_calls=t["tool_calls"],
                        final_picks=t["final"],
                        latency_ms=int(t["latency_ms"]),
                        tokens=t["tokens"],
                    )
                )
                counts["agent_traces"] += 1

    db.commit()
    return counts


def get_table_counts(db: Session) -> dict[str, int]:
    """Return row counts for core operational tables."""
    return {
        "raw_events": int(db.scalar(select(func.count()).select_from(RawEvent)) or 0),
        "processed_events": int(db.scalar(select(func.count()).select_from(ProcessedEvent)) or 0),
        "candidate_current_stage": int(db.scalar(select(func.count()).select_from(CandidateCurrentStage)) or 0),
        "dead_letter_events": int(db.scalar(select(func.count()).select_from(DeadLetterEvent)) or 0),
        "ingestion_runs": int(db.scalar(select(func.count()).select_from(IngestionRun)) or 0),
        "requirements": int(db.scalar(select(func.count()).select_from(Requirement)) or 0),
        "deployments": int(db.scalar(select(func.count()).select_from(Deployment)) or 0),
        "messages": int(db.scalar(select(func.count()).select_from(Message)) or 0),
        "agent_traces": int(db.scalar(select(func.count()).select_from(AgentTrace)) or 0),
    }
