"""Exact contractual weekly metrics engine (matches sql/*_metrics.sql views)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import CONTRACTUAL_TIMEZONES, REPORTING_WEEK_END, REPORTING_WEEK_START
from app.models import Deployment, ProcessedEvent, Requirement

ALPHA_TZ = ZoneInfo(CONTRACTUAL_TIMEZONES["ALPHA"])
BETA_TZ = ZoneInfo(CONTRACTUAL_TIMEZONES["BETA"])
GAMMA_TZ = ZoneInfo(CONTRACTUAL_TIMEZONES["GAMMA"])

REPORTING_WEEKS: list[date] = [
    date.fromisoformat(REPORTING_WEEK_START) + timedelta(days=7 * i) for i in range(8)
]


def add_business_days(dt_local: datetime, n: int = 5) -> datetime:
    """Add `n` business days (Mon-Fri) preserving the same clock time in local timezone."""
    cur = dt_local
    added = 0
    while added < n:
        cur = cur + timedelta(days=1)
        if cur.weekday() < 5:
            added += 1
    return cur


def week_monday(d: date) -> date:
    """Return the Monday of the week containing `d`."""
    return d - timedelta(days=d.weekday())


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _latest_scheduled_interviews(
    db: Session,
) -> dict[tuple[str, str, str], ProcessedEvent]:
    """Return the latest interview_scheduled event per (account, requirement_id, candidate_id) by occurrence time."""
    rows = db.scalars(
        select(ProcessedEvent).where(ProcessedEvent.event_type == "interview_scheduled")
    ).all()
    latest: dict[tuple[str, str, str], ProcessedEvent] = {}
    for ev in rows:
        if not ev.account or not ev.requirement_id:
            continue
        key = (ev.account, ev.requirement_id, ev.candidate_id)
        prev = latest.get(key)
        if prev is None or (ev.occurred_at_ms, ev.event_id) > (prev.occurred_at_ms, prev.event_id):
            latest[key] = ev
    return latest


def _attended_pairs(db: Session) -> set[tuple[str, str, str]]:
    rows = db.execute(
        select(
            ProcessedEvent.account,
            ProcessedEvent.requirement_id,
            ProcessedEvent.candidate_id,
        ).where(ProcessedEvent.event_type == "interview_attended")
    ).all()
    return {(a, r, c) for a, r, c in rows if a and r}


def _active_other_deployments(
    deployments_by_cand: dict[str, list[Deployment]],
    candidate_id: str,
    own_account: str,
    when_date: date,
) -> list[Deployment]:
    res: list[Deployment] = []
    for d in deployments_by_cand.get(candidate_id, []):
        if d.account != own_account and d.start_date <= when_date and (d.end_date is None or d.end_date >= when_date):
            res.append(d)
    return res


def compute_alpha_metrics(db: Session) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute ALPHA weekly SLA metrics and per-requirement evidence."""
    max_utc_raw = db.scalar(select(func.max(ProcessedEvent.occurred_at)))
    max_la = _as_utc(max_utc_raw).astimezone(ALPHA_TZ) if max_utc_raw else datetime.fromisoformat(REPORTING_WEEK_END).replace(tzinfo=ALPHA_TZ)

    reqs = db.scalars(
        select(Requirement).where(Requirement.account == "ALPHA").order_by(Requirement.raised_at, Requirement.requirement_id)
    ).all()
    latest_sched = _latest_scheduled_interviews(db)
    deps_by_cand: dict[str, list[Deployment]] = defaultdict(list)
    for d in db.scalars(select(Deployment)).all():
        deps_by_cand[d.candidate_id].append(d)

    # Index latest scheduled by requirement
    sched_by_req: dict[str, list[ProcessedEvent]] = defaultdict(list)
    for (acc, rid, _cid), ev in latest_sched.items():
        if acc == "ALPHA":
            sched_by_req[rid].append(ev)

    weekly_buckets: dict[date, dict[str, Any]] = {
        w: {"raised": 0, "pending": 0, "met": 0, "denom": 0} for w in REPORTING_WEEKS
    }
    evidence: list[dict[str, Any]] = []

    for req in reqs:
        raised_la = _as_utc(req.raised_at).astimezone(ALPHA_TZ)
        deadline_la = add_business_days(raised_la, 5)
        wk = week_monday(raised_la.date())
        is_pending = deadline_la > max_la

        qualifying_cands: set[str] = set()
        cand_details: list[dict[str, Any]] = []
        for ev in sorted(sched_by_req.get(req.requirement_id, []), key=lambda x: (x.occurred_at_ms, x.event_id)):
            sched_la = _as_utc(ev.occurred_at).astimezone(ALPHA_TZ)
            slot_la = _as_utc(ev.slot_start).astimezone(ALPHA_TZ) if ev.slot_start else None
            in_sla = sched_la <= deadline_la
            in_hours = bool(
                slot_la is not None
                and slot_la.weekday() < 5
                and time(9, 0) <= slot_la.time() < time(17, 0)
            )
            others = _active_other_deployments(deps_by_cand, ev.candidate_id, "ALPHA", sched_la.date())
            is_qual = in_sla and in_hours and len(others) == 0
            if is_qual:
                qualifying_cands.add(ev.candidate_id)
            cand_details.append(
                {
                    "account": "ALPHA",
                    "week_start": wk.isoformat(),
                    "requirement_id": req.requirement_id,
                    "candidate_id": ev.candidate_id,
                    "event_id": ev.event_id,
                    "raised_at_local": raised_la.isoformat(),
                    "deadline_local": deadline_la.isoformat(),
                    "scheduled_at_local": sched_la.isoformat(),
                    "slot_start_local": slot_la.isoformat() if slot_la else "",
                    "slot_timezone": ev.slot_timezone or "",
                    "in_sla": in_sla,
                    "in_working_hours": in_hours,
                    "double_deployed": len(others) > 0,
                    "other_deployment_ids": ",".join(d.deployment_id for d in others),
                    "qualifies": is_qual,
                    "requirement_status": "PENDING" if is_pending else ("MET" if len(qualifying_cands) >= 3 else "MISSED"),
                }
            )

        is_met = (not is_pending) and (len(qualifying_cands) >= 3)
        final_status = "PENDING" if is_pending else ("MET" if is_met else "MISSED")
        for cd in cand_details:
            cd["requirement_status"] = final_status
        evidence.extend(cand_details)

        if wk in weekly_buckets:
            weekly_buckets[wk]["raised"] += 1
            if is_pending:
                weekly_buckets[wk]["pending"] += 1
            else:
                weekly_buckets[wk]["denom"] += 1
                if is_met:
                    weekly_buckets[wk]["met"] += 1

    rows: list[dict[str, Any]] = []
    for w in REPORTING_WEEKS:
        b = weekly_buckets[w]
        pct = round(100.0 * b["met"] / b["denom"], 1) if b["denom"] > 0 else None
        rows.append(
            {
                "account": "ALPHA",
                "week_start": w.isoformat(),
                "week_end": (w + timedelta(days=6)).isoformat(),
                "timezone": "America/Los_Angeles",
                "metric_name": "requirements_met_pct",
                "numerator": b["met"],
                "denominator": b["denom"],
                "pending": b["pending"],
                "metric_pct": pct,
                "target": "100% (>=3 candidates in 5 business days)",
                "status": "PENDING" if b["denom"] == 0 else ("PASS" if pct == 100.0 else "BREACH"),
            }
        )
    return rows, evidence


