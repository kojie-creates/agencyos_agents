-- ==================================================
-- Migration: csmm_rules - Rule Definitions Table (FIXED)
-- Phase 2B Supporting Tables
-- Author: Qwen/qwen3.5-9b (with Gemma/Gemma-4-e4b input)
-- Date: December 3, 2026 - Constraint corrected
-- ==================================================

-- Create rule definitions table with CORRECTED regex pattern
CREATE TABLE IF NOT EXISTS csmm_rules (
    rule_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_code VARCHAR(50) NOT NULL UNIQUE,
    -- FIXED: Changed from [A-Z]{2} to [A-Z]{3} to match codes like GOV-R0001
    rule_name VARCHAR(255) NOT NULL,
    description TEXT,
    severity_level SMALLINT CHECK (severity_level >= 1 AND severity_level <= 4),
    -- Severity: 1=INFO, 2=WARNING, 3=ERROR, 4=CRITICAL
    category VARCHAR(100),
    rule_type VARCHAR(50) DEFAULT 'STATIC',  -- STATIC or DYNAMIC
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    CONSTRAINT csmm_rules_rule_code_format 
        CHECK (rule_code ~ '^[A-Z]{3}-[0-9]{4}$')  -- FIXED: 3 letters (e.g., GOV-R0001)
    
);

-- Create indexes for common queries
CREATE INDEX idx_csmm_rules_severity ON csmm_rules(severity_level);
CREATE INDEX idx_csmm_rules_category ON csmm_rules(category);
CREATE INDEX idx_csmm_rules_active ON csmm_rules(is_active);

-- Add comments
COMMENT ON TABLE csmm_rules IS 'Canonical State Machine Model rule definitions';
COMMENT ON COLUMN csmm_rules.rule_id IS 'Unique identifier for the rule';
COMMENT ON COLUMN csmm_rules.rule_code IS 'Short code (e.g., GOV-R0001) - FIXED: 3 letters + dash + 4 digits';
COMMENT ON COLUMN csmm_rules.rule_name IS 'Full description of the rule behavior';
COMMENT ON COLUMN csmm_rules.severity_level IS 'Violation severity: 1=INFO, 2=WARNING, 3=ERROR, 4=CRITICAL';
COMMENT ON COLUMN csmm_rules.category IS 'Rule category: Validation, Assessment, Evidence Management, Data Integrity, etc.';
