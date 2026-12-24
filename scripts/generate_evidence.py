"""Generate hand-checkable candidate evidence, root-cause evidence CSVs, and config comparison report."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings, load_all_account_configs, validate_account_config
from app.database import get_session_factory, init_db
from app.diagnostics import (
    analyze_agent_traces,
    analyze_alpha_timezone_impact,
    analyze_beta_sprint_backtest,
    analyze_gamma_reminders,
    detect_double_deployments,
)
from app.metrics import compute_all_metrics
from app.repositories import backfill_deployment_sprint_scores, load_reference_data


def main() -> None:
    settings = get_settings()
    init_db()
    SessionLocal = get_session_factory()
    reports_dir = PROJECT_ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    with SessionLocal() as db:
        load_reference_data(db, settings.data_pack_dir)
        backfill_deployment_sprint_scores(db)
        metrics_data = compute_all_metrics(db)
        dd_cases = detect_double_deployments(db)
        alpha_tz = analyze_alpha_timezone_impact(db)
        beta_bt = analyze_beta_sprint_backtest(db)
        gamma_rem = analyze_gamma_reminders(db)
        trace_audit = analyze_agent_traces(db)

    # 1. candidate_evidence.csv (unified hand-checkable evidence across all 3 accounts)
    cand_rows: list[dict] = []
    for ev in metrics_data["evidence"]["ALPHA"]:
        cand_rows.append(
            {
                "account": "ALPHA",
                "week_start": ev["week_start"],
                "entity_id": ev["requirement_id"],
                "candidate_id": ev["candidate_id"],
                "event_id": ev["event_id"],
                "key_date_local": ev["slot_start_local"],
                "status": ev["requirement_status"],
                "detail": (
                    f"in_sla={ev['in_sla']};in_hours={ev['in_working_hours']};"
                    f"double_deployed={ev['double_deployed']};other_dep={ev['other_deployment_ids']};"
                    f"slot_tz={ev['slot_timezone']};qualifies={ev['qualifies']}"
                ),
            }
        )
    for ev in metrics_data["evidence"]["BETA"]:
        cand_rows.append(
            {
                "account": "BETA",
                "week_start": ev["week_start"],
                "entity_id": ev["deployment_id"],
                "candidate_id": ev["candidate_id"],
                "event_id": ev["source"],
                "key_date_local": ev["day_90_date"],
                "status": ev["status"],
                "detail": f"start={ev['start_date']};end={ev['end_date'] or 'active'};sprint_score={ev['sprint_score']}",
            }
        )
    for ev in metrics_data["evidence"]["GAMMA"]:
        cand_rows.append(
            {
                "account": "GAMMA",
                "week_start": ev["week_start"],
                "entity_id": ev["requirement_id"],
                "candidate_id": ev["candidate_id"],
                "event_id": ev["event_id"],
                "key_date_local": ev["slot_start_ist"],
                "status": ev["status"],
                "detail": f"rescheduled={ev['rescheduled']};attended={ev['attended']}",
            }
        )

    cand_csv = reports_dir / "candidate_evidence.csv"
    with cand_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=["account", "week_start", "entity_id", "candidate_id", "event_id", "key_date_local", "status", "detail"],
        )
        w.writeheader()
        w.writerows(cand_rows)

    # 2. root_cause_evidence.csv
    rc_rows: list[dict] = []
    for item in dd_cases:
        rc_rows.append(
            {
                "root_cause": "RC-02_stale_deployed_stage",
                "account": item["account"],
                "record_type": "interview_scheduled",
                "record_id": item["event_id"],
                "candidate_id": item["candidate_id"],
                "requirement_id": item["requirement_id"],
                "detail": f"scheduled={item['scheduled_date']};active_at={item['active_at_account']}:{item['active_deployment_id']};attended={item['attended']}",
            }
        )
    for item in trace_audit["alpha_stale_deployed_suggestions"]:
        rc_rows.append(
            {
                "root_cause": "RC-02_agent_trace_stale_available",
                "account": "ALPHA",
                "record_type": "agent_trace",
                "record_id": item["run_id"],
                "candidate_id": item["candidate_id"],
                "requirement_id": item["requirement_id"],
                "detail": f"reported_stage={item['reported_stage']};reported_available={item['reported_available']};active={item['active_account']}:{item['active_deployment_id']}",
            }
        )
    for item in trace_audit["low_confidence_picks"]:
        rc_rows.append(
            {
                "root_cause": "RC-04_min_confidence_ignored",
                "account": item["account"],
                "record_type": "agent_trace",
                "record_id": item["run_id"],
                "candidate_id": item["candidate_id"],
                "requirement_id": item["requirement_id"],
                "detail": f"confidence={item['confidence']}<min_confidence={item['min_confidence']}",
            }
        )
    for item in trace_audit["beta_traces_with_score_under_40"]:
        for cid, sc in item["candidates"]:
            rc_rows.append(
                {
                    "root_cause": "RC-04_min_sprint_score_not_passed",
                    "account": "BETA",
                    "record_type": "agent_trace",
                    "record_id": item["run_id"],
                    "candidate_id": cid,
                    "requirement_id": item["requirement_id"],
                    "detail": f"sprint_score={sc}<40_and_65",
                }
            )
    for ev in metrics_data["evidence"]["BETA"]:
        if not ev["retained_day_90"]:
            rc_rows.append(
                {
                    "root_cause": "RC-03_beta_churn_before_day_90",
                    "account": "BETA",
                    "record_type": "deployment",
                    "record_id": ev["deployment_id"],
                    "candidate_id": ev["candidate_id"],
                    "requirement_id": "",
                    "detail": f"start={ev['start_date']};day90={ev['day_90_date']};end={ev['end_date']};sprint_score={ev['sprint_score']}",
                }
            )

    rc_csv = reports_dir / "root_cause_evidence.csv"
    with rc_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=["root_cause", "account", "record_type", "record_id", "candidate_id", "requirement_id", "detail"],
        )
        w.writeheader()
        w.writerows(rc_rows)

    # 3. configuration_comparison.md
    orig_cfgs = load_all_account_configs(config_dir=settings.data_pack_dir / "account_config")
    new_cfgs = load_all_account_configs(config_dir=settings.account_config_dir)
    orig_issues = {a: validate_account_config(c) for a, c in orig_cfgs.items()}
    new_issues = {a: validate_account_config(c) for a, c in new_cfgs.items()}

    bt_lines = ["| `min_sprint_score` | Retained | Total | Excluded | Day-90 Retention |", "| ---: | ---: | ---: | ---: | ---: |"]
    for t in beta_bt["thresholds"]:
        bt_lines.append(
            f"| {t['min_sprint_score']} | {t['retained']} | {t['total']} | {t['excluded']} | {t['retention_pct']}% |"
        )

    cmp_md = "\n".join(
        [
            "# Configuration Comparison — Before vs After",
            "",
            "Original files in `data/antbox_fde_pack/account_config/` are preserved **unchanged**.",
            "Remediated configurations live in `account_config/` and are validated by `app/config.py`.",
            "",
            "> **Important:** Historical contractual metrics in `reports/weekly_metrics.csv` reflect what actually happened.",
            "> Projected improvements below are analytical backtests / counterfactuals — historical events are never rewritten.",
            "",
            "## Summary of Changes",
            "",
            "| Account | Field | Original Value | New Value | Reason | Trade-off |",
            "| --- | --- | --- | --- | --- | --- |",
            "| ALPHA | `timezone` | `Asia/Kolkata` | `America/Los_Angeles` | Overwritten by `ops-bot` on `2026-10-26`; caused "
            f"{alpha_tz['after_slot_timezones'].get('Asia/Kolkata', 0)} IST-hour slots and off-hours partner notices (19:00–20:59 LA time). | None — aligns with signed contract. |",
            "| BETA | `eligibility.min_sprint_score` | `40` | `65` | Lowered on `2026-07-20`; backtest shows `>=40` yielded 84.0% (42/50) retention vs **97.3% (36/37)** at `>=65`. | Excludes 13/50 (26%) historical cohort candidates; slower top-of-funnel fill. Alternative `60` hits 95.0% (38/40) with 20% exclusion. |",
            "| GAMMA | `messages.reminder_template` | `interview_reminder_v3` | `interview_reminder_v2` | Changed on `2026-10-19`; `v3` is NOT Meta-approved and failed **111/111 (100%)** (`template_not_approved`), coinciding with **24.3% vs 12.5%** no-show rate. | Reverts newer marketing copy until Meta approves `v3`. |",
            "",
            "## Automated Config Validator Check",
            "",
            "### Original Pack Configs (`data/antbox_fde_pack/account_config/`)",
            f"- ALPHA: {orig_issues['ALPHA'] or ['OK']}",
            f"- BETA: {orig_issues['BETA'] or ['OK']}",
            f"- GAMMA: {orig_issues['GAMMA'] or ['OK']}",
            "",
            "### Remediated Configs (`account_config/`)",
            f"- ALPHA: {new_issues['ALPHA'] or ['OK']}",
            f"- BETA: {new_issues['BETA'] or ['OK']}",
            f"- GAMMA: {new_issues['GAMMA'] or ['OK']}",
            "",
            "## BETA Sprint Score Backtest (Day-90 Cohort: 2026-10-05 to 2026-11-29)",
            "",
            *bt_lines,
            "",
            "## GAMMA Reminder Template Outcome Table",
            "",
            "| Template : Delivery Status | Attended | No-Show | Total | No-Show Rate |",
            "| --- | ---: | ---: | ---: | ---: |",
            *[
                f"| `{k}` | {v['attended']} | {v['no_show']} | {v['total']} | {v['no_show_pct']}% |"
                for k, v in gamma_rem.items()
            ],
            "",
        ]
    )
    cmp_path = reports_dir / "configuration_comparison.md"
    cmp_path.write_text(cmp_md, encoding="utf-8")
    print(f"Wrote {cand_csv} ({len(cand_rows)} rows), {rc_csv} ({len(rc_rows)} rows), and {cmp_path}")


if __name__ == "__main__":
    main()