def compute_beta_metrics(db: Session) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute BETA weekly day-90 retention metrics and per-deployment evidence."""
    deps = db.scalars(
        select(Deployment).where(Deployment.account == "BETA").order_by(Deployment.start_date, Deployment.deployment_id)
    ).all()
    weekly_buckets: dict[date, dict[str, int]] = {
        w: {"retained": 0, "denom": 0} for w in REPORTING_WEEKS
    }
    evidence: list[dict[str, Any]] = []
    for d in deps:
        day90 = d.start_date + timedelta(days=90)
        wk = week_monday(day90)
        retained = (d.end_date is None) or (d.end_date > day90)
        if wk in weekly_buckets:
            weekly_buckets[wk]["denom"] += 1
            if retained:
                weekly_buckets[wk]["retained"] += 1
            evidence.append(
                {
                    "account": "BETA",
                    "week_start": wk.isoformat(),
                    "deployment_id": d.deployment_id,
                    "candidate_id": d.candidate_id,
                    "start_date": d.start_date.isoformat(),
                    "day_90_date": day90.isoformat(),
                    "end_date": d.end_date.isoformat() if d.end_date else "",
                    "sprint_score": d.sprint_score if d.sprint_score is not None else "",
                    "source": d.source,
                    "retained_day_90": retained,
                    "status": "RETAINED" if retained else "CHURNED_BY_DAY_90",
                }
            )

    rows: list[dict[str, Any]] = []
    for w in REPORTING_WEEKS:
        b = weekly_buckets[w]
        pct = round(100.0 * b["retained"] / b["denom"], 1) if b["denom"] > 0 else None
        rows.append(
            {
                "account": "BETA",
                "week_start": w.isoformat(),
                "week_end": (w + timedelta(days=6)).isoformat(),
                "timezone": "Europe/Berlin",
                "metric_name": "day_90_retention_pct",
                "numerator": b["retained"],
                "denominator": b["denom"],
                "pending": 0,
                "metric_pct": pct,
                "target": ">= 90.0%",
                "status": "NO_DATA" if pct is None else ("PASS" if pct >= 90.0 else "BREACH"),
            }
        )
    return rows, evidence


def compute_gamma_metrics(db: Session) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute GAMMA weekly interview no-show rate and per-interview evidence."""
    latest_sched = _latest_scheduled_interviews(db)
    attended = _attended_pairs(db)

    weekly_buckets: dict[date, dict[str, int]] = {
        w: {"noshows": 0, "denom": 0} for w in REPORTING_WEEKS
    }
    evidence: list[dict[str, Any]] = []
    for (acc, rid, cid), ev in sorted(latest_sched.items(), key=lambda item: (item[1].slot_start or item[1].occurred_at, item[1].event_id)):
        if acc != "GAMMA" or ev.slot_start is None:
            continue
        slot_ist = _as_utc(ev.slot_start).astimezone(GAMMA_TZ)
        wk = week_monday(slot_ist.date())
        is_attended = (acc, rid, cid) in attended
        if wk in weekly_buckets:
            weekly_buckets[wk]["denom"] += 1
            if not is_attended:
                weekly_buckets[wk]["noshows"] += 1
            evidence.append(
                {
                    "account": "GAMMA",
                    "week_start": wk.isoformat(),
                    "requirement_id": rid,
                    "candidate_id": cid,
                    "event_id": ev.event_id,
                    "slot_start_ist": slot_ist.isoformat(),
                    "scheduled_at_ist": _as_utc(ev.occurred_at).astimezone(GAMMA_TZ).isoformat(),
                    "rescheduled": bool(ev.rescheduled),
                    "attended": is_attended,
                    "status": "ATTENDED" if is_attended else "NO_SHOW",
                }
            )

    rows: list[dict[str, Any]] = []
    for w in REPORTING_WEEKS:
        b = weekly_buckets[w]
        pct = round(100.0 * b["noshows"] / b["denom"], 1) if b["denom"] > 0 else None
        rows.append(
            {
                "account": "GAMMA",
                "week_start": w.isoformat(),
                "week_end": (w + timedelta(days=6)).isoformat(),
                "timezone": "Asia/Kolkata",
                "metric_name": "no_show_rate_pct",
                "numerator": b["noshows"],
                "denominator": b["denom"],
                "pending": 0,
                "metric_pct": pct,
                "target": "< 10.0%",
                "status": "NO_DATA" if pct is None else ("PASS" if pct < 10.0 else "BREACH"),
            }
        )
    return rows, evidence


def compute_all_metrics(db: Session) -> dict[str, Any]:
    """Return weekly metrics for all three partners."""
    alpha_rows, alpha_ev = compute_alpha_metrics(db)
    beta_rows, beta_ev = compute_beta_metrics(db)
    gamma_rows, gamma_ev = compute_gamma_metrics(db)
    return {
        "ALPHA": alpha_rows,
        "BETA": beta_rows,
        "GAMMA": gamma_rows,
        "all_rows": alpha_rows + beta_rows + gamma_rows,
        "evidence": {
            "ALPHA": alpha_ev,
            "BETA": beta_ev,
            "GAMMA": gamma_ev,
        },
    }
