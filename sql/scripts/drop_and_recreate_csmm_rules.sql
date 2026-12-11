-- ==================================================
-- Fix Script: Recreate csmm_rules table with corrected constraint
-- Phase 2B - Database Schema Correction
-- Author: Qwen/qwen3.5-9b (with Gemma/Gemma-4-e4b input)
-- Date: December 3, 2026
-- ==================================================

-- Drop existing table
DROP TABLE IF EXISTS csmm_rules CASCADE;

-- Create new table with corrected constraint
CREATE TABLE csmm_rules (
    rule_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Allow flexible rule_code format: GOV-R0001, VAL-R0001, etc.
    rule_code VARCHAR(50) NOT NULL UNIQUE,
    rule_name VARCHAR(255) NOT NULL,
    description TEXT,
    severity_level SMALLINT CHECK (severity_level >= 1 AND severity_level <= 4),
    -- Severity: 1=INFO, 2=WARNING, 3=ERROR, 4=CRITICAL  
    category VARCHAR(100),
    rule_type VARCHAR(50) DEFAULT 'STATIC',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create indexes for common queries
CREATE INDEX idx_csmm_rules_severity ON csmm_rules(severity_level);
CREATE INDEX idx_csmm_rules_category ON csmm_rules(category);
CREATE INDEX idx_csmm_rules_active ON csmm_rules(is_active);

-- Add comments
COMMENT ON TABLE csmm_rules IS 'Canonical State Machine Model rule definitions';
COMMENT ON COLUMN csmm_rules.rule_code IS 'Short code (e.g., GOV-R0001, VAL-R0002)';
COMMENT ON COLUMN csmm_rules.severity_level IS 'Violation severity: 1=INFO, 2=WARNING, 3=ERROR, 4=CRITICAL';

-- Show table created successfully
SELECT 'Table csmm_rules recreated successfully!' as status;
