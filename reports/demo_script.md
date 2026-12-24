# AntBox FDE — Demo Screen Recording Script (~4 Minutes)

Use this reproducible script to record the walkthrough video required for submission.

## 0. Setup (before pressing record)
```powershell
cd antbox-fde
python -m pip install -r requirements.txt
```

## 1. Start the FastAPI Application (0:00–0:20)
```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
- **Narrate:** "This is the AntBox webhook ingestion service running FastAPI, SQLAlchemy 2.x, and Alembic migrations targeting PostgreSQL."

## 2. Open `/health` (0:20–0:40)
- Open browser to `http://127.0.0.1:8000/health` (or run `Invoke-RestMethod http://127.0.0.1:8000/health`).
- **Narrate:** Point out `status: ok`, `database: connected`, and live table counts (`raw_events`, `processed_events`, `candidate_current_stage`, `dead_letter_events`).

## 3. Send a Valid Webhook (v1 or v2) (0:40–1:15)
```powershell
$body = '{"schema_version":2,"id":"evt_demo_0001","event_type":"interview.scheduled","occurred_at":1795000000000,"data":{"candidate":{"id":"C99999"},"account_code":"alpha","req_id":"R-ALPHA-001","slot_start":"2026-11-18T10:00:00-08:00","slot_timezone":"America/Los_Angeles"}}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/webhooks/events -ContentType "application/json" -Body $body
```
- Show response: `status: "accepted"`, `schema_version: 2`, `stage_updated: true`.

## 4. Send the Duplicate Webhook (1:15–1:40)
- Run the exact same `POST` command again.
- Show response: `status: "duplicate"`, `stage_updated: false`.
- **Narrate:** "Event-level idempotency is enforced by a database `UNIQUE(event_id)` constraint on `raw_events` and `processed_events` inside a single transaction, plus safe `IntegrityError` rollback on concurrent retries."

## 5. Send a Malformed Webhook (1:40–2:05)
```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/webhooks/events -ContentType "application/json" -Body '{"event_id":"evt_bad","type":"sprint_su'
```
- Show response: `status: "dead_lettered"`, `error_code: "invalid_json"`.
- **Narrate:** "Malformed payloads never crash the API. They are quarantined in `dead_letter_events` with the raw payload, error code, reason, source filename, and receipt timestamp."

## 6. Inspect the Dead-Letter Record (2:05–2:25)
- Open `http://127.0.0.1:8000/dead-letters`.
- Highlight the exact quarantined record created in step 5.

## 7. Show the Event in the Database (2:25–2:55)
- In PostgreSQL:
```sql
SELECT event_id, schema_version, event_type, candidate_id, account, occurred_at FROM processed_events WHERE event_id = 'evt_demo_0001';
SELECT * FROM candidate_current_stage WHERE candidate_id = 'C99999';
SELECT id, error_code, error_reason, source_file FROM dead_letter_events ORDER BY id DESC LIMIT 5;
```

## 8. Explain Duplicate & Out-of-Order Handling (2:55–3:45)
- **Duplicates:** `UNIQUE(event_id)` on `raw_events` and `processed_events`; replaying all 56 files twice (`asc` then `reverse`) leaves row counts and every `candidate_current_stage` row identical.
- **Out-of-Order Events:** `app/stage_tracker.py` compares `(occurred_at_ms, STAGE_TIE_RANK[stage], event_id)`. Arrival order never overwrites a newer event, while all valid raw events remain preserved and late `sprint_submitted` scores still backfill.

## 9. Close with Live Metrics & Tests (3:45–4:00)
- Open `http://127.0.0.1:8000/metrics` and mention all automated pytest tests pass.
