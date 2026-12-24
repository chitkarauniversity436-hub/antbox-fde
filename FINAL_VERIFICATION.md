# Final Verification Report — AntBox Career Sprint FDE

**Verified on:** `2026-12-22`  
**Workspace:** `antbox-fde/`

## 1. Completed Requirements

| Requirement | Status | Verification Evidence |
| --- | --- | --- |
| Original data pack preserved unchanged | **DONE** | Extracted cleanly to `data/antbox_fde_pack/`; original `antbox_fde_pack.zip` untouched. |
| Data dictionary & data quality report | **DONE** | `reports/data_quality_report.md` (`5,676` lines: `5,277` valid unique, `351` duplicates, `48` dead-lettered). |
| Webhook API (`POST /webhooks/events`, `GET /health`) | **DONE** | FastAPI + Pydantic v2 + SQLAlchemy 2.x; verified live via Uvicorn + HTTPX. |
| Schema v1 & v2 normalization (ISO + epoch ms) | **DONE** | `app/normalization.py` (`4,128` v1 + `1,149` v2 unique valid events). |
| Idempotency & full double replay | **DONE** | `UNIQUE(event_id)` + transaction; Replay #1 (`asc`): `accepted=5277 dup=351 dl=48 err=0`. Replay #2 (`reverse`): `accepted=0 dup=5628 dl=48 err=0`. All `2,162` `candidate_current_stage` rows identical. |
| Out-of-order & deterministic tie-breaking | **DONE** | `app/stage_tracker.py` (`(occurred_at_ms, STAGE_TIE_RANK, event_id)`); documented in `ASSUMPTIONS.md` and unit tested. |
| Dead-letter quarantine | **DONE** | `dead_letter_events` table stores raw payload, `error_code`, `error_reason`, `source_file`, `received_at`, `status`. |
| PostgreSQL DDL, metric views & Alembic migration | **DONE** | `sql/schema.sql`, `sql/alpha_metrics.sql`, `sql/beta_metrics.sql`, `sql/gamma_metrics.sql`, `sql/diagnostic_queries.sql`, `sql/verification_queries.sql`, `migrations/versions/0001_initial_schema.py`. |
| 8-week contractual metrics (exact `contracts.md`) | **DONE** | `reports/weekly_metrics.csv` (24 rows: 8 per partner), `reports/weekly_metrics.md` (with WoW > 5pp explanations). |
| Hand-checkable candidate evidence | **DONE** | `reports/candidate_evidence.csv` (`409` rows) and `reports/root_cause_evidence.csv` (`87` rows). |
| Root-cause investigation & reproducible bug reports | **DONE** | `DIAGNOSIS.md` (RC-01..RC-07, BUG-1..BUG-4 with exact IDs and ~10-min repro steps). |
| Remediated account configurations + comparison | **DONE** | `account_config/{alpha,beta,gamma}.yaml` pass `validate_account_config()`; `reports/configuration_comparison.md`. |
| ALPHA email reply & 5-line internal note | **DONE** | `comms/alpha_reply.eml` (under 250 words), `comms/internal_note.md` (exact 5 lines). |
| Automated daily digest + grounding validator | **DONE** | `scripts/generate_digest.py`, `reports/daily_digest_sample.md`, `reports/daily_digest_payload.json` (grounding check PASSED). |
| Automated tests (≥15 required) | **DONE** | **25/25 pytest tests PASSED** in `3.09s` (`75%` total coverage). |
| Docker, Compose, Makefile, `.env.example`, `.gitignore` | **DONE** | All files created cleanly with no hardcoded credentials. |
| Dashboard (P2) & demo recording script | **DONE** | `dashboard/dashboard.py` (Streamlit), `reports/demo_script.md`. |
| Documentation (`README.md`, `ASSUMPTIONS.md`, `AI_USAGE.md`) | **DONE** | Complete, accurate, includes real bugs caught during development. |

## 2. Incomplete / Environment-Limited Items (Transparent Disclosure)

| Item | Status | Reason & What Is Needed |
| --- | --- | --- |
| Live PostgreSQL 16 execution | **NOT RUN LOCALLY** | `psql` / `postgres` and `docker` are not installed on this Windows host. Live API replay, metrics, digest, and tests ran on SQLite (`sqlite:///./antbox.db`, `PRAGMA foreign_keys=ON`). Run `docker compose up --build -d` on a host with Docker to execute against PostgreSQL 16. |
| Live cloud deployment URL | **NOT DEPLOYED** | No cloud hosting CLI/credentials (Render/Railway) are configured in this workspace. |
| Screen recording video | **SCRIPT READY** | Video must be recorded manually following `reports/demo_script.md`. |

