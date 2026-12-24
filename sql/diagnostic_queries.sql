-- =============================================================================
-- Diagnostic Queries for Root Cause Investigation (PostgreSQL)
-- =============================================================================

-- 1. ALPHA: slot timezone shift before vs on/after 2026-10-26
SELECT
    CASE WHEN (occurred_at AT TIME ZONE 'America/Los_Angeles')::date < DATE '2026-10-26'
         THEN 'before_2026-10-26' ELSE 'on_or_after_2026-10-26' END AS period,
    slot_timezone,
    COUNT(*) AS scheduled_events,
    COUNT(*) FILTER (
        WHERE EXTRACT(ISODOW FROM (slot_start AT TIME ZONE 'America/Los_Angeles')) > 5
           OR (slot_start AT TIME ZONE 'America/Los_Angeles')::time < TIME '09:00'
           OR (slot_start AT TIME ZONE 'America/Los_Angeles')::time >= TIME '17:00'
    ) AS outside_la_hours
FROM processed_events
WHERE event_type = 'interview_scheduled' AND account = 'ALPHA'
GROUP BY 1, 2
ORDER BY 1, 2;

-- 2. Double-deployed candidates scheduled for interviews at another partner
WITH latest_sched AS (
    SELECT DISTINCT ON (account, requirement_id, candidate_id)
        account, requirement_id, candidate_id, event_id, occurred_at
    FROM processed_events
    WHERE event_type = 'interview_scheduled'
    ORDER BY account, requirement_id, candidate_id, occurred_at_ms DESC, event_id DESC
)
SELECT
    ls.account AS scheduled_account,
    ls.requirement_id,
    ls.candidate_id,
    ls.event_id,
    ls.occurred_at::date AS scheduled_date_utc,
    d.account AS active_at_account,
    d.deployment_id,
    d.start_date AS active_start_date
FROM latest_sched ls
JOIN deployments d
  ON d.candidate_id = ls.candidate_id
 AND d.account <> ls.account
 AND d.start_date <= ls.occurred_at::date
 AND (d.end_date IS NULL OR d.end_date >= ls.occurred_at::date)
ORDER BY ls.account, ls.occurred_at;

-- 3. BETA: day-90 retention backtest by sprint_score bucket (cohort in 2026-10-05..2026-11-29)
SELECT
    CASE
        WHEN sprint_score < 50 THEN '<50'
        WHEN sprint_score BETWEEN 50 AND 59 THEN '50-59'
        WHEN sprint_score BETWEEN 60 AND 64 THEN '60-64'
        WHEN sprint_score BETWEEN 65 AND 74 THEN '65-74'
        ELSE '75+'
    END AS score_bucket,
    COUNT(*) FILTER (WHERE end_date IS NULL OR end_date > start_date + 90) AS retained,
    COUNT(*) AS total,
    ROUND(100.0 * COUNT(*) FILTER (WHERE end_date IS NULL OR end_date > start_date + 90) / COUNT(*), 1) AS retention_pct
FROM deployments
WHERE account = 'BETA'
  AND start_date + 90 BETWEEN DATE '2026-10-05' AND DATE '2026-11-29'
GROUP BY 1
ORDER BY MIN(sprint_score);

-- 4. GAMMA: reminder template delivery status vs no-shows
WITH latest_sched AS (
    SELECT DISTINCT ON (account, requirement_id, candidate_id)
        account, requirement_id, candidate_id, event_id
    FROM processed_events
    WHERE event_type = 'interview_scheduled' AND account = 'GAMMA'
    ORDER BY account, requirement_id, candidate_id, occurred_at_ms DESC, event_id DESC
),
latest_rem AS (
    SELECT DISTINCT ON (requirement_id, recipient_id)
        requirement_id, recipient_id, template, delivery_status, error
    FROM messages
    WHERE account = 'GAMMA' AND template LIKE 'interview_reminder%'
    ORDER BY requirement_id, recipient_id, sent_at DESC
),
attended AS (
    SELECT DISTINCT requirement_id, candidate_id
    FROM processed_events
    WHERE event_type = 'interview_attended' AND account = 'GAMMA'
)
SELECT
    COALESCE(lr.template || ':' || lr.delivery_status, 'no_reminder_sent') AS reminder_outcome,
    COUNT(*) FILTER (WHERE a.candidate_id IS NULL) AS no_shows,
    COUNT(*) AS total_interviews,
    ROUND(100.0 * COUNT(*) FILTER (WHERE a.candidate_id IS NULL) / COUNT(*), 1) AS no_show_pct
FROM latest_sched ls
LEFT JOIN latest_rem lr ON lr.requirement_id = ls.requirement_id AND lr.recipient_id = ls.candidate_id
LEFT JOIN attended a ON a.requirement_id = ls.requirement_id AND a.candidate_id = ls.candidate_id
GROUP BY 1
ORDER BY 1;

-- 5. Dead-letter breakdown by error_code
SELECT error_code, COUNT(*) AS count
FROM dead_letter_events
GROUP BY error_code
ORDER BY count DESC;
