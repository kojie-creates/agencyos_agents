-- WQ-UNI-3178: Multi-tier scaling infrastructure
-- Migration 001: Add metering_counts and job_queue tables
--
-- Apply via: psql $DATABASE_URL -f 001_metering_and_job_queue.sql

-- ---------------------------------------------------------------------------
-- Table: metering_counts
-- Distributed counter for metering events. Atomic upsert via INSERT ON CONFLICT.
-- Each row represents the count for one tenant/period/category triple.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS metering_counts (
    tenant_id       TEXT NOT NULL,
    period_start    TEXT NOT NULL,  -- ISO8601, e.g. "2026-05-01T00:00:00Z"
    event_category  TEXT NOT NULL,  -- admission|enforcement|violation|verification|egress
    count           INTEGER NOT NULL DEFAULT 0,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, period_start, event_category)
);

-- Index for period-based queries (cap enforcement, billing export)
CREATE INDEX IF NOT EXISTS idx_metering_counts_tenant_period
    ON metering_counts (tenant_id, period_start);

-- ---------------------------------------------------------------------------
-- Table: job_queue
-- Persisted background job queue. Jobs survive process restart.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS job_queue (
    job_id          TEXT PRIMARY KEY,
    task_name       TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'running', 'succeeded', 'failed')),
    payload         JSONB,
    max_attempts    INTEGER NOT NULL DEFAULT 3,
    base_delay_s    FLOAT NOT NULL DEFAULT 1.0,
    attempt         INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_attempt_at TIMESTAMPTZ,
    error           TEXT
);

-- Index for rehydration of pending jobs on restart
CREATE INDEX IF NOT EXISTS idx_job_queue_status_created
    ON job_queue (status, created_at ASC)
    WHERE status = 'pending';
