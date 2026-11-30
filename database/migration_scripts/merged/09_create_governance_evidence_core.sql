-- ==================================================
-- FILE NAME: governance_event_items.sql
-- DESCRIPTION: The core physical table holding all raw evidence items (The Evidence Store Core).
-- Every piece of proof must be stored here and linked to a specific assessment.
-- This is the 'physical' realization of evidence, separate from its *rules* definition in csmm_rules_evidence_items.
-- ==================================================

CREATE TABLE IF NOT EXISTS governance_event_items (
    item_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id VARCHAR(255) NOT NULL, -- Foreign key to the event that produced this item
    assessment_item_id INTEGER NOT NULL, -- Identifier for the assessment context
    source_actor_id VARCHAR(255) NOT NULL, -- Who created/provided the evidence
    evidence_type VARCHAR(100) NOT NULL CHECK (evidence_type IN ('HASH', 'METADATA', 'SIGNATURE')),
    data_payload JSONB, -- The actual data payload (must be pure, machine-readable JSON)
    content_hash CHAR(64) UNIQUE, -- SHA-256 hash of the data_payload for immutability check
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_validated_at TIMESTAMP WITH TIME ZONE NULL,
    is_revoked BOOLEAN DEFAULT FALSE
);
COMMENT ON TABLE governance_event_items IS 'The physical storage layer for all verifiable evidence items (ProofReceipts).';