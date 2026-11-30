-- ==================================================
-- 002_add_csmm_rules.sql: AgencyOS Compliance Rule Engine Contract v1.0.0
-- MANDATE: Defines the storage contract for all formal governance rules and violation records.
-- This file completes the core data layer by making compliance auditable.

BEGIN;

-----------------------------------------------------
-- 1. GOVERNANCE RULE DEFINITION (The "Law" Source)
-----------------------------------------------------
CREATE TABLE IF NOT EXISTS governance_rules (
    rule_uuid uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id text UNIQUE NOT NULL,
    description text NOT NULL,
    severity text NOT NULL,
    rule_text jsonb NOT NULL,
    version text NOT NULL DEFAULT '1.0',
    is_active boolean NOT NULL DEFAULT TRUE,
    effective_date timestamp with time zone NOT NULL DEFAULT now()
);

COMMENT ON TABLE governance_rules IS 'The single source of truth for all mandatory regulatory and internal compliance rules that govern AgencyOS behavior.';


-----------------------------------------------------
-- 2. VIOLATION LOG (Audit Record)
-----------------------------------------------------
CREATE TABLE IF NOT EXISTS rule_violations (
    violation_uuid uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_uuid uuid REFERENCES governance_rules(rule_uuid) ON DELETE RESTRICT,
    triggering_correlation_id text NOT NULL,
    message_uuid uuid REFERENCES interaction_log(record_uuid) ON DELETE SET NULL,
    violation_timestamp timestamp with time zone NOT NULL DEFAULT now(),
    failed_field text,
    actual_value jsonb,
    expected_condition text,
    detection_engine_used text NOT NULL );

COMMENT ON TABLE rule_violations IS 'A mandatory log recording every instance where a process or data point violates an established governance rule.';


-----------------------------------------------------
-- 3. INDEXING & CONSTRAINTS
-----------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_rules_severity ON governance_rules (severity);
CREATE INDEX IF NOT EXISTS idx_violations_correlation ON rule_violations (triggering_correlation_id, violation_timestamp DESC);


COMMIT;
-- ==================================================
-- END OF 002_add_csmm_rules.sql
-- ==================================================
