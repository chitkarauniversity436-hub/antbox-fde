# AI Usage Disclosure

## Tools Used
- **Antigravity** (Gemini) was used as an engineering pair-programmer to inspect the dataset, scaffold the FastAPI/SQLAlchemy/Alembic project, draft SQL views, generate unit tests, and prepare documentation.
- **Deterministic Python & SQL code** performed all metric calculations, data quality counts, backtests, and digest generation. No LLM was permitted to write to the database or compute contractual metrics.

## Components AI-Assisted
- `app/` ingestion service, schema v1/v2 normalizer, stage tracker, metrics engine, diagnostics, and digest grounding validator.
- `sql/` PostgreSQL DDL, metric views, diagnostic and verification queries.
- `scripts/` replay, analysis, metrics, evidence, digest, and verification scripts.
- `tests/` 25 automated pytest tests.
- `DIAGNOSIS.md`, `ASSUMPTIONS.md`, `README.md`, `comms/`, and `dashboard/dashboard.py`.

## Actual AI-Generated Bugs Observed & Corrected During Development

1. **Foreign-key flush order masked as duplicate event (`app/ingestion.py`):**
   - *Mistake:* The initial AI-generated `ingest_event_dict()` added both `ProcessedEvent` and `CandidateCurrentStage` (which has a FK referencing `processed_events.event_id`) and caught *any* `IntegrityError` as `"duplicate"`. Under SQLite with `PRAGMA foreign_keys=ON`, SQLAlchemy flushed `candidate_current_stage` before `processed_events`, raising a FK `IntegrityError` that was silently swallowed as `status="duplicate"`.
   - *How detected:* Running `pytest tests/test_digest.py` failed with `stuck_candidates_count == 0` instead of `1`, and a quick debug print revealed `INGEST: status='duplicate'` on an empty in-memory DB.
   - *How fixed:* Added `db.flush()` after `db.add(processed_row)` before updating `candidate_current_stage`, and narrowed the `except IntegrityError` handler to only return `"duplicate"` for `UNIQUE` violations on `event_id` (re-raising all other integrity errors).

2. **Date regex boundary failed inside ISO timestamps (`app/digest.py`):**
   - *Mistake:* `_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")` used `\b` word boundaries, which failed to match dates directly followed by `T` in ISO timestamps (e.g., `2026-11-29T16:28:53.002000+00:00`), and the time-stripping regex missed fractional seconds (`.002000`).
   - *How detected:* Both `test_llm_grounding_validator_catches_hallucinations` and `scripts/generate_digest.py` failed with false-positive unsupported date/number errors (`2026-11-29`, `002000`).
   - *How fixed:* Replaced `\b` with `(?<!\d)` / `(?!\d)` and added optional fractional seconds `(?:\.\d+)?` to the timestamp scrubber.

3. **CSV merge skipped `event_offboard_first` placeholder rows (`app/repositories.py`):**
   - *Mistake:* When `replay.py` ran before `deployments.csv` was loaded, pre-snapshot `offboarded` events created placeholder deployment rows with `start_date = end_date`. `load_reference_data()` originally checked `if db.get(Deployment, id) is None:`, which would have skipped restoring the real `start_date` and `sprint_score` from CSV.
   - *How detected:* Inspection of live replay counts showed `deployments: 62` (55 new + 7 pre-snapshot offboarded placeholders).
   - *How fixed:* Updated `load_reference_data()` to merge CSV `start_date`, `role`, and `sprint_score` onto `event_offboard_first` rows, yielding the exact verified total of `177` deployments (122 CSV + 55 event-sourced).

4. **Draft note left in `calculate_metrics.py` WoW explanation:**
   - *Mistake:* Initial draft text for BETA's `2026-10-19` explanation contained an unverified placeholder (`D0021 score 55? check candidate_evidence.csv`).
   - *How detected:* Reading `reports/weekly_metrics.md` directly after running the script.
   - *How fixed:* Queried `reports/candidate_evidence.csv` for exact cohort rows and replaced with verified IDs (`D0014`, `D0020`, `D0025`, `D0028` for W3; `D0021` for W4).
