"""Schema normalization layer converting v1 and v2 payloads to CanonicalEvent."""

from __future__ import annotations

from typing import Any

from app.schemas import CanonicalEvent
from app.validation import (
    ACCOUNT_REQUIRED_EVENTS,
    EVENT_TO_STAGE,
    VALID_V1_EVENT_TYPES,
    VALID_V2_EVENT_TYPES,
    EventValidationError,
    parse_epoch_ms,
    parse_iso_timestamp,
    parse_optional_date,
    validate_account,
)


def detect_schema_version(raw: dict[str, Any]) -> int:
    """Detect whether an incoming webhook payload uses schema v1 or v2."""
    sv = raw.get("schema_version")
    if sv == 2 or ("event_type" in raw and "occurred_at" in raw and "data" in raw):
        return 2
    if sv is not None and sv not in (1, 2):
        raise EventValidationError("unsupported_schema_version", f"Unsupported schema_version: {sv!r}")
    if "event_id" in raw and "type" in raw and "ts" in raw:
        return 1
    raise EventValidationError(
        "unrecognized_schema",
        f"Payload keys {sorted(raw.keys())} do not match schema v1 or v2",
    )


def _extract_nonempty_str(value: Any, code: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EventValidationError(code, f"Missing or invalid {field_name}: {value!r}")
    return value.strip()


def _normalize_v1(raw: dict[str, Any]) -> CanonicalEvent:
    event_id = _extract_nonempty_str(raw.get("event_id"), "missing_event_id", "event_id")
    raw_type = _extract_nonempty_str(raw.get("type"), "missing_event_type", "type")
    canonical_type = VALID_V1_EVENT_TYPES.get(raw_type)
    if canonical_type is None:
        raise EventValidationError("unknown_event_type", f"Unknown v1 event type: {raw_type!r}")

    candidate_id = _extract_nonempty_str(raw.get("candidate_id"), "missing_candidate_id", "candidate_id")
    occurred_at, occurred_at_ms = parse_iso_timestamp(raw.get("ts"), field_name="ts")
    account = validate_account(raw.get("account"), required=canonical_type in ACCOUNT_REQUIRED_EVENTS)
    req_raw = raw.get("requirement_id")
    requirement_id = req_raw.strip() if isinstance(req_raw, str) and req_raw.strip() else None

    payload = raw.get("payload")
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise EventValidationError("invalid_payload", "v1 payload must be a JSON object")

    return _build_canonical(
        event_id=event_id,
        schema_version=1,
        raw_type=raw_type,
        canonical_type=canonical_type,
        candidate_id=candidate_id,
        account=account,
        requirement_id=requirement_id,
        occurred_at=occurred_at,
        occurred_at_ms=occurred_at_ms,
        payload=payload,
    )


def _normalize_v2(raw: dict[str, Any]) -> CanonicalEvent:
    event_id = _extract_nonempty_str(raw.get("id"), "missing_event_id", "id")
    raw_type = _extract_nonempty_str(raw.get("event_type"), "missing_event_type", "event_type")
    canonical_type = VALID_V2_EVENT_TYPES.get(raw_type)
    if canonical_type is None:
        raise EventValidationError("unknown_event_type", f"Unknown v2 event type: {raw_type!r}")

    occurred_at, occurred_at_ms = parse_epoch_ms(raw.get("occurred_at"), field_name="occurred_at")

    data = raw.get("data")
    if not isinstance(data, dict):
        raise EventValidationError("invalid_payload", "v2 data field must be a JSON object")

    cand_obj = data.get("candidate")
    cand_id_val = cand_obj.get("id") if isinstance(cand_obj, dict) else None
    candidate_id = _extract_nonempty_str(cand_id_val, "missing_candidate_id", "data.candidate.id")

    account = validate_account(data.get("account_code"), required=canonical_type in ACCOUNT_REQUIRED_EVENTS)
    req_raw = data.get("req_id")
    requirement_id = req_raw.strip() if isinstance(req_raw, str) and req_raw.strip() else None

    # Copy extra fields without duplicating envelope keys
    payload = {k: v for k, v in data.items() if k not in ("candidate", "account_code", "req_id")}

    return _build_canonical(
        event_id=event_id,
        schema_version=2,
        raw_type=raw_type,
        canonical_type=canonical_type,
        candidate_id=candidate_id,
        account=account,
        requirement_id=requirement_id,
        occurred_at=occurred_at,
        occurred_at_ms=occurred_at_ms,
        payload=payload,
    )


def _build_canonical(
    *,
    event_id: str,
    schema_version: int,
    raw_type: str,
    canonical_type: str,
    candidate_id: str,
    account: str | None,
    requirement_id: str | None,
    occurred_at: Any,
    occurred_at_ms: int,
    payload: dict[str, Any],
) -> CanonicalEvent:
    slot_start = None
    slot_timezone = None
    rescheduled = None
    deployment_id = None
    start_date = None
    end_date = None
    sprint_score = None

    if canonical_type == "interview_scheduled":
        slot_start, _ = parse_iso_timestamp(payload.get("slot_start"), field_name="slot_start")
        tz_val = payload.get("slot_timezone")
        slot_timezone = tz_val.strip() if isinstance(tz_val, str) and tz_val.strip() else None
        if "rescheduled" in payload and payload["rescheduled"] is not None:
            rescheduled = bool(payload["rescheduled"])

    elif canonical_type == "sprint_submitted":
        sc = payload.get("score")
        if sc is not None:
            if isinstance(sc, bool) or not isinstance(sc, (int, float)) or not (0 <= sc <= 100):
                raise EventValidationError("invalid_score", f"sprint score must be 0..100, got {sc!r}")
            sprint_score = int(sc)

    elif canonical_type == "deployed":
        deployment_id = _extract_nonempty_str(
            payload.get("deployment_id"), "missing_deployment_id", "deployment_id"
        )
        start_date = parse_optional_date(payload.get("start_date"), "start_date")
        if start_date is None:
            raise EventValidationError("missing_start_date", "start_date is required for deployed events")

    elif canonical_type == "offboarded":
        deployment_id = _extract_nonempty_str(
            payload.get("deployment_id"), "missing_deployment_id", "deployment_id"
        )
        end_date = parse_optional_date(payload.get("end_date"), "end_date")
        if end_date is None:
            raise EventValidationError("missing_end_date", "end_date is required for offboarded events")

    return CanonicalEvent(
        event_id=event_id,
        schema_version=schema_version,  # type: ignore[arg-type]
        raw_event_type=raw_type,
        event_type=canonical_type,
        candidate_id=candidate_id,
        account=account,
        requirement_id=requirement_id,
        occurred_at=occurred_at,
        occurred_at_ms=occurred_at_ms,
        stage=EVENT_TO_STAGE[canonical_type],
        slot_start=slot_start,
        slot_timezone=slot_timezone,
        rescheduled=rescheduled,
        deployment_id=deployment_id,
        start_date=start_date,
        end_date=end_date,
        sprint_score=sprint_score,
        payload=payload,
    )


def normalize_event(raw: Any) -> CanonicalEvent:
    """Normalize a parsed JSON webhook object (v1 or v2) into a CanonicalEvent."""
    if not isinstance(raw, dict):
        raise EventValidationError("invalid_payload", "Webhook body must be a JSON object")
    version = detect_schema_version(raw)
    if version == 2:
        return _normalize_v2(raw)
    return _normalize_v1(raw)
