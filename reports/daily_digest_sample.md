# AntBox Daily Operations Digest — 2026-11-29

**Snapshot (UTC):** `2026-11-29T16:28:53.002000+00:00`  
**Stuck threshold:** `> 48.0 working hours` (Mon–Fri, 09:00–18:00 account local time)

## Executive Summary

- **Stuck candidates:** 1974
- **Dual active deployments (two accounts):** 0
- **Scheduled while actively deployed elsewhere:** 42
- **Messages sent outside recipient working hours:** 758 (partner notices: 189)

## 1. Stuck Candidates (Top 15 of 1974)

| Candidate | Account | Stage | Req ID | Working Hours Stuck | Last Event | Last Occurred (Local) |
| --- | --- | --- | --- | ---: | --- | --- |
| C00810 | UNASSIGNED | applied | - | 360.0 | `evt_4fefcabea50ad5b08a84` | 2026-10-05T08:14:55+05:30 |
| C02451 | UNASSIGNED | sprint_submitted | - | 360.0 | `evt_503dd5f3dfc14e3af396` | 2026-10-05T05:27:54+05:30 |
| C00544 | UNASSIGNED | applied | - | 359.27 | `evt_43346c4c652e728a4a67` | 2026-10-05T09:43:59+05:30 |
| C00698 | UNASSIGNED | applied | - | 357.72 | `evt_305dfd0265434a56694d` | 2026-10-05T11:16:31+05:30 |
| C01692 | UNASSIGNED | applied | - | 357.11 | `evt_b8f32ee42339592c9169` | 2026-10-05T11:53:08+05:30 |
| C00490 | UNASSIGNED | applied | - | 356.58 | `evt_647b05d6398168042742` | 2026-10-05T12:25:29+05:30 |
| C01283 | UNASSIGNED | applied | - | 353.01 | `evt_eee3ff755af9a2b302db` | 2026-10-05T15:59:11+05:30 |
| C00353 | UNASSIGNED | applied | - | 352.97 | `evt_b6912c447559a4c79479` | 2026-10-05T16:01:54+05:30 |
| C00961 | UNASSIGNED | applied | - | 351.34 | `evt_90bc417d184b4033b9e9` | 2026-10-05T17:39:29+05:30 |
| C00006 | UNASSIGNED | applied | - | 351.0 | `evt_13cb372f5ecd7432835f` | 2026-10-05T22:12:50+05:30 |
| C00367 | ALPHA | shortlisted | R-ALPHA-001 | 351.0 | `evt_fcf558995da5473c8688` | 2026-10-06T02:45:12-07:00 |
| C00816 | GAMMA | shortlisted | R-GAMMA-001 | 351.0 | `evt_0b82b73c1e381c6bc1c5` | 2026-10-06T05:12:37+05:30 |
| C01716 | GAMMA | shortlisted | R-GAMMA-002 | 351.0 | `evt_48be757f8effffbce2f4` | 2026-10-06T08:55:33+05:30 |
| C01981 | UNASSIGNED | applied | - | 351.0 | `evt_76a6e6ab699d0f85b43e` | 2026-10-05T19:44:24+05:30 |
| C02020 | UNASSIGNED | applied | - | 351.0 | `evt_056b2412e7954da99ff0` | 2026-10-05T19:00:17+05:30 |

## 2. Double-Deployment Risks

- **Simultaneous active deployments:** 0
- **Interviews scheduled while actively deployed at another partner:** 42

| Account | Requirement | Candidate | Event ID | Active At | Deployment | Attended |
| --- | --- | --- | --- | --- | --- | --- |
| GAMMA | R-GAMMA-021 | C01047 | `evt_04200d7476787c5701a4` | ALPHA | D0141 | No |
| ALPHA | R-ALPHA-025 | C02320 | `evt_e54b6c58784636ff7e24` | GAMMA | D0131 | No |
| ALPHA | R-ALPHA-027 | C00687 | `evt_e5e23e0e655fe5ed0a8f` | GAMMA | D0129 | No |
| ALPHA | R-ALPHA-027 | C02309 | `evt_d8309a0e7ee4170ca655` | GAMMA | D0138 | No |
| GAMMA | R-GAMMA-025 | C00448 | `evt_1a1a8e578856f263cc5a` | ALPHA | D0130 | No |
| ALPHA | R-ALPHA-031 | C01610 | `evt_1e869a4116204d8e34e8` | BETA | D0147 | Yes |
| ALPHA | R-ALPHA-032 | C02241 | `evt_82f6dd49343f1727460e` | GAMMA | D0132 | No |
| GAMMA | R-GAMMA-027 | C01047 | `evt_49fafc8f5b3a63a9961b` | ALPHA | D0141 | Yes |
| GAMMA | R-GAMMA-026 | C01214 | `evt_3a706bbbf6aabc236af3` | BETA | D0128 | No |
| GAMMA | R-GAMMA-028 | C00454 | `evt_76e207fab0ef98a21811` | ALPHA | D0144 | No |
| ALPHA | R-ALPHA-034 | C00828 | `evt_56835fd9478fb1df9b31` | BETA | D0136 | No |
| ALPHA | R-ALPHA-035 | C01214 | `evt_c328f2909b2936aa4a8f` | BETA | D0128 | No |
| ALPHA | R-ALPHA-035 | C02320 | `evt_5602ac8d136ed8c0b502` | GAMMA | D0131 | Yes |
| ALPHA | R-ALPHA-034 | C01557 | `evt_90d410faf245f877b5e2` | GAMMA | D0124 | No |
| GAMMA | R-GAMMA-030 | C00605 | `evt_c5c97f676d71d32dc5c6` | ALPHA | D0125 | No |

## 3. Messages Sent Outside Recipient Working Hours

| Group (Account:Recipient:Template) | Count |
| --- | ---: |
| ALPHA:candidate:interview_confirmation | 175 |
| ALPHA:candidate:interview_reminder_v2 | 165 |
| ALPHA:partner_interviewer:partner_interview_notice | 123 |
| BETA:candidate:interview_confirmation | 35 |
| BETA:candidate:interview_reminder_v2 | 30 |
| BETA:partner_interviewer:partner_interview_notice | 15 |
| GAMMA:candidate:interview_confirmation | 114 |
| GAMMA:candidate:interview_reminder_v2 | 10 |
| GAMMA:candidate:interview_reminder_v3 | 40 |
| GAMMA:partner_interviewer:partner_interview_notice | 51 |
