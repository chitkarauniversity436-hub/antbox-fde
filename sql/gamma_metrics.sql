-- =============================================================================
-- GAMMA Contractual Weekly Metrics View (PostgreSQL)
-- Timezone: Asia/Kolkata
-- Promise: Interview no-show rate < 10%.
--          Count every interview whose latest scheduled slot starts in the week
--          (Monday-Sunday IST). No-show = no attended event for (candidate, req).
-- =============================================================================

CREATE OR REPLACE VIEW v_gamma_weekly_metrics AS
WITH weeks AS (
    SELECT gs::date AS week_start, (gs::date + 6) AS week_end
    FROM generate_series('2026-10-05'::date, '2026-11-23'::date, interval '7 days') AS gs
),
latest_schedules AS (
    SELECT DISTINCT ON (account, requirement_id, candidate_id)
        account,
        requirement_id,
        candidate_id,
        event_id,
        (slot_start AT TIME ZONE 'Asia/Kolkata') AS slot_ist,
        date_trunc('week', slot_start AT TIME ZONE 'Asia/Kolkata')::date AS week_start
    FROM processed_events
    WHERE event_type = 'interview_scheduled'
      AND account = 'GAMMA'
      AND requirement_id IS NOT NULL
      AND slot_start IS NOT NULL
    ORDER BY account, requirement_id, candidate_id, occurred_at_ms DESC, event_id DESC
),
attended AS (
    SELECT DISTINCT account, requirement_id, candidate_id
    FROM processed_events
    WHERE event_type = 'interview_attended'
      AND account = 'GAMMA'
      AND requirement_id IS NOT NULL
)
SELECT
    'GAMMA' AS account,
    w.week_start,
    w.week_end,
    'Asia/Kolkata' AS timezone,
    COUNT(CASE WHEN ls.event_id IS NOT NULL AND a.candidate_id IS NULL THEN 1 END) AS no_shows,
    COUNT(ls.event_id) AS total_interviews,
    CASE
        WHEN COUNT(ls.event_id) = 0 THEN NULL
        ELSE ROUND(
            100.0 * COUNT(CASE WHEN ls.event_id IS NOT NULL AND a.candidate_id IS NULL THEN 1 END)
            / COUNT(ls.event_id),
            1
        )
    END AS no_show_pct
FROM weeks w
LEFT JOIN latest_schedules ls ON ls.week_start = w.week_start
LEFT JOIN attended a
  ON a.account = ls.account
 AND a.requirement_id = ls.requirement_id
 AND a.candidate_id = ls.candidate_id
GROUP BY w.week_start, w.week_end
ORDER BY w.week_start;
