# Weekly Contractual Metrics Report (2026-10-05 to 2026-11-29)

All numbers computed strictly from PostgreSQL/SQLAlchemy database records following `contracts.md`.

## ALPHA — Requirements Met Within 5 Business Days (America/Los_Angeles)

| Week Start | Week End | Numerator | Denominator | Pending | Metric (%) | Status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 2026-10-05 | 2026-10-11 | 5 | 6 | 0 | 83.3% | BREACH |
| 2026-10-12 | 2026-10-18 | 5 | 6 | 0 | 83.3% | BREACH |
| 2026-10-19 | 2026-10-25 | 5 | 6 | 0 | 83.3% | BREACH |
| 2026-10-26 | 2026-11-01 | 4 | 6 | 0 | 66.7% | BREACH |
| 2026-11-02 | 2026-11-08 | 1 | 6 | 0 | 16.7% | BREACH |
| 2026-11-09 | 2026-11-15 | 3 | 6 | 0 | 50.0% | BREACH |
| 2026-11-16 | 2026-11-22 | 1 | 6 | 0 | 16.7% | BREACH |
| 2026-11-23 | 2026-11-29 | 0 | 0 | 6 | N/A (pending) | PENDING |

## BETA — Day-90 Intern Retention (Europe/Berlin, target ≥ 90%)

| Week Start | Week End | Numerator | Denominator | Pending | Metric (%) | Status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 2026-10-05 | 2026-10-11 | 6 | 6 | 0 | 100.0% | PASS |
| 2026-10-12 | 2026-10-18 | 5 | 6 | 0 | 83.3% | BREACH |
| 2026-10-19 | 2026-10-25 | 5 | 9 | 0 | 55.6% | BREACH |
| 2026-10-26 | 2026-11-01 | 6 | 7 | 0 | 85.7% | BREACH |
| 2026-11-02 | 2026-11-08 | 7 | 8 | 0 | 87.5% | BREACH |
| 2026-11-09 | 2026-11-15 | 3 | 3 | 0 | 100.0% | PASS |
| 2026-11-16 | 2026-11-22 | 5 | 6 | 0 | 83.3% | BREACH |
| 2026-11-23 | 2026-11-29 | 5 | 5 | 0 | 100.0% | PASS |

## GAMMA — Interview No-Show Rate (Asia/Kolkata, target < 10%)

| Week Start | Week End | Numerator | Denominator | Pending | Metric (%) | Status |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 2026-10-05 | 2026-10-11 | 1 | 10 | 0 | 10.0% | BREACH |
| 2026-10-12 | 2026-10-18 | 2 | 13 | 0 | 15.4% | BREACH |
| 2026-10-19 | 2026-10-25 | 1 | 10 | 0 | 10.0% | BREACH |
| 2026-10-26 | 2026-11-01 | 4 | 23 | 0 | 17.4% | BREACH |
| 2026-11-02 | 2026-11-08 | 4 | 26 | 0 | 15.4% | BREACH |
| 2026-11-09 | 2026-11-15 | 5 | 21 | 0 | 23.8% | BREACH |
| 2026-11-16 | 2026-11-22 | 2 | 14 | 0 | 14.3% | BREACH |
| 2026-11-23 | 2026-11-29 | 7 | 21 | 0 | 33.3% | BREACH |

## Week-on-Week Movements > 5 Percentage Points

