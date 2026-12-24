# AntBox Career Sprint — Forward Deployed Engineer Solution


Production-style webhook ingestion, PostgreSQL contractual metrics, root-cause diagnosis, remediated configurations, partner communications, automated daily monitoring digest, and Streamlit dashboard for the AntBox Career Sprint assignment.

## Architecture

```text
data/antbox_fde_pack/events/*.jsonl (56 files, v1 ISO + v2 epoch-ms)
        │
        ▼  scripts/replay.py (strictly HTTP POST, never direct DB insert)
FastAPI  POST /webhooks/events  (app/main.py)
        │
        ├─ app/normalization.py  → v1/v2 → CanonicalEvent (UTC + epoch ms)
        ├─ app/validation.py     → schema, account, timestamp, score validation
        ├─ Invalid payloads      → dead_letter_events (quarantined, never dropped)
        ├─ Duplicate event_id    → UNIQUE(event_id) transaction → status="duplicate"
        └─ Valid unique events   → raw_events + processed_events
                                   ├─ app/stage_tracker.py → candidate_current_stage (event-time ordered)
                                   └─ app/repositories.py  → deployments sync (CSV + events)
        │
        ▼
PostgreSQL 16 (or SQLite for local zero-dependency execution)
        ├─ sql/alpha_metrics.sql  → v_alpha_weekly_metrics (America/Los_Angeles)
        ├─ sql/beta_metrics.sql   → v_beta_weekly_metrics  (Europe/Berlin)
        ├─ sql/gamma_metrics.sql  → v_gamma_weekly_metrics (Asia/Kolkata)
        ├─ scripts/calculate_metrics.py & generate_evidence.py → reports/
        ├─ scripts/generate_digest.py → deterministic digest + grounding validator
        └─ dashboard/dashboard.py → Streamlit monitoring dashboard
```

## Tech Stack
- **Backend:** Python 3.11+ (tested on 3.14.4), FastAPI, Uvicorn, Pydantic v2
- **Database:** PostgreSQL 16 (Docker Compose + Alembic + `psycopg`), SQLAlchemy 2.x (SQLite supported locally)
- **Analytics & Testing:** Pandas, `zoneinfo` + `tzdata`, Pytest, HTTPX, pytest-cov
- **Dashboard:** Streamlit (optional P2)

## Key Verified Results

- **Ingestion (`5,676` raw lines across `56` files):** `5,277` valid unique events (`4,128` v1, `1,149` v2), `351` duplicates skipped, `48` malformed records dead-lettered, `0` HTTP errors. Replaying in reverse order yields `0` new accepted events and **byte-for-byte identical** `raw_events`, `processed_events`, and all `2,162` `candidate_current_stage` rows.
- **ALPHA (LA, ≥3 candidates in 5 business days):** `24/42 (57.1%)` met across W1–W7; W8 `6/6 PENDING`. Crashed from `83.3%` (W1–W3) to `16.7%` (W5, W7) after `ops-bot` overwrote `timezone` to `Asia/Kolkata` on `2026-10-26` + stale deployed candidates returned as `available: true`.
- **BETA (Berlin, ≥90% Day-90 retention):** `42/50 (84.0%)` retained; W3 trough `5/9 (55.6%)` right after `min_sprint_score` dropped `65 → 40` on `2026-07-20`. Backtest: `>=65` yields **97.3% (36/37)** vs **84.0% (42/50)** at `>=40`.
- **GAMMA (IST, <10% no-shows):** `26/138 (18.8%)` no-shows; W8 peak `7/21 (33.3%)`. Unapproved template `interview_reminder_v3` failed **111/111 (100%)** (`template_not_approved`), coinciding with **24.3%** vs **12.5%** no-show rate.

See [DIAGNOSIS.md](DIAGNOSIS.md) and [reports/configuration_comparison.md](reports/configuration_comparison.md) for full evidence.

## Quick Start (Docker Compose — PostgreSQL 16 + FastAPI)

```bash
cp .env.example .env
docker compose up --build -d
# API: http://localhost:8000/health
# Docs: http://localhost:8000/docs

# Replay dataset twice (asc then reverse)
python scripts/replay.py --url http://localhost:8000 --order asc
python scripts/replay.py --url http://localhost:8000 --order reverse

# Run SQL metric views directly in PostgreSQL
docker compose exec db psql -U antbox -d antbox -f /docker-entrypoint-initdb.d/02_alpha_metrics.sql
docker compose exec db psql -U antbox -d antbox -c "SELECT * FROM v_alpha_weekly_metrics;"
docker compose exec db psql -U antbox -d antbox -c "SELECT * FROM v_beta_weekly_metrics;"
docker compose exec db psql -U antbox -d antbox -c "SELECT * FROM v_gamma_weekly_metrics;"
```

## Local Setup (Without Docker)

```bash
python -m pip install -r requirements.txt
cp .env.example .env
# For local SQLite: set DATABASE_URL=sqlite:///./antbox.db

uvicorn app.main:app --host 127.0.0.1 --port 8000
python scripts/replay.py --url http://127.0.0.1:8000 --order asc
python scripts/replay.py --url http://127.0.0.1:8000 --order reverse
python scripts/analyse_data.py
python scripts/calculate_metrics.py
python scripts/generate_evidence.py
python scripts/generate_digest.py
python scripts/verify_project.py
python -m pytest --cov=app --cov-report=term-missing
```

## Makefile Commands
`make setup` · `make migrate` · `make run` · `make replay` · `make metrics` · `make digest` · `make test` · `make clean`

## Dashboard (Optional P2)
```bash
pip install streamlit
streamlit run dashboard/dashboard.py
```

## Documentation Index
- [DIAGNOSIS.md](DIAGNOSIS.md) — Root-cause analysis & reproducible engineering bugs
- [ASSUMPTIONS.md](ASSUMPTIONS.md) — Every contractual/edge-case decision
- [AI_USAGE.md](AI_USAGE.md) — AI assistance disclosure + real bugs caught and fixed
- [FINAL_VERIFICATION.md](FINAL_VERIFICATION.md) — Complete verification log & environment notes
- [comms/alpha_reply.eml](comms/alpha_reply.eml) & [comms/internal_note.md](comms/internal_note.md)
- [reports/demo_script.md](reports/demo_script.md) — 4-minute screen recording script

## Known Gaps
- Docker and PostgreSQL are not installed on the local build machine, so live runtime execution/replay/tests ran against SQLite (`PRAGMA foreign_keys=ON`); PostgreSQL DDL, Alembic migrations, SQL views, and `docker-compose.yml` are provided and ready for PostgreSQL 16.
- No live cloud deployment URL is claimed because no cloud provider credentials/CLI were configured in this environment.
- Screen recording video must be recorded separately using `reports/demo_script.md`.
- US public holidays are not excluded from ALPHA business-day counting (`ASSUMPTIONS.md` #4).
