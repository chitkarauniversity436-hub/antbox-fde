-- =============================================================================
-- ALPHA Contractual Weekly Metrics View (PostgreSQL)
-- Timezone: America/Los_Angeles
-- Promise: >= 3 distinct interview-ready candidates scheduled within 5 business
--          days (Mon-Fri, same clock time in LA) with slots Mon-Fri 09:00-17:00
--          LA, excluding candidates actively deployed at another partner.
--          If rescheduled, only the latest schedule by occurrence time counts.
--          Requirements whose 5-business-day deadline falls after max(occurred_at)
--          are PENDING and excluded from the denominator.
-- =============================================================================

CREATE OR REPLACE FUNCTION add_business_days_local(ts_local TIMESTAMP, n INT)
RETURNS TIMESTAMP
LANGUAGE SQL
IMMUTABLE
AS $$
    SELECT (
        SELECT d::date + ts_local::time
        FROM generate_series(ts_local::date + 1, ts_local::date + (n * 3 + 7), interval '1 day') AS d
        WHERE EXTRACT(ISODOW FROM d) BETWEEN 1 AND 5
        ORDER BY d
        OFFSET (n - 1)
        LIMIT 1
    );
$$;

CREATE OR REPLACE VIEW v_alpha_weekly_metrics AS
WITH weeks AS (
    SELECT gs::date AS week_start, (gs::date + 6) AS week_end
    FROM generate_series('2026-10-05'::date, '2026-11-23'::date, interval '7 days') AS gs
),
data_cutoff AS (
    SELECT (MAX(occurred_at) AT TIME ZONE 'America/Los_Angeles') AS max_la
    FROM processed_events
),
latest_schedules AS (
    SELECT DISTINCT ON (account, requirement_id, candidate_id)
        account,
        requirement_id,
        candidate_id,
        event_id,
        (occurred_at AT TIME ZONE 'America/Los_Angeles') AS scheduled_la,
        (slot_start AT TIME ZONE 'America/Los_Angeles')  AS slot_la
    FROM processed_events
    WHERE event_type = 'interview_scheduled'
      AND account = 'ALPHA'
      AND requirement_id IS NOT NULL
    ORDER BY account, requirement_id, candidate_id, occurred_at_ms DESC, event_id DESC
),
req_eval AS (
    SELECT
        r.requirement_id,
        (r.raised_at AT TIME ZONE 'America/Los_Angeles') AS raised_la,
        date_trunc('week', r.raised_at AT TIME ZONE 'America/Los_Angeles')::date AS week_start,
        add_business_days_local(r.raised_at AT TIME ZONE 'America/Los_Angeles', 5) AS deadline_la,
        add_business_days_local(r.raised_at AT TIME ZONE 'America/Los_Angeles', 5) > c.max_la AS is_pending,
        COUNT(DISTINCT CASE
            WHEN ls.scheduled_la <= add_business_days_local(r.raised_at AT TIME ZONE 'America/Los_Angeles', 5)
             AND EXTRACT(ISODOW FROM ls.slot_la) BETWEEN 1 AND 5
             AND ls.slot_la::time >= TIME '09:00:00'
             AND ls.slot_la::time <  TIME '17:00:00'
             AND NOT EXISTS (
                 SELECT 1
                 FROM deployments d
                 WHERE d.candidate_id = ls.candidate_id
                   AND d.account <> 'ALPHA'
                   AND d.start_date <= ls.scheduled_la::date
                   AND (d.end_date IS NULL OR d.end_date >= ls.scheduled_la::date)
             )
            THEN ls.candidate_id
        END) AS qualifying_candidates
    FROM requirements r
    CROSS JOIN data_cutoff c
    LEFT JOIN latest_schedules ls
      ON ls.requirement_id = r.requirement_id
    WHERE r.account = 'ALPHA'
    GROUP BY r.requirement_id, r.raised_at, c.max_la
)
SELECT
    'ALPHA' AS account,
    w.week_start,
    w.week_end,
    'America/Los_Angeles' AS timezone,
    COUNT(CASE WHEN NOT re.is_pending AND re.qualifying_candidates >= 3 THEN 1 END) AS met_requirements,
    COUNT(CASE WHEN NOT re.is_pending THEN 1 END) AS evaluated_requirements,
    COUNT(CASE WHEN re.is_pending THEN 1 END) AS pending_requirements,
    CASE
        WHEN COUNT(CASE WHEN NOT re.is_pending THEN 1 END) = 0 THEN NULL
        ELSE ROUND(
            100.0 * COUNT(CASE WHEN NOT re.is_pending AND re.qualifying_candidates >= 3 THEN 1 END)
            / COUNT(CASE WHEN NOT re.is_pending THEN 1 END),
            1
        )
    END AS met_pct
FROM weeks w
LEFT JOIN req_eval re ON re.week_start = w.week_start
GROUP BY w.week_start, w.week_end
ORDER BY w.week_start;
