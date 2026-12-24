# Data Dictionary & Data Quality Report

Generated from `C:/Users/Dell/Downloads/antbox-fde/data/antbox_fde_pack` (original pack untouched).

## 1. File Inventory

| File | Records | Notes |
| --- | ---: | --- |
| `events/*.jsonl` (56 files: `2026-10-05.jsonl`..`2026-11-29.jsonl`) | 5676 | Arrival order in IST; mixes schema v1 and v2 |
| `requirements.csv` | 104 | {'GAMMA': 40, 'ALPHA': 48, 'BETA': 16} |
| `deployments.csv` | 122 | Snapshot taken 2026-10-04: {'BETA': 52, 'ALPHA': 35, 'GAMMA': 35} |
| `messages.jsonl` | 1248 | Outbound email & WhatsApp logs |
| `agent_traces.jsonl` | 104 | Matching agent runs (1 per requirement) |

## 2. Event Ingestion Quality Breakdown

| Category | Count | Share |
| --- | ---: | ---: |
| Valid unique events | 5277 | 92.97% |
| Duplicate `event_id` rows (exact payload match; 0 conflicts) | 351 | 6.18% |
| Dead-lettered / malformed records | 48 | 0.85% |
| **Total raw lines** | **5676** | **100.00%** |

### Dead-Letter Error Breakdown

| Error Code | Count | Sample |
| --- | ---: | --- |
| `missing_candidate_id` | 15 | 2026-10-05.jsonl:3 — Missing or invalid candidate_id: None; 2026-10-11.jsonl:207 — Missing or invalid candidate_id: None |
| `unknown_event_type` | 10 | 2026-10-09.jsonl:134 — Unknown v2 event type: 'interview.feedback_added'; 2026-10-11.jsonl:18 — Unknown v2 event type: 'interview.feedback_added' |
| `invalid_timestamp` | 10 | 2026-10-10.jsonl:99 — ts must be a non-empty ISO 8601 string; 2026-10-13.jsonl:80 — Invalid ISO 8601 ts: '2026-13-01T10:00:00' (month must be in 1..12, not 13) |
| `invalid_account` | 7 | 2026-10-13.jsonl:12 — Unknown account code 'gama'; expected one of ['ALPHA', 'BETA', 'GAMMA']; 2026-10-29.jsonl:89 — Unknown account code 'DELTA'; expected one of ['ALPHA', 'BETA', 'GAMMA'] |
| `invalid_json` | 6 | 2026-10-07.jsonl:124 (Unterminated string starting at); 2026-10-17.jsonl:14 (Unterminated string starting at) |

## 3. Schema Versions Discovered

| Schema Version | Unique Valid Events | Timestamp Format | Top-Level Keys |
| --- | ---: | --- | --- |
| v1 | 4128 | ISO 8601 with offset (`ts`) | `event_id`, `type`, `candidate_id`, `account`, `requirement_id`, `ts`, `payload` |
| v2 | 1149 | Epoch milliseconds (`occurred_at`) | `schema_version`, `id`, `event_type`, `occurred_at`, `data` (nested `candidate.id`, lowercase `account_code`, `req_id`) |

### Event Type Mapping (16 Valid Raw Types → 8 Canonical Types)

| Canonical Type | Resulting Stage | v1 Name | v2 Name | Unique Valid Count |
| --- | --- | --- | --- | ---: |
| `application_received` | `applied` | `application_received` | `application.received` | 1985 |
| `sprint_submitted` | `sprint_submitted` | `sprint_submitted` | `sprint.submitted` | 1805 |
| `shortlisted` | `shortlisted` | `shortlisted` | `candidate.shortlisted` | 552 |
| `interview_scheduled` | `interview_scheduled` | `interview_scheduled` | `interview.scheduled` | 450 |
| `interview_attended` | `interview_attended` | `interview_attended` | `interview.completed` | 323 |
| `offer_sent` | `offer_sent` | `offer_sent` | `offer.sent` | 100 |
| `deployed` | `deployed` | `deployed` | `placement.confirmed` | 55 |
| `offboarded` | `offboarded` | `offboarded` | `placement.ended` | 7 |

Note: 10 v2 records carried unknown event type `interview.feedback_added` with mismatched payloads (duplicate/mutated copies of application/sprint/shortlist events) and are dead-lettered.

## 4. Ordering & Timing Summary

- **Event occurrence range (UTC):** `2026-10-04T19:49:30+00:00` to `2026-11-29T16:28:53.002000+00:00`
- **Unique valid events out-of-order vs previous global record:** 814
- **Unique valid events out-of-order within same arrival file:** 806
- **Unique valid events arriving on a different IST day than occurrence:** 221

## 5. Outbound Message Delivery Failures

| Account | Template | Error | Failed Count |
| --- | --- | --- | ---: |
| ALPHA | `interview_reminder_v2` | `recipient_unreachable` | 1 |
| GAMMA | `interview_reminder_v3` | `template_not_approved` | 111 |
