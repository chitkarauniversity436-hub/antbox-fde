"""Transactional, idempotent webhook ingestion service."""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import DeadLetterEvent, ProcessedEvent, RawEvent
from app.normalization import normalize_event
from app.repositories import apply_deployment_event
from app.schemas import WebhookResponse
from app.stage_tracker import update_candidate_stage
from app.validation import EventValidationError

logger = logging.getLogger(__name__)


def _record_dead_letter(
    db: Session,
    *,
    raw_text: str,
    error_code: str,
    error_reason: str,
    source_file: str | None = None,
) -> DeadLetterEvent:
    dl = DeadLetterEvent(
        raw_payload=raw_text,
        error_code=error_code,
        error_reason=error_reason,
        source_file=source_file,
        status="quarantined",
    )
    db.add(dl)
    db.commit()
    db.refresh(dl)
    logger.warning(
        "Dead-lettered event id=%s code=%s source=%s reason=%s",
        dl.id,
        error_code,
        source_file,
        error_reason,
    )
    return dl


def ingest_raw_body(
    db: Session,
    raw_body: str | bytes,
    *,
    source_file: str | None = None,
    ingestion_run_id: int | None = None,
) -> WebhookResponse:
    """Parse raw HTTP body, validate, normalize, deduplicate, and persist in one transaction."""
    if isinstance(raw_body, bytes):
        raw_text = raw_body.decode("utf-8", errors="replace")
    else:
        raw_text = raw_body

    if not raw_text or not raw_text.strip():
        dl = _record_dead_letter(
            db,
            raw_text=raw_text,
            error_code="empty_body",
            error_reason="Request body is empty",
            source_file=source_file,
        )
        return WebhookResponse(
            status="dead_lettered",
            error_code="empty_body",
            error_reason="Request body is empty",
            dead_letter_id=dl.id,
        )

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        dl = _record_dead_letter(
            db,
            raw_text=raw_text,
            error_code="invalid_json",
            error_reason=f"Malformed JSON: {exc.msg} at line {exc.lineno} col {exc.colno}",
            source_file=source_file,
        )
        return WebhookResponse(
            status="dead_lettered",
            error_code="invalid_json",
            error_reason=dl.error_reason,
            dead_letter_id=dl.id,
        )

    return ingest_event_dict(
        db,
        parsed,
        raw_text=raw_text,
        source_file=source_file,
        ingestion_run_id=ingestion_run_id,
    )


def ingest_event_dict(
    db: Session,
    payload: Any,
    *,
    raw_text: str | None = None,
    source_file: str | None = None,
    ingestion_run_id: int | None = None,
) -> WebhookResponse:
    """Validate, normalize, deduplicate, and store a parsed webhook JSON object."""
    serialized = raw_text if raw_text is not None else json.dumps(payload, default=str)

    try:
        canonical = normalize_event(payload)
    except EventValidationError as exc:
        dl = _record_dead_letter(
            db,
            raw_text=serialized,
            error_code=exc.code,
            error_reason=exc.reason,
            source_file=source_file,
        )
        return WebhookResponse(
            status="dead_lettered",
            error_code=exc.code,
            error_reason=exc.reason,
            dead_letter_id=dl.id,
        )

    # Fast pre-check for duplicate event_id (uniqueness constraint still guards concurrent races)
    existing_raw_id = db.scalar(
        select(RawEvent.id).where(RawEvent.event_id == canonical.event_id)
    )
    if existing_raw_id is not None:
        return WebhookResponse(
            status="duplicate",
            event_id=canonical.event_id,
            schema_version=canonical.schema_version,
            stage_updated=False,
        )

    try:
        raw_row = RawEvent(
            event_id=canonical.event_id,
            schema_version=canonical.schema_version,
            raw_event_type=canonical.raw_event_type,
            raw_payload=payload,
            source_file=source_file,
            ingestion_run_id=ingestion_run_id,
        )
        db.add(raw_row)
        db.flush()  # Obtain raw_row.id and enforce UNIQUE(event_id)

        processed_row = ProcessedEvent(
            event_id=canonical.event_id,
            raw_event_id=raw_row.id,
            schema_version=canonical.schema_version,
            event_type=canonical.event_type,
            candidate_id=canonical.candidate_id,
            account=canonical.account,
            requirement_id=canonical.requirement_id,
            occurred_at=canonical.occurred_at,
            occurred_at_ms=canonical.occurred_at_ms,
            stage=canonical.stage,
            slot_start=canonical.slot_start,
            slot_timezone=canonical.slot_timezone,
            rescheduled=canonical.rescheduled,
            deployment_id=canonical.deployment_id,
            start_date=canonical.start_date,
            end_date=canonical.end_date,
            sprint_score=canonical.sprint_score,
            payload=canonical.payload,
        )
        db.add(processed_row)
        db.flush()  # Ensure processed_events row exists before candidate_current_stage FK insert

        stage_updated = update_candidate_stage(db, canonical)
        apply_deployment_event(db, canonical)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        err_msg = str(exc.orig).lower()
        if "unique" in err_msg and "event_id" in err_msg:
            return WebhookResponse(
                status="duplicate",
                event_id=canonical.event_id,
                schema_version=canonical.schema_version,
                stage_updated=False,
            )
        raise

    return WebhookResponse(
        status="accepted",
        event_id=canonical.event_id,
        schema_version=canonical.schema_version,
        stage_updated=stage_updated,
    )
