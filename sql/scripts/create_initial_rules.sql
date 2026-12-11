-- ==================================================
-- Seed Script: Initial Rules for csmm_rules Table
-- Phase 2B - Rule Definitions
-- Author: Qwen/qwen3.5-9b (with Gemma/Gemma-4-e4b input)
-- Date: December 3, 2026
-- ==================================================

-- Clear any existing rules first
DELETE FROM csmm_rules;

-- ==================================================
-- Insert Rules - Normal Success Paths
-- ==================================================

INSERT INTO csmm_rules (rule_code, rule_name, description, severity_level, category, rule_type, is_active) VALUES
('GOV-R0001', 'Compliance Record Validation Success', 'Normal validation success path for compliance records with score >= 70 and evidence present', 1, 'Validation', 'STATIC', true),

('GOV-R0002', 'Compliance Record Validation Failed - Low Score', 'Rejection path for validations failing with score < 50 (triggers NACK to DLQ)', 3, 'Validation', 'STATIC', true),

('GOV-R0003', 'Compliance Record Under Review', 'Review initiation for records with moderate score >= 50 requiring manual review', 2, 'Validation', 'STATIC', true),

('GOV-R0004', 'Assessment Process Completed Successfully', 'Normal assessment completion with all checks passed', 1, 'Assessment', 'STATIC', true),

('GOV-R0005', 'Assessment Process Failed', 'Assessment failure when checks fail (triggers remediation workflow)', 3, 'Assessment', 'STATIC', true),

('GOV-R0006', 'Evidence Item Validated and Collected', 'Evidence collection completion with successful verification', 1, 'Evidence Management', 'STATIC', true),

('GOV-R0007', 'Evidence Item Validation Failed - Invalid Data', 'Invalid evidence submission requiring re-submission or rejection', 3, 'Evidence Management', 'STATIC', true);

-- ==================================================
-- Insert Rules - Data Integrity Checks
-- ==================================================

INSERT INTO csmm_rules (rule_code, rule_name, description, severity_level, category, rule_type, is_active) VALUES
('GOV-R0008', 'Temporal Consistency Check - Valid Range', 'Temporal constraint validation with submission within acceptable date range', 1, 'Data Integrity', 'STATIC', true),

('GOV-R0009', 'Source Authority Verified', 'Source authority verification successful for compliance records', 1, 'Data Integrity', 'STATIC', true),

('GOV-R0010', 'Schema Structure Validation Passed', 'Schema structure validation successful (UUID present, entity type matches)', 1, 'Data Integrity', 'STATIC', true);

-- ==================================================
-- Insert Rules - Test Cases for Critical Failures
-- ==================================================

INSERT INTO csmm_rules (rule_code, rule_name, description, severity_level, category, rule_type, is_active) VALUES
('GOV-R0011', 'Score Threshold Violation - Critical Failure', 'Integration test case for score < 50 threshold violation (triggers NACK)', 4, 'Validation', 'STATIC', true),

('GOV-R0012', 'Evidence Requirement Not Met - Critical Failure', 'Integration test case for missing evidence (evidence_count = 0) violation', 4, 'Validation', 'STATIC', true),

('GOV-R0013', 'Temporal Boundary Violation - Critical Failure', 'Integration test case for future-dated submissions beyond 24 hour boundary', 4, 'Data Integrity', 'STATIC', true);

-- ==================================================
-- Summary
-- ==================================================

SELECT 
    COUNT(*) as total_rules,
    SUM(CASE WHEN severity_level = 1 THEN 1 ELSE 0 END) as info_count,
    SUM(CASE WHEN severity_level = 2 THEN 1 ELSE 0 END) as warning_count,
    SUM(CASE WHEN severity_level = 3 THEN 1 ELSE 0 END) as error_count,
    SUM(CASE WHEN severity_level = 4 THEN 1 ELSE 0 END) as critical_count,
    SUM(CASE WHEN is_active = true THEN 1 ELSE 0 END) as active_count
FROM csmm_rules;

-- Show all inserted rules
SELECT rule_code, rule_name, description, severity_level, category 
FROM csmm_rules 
ORDER BY rule_code;
