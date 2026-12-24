"""Streamlit Monitoring Dashboard for AntBox Career Sprint FDE.

Run locally:
    streamlit run dashboard/dashboard.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import streamlit as st

from app.config import get_settings, load_all_account_configs, validate_account_config
from app.database import get_session_factory, init_db
from app.diagnostics import detect_double_deployments
from app.digest import build_digest_payload
from app.metrics import compute_all_metrics
from app.models import CandidateCurrentStage, DeadLetterEvent
from app.repositories import backfill_deployment_sprint_scores, get_table_counts, load_reference_data

st.set_page_config(page_title="AntBox FDE Monitoring Dashboard", layout="wide")
st.title("AntBox Career Sprint — FDE Monitoring Dashboard")
st.caption("Contractual SLA tracking, root-cause alerts, pipeline stage health, and dead-letter monitoring.")

init_db()
settings = get_settings()
SessionLocal = get_session_factory()

with SessionLocal() as db:
    load_reference_data(db, settings.data_pack_dir)
    backfill_deployment_sprint_scores(db)
    counts = get_table_counts(db)
    metrics = compute_all_metrics(db)
    dd = detect_double_deployments(db)
    digest = build_digest_payload(db)
    stage_rows = [
        {
            "candidate_id": c.candidate_id,
            "current_stage": c.current_stage,
            "account": c.last_account,
            "requirement_id": c.last_requirement_id,
            "sprint_score": c.latest_sprint_score,
            "last_occurred_at": c.last_occurred_at.isoformat(),
        }
        for c in db.query(CandidateCurrentStage).order_by(CandidateCurrentStage.last_occurred_at.desc()).limit(200).all()
    ]
    dl_rows = [
        {
            "id": d.id,
            "error_code": d.error_code,
            "error_reason": d.error_reason,
            "source_file": d.source_file,
            "received_at": d.received_at.isoformat(),
        }
        for d in db.query(DeadLetterEvent).order_by(DeadLetterEvent.id.desc()).limit(50).all()
    ]

# Top KPI Row
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Unique Valid Events", counts["processed_events"])
k2.metric("Dead-Letter Events", counts["dead_letter_events"])
k3.metric("Stuck Candidates (>48h)", digest["summary"]["stuck_candidates_count"])
k4.metric("Scheduled While Deployed", len(dd))
k5.metric("Off-Hours Messages", digest["summary"]["off_hours_messages_count"])

# Account Config Status
st.subheader("Account Configuration Health")
cfgs = load_all_account_configs(settings.account_config_dir)
cols = st.columns(3)
for idx, acc in enumerate(("ALPHA", "BETA", "GAMMA")):
    issues = validate_account_config(cfgs[acc])
    with cols[idx]:
        if not issues:
            st.success(f"{acc}: Config valid")
        else:
            st.error(f"{acc}: " + "; ".join(issues))

# Weekly Contractual Metrics
st.subheader("Contractual Weekly Performance (2026-10-05 to 2026-11-29)")
tab_a, tab_b, tab_g = st.tabs(["ALPHA (LA)", "BETA (Berlin)", "GAMMA (IST)"])
for tab, acc, col_label in (
    (tab_a, "ALPHA", "Met % (Target: 100%)"),
    (tab_b, "BETA", "Day-90 Retention % (Target: ≥90%)"),
    (tab_g, "GAMMA", "No-Show % (Target: <10%)"),
):
    with tab:
        df = pd.DataFrame(metrics[acc])
        st.dataframe(df, width="stretch", hide_index=True)
        chart_df = df.dropna(subset=["metric_pct"]).set_index("week_start")[["metric_pct"]]
        if not chart_df.empty:
            st.line_chart(chart_df, y="metric_pct")
            st.caption(col_label)

# Alerts & Pipeline
c_left, c_right = st.columns(2)
with c_left:
    st.subheader("Stuck Candidates (>48 Working Hours)")
    st.dataframe(pd.DataFrame(digest["stuck_candidates"][:50]), width="stretch", hide_index=True)
with c_right:
    st.subheader("Double-Deployment Alerts (Scheduled While Active Elsewhere)")
    st.dataframe(pd.DataFrame(dd), width="stretch", hide_index=True)

st.subheader("Message Timing Alerts (Outside Recipient Working Hours)")
st.json(digest["off_hours_by_group"])

st.subheader("Recent Pipeline Candidates")
st.dataframe(pd.DataFrame(stage_rows), width="stretch", hide_index=True)

st.subheader("Recent Dead-Letter Events")
st.dataframe(pd.DataFrame(dl_rows), width="stretch", hide_index=True)
