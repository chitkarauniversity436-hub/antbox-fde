# Configuration Comparison — Before vs After

Original files in `data/antbox_fde_pack/account_config/` are preserved **unchanged**.
Remediated configurations live in `account_config/` and are validated by `app/config.py`.

> **Important:** Historical contractual metrics in `reports/weekly_metrics.csv` reflect what actually happened.
> Projected improvements below are analytical backtests / counterfactuals — historical events are never rewritten.

## Summary of Changes

| Account | Field | Original Value | New Value | Reason | Trade-off |
| --- | --- | --- | --- | --- | --- |
| ALPHA | `timezone` | `Asia/Kolkata` | `America/Los_Angeles` | Overwritten by `ops-bot` on `2026-10-26`; caused 66 IST-hour slots and off-hours partner notices (19:00–20:59 LA time). | None — aligns with signed contract. |
| BETA | `eligibility.min_sprint_score` | `40` | `65` | Lowered on `2026-07-20`; backtest shows `>=40` yielded 84.0% (42/50) retention vs **97.3% (36/37)** at `>=65`. | Excludes 13/50 (26%) historical cohort candidates; slower top-of-funnel fill. Alternative `60` hits 95.0% (38/40) with 20% exclusion. |
| GAMMA | `messages.reminder_template` | `interview_reminder_v3` | `interview_reminder_v2` | Changed on `2026-10-19`; `v3` is NOT Meta-approved and failed **111/111 (100%)** (`template_not_approved`), coinciding with **24.3% vs 12.5%** no-show rate. | Reverts newer marketing copy until Meta approves `v3`. |

## Automated Config Validator Check

### Original Pack Configs (`data/antbox_fde_pack/account_config/`)
- ALPHA: ["ALPHA: timezone 'Asia/Kolkata' differs from contractual timezone 'America/Los_Angeles'"]
- BETA: ['BETA: eligibility.min_sprint_score=40 is below recommended retention floor (60+)']
- GAMMA: ["GAMMA: reminder_template 'interview_reminder_v3' is not in approved list ['interview_reminder_v1', 'interview_reminder_v2']"]

### Remediated Configs (`account_config/`)
- ALPHA: ['OK']
- BETA: ['OK']
- GAMMA: ['OK']

## BETA Sprint Score Backtest (Day-90 Cohort: 2026-10-05 to 2026-11-29)

| `min_sprint_score` | Retained | Total | Excluded | Day-90 Retention |
| ---: | ---: | ---: | ---: | ---: |
| 40 | 42 | 50 | 0 | 84.0% |
| 50 | 40 | 46 | 4 | 87.0% |
| 55 | 39 | 43 | 7 | 90.7% |
| 60 | 38 | 40 | 10 | 95.0% |
| 65 | 36 | 37 | 13 | 97.3% |
| 70 | 29 | 29 | 21 | 100.0% |

## GAMMA Reminder Template Outcome Table

| Template : Delivery Status | Attended | No-Show | Total | No-Show Rate |
| --- | ---: | ---: | ---: | ---: |
| `interview_reminder_v2:delivered` | 28 | 4 | 32 | 12.5% |
| `interview_reminder_v3:failed` | 84 | 27 | 111 | 24.3% |
| `no_reminder_sent` | 0 | 10 | 10 | 100.0% |
