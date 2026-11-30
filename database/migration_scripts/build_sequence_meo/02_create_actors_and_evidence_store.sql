-- ============================================= --
-- FILE NAME: 02_create_actors_and_evidence_store.sql --
-- DESCRIPTION: Creates mandatory tables for accountability (Actors) and audit evidence storage. --
-- MANDATE LEVEL: CRITICAL -----------------------
-- This script must run immediately after the violation logging table is created. --
-- ============================================= --

-- 1. System Actors Registry Table --
CREATE TABLE IF NOT EXISTS system_actors (
    actor_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id VARCHAR(255) UNIQUE NOT NULL, -- The string used in the code (e.g., 'StateService', 'User_123')
    actor_type VARCHAR(50) NOT NULL CHECK (actor_type IN ('SERVICE', 'HUMAN', 'SYSTEM')), -- Defines who the actor is
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE system_actors IS 'The canonical registry of all authorized actors (services or users) that can perform actions in AgencyOS. Enforces absolute accountability.';

-- 2. Evidence Store Table (ProofReceipts) --
CREATE TABLE IF NOT EXISTS evidence_store (
    receipt_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    state_transition_id UUID NOT NULL, -- Foreign key link to the specific state change that generated this proof
    source_message_id UUID NOT NULL,   -- The original message ID that triggered this evidence creation.
    evidence_type VARCHAR(100) NOT NULL, -- e.g., 'ComplianceValidatorReport', 'ExternalAPIProof'
    content_hash TEXT UNIQUE NOT NULL, -- A cryptographic hash of the content to prove immutability (Content Integrity Mandate).
    proof_receipt JSONB NOT NULL,      -- The structured payload containing all necessary receipts/justifications.
    evidence_attachments JSONB          -- Metadata list for attached external documents or data sources.
);

CREATE INDEX idx_evidence_state ON evidence_store (state_transition_id);
COMMENT ON TABLE evidence_store IS 'Immutable record of every piece of evidence and proof artifact generated during a state transition.';
