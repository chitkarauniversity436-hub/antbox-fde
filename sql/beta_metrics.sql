-- =============================================================================
-- BETA Contractual Weekly Metrics View (PostgreSQL)
-- Timezone: Europe/Berlin
-- Promise: >= 90% of deployed interns remain active on day 90 (start_date + 90).
--          A deployment is retained if it has NOT ended on or before day 90.
--          Includes deployments.csv snapshot + subsequent deployed/offboarded events.
-- =============================================================================

CREATE OR REPLACE VIEW v_beta_weekly_metrics AS
WITH weeks AS (
    SELECT gs::date AS week_start, (gs::date + 6) AS week_end
    FROM generate_series('2026-10-05'::date, '2026-11-23'::date, interval '7 days') AS gs
),
beta_deployments AS (
    SELECT
        d.deployment_id,
        d.candidate_id,
        d.start_date,
        (d.start_date + 90) AS day_90_date,
        COALESCE(off_evt.end_date, d.end_date) AS effective_end_date,
        date_trunc('week', (d.start_date + 90)::timestamp)::date AS week_start
    FROM deployments d
    LEFT JOIN (
        SELECT deployment_id, MIN(end_date) AS end_date
        FROM processed_events
        WHERE event_type = 'offboarded'
          AND deployment_id IS NOT NULL
        GROUP BY deployment_id
    ) off_evt ON off_evt.deployment_id = d.deployment_id
    WHERE d.account = 'BETA'
)
SELECT
    'BETA' AS account,
    w.week_start,
    w.week_end,
    'Europe/Berlin' AS timezone,
    COUNT(CASE WHEN bd.effective_end_date IS NULL OR bd.effective_end_date > bd.day_90_date THEN 1 END) AS retained_deployments,
    COUNT(bd.deployment_id) AS day_90_cohort,
    CASE
        WHEN COUNT(bd.deployment_id) = 0 THEN NULL
        ELSE ROUND(
            100.0 * COUNT(CASE WHEN bd.effective_end_date IS NULL OR bd.effective_end_date > bd.day_90_date THEN 1 END)
            / COUNT(bd.deployment_id),
            1
        )
    END AS retention_pct
FROM weeks w
LEFT JOIN beta_deployments bd ON bd.week_start = w.week_start
GROUP BY w.week_start, w.week_end
ORDER BY w.week_start;
