-- WQ-UNI-3379: Risky Action Authority and Override Registry
-- Migration 003: escalation_link table with trigger_kind enum
--
-- Apply via: psql $DATABASE_URL -f 003_escalation_link.sql
-- Prerequisite: 002_authority_registry.sql must be applied first.

-- ---------------------------------------------------------------------------
-- Enum: trigger_kind
-- ---------------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE trigger_kind AS ENUM (
        'timeout',
        'denied',
        'data_class_uplift',
        'manual_request'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- ---------------------------------------------------------------------------
-- Table: escalation_link
-- Forms a DAG of authority escalation within (tenant_id, action_class).
-- Cycle insertion is rejected at the application layer.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS escalation_link (
    id              UUID PRIMARY KEY,
    tenant_id       UUID NOT NULL,
    from_authority  UUID NOT NULL REFERENCES authority_grant(id),
    to_authority    UUID NOT NULL REFERENCES authority_grant(id),
    trigger_kind    trigger_kind NOT NULL,
    position        INT NOT NULL,

    CONSTRAINT chk_escalation_no_self_loop
        CHECK (from_authority <> to_authority)
);

-- ---------------------------------------------------------------------------
-- Index: tenant + from_authority lookup for chain traversal
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_escalation_link_from
    ON escalation_link (tenant_id, from_authority);

-- ---------------------------------------------------------------------------
-- Index: tenant + to_authority for reverse-lookup (who escalates to me)
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_escalation_link_to
    ON escalation_link (tenant_id, to_authority);
