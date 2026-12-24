-- =============================================================================
-- AntBox Career Sprint FDE — PostgreSQL Schema Definition
-- =============================================================================

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id            SERIAL PRIMARY KEY,
    source            VARCHAR(128) NOT NULL,
    file_order        VARCHAR(32),
    started_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at       TIMESTAMPTZ,
    total_records     INTEGER NOT NULL DEFAULT 0,
    accepted_count    INTEGER NOT NULL DEFAULT 0,
    duplicate_count   INTEGER NOT NULL DEFAULT 0,
    dead_letter_count INTEGER NOT NULL DEFAULT 0,
    status            VARCHAR(32) NOT NULL DEFAULT 'running'
);

CREATE TABLE IF NOT EXISTS raw_events (
    id                SERIAL PRIMARY KEY,
    event_id          VARCHAR(64) NOT NULL,
    schema_version    INTEGER NOT NULL CHECK (schema_version IN (1, 2)),
    raw_event_type    VARCHAR(64) NOT NULL,
    raw_payload       JSONB NOT NULL,
    source_file       VARCHAR(255),
    received_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ingestion_run_id  INTEGER REFERENCES ingestion_runs(run_id) ON DELETE SET NULL,
    CONSTRAINT uq_raw_events_event_id UNIQUE (event_id)
);
CREATE INDEX IF NOT EXISTS ix_raw_events_source_file ON raw_events (source_file);
CREATE INDEX IF NOT EXISTS ix_raw_events_received_at ON raw_events (received_at);

CREATE TABLE IF NOT EXISTS processed_events (
    event_id          VARCHAR(64) PRIMARY KEY,
    raw_event_id      INTEGER NOT NULL REFERENCES raw_events(id) ON DELETE CASCADE,
    schema_version    INTEGER NOT NULL CHECK (schema_version IN (1, 2)),
    event_type        VARCHAR(64) NOT NULL,
    candidate_id      VARCHAR(32) NOT NULL,
    account           VARCHAR(16),
    requirement_id    VARCHAR(32),
    occurred_at       TIMESTAMPTZ NOT NULL,
    occurred_at_ms    BIGINT NOT NULL,
    stage             VARCHAR(64) NOT NULL,
    slot_start        TIMESTAMPTZ,
    slot_timezone     VARCHAR(64),
    rescheduled       BOOLEAN,
    deployment_id     VARCHAR(32),
    start_date        DATE,
    end_date          DATE,
    sprint_score      INTEGER CHECK (sprint_score IS NULL OR sprint_score BETWEEN 0 AND 100),
    payload           JSONB NOT NULL DEFAULT '{}'::jsonb,
    processed_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_processed_events_event_id UNIQUE (event_id)
);
CREATE INDEX IF NOT EXISTS ix_processed_events_candidate_time ON processed_events (candidate_id, occurred_at);
CREATE INDEX IF NOT EXISTS ix_processed_events_account_req ON processed_events (account, requirement_id);
CREATE INDEX IF NOT EXISTS ix_processed_events_type ON processed_events (event_type);

CREATE TABLE IF NOT EXISTS candidate_current_stage (
    candidate_id        VARCHAR(32) PRIMARY KEY,
    current_stage       VARCHAR(64) NOT NULL,
    last_event_id       VARCHAR(64) NOT NULL REFERENCES processed_events(event_id) ON DELETE CASCADE,
    last_event_type     VARCHAR(64) NOT NULL,
    last_occurred_at    TIMESTAMPTZ NOT NULL,
    last_occurred_at_ms BIGINT NOT NULL,
    last_account        VARCHAR(16),
    last_requirement_id VARCHAR(32),
    latest_sprint_score INTEGER,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_ccs_stage ON candidate_current_stage (current_stage);
CREATE INDEX IF NOT EXISTS ix_ccs_account ON candidate_current_stage (last_account);

CREATE TABLE IF NOT EXISTS dead_letter_events (
    id                SERIAL PRIMARY KEY,
    raw_payload       TEXT NOT NULL,
    error_code        VARCHAR(64) NOT NULL,
    error_reason      TEXT NOT NULL,
    source_file       VARCHAR(255),
    received_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status            VARCHAR(32) NOT NULL DEFAULT 'quarantined'
);
CREATE INDEX IF NOT EXISTS ix_dle_status ON dead_letter_events (status);
CREATE INDEX IF NOT EXISTS ix_dle_reason ON dead_letter_events (error_code);
CREATE INDEX IF NOT EXISTS ix_dle_received_at ON dead_letter_events (received_at);

CREATE TABLE IF NOT EXISTS requirements (
    requirement_id    VARCHAR(32) PRIMARY KEY,
    account           VARCHAR(16) NOT NULL,
    role              VARCHAR(128) NOT NULL,
    headcount         INTEGER NOT NULL,
    min_cgpa          DOUBLE PRECISION NOT NULL,
    raised_at         TIMESTAMPTZ NOT NULL,
    status            VARCHAR(32) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_req_account_raised ON requirements (account, raised_at);

CREATE TABLE IF NOT EXISTS deployments (
    deployment_id     VARCHAR(32) PRIMARY KEY,
    candidate_id      VARCHAR(32) NOT NULL,
    account           VARCHAR(16) NOT NULL,
    role              VARCHAR(128),
    start_date        DATE NOT NULL,
    end_date          DATE,
    sprint_score      INTEGER,
    source            VARCHAR(16) NOT NULL DEFAULT 'csv',
    offboard_reason   VARCHAR(128)
);
CREATE INDEX IF NOT EXISTS ix_dep_account_start ON deployments (account, start_date);
CREATE INDEX IF NOT EXISTS ix_dep_candidate ON deployments (candidate_id);

CREATE TABLE IF NOT EXISTS messages (
    message_id          VARCHAR(64) PRIMARY KEY,
    channel             VARCHAR(32) NOT NULL,
    recipient_type      VARCHAR(32) NOT NULL,
    recipient_id        VARCHAR(64) NOT NULL,
    account             VARCHAR(16) NOT NULL,
    requirement_id      VARCHAR(32),
    template            VARCHAR(64) NOT NULL,
    sent_at             TIMESTAMPTZ NOT NULL,
    recipient_timezone  VARCHAR(64) NOT NULL,
    delivery_status     VARCHAR(32) NOT NULL,
    error               VARCHAR(128)
);
CREATE INDEX IF NOT EXISTS ix_msg_account_sent ON messages (account, sent_at);
CREATE INDEX IF NOT EXISTS ix_msg_template_status ON messages (template, delivery_status);

CREATE TABLE IF NOT EXISTS agent_traces (
    run_id            VARCHAR(64) PRIMARY KEY,
    started_at        TIMESTAMPTZ NOT NULL,
    account           VARCHAR(16) NOT NULL,
    requirement_id    VARCHAR(32) NOT NULL,
    model             VARCHAR(64) NOT NULL,
    input_data        JSONB NOT NULL,
    tool_calls        JSONB NOT NULL,
    final_picks       JSONB NOT NULL,
    latency_ms        INTEGER NOT NULL,
    tokens            JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_trace_account_req ON agent_traces (account, requirement_id);
