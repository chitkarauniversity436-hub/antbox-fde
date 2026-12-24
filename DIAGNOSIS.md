# AntBox Career Sprint — Root Cause Diagnosis & Engineering Bug Reports

## 1. Executive Summary

All three partner accounts breached their contractual SLAs during the eight-week window (`2026-10-05` to `2026-11-29`). Our investigation separates **configuration defects** (fixed in `account_config/`) from **engineering bugs** (documented below with ~10-minute reproduction steps):

| Account | Metric | Target | Actual (8-Week Window) | Primary Root Causes |
| --- | --- | --- | --- | --- |
| **ALPHA** | ≥3 interview-ready candidates in 5 business days (LA) | 100% | **24 / 42 (57.1%)** evaluated; 6 pending (W8). Crashed from **83.3%** (W1–W3) to **16.7%** (W5, W7) | (1) Config: `timezone` overwritten to `Asia/Kolkata` on `2026-10-26`. (2) Bug: matching agent returns already-deployed candidates as `available: true`. |
| **BETA** | Day-90 intern retention (Berlin) | ≥ 90% | **42 / 50 (84.0%)**; W3 trough **5/9 (55.6%)** | (1) Config: `min_sprint_score` lowered `65 → 40` on `2026-07-20`. (2) Bug: matching agent omits `min_sprint_score` from tool args and violates `min_confidence: 0.60`. |
| **GAMMA** | Interview no-show rate (IST) | < 10% | **26 / 138 (18.8%)**; W8 peak **7/21 (33.3%)** | (1) Config: unapproved WhatsApp template `interview_reminder_v3` deployed `2026-10-19` (**111/111 failed**). (2) Bug: missing reminders & off-hours scheduler. |

> **Data Integrity Note:** Historical events and weekly metrics (`reports/weekly_metrics.csv`) are **never rewritten**. All configuration fixes apply strictly to future runs; backtests are presented separately in `reports/configuration_comparison.md`.

---

## 2. ALPHA Findings (`America/Los_Angeles`)

### RC-01: Account Timezone Overwritten (`Asia/Kolkata`) — **Configuration**
- **Affected account:** ALPHA
- **Evidence:** `data/antbox_fde_pack/account_config/alpha.yaml` (`config_history`: `2026-10-26`, `ops-bot`, `"bulk template sync"`, `America/Los_Angeles → Asia/Kolkata`).
- **Measured impact:**
  - Before `2026-10-26`: **78 / 78** latest scheduled interview slots used `slot_timezone: America/Los_Angeles` (all `09:00–17:00` LA time).
  - On/After `2026-10-26`: **66 / 143** slots used `slot_timezone: Asia/Kolkata`, placing them at **`19:00–02:00` PST** (including **8** on Sunday evening PST).
  - In `agent_traces.jsonl`: `check_calendar` returned `America/Los_Angeles` **18** times (pre-Oct 26) vs `Asia/Kolkata` **30** times (on/after Oct 26).
  - Partner notices (`partner_interview_notice`): **75 / 75** sent at `09:xx` LA time before Oct 26 vs **65 / 145** sent at `19:00–20:59` LA time on/after Oct 26.
  - Met SLA fell from **5/6 (83.3%)** in W1–W3 to **4/6 (66.7%)** W4, **1/6 (16.7%)** W5, **3/6 (50.0%)** W6, and **1/6 (16.7%)** W7.
- **SQL / Reproducible analysis:** `sql/diagnostic_queries.sql` Query #1; `app/diagnostics.py:analyze_alpha_timezone_impact`.
- **Fix applied:** Restored `timezone: America/Los_Angeles` in `account_config/alpha.yaml`.
- **Verification:** `tests/test_config.py` and `app/config.py:validate_account_config` pass with zero errors.

### RC-02: Deployed Candidates Returned as `available: true` — **Engineering Bug**
- **Affected accounts:** ALPHA (primary), GAMMA (also affected)
- **Evidence:** `reports/root_cause_evidence.csv` (`RC-02_stale_deployed_stage` and `RC-02_agent_trace_stale_available`).
  - `agent_traces.jsonl`: **29** ALPHA `search_candidates` outputs returned actively deployed candidates with `stage: "sprint_submitted", available: true`.
  - Scheduled while actively deployed elsewhere: **42 total** (**22 ALPHA**, **20 GAMMA**).
  - **Attended** while actively deployed elsewhere: **10 total** (**5 ALPHA**, **5 GAMMA**).
