-- ============================================= --
-- FILE NAME: 03_create_interactions_schema.sql ---
-- DESCRIPTION: Creates the physical storage table for all audited service interactions. --
-- This is mandatory to support the governance trigger (Step 4) and completes the core schema set. --
-- MANDATE LEVEL: CRITICAL ---------------------
-- ============================================= --

CREATE TABLE IF NOT EXISTS csmm_interactions (
    interaction_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    correlation_id UUID NOT NULL,      -- Links this record back to a larger process flow. Mandatory for tracing.
    source_actor_id VARCHAR(255) NOT NULL, -- The mandatory actor ID performing the action. Enforced by trigger.
    event_timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP, -- Mandatory time stamp of when event was recorded. Enforced by trigger.
    from_service VARCHAR(100) NOT NULL,
    to_service VARCHAR(100),             -- Nullable: The intended recipient service.
    envelope_version INT NOT NULL,       -- Version tracking for the message envelope contract (ADR-002).
    message_content JSONB NOT NULL,      -- The structured payload of the message { "intent": "...", "entity_id": "..." }.
    raw_payload JSONB                     -- The raw, full input data dictionary used for transaction state change.
);

CREATE INDEX idx_interactions_correlation ON csmm_interactions (correlation_id);
CREATE INDEX idx_interactions_source_actor ON csmm_interactions (source_actor_id);
COMMENT ON TABLE csmm_interactions IS 'The primary audit log for all service interactions that pass through the state machine.';
