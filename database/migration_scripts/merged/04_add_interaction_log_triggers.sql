-- FILE NAME: 04_add_interaction_log_triggers.sql
-- DESCRIPTION: Implements mandatory, passive monitoring on the interaction_log table.

-- =============================================
-- TRIGGER FOR INTERACTION_LOG (BEFORE INSERT)
-- Checks for critical violations *before* the record is finalized in the log.
-- This prevents recording data that fails basic governance contracts.
-- =============================================
CREATE OR REPLACE FUNCTION check_interaction_log_violation()
RETURNS TRIGGER AS 219
DECLARE
    v_violation_id UUID;
BEGIN
    -- 1. Mandatory Field Check: source_actor_id must NEVER be null or missing. (Mandate Violation)
    IF NEW.source_actor_id IS NULL OR TRIM(NEW.source_actor_id) = '' THEN
        -- Log violation to the central audit table
        INSERT INTO csmm_rules_rule_violations (
            transaction_context_id, source_actor_id, target_table,
            violating_field, violation_severity, rule_identifier,
            violation_description, payload_snapshot
        ) VALUES (
            NEW.interaction_id,
            'UNKNOWN', -- Cannot reliably get the actor if this field is missing!
            'interaction_log',
            'source_actor_id',
            'CRITICAL',
            'ADR-002/MandatoryActorID',
            'Attempted insertion of an interaction record without a mandated source_actor_id.',
            jsonb_build_object('data', NEW)
        ) RETURNING violation_id INTO v_violation_id;

        RAISE EXCEPTION 'Governance Violation Detected: Missing Mandatory Source Actor ID (Violation Ref: %)', v_violation_id USING ERRCODE = 'P0001';

    -- 2. Mandatory Field Check: The event timestamp must be explicitly provided and non-placeholder.
    ELSIF NEW.event_timestamp IS NULL OR TRIM(NEW.event_timestamp) = '' THEN
        INSERT INTO csmm_rules_rule_violations (
            transaction_context_id, source_actor_id, target_table,
            violating_field, violation_severity, rule_identifier,
            violation_description, payload_snapshot
        ) VALUES (
            NEW.interaction_id,
            NEW.source_actor_id,
            'interaction_log',
            'event_timestamp',
            'CRITICAL',
            'ADR-002/MandatoryTimestamp',
            'Interaction record failed to capture a mandatory event timestamp.',
            jsonb_build_object('data', NEW)
        ) RETURNING violation_id INTO v_violation_id;

        RAISE EXCEPTION 'Governance Violation Detected: Missing Mandatory Event Timestamp (Violation Ref: %)', v_violation_id USING ERRCODE = 'P0002';

    -- 3. Payload Integrity Check (Example: Correlation ID must exist)
    ELSIF NEW.correlation_id IS NULL THEN
         INSERT INTO csmm_rules_rule_violations (
            transaction_context_id, source_actor_id, target_table,
            violating_field, violation_severity, rule_identifier,
            violation_description, payload_snapshot
        ) VALUES (
            NEW.interaction_id,
            NEW.source_actor_id,
            'interaction_log',
            'correlation_id',
            'HIGH',
            'ADR-002/MandatoryCorrelationID',
            'Interaction record is missing a mandatory correlation ID.',
            jsonb_build_object('data', NEW)
        );
         RAISE WARNING 'Governance Warning: Interaction log entry recorded but is missing Correlation ID. Review required.';

    END IF;

    -- If no violation triggers, allow the insert to proceed
    RETURN NEW;
END;
219 LANGUAGE plpgsql SECURITY DEFINER;

CREATE TRIGGER trg_interaction_log_before_insert
BEFORE INSERT ON interaction_log
FOR EACH ROW EXECUTE FUNCTION check_interaction_log_violation();

COMMENT ON TRIGGER trg_interaction_log_before_insert ON interaction_log IS 'Mandatory pre-commit governance validation for all interactions.';