- **Exact ALPHA attended cases (Event IDs & Active Deployments):**
  | Requirement | Candidate | Schedule Event ID | Active At | Deployment |
  | --- | --- | --- | --- | --- |
  | `R-ALPHA-031` | `C01610` | `evt_1e869a4116204d8e34e8` | BETA | `D0147` (from `2026-11-07`) |
  | `R-ALPHA-035` | `C02320` | `evt_5602ac8d136ed8c0b502` | GAMMA | `D0131` (from `2026-10-30`) |
  | `R-ALPHA-038` | `C00116` | `evt_3f6f5b6b03de24b726b3` | GAMMA | `D0137` (from `2026-11-02`) |
  | `R-ALPHA-040` | `C00475` | `evt_2941d95a0b581c76c8e6` | GAMMA | `D0158` (from `2026-11-17`) |
  | `R-ALPHA-046` | `C00613` | `evt_f9e3b7a4f7a1cfc8e6d0` | GAMMA | `D0167` (from `2026-11-24`) |
- **Sample Trace IDs:** `run_731c6875e952` (`R-ALPHA-025`/`C02320`), `run_c70fccefd204` (`R-ALPHA-031`/`C01610`), `run_37ec0d657179` (`R-ALPHA-032`/`C02241`), `run_c04a9966dddb` (`R-ALPHA-033`/`C01214`).
- **Business impact:** Wasted partner engineer interview slots, damaged trust with ALPHA, and disqualified 22 ALPHA candidate-requirement entries from SLA credit.

---

## 3. BETA Findings (`Europe/Berlin`)

### RC-03: `eligibility.min_sprint_score` Lowered `65 → 40` — **Configuration**
- **Affected account:** BETA
- **Evidence:** `data/antbox_fde_pack/account_config/beta.yaml` (`config_history`: `2026-07-20`, `rahul.ops`, `"fill BETA backlog faster"`, `65 → 40`).
- **Historical Backtest (50 deployments with Day 90 in `2026-10-05..2026-11-29`):**
  | Sprint Score Bucket | Retained | Total | Retention % |
  | --- | ---: | ---: | ---: |
  | `< 50` | 2 | 4 | 50.0% |
  | `50–59` | 2 | 6 | 33.3% |
  | `60–64` | 2 | 3 | 66.7% |
  | `65–74` | 9 | 10 | 90.0% |
  | `75+` | 27 | 27 | 100.0% |
- **Threshold comparison:** `>=40` = **42/50 (84.0%)**; `>=60` = **38/40 (95.0%, 10 excluded)**; `>=65` = **36/37 (97.3%, 13 excluded)**.
- **Churned deployments (7 of 8 scored ≤ 60):** `D0009` (`C90009`, score 69), `D0014` (`C90014`, 44), `D0020` (`C90020`, 60), `D0025` (`C90025`, 52), `D0028` (`C90028`, 53), `D0021` (`C90021`, 55), `D0037` (`C90037`, 57), `D0047` (`C90047`, 45).
- **SQL / Reproducible analysis:** `sql/diagnostic_queries.sql` Query #3; `app/diagnostics.py:analyze_beta_sprint_backtest`.
- **Fix applied:** Restored `eligibility.min_sprint_score: 65` in `account_config/beta.yaml`.

### RC-04: Matching Agent Omits `min_sprint_score` & Ignores `min_confidence` — **Engineering Bug**
- **Affected account:** BETA (tool schema impacts all 104 traces)
- **Evidence:**
  - **104 / 104** `search_candidates` calls omit `min_sprint_score` in `args` (only `role`, `min_cgpa`, `exclude_stages`).
  - **16 / 16** BETA traces returned candidates with `sprint_score < 65`.
  - **2 / 16** BETA traces even returned candidates **below 40**: `run_6335eb61fa7f` (`R-BETA-001`, `C00988`, score **39**) and `run_058eec40d3d3` (`R-BETA-013`, `C01000`, score **38**).
  - **6** BETA final picks fell **below `matching.min_confidence: 0.60`**:
    - `run_b5630058a400` (`R-BETA-004`, `C01426`, conf `0.56`)
    - `run_68b145d1d335` (`R-BETA-005`, `C00178`, conf `0.59`)
    - `run_c31ac40d4523` (`R-BETA-007`, `C00063`, conf `0.55`)
    - `run_783c8c4ea2bd` (`R-BETA-011`, `C01706`, conf `0.57`)
    - `run_ada657336260` (`R-BETA-014`, `C02143`, conf `0.57`)
    - `run_92f40e0386d8` (`R-BETA-016`, `C01518`, conf `0.58`)

