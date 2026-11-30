-- ============================================= --
-- FILE NAME: 04_1_add_interactions_triggers.sql --
-- DESCRIPTION: Implements mandatory, passive monitoring on the csmm_interactions table. --
-- MANDATE LEVEL: CRITICAL (DML/DDL enforcement) --
-- ============================================= --

CREATE OR REPLACE FUNCTION check_interactions_violation()
RETURNS TRIGGER AS $$
DECLARE
    v_violation_id UUID;
BEGIN
    RAISE NOTICE '--- Running Interactions Log Governance Check ---';

    -- 1. Mandatory Source Actor ID Check (Highest Priority Violation) --
    IF NEW.source_actor_id IS NULL OR TRIM(NEW.source_actor_id) = '' THEN
        INSERT INTO csmm_rules_rule_violations (
            transaction_context_id, source_actor_id, target_table,
            violating_field, violation_severity, rule_identifier,
            violation_description, payload_snapshot
        ) VALUES (
            NEW.interaction_id, -- Use the primary key/ID of the record attempting to insert
            'UNKNOWN',
            'csmm_interactions',
            'source_actor_id',
            'CRITICAL',
            'ADR-002/MandatoryActorID',
            'Attempted insertion of an interactions record without a mandated source_actor_id.',
            jsonb_build_object('data', NEW)
        ) RETURNING violation_id INTO v_violation_id;

        -- Fail the transaction with clear, specific error codes.  --
        RAISE EXCEPTION 'Governance Violation Detected: Missing Mandatory Source Actor ID (Violation Ref: %)', v_violation_id USING ERRCODE = 'P0001';


    -- 2. Mandatory Event Timestamp Check  --
    ELSIF NEW.event_timestamp IS NULL OR TRIM(NEW.event_timestamp) = '' THEN
        INSERT INTO csmm_rules_rule_violations (
            transaction_context_id, source_actor_id, target_table,
            violating_field, violation_severity, rule_identifier,
            violation_description, payload_snapshot
        ) VALUES (
            NEW.interaction_id,
            NEW.source_actor_id,
            'csmm_interactions',
            'event_timestamp',
            'CRITICAL',
            'ADR-002/MandatoryTimestamp',
            'Interactions record failed to capture a mandatory event timestamp.',
            jsonb_build_object('data', NEW)
        ) RETURNING violation_id INTO v_violation_id;

        RAISE EXCEPTION 'Governance Violation Detected: Missing Mandatory Event Timestamp (Violation Ref: %)', v_violation_id USING ERRCODE = 'P0002';


    -- 3. Payload Integrity Check (Correlation ID) - Warning Only --
    ELSIF NEW.correlation_id IS NULL THEN
        INSERT INTO csmm_rules_rule_violations (
            transaction_context_id, source_actor_id, target_table,
            violating_field, violation_severity, rule_identifier,
            violation_description, payload_snapshot
        ) VALUES (
            NEW.interaction_id,
            NEW.source_actor_id,
            'csmm_interactions',
            'correlation_id',
            'HIGH',
            'ADR-002/MandatoryCorrelationID',
            'Interactions record is missing a mandatory correlation ID. This will be tracked as a warning.',
            jsonb_build_object('data', NEW)
        );
        RAISE WARNING 'Governance Warning: Interactions record recorded but is missing Correlation ID (Ref: %). Review required.', v_violation_id;

    END IF;

    -- If execution reaches here, no violation occurred, and the INSERT proceeds naturally. --
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

CREATE TRIGGER trg_interactions_before_insert
BEFORE INSERT ON csmm_interactions
FOR EACH ROW EXECUTE FUNCTION check_interactions_violation();

COMMENT ON TRIGGER trg_interactions_before_insert ON csmm_interactions IS 'Mandatory pre-commit governance validation for all interactions. Enforces critical contract adherence at the DB layer.';
