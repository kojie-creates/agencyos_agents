-- FILE NAME: 05_add_state_machine_and_evidence_triggers.sql --
-- DESCRIPTION: Implements mandatory, passive monitoring on the state machine and evidence store. --

CREATE OR REPLACE FUNCTION check_state_machine_violation()
RETURNS TRIGGER AS 824
DECLARE v_violation_id UUID;
BEGIN

    IF TG_OP = 'INSERT' AND NEW.previous_state IS NULL THEN
        NULL;

    ELSIF NOT EXISTS (SELECT 1 FROM canonical_state_machine WHERE state_id = OLD.state_id AND actor_id = NEW.source_actor_id) THEN
    END IF;

    IF NEW.source_actor_id IS NULL OR TRIM(NEW.source_actor_id) = '' THEN
        INSERT INTO csmm_rules_rule_violations (...) VALUES (...);
        RAISE EXCEPTION 'Governance Violation Detected: Missing Source Actor ID on State Transition.';
    END IF;
    RETURN NEW;
END;
LANGUAGE plpgsql SECURITY DEFINER;

CREATE TRIGGER trg_state_machine_before_insert
BEFORE INSERT ON canonical_state_machine
FOR EACH ROW EXECUTE FUNCTION check_state_machine_violation();

CREATE OR REPLACE FUNCTION check_evidence_store_violation()
RETURNS TRIGGER AS 824
DECLARE
    v_violation_id UUID;
BEGIN

    IF NEW.state_transition_id IS NULL THEN
        INSERT INTO csmm_rules_rule_violations (...) VALUES (...);
        RAISE EXCEPTION 'Governance Violation Detected: Evidence artifact cannot exist without linking to a specific State Transition ID.';


    ELSIF NEW.content_hash IS NULL OR TRIM(NEW.content_hash) = '' THEN
        INSERT INTO csmm_rules_rule_violations (...) VALUES (...);
        RAISE EXCEPTION 'Governance Violation Detected: Evidence artifact failed to generate a content hash.';

    END IF;

    RETURN NEW;
END;
824 LANGUAGE plpgsql SECURITY DEFINER;

CREATE TRIGGER trg_evidence_store_after_insert
AFTER INSERT ON evidence_store
FOR EACH ROW EXECUTE FUNCTION check_evidence_store_violation();

COMMENT ON TRIGGER trg_state_machine_before_insert ON canonical_state_machine IS 'Mandatory pre-commit governance validation for state changes.';
COMMENT ON TRIGGER trg_evidence_store_after_insert ON evidence_store IS 'Audit of the Evidence Store, ensuring all artifacts are traceable to a state transition.';
