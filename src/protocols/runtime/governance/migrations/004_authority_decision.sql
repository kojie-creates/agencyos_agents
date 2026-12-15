-- WQ-UNI-3379: Risky Action Authority and Override Registry
-- Migration 004: authority_decision table with decision enum
--
-- Apply via: psql $DATABASE_URL -f 004_authority_decision.sql
-- Prerequisite: 002_authority_registry.sql must be applied first.

-- ---------------------------------------------------------------------------
-- Enum: decision
-- ---------------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE decision AS ENUM (
        'approved',
        'denied',
        'escalated'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- ---------------------------------------------------------------------------
-- Table: authority_decision
-- Append-only record of every authority resolution.
-- No UPDATE or DELETE is permitted on this table.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS authority_decision (
    id                  UUID PRIMARY KEY,
    tenant_id           UUID NOT NULL,
    authority_grant_id  UUID NOT NULL REFERENCES authority_grant(id),
    rule_id             TEXT NOT NULL,
    operator_id         UUID NOT NULL,
    subject_event_id    UUID NOT NULL,
    decided_at          TIMESTAMPTZ NOT NULL,
    decision            decision NOT NULL,
    artifact_digest     TEXT NOT NULL,
    justification       TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- Index: tenant + decided_at for audit/export queries
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_authority_decision_tenant_time
    ON authority_decision (tenant_id, decided_at DESC);

-- ---------------------------------------------------------------------------
-- Index: authority_grant_id for grant-scoped decision lookups
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_authority_decision_grant
    ON authority_decision (authority_grant_id);

-- ---------------------------------------------------------------------------
-- Index: subject_event_id for event-scoped lookups
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_authority_decision_event
    ON authority_decision (subject_event_id);
