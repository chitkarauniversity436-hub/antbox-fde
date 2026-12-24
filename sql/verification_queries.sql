-- =============================================================================
-- Verification Queries (Idempotency, Integrity & Metric Checks)
-- =============================================================================

-- Table row counts (should remain identical across replay #1 and replay #2)
SELECT 'raw_events' AS table_name, COUNT(*) AS rows FROM raw_events
UNION ALL SELECT 'processed_events', COUNT(*) FROM processed_events
UNION ALL SELECT 'candidate_current_stage', COUNT(*) FROM candidate_current_stage
UNION ALL SELECT 'dead_letter_events', COUNT(*) FROM dead_letter_events
UNION ALL SELECT 'ingestion_runs', COUNT(*) FROM ingestion_runs
UNION ALL SELECT 'requirements', COUNT(*) FROM requirements
UNION ALL SELECT 'deployments', COUNT(*) FROM deployments
UNION ALL SELECT 'messages', COUNT(*) FROM messages
UNION ALL SELECT 'agent_traces', COUNT(*) FROM agent_traces;

-- Confirm zero duplicate event_ids in raw_events and processed_events
SELECT event_id, COUNT(*)
FROM raw_events
GROUP BY event_id
HAVING COUNT(*) > 1;

SELECT event_id, COUNT(*)
FROM processed_events
GROUP BY event_id
HAVING COUNT(*) > 1;

-- Schema version breakdown
SELECT schema_version, COUNT(*) AS events
FROM processed_events
GROUP BY schema_version
ORDER BY schema_version;

-- Verify all 3 contractual metric views produce exactly 8 rows each
SELECT * FROM v_alpha_weekly_metrics;
SELECT * FROM v_beta_weekly_metrics;
SELECT * FROM v_gamma_weekly_metrics;
