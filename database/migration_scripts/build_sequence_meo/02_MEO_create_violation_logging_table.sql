-- FILE NAME: 03_create_violation_logging_table.sql --
-- DESCRIPTION: Creates the mandatory, immutable record of all detected governance violations. --
-- This table must be accessible and writeable by the StateService for auditing purposes. --

CREATE TABLE IF NOT EXISTS csmm_rules_rule_violations (
    violation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transaction_context_id UUID NOT NULL, -- Links violation to the originating transaction attempt
    timestamp_detected TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    source_actor_id VARCHAR(255) NOT NULL,  -- The actor attempting the violating action
    target_table VARCHAR(100) NOT NULL,    -- Table where the violation occurred (e.g., interaction_log)
    violating_field VARCHAR(100),          -- Field that caused the breach (e.g., 'timestamp', 'source_actor_id')
    violation_severity VARCHAR(50) NOT NULL CHECK (violation_severity IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')),
    rule_identifier VARCHAR(255) NOT NULL, -- Reference to the specific rule that was broken (e.g., ADR-004-A)
    violation_description TEXT NOT NULL,  -- Detailed explanation of *why* this is a violation
    payload_snapshot JSONB                    -- Snapshot of the data that triggered the breach for forensic review
);

CREATE INDEX idx_violations_actor_time ON csmm_rules_rule_violations (source_actor_id, timestamp_detected DESC);
CREATE INDEX idx_violations_table ON csmm_rules_rule_violations (target_table);
