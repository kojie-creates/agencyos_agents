-- --------------------------------------------------------------
-- Migration 001 (merged 001 + 002 + 003): Canonical State Machine Model
-- Creates: canonical_state_machine (SSOT event log), csmm_rules (transition rules)
-- Idempotent. Safe to rerun.
-- --------------------------------------------------------------

-- gen_random_uuid() is built in on Postgres 13+. No extension needed.

-- ---------- canonical_state_machine ----------
CREATE TABLE IF NOT EXISTS canonical_state_machine (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Entity identification
    entity_type VARCHAR(100) NOT NULL,   -- e.g., 'ComplianceRecord', 'AssemblyPlan'
    entity_uuid UUID NOT NULL,           -- Entity instance ID

    -- State information
    current_state VARCHAR(100) NOT NULL, -- New state reached by this transition
    previous_state VARCHAR(100),         -- State before. NULL on initial creation.

    -- Governance traceability (ADR-006)
    process_identifiers JSONB,           -- {"ticket_id": "...", "correlation_id": "..."}

    -- Compliance and proof (ADR-004)
    regulatory_articles_met JSONB,       -- Array of satisfied articles. NULL if n/a.
    compliance_evidence_hash VARCHAR(64),-- SHA-256 of evidence artifact. NULL if none.

    -- Advanced governance (ADR-007)
    data_trust_score NUMERIC,            -- 0.0 - 1.0. NULL if uncheckable.
    predicted_risk_score NUMERIC,        -- Predictive engine output.
    governing_policy_map_id VARCHAR(255),-- Link to global policy definition.

    -- Transition metadata
    transitioned_by VARCHAR(255) NOT NULL DEFAULT 'system',
    source_module VARCHAR(100),

    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- No UNIQUE (entity_uuid, entity_type): that allowed one row per entity
-- and blocked transition history. One row = one transition event.

CREATE INDEX IF NOT EXISTS idx_csm_entity_lookup
    ON canonical_state_machine (entity_uuid, entity_type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_csm_time_lookup
    ON canonical_state_machine (created_at DESC);

-- ---------- csmm_rules ----------
CREATE TABLE IF NOT EXISTS csmm_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_name VARCHAR(255) UNIQUE NOT NULL,   -- e.g., 'ComplianceRecord:PENDING->VALIDATED'
    entity_type VARCHAR(100) NOT NULL,
    from_state VARCHAR(100) NOT NULL,
    to_state VARCHAR(100) NOT NULL,
    required_event VARCHAR(255) NOT NULL,     -- e.g., 'VALIDATED'
    condition_expression TEXT,                -- Optional advanced condition
    is_active BOOLEAN DEFAULT TRUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_csmm_lookup
    ON csmm_rules (entity_type, from_state, required_event);