## 3. Verified Database State (After Double Replay + Reference Load)

| Table | Row Count |
| --- | ---: |
| `raw_events` | 5,277 |
| `processed_events` | 5,277 |
| `candidate_current_stage` | 2,162 |
| `dead_letter_events` | 96 (48 per replay pass) |
| `requirements` | 104 |
| `deployments` | 177 (122 CSV snapshot + 55 event-sourced) |
| `messages` | 1,248 |
| `agent_traces` | 104 |

## 4. Test Results

- Command: `python -m pytest --cov=app --cov-report=term-missing`
- Result: **25 passed, 0 failed, 1 warning in 3.09s**
- Coverage highlights: `app/models.py` 100%, `app/schemas.py` 100%, `app/stage_tracker.py` 100%, `app/metrics.py` 96%, `app/digest.py` 94%, `app/database.py` 93%, `TOTAL` **75%**.

## 5. Weekly Metrics Summary (2026-10-05 to 2026-11-29)

- **ALPHA** (`America/Los_Angeles`, met/evaluated): `5/6 (83.3%)`, `5/6 (83.3%)`, `5/6 (83.3%)`, `4/6 (66.7%)`, `1/6 (16.7%)`, `3/6 (50.0%)`, `1/6 (16.7%)`, `0/0 (PENDING, 6 pending)`
- **BETA** (`Europe/Berlin`, retained/cohort): `6/6 (100.0%)`, `5/6 (83.3%)`, `5/9 (55.6%)`, `6/7 (85.7%)`, `7/8 (87.5%)`, `3/3 (100.0%)`, `5/6 (83.3%)`, `5/5 (100.0%)`
- **GAMMA** (`Asia/Kolkata`, no-shows/interviews): `1/10 (10.0%)`, `2/13 (15.4%)`, `1/10 (10.0%)`, `4/23 (17.4%)`, `4/26 (15.4%)`, `5/21 (23.8%)`, `2/14 (14.3%)`, `7/21 (33.3%)`

## 6. Confirmed Root Causes & Config Fixes

1. **RC-01 (Config — Fixed):** ALPHA `timezone` overwritten `America/Los_Angeles → Asia/Kolkata` (`2026-10-26`, `ops-bot`). Restored `America/Los_Angeles`.
2. **RC-02 (Bug — BUG-1):** Search index returns actively deployed candidates as `available: true` (29 ALPHA trace hits, 42 double-deployed schedules, 10 attended).
3. **RC-03 (Config — Fixed):** BETA `min_sprint_score` lowered `65 → 40` (`2026-07-20`, `rahul.ops`). Restored `65` (backtest: `97.3%` vs `84.0%`).
4. **RC-04 (Bug — BUG-2):** Agent omits `min_sprint_score` (0/104 traces) and returned 6 BETA picks below `min_confidence: 0.60`.
5. **RC-05 (Config — Fixed):** GAMMA `reminder_template` changed to unapproved `interview_reminder_v3` (`2026-10-19`, `neha.ops`; `111/111` failed). Reverted to `interview_reminder_v2`.
6. **RC-06 (Bug — BUG-4):** Producer schema drift, duplicates, out-of-order deliveries, and 48 malformed records.
7. **RC-07 (Bug — BUG-3):** Scheduler ignores weekends/working hours (`758` off-hours messages, `189` partner notices).

## 7. Daily Digest Verification

- `stuck_candidates_count`: **1,974**
- `dual_active_deployments_count`: **0**
- `scheduled_while_deployed_count`: **42**
- `off_hours_messages_count`: **758** (partner notices: **189**)
- Deterministic grounding validator: **PASSED** (`0` violations)

## 8. Submission Archive Checklist

Packaged in `antbox-fde-submission.zip` containing: `app/`, `sql/`, `scripts/`, `tests/`, `account_config/`, `comms/`, `reports/`, `dashboard/`, `migrations/`, `data/antbox_fde_pack/`, `README.md`, `DIAGNOSIS.md`, `ASSUMPTIONS.md`, `AI_USAGE.md`, `FINAL_VERIFICATION.md`, `Dockerfile`, `docker-compose.yml`, `Makefile`, `alembic.ini`, `pytest.ini`, `requirements.txt`, `.env.example`, `.gitignore`.
