-- ==================================================
-- Migration: csmm_rules_evidence_items - Rule-Evidence Mappings
-- Phase 2B Supporting Tables
-- ==================================================

-- Create rule-evidence mappings table
CREATE TABLE IF NOT EXISTS csmm_rules_evidence_items (
    mapping_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id UUID NOT NULL REFERENCES csmm_rules(rule_id) ON DELETE CASCADE,
    evidence_source VARCHAR(255) NOT NULL,  -- External source name or ID
    evidence_type VARCHAR(100),              -- DOCUMENT, API_RESPONSE, FILE, etc.
    evidence_format VARCHAR(100),            -- PDF, JSON, XML, IMAGE, etc.
    required_for_validation BOOLEAN DEFAULT FALSE,
    validation_weight DECIMAL(5,2) DEFAULT 0.0,  -- Weight in compliance scoring (0-100)
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create indexes for common queries
CREATE INDEX idx_csmm_rules_evidence_rule_id ON csmm_rules_evidence_items(rule_id);
CREATE INDEX idx_csmm_rules_evidence_source ON csmm_rules_evidence_items(evidence_source);
CREATE INDEX idx_csmm_rules_evidence_required ON csmm_rules_evidence_items(required_for_validation);

-- Add comments
COMMENT ON TABLE csmm_rules_evidence_items IS 'Evidence sources mapped to rules for validation';
COMMENT ON COLUMN csmm_rules_evidence_items.rule_id IS 'Rule being supported by this evidence';
COMMENT ON COLUMN csmm_rules_evidence_items.evidence_source IS 'External source providing the evidence';

