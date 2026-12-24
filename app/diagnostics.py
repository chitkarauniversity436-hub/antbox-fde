"""Diagnostic queries and root-cause evidence extractors (read-only)."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import CONTRACTUAL_TIMEZONES, load_all_account_configs
from app.metrics import _as_utc, _attended_pairs, _latest_scheduled_interviews
from app.models import AgentTrace, Deployment, Message

LA_TZ = ZoneInfo(CONTRACTUAL_TIMEZONES["ALPHA"])


def detect_double_deployments(db: Session) -> list[dict[str, Any]]:
    """Find interviews scheduled for candidates actively deployed at another partner, plus dual active deployments."""
    latest_sched = _latest_scheduled_interviews(db)
    attended = _attended_pairs(db)
    deps_by_cand: dict[str, list[Deployment]] = defaultdict(list)
    for d in db.scalars(select(Deployment)).all():
        deps_by_cand[d.candidate_id].append(d)

    findings: list[dict[str, Any]] = []
    for (acc, rid, cid), ev in sorted(latest_sched.items(), key=lambda x: (x[1].occurred_at_ms, x[1].event_id)):
        tz = ZoneInfo(CONTRACTUAL_TIMEZONES[acc])
        sched_date = _as_utc(ev.occurred_at).astimezone(tz).date()
        others = [
            d
            for d in deps_by_cand.get(cid, [])
            if d.account != acc and d.start_date <= sched_date and (d.end_date is None or d.end_date >= sched_date)
        ]
        if others:
            findings.append(
                {
                    "type": "scheduled_while_deployed_elsewhere",
                    "account": acc,
                    "requirement_id": rid,
                    "candidate_id": cid,
                    "event_id": ev.event_id,
                    "scheduled_date": sched_date.isoformat(),
                    "active_at_account": others[0].account,
                    "active_deployment_id": others[0].deployment_id,
                    "active_start_date": others[0].start_date.isoformat(),
                    "attended": (acc, rid, cid) in attended,
                }
            )
    return findings


def detect_simultaneous_active_deployments(db: Session) -> list[dict[str, Any]]:
    """Find candidates holding overlapping active deployments at two different accounts."""
    deps_by_cand: dict[str, list[Deployment]] = defaultdict(list)
    for d in db.scalars(select(Deployment)).all():
        deps_by_cand[d.candidate_id].append(d)

    overlaps: list[dict[str, Any]] = []
    for cid, dlist in sorted(deps_by_cand.items()):
        for i in range(len(dlist)):
            for j in range(i + 1, len(dlist)):
                a, b = dlist[i], dlist[j]
                if a.account == b.account:
                    continue
                a_end = a.end_date or date.max
                b_end = b.end_date or date.max
                if a.start_date <= b_end and b.start_date <= a_end:
                    overlaps.append(
                        {
                            "candidate_id": cid,
                            "account_a": a.account,
                            "deployment_a": a.deployment_id,
                            "account_b": b.account,
                            "deployment_b": b.deployment_id,
                        }
                    )
    return overlaps


def analyze_alpha_timezone_impact(db: Session) -> dict[str, Any]:
    """Compare ALPHA slot timezones and partner notice hours before vs on/after 2026-10-26."""
    cutoff = date(2026, 10, 26)
    latest_sched = _latest_scheduled_interviews(db)
    before_tz: Counter[str] = Counter()
    after_tz: Counter[str] = Counter()
    before_outside = 0
    after_outside = 0
    before_total = 0
    after_total = 0

    for (acc, _rid, _cid), ev in latest_sched.items():
        if acc != "ALPHA" or ev.slot_start is None:
            continue
        sched_date = _as_utc(ev.occurred_at).astimezone(LA_TZ).date()
        slot_la = _as_utc(ev.slot_start).astimezone(LA_TZ)
        outside = not (slot_la.weekday() < 5 and time(9, 0) <= slot_la.time() < time(17, 0))
        if sched_date < cutoff:
            before_total += 1
            before_tz[ev.slot_timezone or "unknown"] += 1
            if outside:
                before_outside += 1
        else:
            after_total += 1
            after_tz[ev.slot_timezone or "unknown"] += 1
            if outside:
                after_outside += 1

    notices = db.scalars(
        select(Message).where(Message.account == "ALPHA", Message.recipient_type == "partner_interviewer")
    ).all()
    pn_before_hours: Counter[int] = Counter()
    pn_after_hours: Counter[int] = Counter()
    for m in notices:
        loc = _as_utc(m.sent_at).astimezone(LA_TZ)
        if loc.date() < cutoff:
            pn_before_hours[loc.hour] += 1
        else:
            pn_after_hours[loc.hour] += 1

    return {
        "cutoff_date": cutoff.isoformat(),
        "before_total_slots": before_total,
        "before_outside_hours": before_outside,
        "before_slot_timezones": dict(before_tz),
        "after_total_slots": after_total,
        "after_outside_hours": after_outside,
        "after_slot_timezones": dict(after_tz),
        "partner_notice_before_hours_la": dict(sorted(pn_before_hours.items())),
        "partner_notice_after_hours_la": dict(sorted(pn_after_hours.items())),
    }


def analyze_beta_sprint_backtest(db: Session) -> dict[str, Any]:
    """Backtest BETA day-90 retention across sprint_score thresholds."""
    win_start = date(2026, 10, 5)
    win_end = date(2026, 11, 29)
    deps = db.scalars(select(Deployment).where(Deployment.account == "BETA")).all()
    in_window = [d for d in deps if win_start <= d.start_date + __import__("datetime").timedelta(days=90) <= win_end]

    def _ret(d: Deployment) -> bool:
        from datetime import timedelta
        d90 = d.start_date + timedelta(days=90)
        return (d.end_date is None) or (d.end_date > d90)

    buckets: list[dict[str, Any]] = []
    for label, lo, hi in [("<50", 0, 49), ("50-59", 50, 59), ("60-64", 60, 64), ("65-74", 65, 74), ("75+", 75, 100)]:
        grp = [d for d in in_window if d.sprint_score is not None and lo <= d.sprint_score <= hi]
        ret = sum(1 for d in grp if _ret(d))
        buckets.append(
            {
                "bucket": label,
                "retained": ret,
                "total": len(grp),
                "retention_pct": round(100.0 * ret / len(grp), 1) if grp else None,
            }
        )

    thresholds: list[dict[str, Any]] = []
    for thr in (40, 50, 55, 60, 65, 70):
        grp = [d for d in in_window if d.sprint_score is not None and d.sprint_score >= thr]
        ret = sum(1 for d in grp if _ret(d))
        thresholds.append(
            {
                "min_sprint_score": thr,
                "retained": ret,
                "total": len(grp),
                "excluded": len(in_window) - len(grp),
                "retention_pct": round(100.0 * ret / len(grp), 1) if grp else None,
            }
        )

    return {
        "cohort_total": len(in_window),
        "buckets": buckets,
        "thresholds": thresholds,
    }


def analyze_gamma_reminders(db: Session) -> dict[str, Any]:
    """Cross-tabulate GAMMA reminder template delivery status against interview attendance."""
    latest_sched = _latest_scheduled_interviews(db)
    attended = _attended_pairs(db)
    msgs = db.scalars(select(Message).where(Message.account == "GAMMA")).all()
    rem_by_pair: dict[tuple[str, str], list[Message]] = defaultdict(list)
    for m in msgs:
        if m.template.startswith("interview_reminder") and m.requirement_id:
            rem_by_pair[(m.requirement_id, m.recipient_id)].append(m)

    summary: dict[str, dict[str, int]] = defaultdict(lambda: {"attended": 0, "no_show": 0, "total": 0})
    for (acc, rid, cid), _ev in latest_sched.items():
        if acc != "GAMMA":
            continue
        rems = rem_by_pair.get((rid, cid), [])
        if not rems:
            key = "no_reminder_sent"
        else:
            latest_r = max(rems, key=lambda x: x.sent_at)
            key = f"{latest_r.template}:{latest_r.delivery_status}"
        summary[key]["total"] += 1
        if (acc, rid, cid) in attended:
            summary[key]["attended"] += 1
        else:
            summary[key]["no_show"] += 1

    out: dict[str, Any] = {}
    for k, v in sorted(summary.items()):
        out[k] = {
            **v,
            "no_show_pct": round(100.0 * v["no_show"] / v["total"], 1) if v["total"] else 0.0,
        }
    return out


def analyze_agent_traces(db: Session) -> dict[str, Any]:
    """Audit matching agent tool calls against account configs and live deployments."""
    traces = db.scalars(select(AgentTrace)).all()
    deps_by_cand: dict[str, list[Deployment]] = defaultdict(list)
    for d in db.scalars(select(Deployment)).all():
        deps_by_cand[d.candidate_id].append(d)

    cfgs = load_all_account_configs()
    conf_thresholds = {
        acc: float((cfgs[acc].get("matching") or {}).get("min_confidence", 0.0)) for acc in cfgs
    }

    missing_sprint_filter = 0
    low_conf_picks: list[dict[str, Any]] = []
    beta_under_65: list[str] = []
    beta_under_40: list[dict[str, Any]] = []
    alpha_stale_deployed: list[dict[str, Any]] = []
    alpha_calendar_tz: Counter[str] = Counter()

    for t in traces:
        tz = ZoneInfo(CONTRACTUAL_TIMEZONES[t.account])
        trace_date = _as_utc(t.started_at).astimezone(tz).date()
        for tc in t.tool_calls:
            tool = tc.get("tool")
            args = tc.get("args") or {}
            out = tc.get("output")
            if tool == "search_candidates":
                if "min_sprint_score" not in args:
                    missing_sprint_filter += 1
                if t.account == "BETA" and isinstance(out, list):
                    if any((c.get("sprint_score") or 0) < 65 for c in out):
                        beta_under_65.append(t.run_id)
                    under_40 = [c for c in out if (c.get("sprint_score") or 0) < 40]
                    if under_40:
                        beta_under_40.append(
                            {
                                "run_id": t.run_id,
                                "requirement_id": t.requirement_id,
                                "candidates": [(c["candidate_id"], c["sprint_score"]) for c in under_40],
                            }
                        )
                if t.account == "ALPHA" and isinstance(out, list):
                    for c in out:
                        cid = c.get("candidate_id")
                        others = [
                            d
                            for d in deps_by_cand.get(cid, [])
                            if d.account != "ALPHA" and d.start_date <= trace_date and (d.end_date is None or d.end_date >= trace_date)
                        ]
                        if others:
                            alpha_stale_deployed.append(
                                {
                                    "run_id": t.run_id,
                                    "requirement_id": t.requirement_id,
                                    "candidate_id": cid,
                                    "reported_available": c.get("available"),
                                    "reported_stage": c.get("stage"),
                                    "active_deployment_id": others[0].deployment_id,
                                    "active_account": others[0].account,
                                }
                            )
            elif tool == "check_calendar" and t.account == "ALPHA" and isinstance(out, dict):
                alpha_calendar_tz[str(out.get("timezone"))] += 1

        thr = conf_thresholds.get(t.account, 0.0)
        for pick in t.final_picks:
            conf = float(pick.get("confidence", 0.0))
            if conf < thr:
                low_conf_picks.append(
                    {
                        "account": t.account,
                        "run_id": t.run_id,
                        "requirement_id": t.requirement_id,
                        "candidate_id": pick.get("candidate_id"),
                        "confidence": conf,
                        "min_confidence": thr,
                    }
                )

    return {
        "total_traces": len(traces),
        "missing_min_sprint_score_arg_count": missing_sprint_filter,
        "beta_traces_with_score_under_65": len(beta_under_65),
        "beta_traces_with_score_under_40": beta_under_40,
        "alpha_stale_deployed_suggestions": alpha_stale_deployed,
        "alpha_calendar_timezones": dict(alpha_calendar_tz),
        "low_confidence_picks": low_conf_picks,
    }
