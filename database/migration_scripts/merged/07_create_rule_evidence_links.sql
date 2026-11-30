-- ==================================================
-- FILE NAME: csmm_rules_evidence_items.sql
-- DESCRIPTION: Links specific rules to the evidence items required for enforcement.
-- This defines WHICH pieces of proof (Evidence Items) satisfy a given Rule.
-- ==================================================

CREATE TABLE IF NOT EXISTS csmm_rules_evidence_items (
    rule_uuid UUID REFERENCES csmm_rules(rule_uuid) ON DELETE CASCADE, -- The rule this evidence item fulfills
    assessment_item_id INTEGER NOT NULL, -- Links to the assessment/evidence being evaluated
    required_evidence_type VARCHAR(100), -- e.g., 'HASH', 'METADATA', 'SIGNATURE'
    required_min_evidence_items INTEGER DEFAULT 1 CHECK (required_min_evidence_items >= 1), -- Minimum count required for this rule to pass
    required_hours INTEGER, -- Time window constraint in hours (if applicable)
    required_evidence_types TEXT[], -- Array of specific types needed (e.g., {'IP', 'GEO'})
    PRIMARY KEY (rule_uuid, assessment_item_id),
    UNIQUE (assessment_item_id, rule_uuid)
);
COMMENT ON TABLE csmm_rules_evidence_items IS 'Defines the contractual requirements linking a specific business rule to necessary evidence items.';