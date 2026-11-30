-- ==================================================
-- FILE NAME: csmm_rules_table.sql
-- DESCRIPTION: The canonical table holding all defined business rules. 
-- This is the source of truth for system contracts and governance.
-- ==================================================

CREATE TABLE IF NOT EXISTS csmm_rules (
    rule_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id VARCHAR(100) UNIQUE NOT NULL, -- The human-readable ID (e.g., "ADR-003", "ACT-04")
    description TEXT NOT NULL,
    priority INTEGER DEFAULT 100 CHECK (priority >= 0), -- Lower number = higher priority
    is_active BOOLEAN DEFAULT TRUE,
    defined_by VARCHAR(255) NOT NULL, -- Source actor who defined the rule
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
COMMENT ON TABLE csmm_rules IS 'Defines all canonical rules governing system state transitions and compliance.';