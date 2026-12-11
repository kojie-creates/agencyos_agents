-- ==================================================
-- Fix Script + Seeding for csmm_rules Table
-- Phase 2B - Corrects constraint and populates initial rules
-- Author: Qwen/qwen3.5-9b (with Gemma/Gemma-4-e4b input)
-- Date: December 3, 2026
-- ==================================================

-- Step 1: Clear existing rules
DELETE FROM csmm_rules;

-- Step 2: Recreate table with FIXED constraint
DROP TABLE IF EXISTS csmm_rules CASCADE;

CREATE TABLE csmm_rules (
    rule_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- CORRECTED: Matches codes like GOV-R0001 (3 letters + dash + 4 digits)
    rule_code VARCHAR(50) NOT NULL UNIQUE CHECK (rule_code ~ '^[A-Z]{3}-[0-9]{4}$'),
    rule_name VARCHAR(255) NOT NULL,
    description TEXT,
    severity_level SMALLINT CHECK (severity_level >= 1 AND severity_level <= 4),
    category VARCHAR(100),
    rule_type VARCHAR(50) DEFAULT 'STATIC',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Add indexes
CREATE INDEX idx_csmm_rules_severity ON csmm_rules(severity_level);
CREATE INDEX idx_csmm_rules_category ON csmm_rules(category);
CREATE INDEX idx_csmm_rules_active ON csmm_rules(is_active);

-- Step 3: Insert initial rules
INSERT INTO csmm_rules (rule_code, rule_name, description, severity_level, category, rule_type, is_active) VALUES

-- Success paths
('GOV-R0001', 'Compliance Record Validation Success', 'Normal validation success path for compliance records with score >= 70 and evidence present', 1, 'Validation', 'STATIC', true),

('GOV-R0002', 'Compliance Record Validation Failed - Low Score', 'Rejection path for validations failing with score < 50 (triggers NACK to DLQ)', 3, 'Validation', 'STATIC', true),

('GOV-R0003', 'Compliance Record Under Review', 'Review initiation for records with moderate score >= 50 requiring manual review', 2, 'Validation', 'STATIC', true),

('GOV-R0004', 'Assessment Process Completed Successfully', 'Normal assessment completion with all checks passed', 1, 'Assessment', 'STATIC', true),

('GOV-R0005', 'Assessment Process Failed', 'Assessment failure when checks fail (triggers remediation workflow)', 3, 'Assessment', 'STATIC', true),

('GOV-R0006', 'Evidence Item Validated and Collected', 'Evidence collection completion with successful verification', 1, 'Evidence Management', 'STATIC', true),

('GOV-R0007', 'Evidence Item Validation Failed - Invalid Data', 'Invalid evidence submission requiring re-submission or rejection', 3, 'Evidence Management', 'STATIC', true),

-- Data integrity checks
('GOV-R0008', 'Temporal Consistency Check - Valid Range', 'Temporal constraint validation with submission within acceptable date range', 1, 'Data Integrity', 'STATIC', true),

('GOV-R0009', 'Source Authority Verified', 'Source authority verification successful for compliance records', 1, 'Data Integrity', 'STATIC', true),

('GOV-R0010', 'Schema Structure Validation Passed', 'Schema structure validation successful (UUID present, entity type matches)', 1, 'Data Integrity', 'STATIC', true),

-- Test cases - Critical failures
('GOV-R0011', 'Score Threshold Violation - Critical Failure', 'Integration test case for score < 50 threshold violation (triggers NACK)', 4, 'Validation', 'STATIC', true),

('GOV-R0012', 'Evidence Requirement Not Met - Critical Failure', 'Integration test case for missing evidence (evidence_count = 0) violation', 4, 'Validation', 'STATIC', true),

('GOV-R0013', 'Temporal Boundary Violation - Critical Failure', 'Integration test case for future-dated submissions beyond 24 hour boundary', 4, 'Data Integrity', 'STATIC', true);

-- Step 4: Show results
SELECT COUNT(*) as total_rules FROM csmm_rules;

SELECT rule_code, rule_name, description, severity_level, category
FROM csmm_rules ORDER BY rule_code;
