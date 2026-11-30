-- --------------------------------------------------------------
-- Schema Migration 002: Canonical State Machine Model (CSMM) - FINAL V2.0
-- Purpose: To create the Single Source of Truth (SSOT) table, incorporating all governance layers.
-- This replaces the old state tracking mechanism with a highly robust, auditable contract.
-- --------------------------------------------------------------

CREATE TABLE IF NOT EXISTS canonical_state_machine (
    -- Primary Key / Event ID
    event_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(), 
    
    -- Entity Identification
    entity_type VARCHAR(100) NOT NULL, -- e.g., 'ComplianceRecord', 'AssemblyPlan'
    entity_uuid UUID NOT NULL,         -- The unique identifier of the entity instance
    
    -- State Information
    current_state VARCHAR(100) NOT NULL, -- The final/new state achieved.
    previous_state VARCHAR(100),      -- State before this transition occurred. Null for initial creation.
    
    -- Governance Traceability (ADR-006)
    process_identifiers JSONB,       -- Composite map: {"ticket_id": "...", "correlation_id": "..."}
    
    -- Compliance & Proof (ADR-004)
    regulatory_articles_met JSONB,   -- Array of satisfied regulatory articles. NULL if not applicable/TBD.
    compliance_evidence_hash VARCHAR(64), -- SHA-256 hash pointing to external proof artifact. NULL if no evidence required.
    
    -- Advanced Governance Fields (The New Pillars)
    data_trust_score NUMERIC,        -- The Trust Score of the input data (0.0 - 1.0). NULL if uncheckable.
    predicted_risk_score NUMERIC,    -- The score calculated by the predictive engine for future risk.
    governing_policy_map_id VARCHAR(255), -- ID linking this state change to a global policy definition (Policy Mapping).

    -- Transition Metadata 
    transitioned_by VARCHAR(255) NOT NULL DEFAULT 'system', -- The service or agent that initiated the action/transition.
    source_module VARCHAR(100),       -- Which module triggered it.
    
    -- Audit Trail & Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    -- Constraints and Indexes for performance
    UNIQUE (entity_uuid, entity_type) -- Ensures we track transitions per unique entity.
);

-- Indexing for fast lookups of an entity's history (FIXED: Added IF NOT EXISTS)
CREATE INDEX IF NOT EXISTS idx_csm_entity_lookup ON canonical_state_machine (entity_uuid, entity_type);
CREATE INDEX IF NOT EXISTS idx_csm_time_lookup ON canonical_state_machine (created_at DESC);