---

## 4. GAMMA Findings (`Asia/Kolkata`)

### RC-05: Unapproved WhatsApp Template `interview_reminder_v3` — **Configuration**
- **Affected account:** GAMMA
- **Evidence:** `data/antbox_fde_pack/account_config/gamma.yaml` (`config_history`: `2026-10-19`, `neha.ops`, `interview_reminder_v2 → interview_reminder_v3`). YAML comment explicitly states approved templates are `interview_reminder_v1, interview_reminder_v2`.
- **Delivery status (`messages.jsonl`):** **111 / 111 (100%)** `interview_reminder_v3` messages failed with `error: "template_not_approved"`.
- **Outcome cross-tabulation (latest scheduled GAMMA interviews vs attendance):**
  | Reminder Outcome | Attended | No-Show | Total | No-Show Rate |
  | --- | ---: | ---: | ---: | ---: |
  | `interview_reminder_v2:delivered` | 28 | 4 | 32 | **12.5%** |
  | `interview_reminder_v3:failed` | 84 | 27 | 111 | **24.3%** |
  | `no_reminder_sent` | 0 | 10 | 10 | **100.0%** |
- **Important analytical nuance:** Failed `v3` reminders are strongly associated with a **nearly 2× higher** no-show rate (`24.3%` vs `12.5%`, +11.8 pp). However, even **delivered** `v2` reminders had a `12.5%` no-show rate (above GAMMA's `< 10%` target), indicating reminder failure was a major driver **but not the sole cause**. (Candidate confirmation/channel hygiene and the 10 interviews with no reminder sent warrant follow-up.)
- **Fix applied:** Reverted `messages.reminder_template` to `interview_reminder_v2` in `account_config/gamma.yaml`.

---

## 5. Cross-Cutting Engineering Issues

### RC-06: Webhook Schema Drift, Duplicates, Out-of-Order & Corrupted Events — **Engineering Bug**
- **Affected accounts:** All
- **Evidence (`reports/data_quality_report.md`):**
  - Unannounced schema v2 rollout starting `2026-10-09` (epoch ms `occurred_at`, lowercase `account_code`, nested `data.candidate.id`, dotted `event_type`).
  - **351** duplicate `event_id` deliveries across the 56 arrival files.
  - **1,141** out-of-order arrivals (**450** crossing IST day boundaries).
  - **48** corrupted/malformed records: `invalid_json` (6), `invalid_timestamp` (10), `missing_candidate_id` (15), `invalid_account` typo codes `gama`/`DELTA`/`ALPA` (7), and unknown `interview.feedback_added` (10).
- **Mitigation implemented:** Our ingestion API (`app/normalization.py`, `app/ingestion.py`, `app/stage_tracker.py`) handles v1/v2 normalization, `UNIQUE(event_id)` idempotency, event-time ordering, and dead-letter quarantine.

### RC-07: Notification Scheduler Ignores Weekends & Uses Unvalidated Config — **Engineering Bug**
- **Affected accounts:** All
- **Evidence:** `758` total messages sent outside Mon–Fri `09:00–18:00` recipient local time, including **189 partner notices** (`123 ALPHA`, `15 BETA`, `51 GAMMA`) sent on weekends or evenings/nights.

---

## 6. Reproducible Engineering Bug Reports (~10 min each)

### BUG-1: Matching agent search index ignores active cross-account deployments
- **Title:** `search_candidates` returns actively deployed candidates with `available: true`
- **Steps to reproduce:**
  1. Load `data/antbox_fde_pack/agent_traces.jsonl` and `deployments.csv` + `events/*.jsonl`.
  2. Inspect `run_c70fccefd204` (`R-ALPHA-031`, started `2026-11-10`).
  3. Check `C01610` against deployment `D0147` (BETA, `start_date: 2026-11-07`, `end_date: null`).
- **Expected result:** `C01610` is excluded because `exclude_stages: ["deployed"]` was passed and `D0147` is active.
- **Actual result:** Tool returns `stage: "sprint_submitted", available: true` and candidate is scheduled (`evt_1e869a4116204d8e34e8`) and attends (`evt_b9f6fcfb69efe32c127a`).
- **Evidence:** 29 ALPHA trace suggestions, 42 double-deployed scheduled interviews, 10 attended (`reports/root_cause_evidence.csv`).
- **Affected records:** `C01610`, `C02320`, `C00116`, `C00475`, `C00613` (ALPHA attended) plus 17 other ALPHA and 20 GAMMA scheduled pairs.
- **Suggested fix:** Add a hard pre-schedule SQL gate checking `deployments` (`start_date <= CURRENT_DATE AND (end_date IS NULL OR end_date >= CURRENT_DATE)`) and join live `deployments` into the search index instead of relying solely on cached stage.
- **Acceptance criteria:** Zero interviews can be scheduled for any candidate with an active deployment at another partner; integration test fails if attempted.

### BUG-2: Matching agent omits `min_sprint_score` and fails to enforce `min_confidence`
- **Title:** Matching agent ignores `eligibility.min_sprint_score` and `matching.min_confidence` from account YAML
- **Steps to reproduce:**
  1. Search `data/antbox_fde_pack/agent_traces.jsonl` for `"min_sprint_score"`.
  2. Inspect `run_6335eb61fa7f` (`R-BETA-001`) and `run_b5630058a400` (`R-BETA-004`).
- **Expected result:** `search_candidates` passes `min_sprint_score` from `account_config/beta.yaml`, and all `final` picks meet `confidence >= 0.60`.
- **Actual result:** 0/104 traces pass `min_sprint_score`; `run_6335eb61fa7f` returns `C00988` (score 39) and 6 BETA final picks are `0.55–0.59`.
- **Evidence:** `reports/root_cause_evidence.csv` (`RC-04_*`).
- **Affected records:** 16/16 BETA traces (2 below 40), 6 low-confidence BETA picks.
- **Suggested fix:** Extend `search_candidates` schema with `min_sprint_score: int`, load directly from YAML config, and add a post-rank filter rejecting `confidence < matching.min_confidence`.
- **Acceptance criteria:** Unit test asserts `min_sprint_score` is passed in tool args and no pick below `min_confidence` is returned.

### BUG-3: Config sync bot & scheduler lack schema/approval validation and weekend guards
- **Title:** Unvalidated YAML config writes allow invalid timezone and unapproved WhatsApp templates; scheduler sends on weekends
- **Steps to reproduce:**
  1. Run `python -m pytest tests/test_config.py`.
  2. Inspect `messages.jsonl` for `error == "template_not_approved"` and weekend `sent_at` dates.
- **Expected result:** CI/config loader blocks timezone mismatch with contract and unapproved WhatsApp templates; partner notices queue until next business day 09:00 local.
- **Actual result:** `ops-bot` changed ALPHA `timezone` to `Asia/Kolkata`, `neha.ops` set `interview_reminder_v3` (111/111 failed), and 189 partner notices sent off-hours.
- **Suggested fix:** Enforce `app/config.py:validate_account_config()` in CI pre-merge checks and restrict notification dispatch to Mon–Fri `09:00–18:00` in `recipient_timezone`.
- **Acceptance criteria:** Invalid timezone/unapproved template fails CI; zero partner notices sent outside Mon–Fri `09:00–18:00` local time.

### BUG-4: Webhook producer sends undocumented v2 schema and malformed payloads without dead-letter alerting
- **Title:** Producer emits mixed v1/v2 payloads, duplicates, typo accounts, and `interview.feedback_added` mutations
- **Steps to reproduce:** Run `python scripts/analyse_data.py` and inspect `reports/data_quality_report.md`.
- **Expected result:** Versioned webhook contract with strict schema validation before emission.
- **Actual result:** 48 malformed records, 351 duplicates, and 1,141 out-of-order deliveries across 56 files.
- **Suggested fix:** Contract-test producers against JSON Schema; keep our API dead-letter quarantine and wire alerting on `dead_letter_events` growth.
- **Acceptance criteria:** Zero `invalid_account`, `missing_candidate_id`, or `unknown_event_type` records emitted in staging replay.
