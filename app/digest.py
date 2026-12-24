"""Automated daily monitoring digest with strict deterministic SQL facts & LLM grounding validator."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import CONTRACTUAL_TIMEZONES
from app.diagnostics import detect_double_deployments, detect_simultaneous_active_deployments
from app.metrics import _as_utc
from app.models import CandidateCurrentStage, Deployment, Message

TERMINAL_STAGES = frozenset({"deployed", "offboarded"})
DEFAULT_WORK_START = time(9, 0)
DEFAULT_WORK_END = time(18, 0)


def working_hours_between(
    start_dt: datetime,
    end_dt: datetime,
    tz_name: str,
    work_start: time = DEFAULT_WORK_START,
    work_end: time = DEFAULT_WORK_END,
) -> float:
    """Calculate working hours (Mon-Fri, work_start..work_end) in `tz_name` between start_dt and end_dt."""
    tz = ZoneInfo(tz_name)
    s = _as_utc(start_dt).astimezone(tz)
    e = _as_utc(end_dt).astimezone(tz)
    if e <= s:
        return 0.0

    total_seconds = 0.0
    cur_date = s.date()
    end_date = e.date()
    while cur_date <= end_date:
        if cur_date.weekday() < 5:  # Mon..Fri
            day_start = datetime.combine(cur_date, work_start, tzinfo=tz)
            day_end = datetime.combine(cur_date, work_end, tzinfo=tz)
            overlap_start = max(s, day_start)
            overlap_end = min(e, day_end)
            if overlap_end > overlap_start:
                total_seconds += (overlap_end - overlap_start).total_seconds()
        cur_date += timedelta(days=1)

    return round(total_seconds / 3600.0, 2)


def is_within_working_hours(
    dt: datetime,
    tz_name: str,
    work_start: time = DEFAULT_WORK_START,
    work_end: time = DEFAULT_WORK_END,
) -> bool:
    """Return True if `dt` falls on Mon-Fri between work_start (inclusive) and work_end (exclusive)."""
    loc = _as_utc(dt).astimezone(ZoneInfo(tz_name))
    return loc.weekday() < 5 and work_start <= loc.time() < work_end


def build_digest_payload(
    db: Session,
    *,
    as_of: datetime | None = None,
    stuck_threshold_hours: float = 48.0,
) -> dict[str, Any]:
    """Build a strictly factual, database-derived JSON payload for the daily digest."""
    if as_of is None:
        max_dt = db.scalar(select(func.max(CandidateCurrentStage.last_occurred_at)))
        as_of = _as_utc(max_dt) if max_dt else datetime.now(timezone.utc)
    else:
        as_of = _as_utc(as_of)

    # 1. Stuck candidates (> 48 working hours in same non-terminal pipeline stage)
    stuck: list[dict[str, Any]] = []
    stages = db.scalars(select(CandidateCurrentStage)).all()
    for c in stages:
        if c.current_stage in TERMINAL_STAGES:
            continue
        acc = c.last_account
        tz_name = CONTRACTUAL_TIMEZONES.get(acc or "", "Asia/Kolkata")
        wh = working_hours_between(c.last_occurred_at, as_of, tz_name)
        if wh > stuck_threshold_hours:
            stuck.append(
                {
                    "candidate_id": c.candidate_id,
                    "account": acc or "UNASSIGNED",
                    "stage": c.current_stage,
                    "requirement_id": c.last_requirement_id or "",
                    "last_event_id": c.last_event_id,
                    "last_occurred_at": _as_utc(c.last_occurred_at).astimezone(ZoneInfo(tz_name)).isoformat(),
                    "working_hours_stuck": wh,
                    "timezone": tz_name,
                }
            )
    stuck.sort(key=lambda x: (-x["working_hours_stuck"], x["candidate_id"]))

    # 2. Candidates active on two accounts simultaneously (plus scheduled-while-deployed)
    dual_deployments = detect_simultaneous_active_deployments(db)
    scheduled_while_deployed = detect_double_deployments(db)

    # 3. Messages sent outside recipient's working hours
    msgs = db.scalars(select(Message).order_by(Message.sent_at, Message.message_id)).all()
    off_hours_msgs: list[dict[str, Any]] = []
    off_hours_by_group: dict[str, int] = defaultdict(int)
    for m in msgs:
        if not is_within_working_hours(m.sent_at, m.recipient_timezone):
            loc = _as_utc(m.sent_at).astimezone(ZoneInfo(m.recipient_timezone))
            group_key = f"{m.account}:{m.recipient_type}:{m.template}"
            off_hours_by_group[group_key] += 1
            off_hours_msgs.append(
                {
                    "message_id": m.message_id,
                    "account": m.account,
                    "recipient_type": m.recipient_type,
                    "recipient_id": m.recipient_id,
                    "template": m.template,
                    "sent_at_local": loc.isoformat(),
                    "recipient_timezone": m.recipient_timezone,
                    "delivery_status": m.delivery_status,
                }
            )

    # Summary counts
    return {
        "as_of_utc": as_of.isoformat(),
        "stuck_threshold_working_hours": stuck_threshold_hours,
        "summary": {
            "stuck_candidates_count": len(stuck),
            "dual_active_deployments_count": len(dual_deployments),
            "scheduled_while_deployed_count": len(scheduled_while_deployed),
            "off_hours_messages_count": len(off_hours_msgs),
            "off_hours_partner_notices_count": sum(
                1 for m in off_hours_msgs if m["recipient_type"] == "partner_interviewer"
            ),
        },
        "stuck_candidates": stuck,
        "dual_active_deployments": dual_deployments,
        "scheduled_while_deployed": scheduled_while_deployed,
        "off_hours_by_group": dict(sorted(off_hours_by_group.items())),
        "off_hours_partner_notices_sample": [
            m for m in off_hours_msgs if m["recipient_type"] == "partner_interviewer"
        ][:20],
    }


def render_deterministic_digest(payload: dict[str, Any], top_n: int = 15) -> str:
    """Render deterministic Markdown daily digest strictly from the factual SQL payload (no LLM)."""
    s = payload["summary"]
    lines = [
        f"# AntBox Daily Operations Digest — {payload['as_of_utc'][:10]}",
        "",
        f"**Snapshot (UTC):** `{payload['as_of_utc']}`  ",
        f"**Stuck threshold:** `> {payload['stuck_threshold_working_hours']} working hours` (Mon–Fri, 09:00–18:00 account local time)",
        "",
        "## Executive Summary",
        "",
        f"- **Stuck candidates:** {s['stuck_candidates_count']}",
        f"- **Dual active deployments (two accounts):** {s['dual_active_deployments_count']}",
        f"- **Scheduled while actively deployed elsewhere:** {s['scheduled_while_deployed_count']}",
        f"- **Messages sent outside recipient working hours:** {s['off_hours_messages_count']} "
        f"(partner notices: {s['off_hours_partner_notices_count']})",
        "",
        f"## 1. Stuck Candidates (Top {min(top_n, len(payload['stuck_candidates']))} of {s['stuck_candidates_count']})",
        "",
        "| Candidate | Account | Stage | Req ID | Working Hours Stuck | Last Event | Last Occurred (Local) |",
        "| --- | --- | --- | --- | ---: | --- | --- |",
    ]
    for item in payload["stuck_candidates"][:top_n]:
        lines.append(
            f"| {item['candidate_id']} | {item['account']} | {item['stage']} | {item['requirement_id'] or '-'} | "
            f"{item['working_hours_stuck']} | `{item['last_event_id']}` | {item['last_occurred_at']} |"
        )

    lines.extend(
        [
            "",
            "## 2. Double-Deployment Risks",
            "",
            f"- **Simultaneous active deployments:** {s['dual_active_deployments_count']}",
            f"- **Interviews scheduled while actively deployed at another partner:** {s['scheduled_while_deployed_count']}",
            "",
        ]
    )
    if payload["scheduled_while_deployed"]:
        lines.extend(
            [
                "| Account | Requirement | Candidate | Event ID | Active At | Deployment | Attended |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for item in payload["scheduled_while_deployed"][:top_n]:
            lines.append(
                f"| {item['account']} | {item['requirement_id']} | {item['candidate_id']} | `{item['event_id']}` | "
                f"{item['active_at_account']} | {item['active_deployment_id']} | {'Yes' if item['attended'] else 'No'} |"
            )

    lines.extend(
        [
            "",
            "## 3. Messages Sent Outside Recipient Working Hours",
            "",
            "| Group (Account:Recipient:Template) | Count |",
            "| --- | ---: |",
        ]
    )
    for group_key, cnt in payload["off_hours_by_group"].items():
        lines.append(f"| {group_key} | {cnt} |")

    lines.append("")
    return "\n".join(lines)


# Grounding validator: ensures optional LLM summary never hallucinates or alters factual tokens
_CANDIDATE_RE = re.compile(r"\bC\d{5}\b")
_EVENT_RE = re.compile(r"\bevt_[0-9a-f]{12,}\b")
_REQ_RE = re.compile(r"\bR-(?:ALPHA|BETA|GAMMA)-\d{3}\b")
_ACCOUNT_RE = re.compile(r"\b(ALPHA|BETA|GAMMA|DELTA|OMEGA|SIGMA)\b")
_DATE_RE = re.compile(r"(?<!\d)20\d{2}-\d{2}-\d{2}(?!\d)")
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_-])\d+(?:\.\d+)?(?![A-Za-z0-9_-])")


def _extract_fact_tokens(payload: dict[str, Any]) -> dict[str, set[str]]:
    raw = str(payload)
    # Collect explicit allowed tokens from the structured payload
    dates = set(_DATE_RE.findall(raw))
    nums = set(_NUM_RE.findall(raw))
    # Also allow integer forms of rounded floats (e.g., 48 for 48.0)
    for n in list(nums):
        if n.endswith(".0"):
            nums.add(n[:-2])
    return {
        "candidates": set(_CANDIDATE_RE.findall(raw)),
        "events": set(_EVENT_RE.findall(raw)),
        "requirements": set(_REQ_RE.findall(raw)),
        "accounts": set(_ACCOUNT_RE.findall(raw)),
        "dates": dates,
        "numbers": nums,
    }


def validate_llm_grounding(generated_text: str, payload: dict[str, Any]) -> list[str]:
    """Fail-closed validator checking that generated text introduces zero unsupported facts.

    Returns a list of violation descriptions; empty list means strictly grounded.
    """
    allowed = _extract_fact_tokens(payload)
    violations: list[str] = []

    for label, pattern, key in (
        ("candidate_id", _CANDIDATE_RE, "candidates"),
        ("event_id", _EVENT_RE, "events"),
        ("requirement_id", _REQ_RE, "requirements"),
        ("account", _ACCOUNT_RE, "accounts"),
        ("date", _DATE_RE, "dates"),
    ):
        found = set(pattern.findall(generated_text))
        extra = sorted(found - allowed[key])
        if extra:
            violations.append(f"Unsupported {label}(s) not in SQL payload: {extra}")

    # Remove markdown heading numbers, IDs, dates, and HH:MM timestamps before checking numeric counts
    scrubbed = re.sub(r"(?m)^#{1,6}\s+\d+\.\s+", "", generated_text)
    scrubbed = _EVENT_RE.sub("", scrubbed)
    scrubbed = _CANDIDATE_RE.sub("", scrubbed)
    scrubbed = _REQ_RE.sub("", scrubbed)
    scrubbed = _DATE_RE.sub("", scrubbed)
    scrubbed = re.sub(r"(?<!\d)\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?!\d)", "", scrubbed)
    found_nums = set(_NUM_RE.findall(scrubbed))
    extra_nums = sorted(found_nums - allowed["numbers"])
    if extra_nums:
        violations.append(f"Unsupported number(s) not in SQL payload: {extra_nums}")

    return violations
