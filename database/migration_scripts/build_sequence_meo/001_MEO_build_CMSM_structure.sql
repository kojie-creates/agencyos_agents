-- ============================================= --
-- FILE NAME: 001_create_state_machine.sql -----
-- DESCRIPTION: Creates the foundational table for the canonical state machine (CMSM). --
-- MANDATE LEVEL: CRITICAL ---------------------
-- ============================================= --

CREATE TABLE IF NOT EXISTS canonical_state_machine (
    record_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR(100) NOT NULL,
    entity_id VARCHAR(255) NOT NULL,
    current_state JSONB NOT NULL,          -- The definitive current state of the entity. Must be a valid state object.
    last_updated TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    triggering_correlation_id UUID,        -- Links to the external process that caused this change (ADR-002)
    triggering_source_uuid UUID,           -- Unique ID of the service module/process that initiated the write (For forensic auditability)
    state_history JSONB                      -- Optional: For tracking simple state history if needed.
);

CREATE UNIQUE INDEX idx_cmsm_entity ON canonical_state_machine (entity_type, entity_id);
COMMENT ON TABLE canonical_state_machine IS 'The absolute single source of truth for the operational status of all entities in AgencyOS.';
