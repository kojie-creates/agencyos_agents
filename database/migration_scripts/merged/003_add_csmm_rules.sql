-- --------------------------------------------------------------
-- Schema Migration 003: CSMM Rule Repository Table
-- Purpose: Stores the Canonical State Machine Model (CSMM) rules, allowing
-- non-technical domain experts to define valid transitions without code changes.
-- This table is read by StateService at startup and consulted during validation.
-- --------------------------------------------------------------

CREATE TABLE IF NOT EXISTS csmm_rules (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_name VARCHAR(255) UNIQUE NOT NULL, -- Unique identifier for the rule (e.g., 'ComplianceRecord:StateTransition')
    entity_type VARCHAR(100) NOT NULL,     -- Which entity this rule applies to
    from_state VARCHAR(100) NOT NULL,      -- The required starting state
    to_state VARCHAR(100) NOT NULL,       -- The only allowed destination state via a specific event.
    required_event VARCHAR(255) NOT NULL,  -- The name of the triggering event (e.g., 'VALIDATED').
    condition_expression TEXT,              -- Optional: A complex rule expression (e.g., "payload->>'score' >= 0.9") for advanced validation.
    is_active BOOLEAN DEFAULT TRUE NOT NULL, -- Allows rules to be temporarily disabled for maintenance.
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexing for quick lookups by entity type and current state (most common query)
CREATE INDEX IF NOT EXISTS idx_csmm_lookup ON csmm_rules (entity_type, from_state, required_event);