| Account | From → To | Change | Ratios | Evidence-Backed Explanation |
| --- | --- | ---: | --- | --- |
| ALPHA | 2026-10-19 → 2026-10-26 | -16.6 pp | 5/6 → 4/6 | ALPHA config `timezone` was overwritten to `Asia/Kolkata` by `ops-bot` on 2026-10-26, causing IST-hour slots that disqualified candidates on `R-ALPHA-020` (2/5 qualifying) and `R-ALPHA-023` (2/6 qualifying). |
| ALPHA | 2026-10-26 → 2026-11-02 | -50.0 pp | 4/6 → 1/6 | First full week under the misconfigured `Asia/Kolkata` timezone plus double-deployed candidate suggestions (29 trace hits post-Oct 26) caused 5/6 requirements to miss. |
| ALPHA | 2026-11-02 → 2026-11-09 | +33.3 pp | 1/6 → 3/6 | Rebound from 1/6 to 3/6 (+33.3 pp) with small sample size (n=6): 3 requirements received enough LA-hour slots despite ongoing IST slot leakage and double-deployed suggestions. |
| ALPHA | 2026-11-09 → 2026-11-16 | -33.3 pp | 3/6 → 1/6 | Dropped back to 1/6 (-33.3 pp) as both IST-booked slots and double-deployed candidate assignments (`C00828`, `C01557`, `C00116`, `C00012`, `C00475`, `C01395`, `C01214`) disqualified scheduled candidates. |
| BETA | 2026-10-05 → 2026-10-12 | -16.7 pp | 6/6 → 5/6 | 1/6 churned in the 2026-07-14..20 start cohort (n=6: `D0009` C90009 started 2026-07-15, score 69, ended 2026-08-04). |
| BETA | 2026-10-12 → 2026-10-19 | -27.7 pp | 5/6 → 5/9 | Sharp drop to 5/9 (55.6%): this week's Day-90 cohort started 2026-07-21..27 — immediately after `min_sprint_score` dropped from 65 → 40 on 2026-07-20. All 4 churned interns scored ≤ 60: `D0014` (`C90014`, score 44), `D0020` (`C90020`, score 60), `D0025` (`C90025`, score 52), and `D0028` (`C90028`, score 53). |
| BETA | 2026-10-19 → 2026-10-26 | +30.1 pp | 5/9 → 6/7 | Rebounded to 6/7 (85.7%) with only 1 churned intern (`D0021` `C90021`, start 2026-07-30, end 2026-09-07, score 55). |
| BETA | 2026-11-02 → 2026-11-09 | +12.5 pp | 7/8 → 3/3 | Small cohort (n=3), all 3 retained (100.0%). |
| BETA | 2026-11-09 → 2026-11-16 | -16.7 pp | 3/3 → 5/6 | 1/6 churned (`D0047` `C90047`, start 2026-08-20, end 2026-10-22, score 45), lowering retention from 100.0% to 83.3% (-16.7 pp). |
| BETA | 2026-11-16 → 2026-11-23 | +16.7 pp | 5/6 → 5/5 | Small cohort (n=5), all 5 retained (100.0%, +16.7 pp). |
| GAMMA | 2026-10-05 → 2026-10-12 | +5.4 pp | 1/10 → 2/13 | Small denominator (n=13): 2 no-shows vs 1 in W1 (+5.4 pp) before the template change. |
| GAMMA | 2026-10-12 → 2026-10-19 | -5.4 pp | 2/13 → 1/10 | 2 fewer pp (1/10 = 10.0%) right as `interview_reminder_v3` was deployed on 2026-10-19; most slots in W3 still received W2 `v2` reminders. |
| GAMMA | 2026-10-19 → 2026-10-26 | +7.4 pp | 1/10 → 4/23 | First full week impacted by `interview_reminder_v3` failing 100% with `template_not_approved`, pushing no-shows to 4/23 (17.4%, +7.4 pp). |
| GAMMA | 2026-11-02 → 2026-11-09 | +8.4 pp | 4/26 → 5/21 | Ongoing 100% WhatsApp reminder failures under `v3` pushed no-shows to 5/21 (23.8%, +8.4 pp). |
| GAMMA | 2026-11-09 → 2026-11-16 | -9.5 pp | 5/21 → 2/14 | Temporary dip to 2/14 (14.3%, -9.5 pp) with smaller interview volume (n=14), still above the 10% ceiling. |
| GAMMA | 2026-11-16 → 2026-11-23 | +19.0 pp | 2/14 → 7/21 | Peak breach at 7/21 (33.3%, +19.0 pp): ongoing `v3` template failures compounded by interviews with no reminder sent near end of data window. |
