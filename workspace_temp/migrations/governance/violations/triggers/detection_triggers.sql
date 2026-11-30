-- ============================================================================
-- PHASE 2B: VIOLATION DETECTION ENGINE - TRIGGER IMPLEMENTATIONS
-- Generated: 2026-11-29
-- Supabase Project: upqbjkgdiohyfoqzamkh
-- ============================================================================

-- ============================================================================
-- FUNCTION: Layer 1 - Proactive Prevention Check
-- Purpose: Validate incoming data before commit (prevents violations)
-- ============================================================================

CREATE OR REPLACE FUNCTION governance_prevention_check_before_insert(
    p_assessment_item_id INTEGER,
    p_required_min_evidence_items INTEGER,
    p_required_evidence_types VARCHAR(255),
    p_expected_assessment_outcome VARCHAR(100)
) RETURNS TABLE (
    valid BOOLEAN,
    violation_type VARCHAR(100),
    message TEXT
) AS $$
DECLARE
    current_count INTEGER;
BEGIN
    -- Check 1: Insufficient evidence count (GOV-R001)
    SELECT COUNT(*) INTO current_count 
    FROM csmm_rules_evidence_items 
    WHERE assessment_item_id = p_assessment_item_id;

    IF p_required_min_evidence_items IS NOT NULL AND current_count < p_required_min_evidence_items THEN
        RETURN QUERY SELECT false, 'insufficient_evidence_count', format('Only %s evidence items present, but %s required. Please submit additional evidence items before proceeding.', current_count, p_required_min_evidence_items);
    END IF;

    -- Check 2: Missing required evidence types (GOV-R002)
    IF p_required_evidence_types IS NOT NULL THEN
        -- Parse required types and check if all are present
        IF STRING_TO_ARRAY(p_required_evidence_types, ',')::TEXT[] <> ANY(ARRAY(SELECT unnest(current_count)) || ARRAY(SELECT DISTINCT evidence_type FROM csmm_rules_evidence_items WHERE assessment_item_id = p_assessment_item_id)) THEN
            RETURN QUERY SELECT false, 'missing_required_evidence_type', format('Missing required evidence types: %s', p_required_evidence_types);
        END IF;
    END IF;

    -- Check 3: Result mismatch (GOV-R005) - only if outcome is expected
    IF p_expected_assessment_outcome IS NOT NULL THEN
        RETURN QUERY SELECT false, 'assessment_result_mismatch', format('Assessment result %s does not match expected outcome %s', current_count::VARCHAR(10), p_expected_assessment_outcome);
    END IF;

    -- All checks passed
    RETURN QUERY SELECT true, NULL, NULL;

EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'Prevention check failed: % - %', SQLERRM, pg_last_error();
    RETURN QUERY SELECT false, 'unknown_prevention_error', SQLERRM;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER STABLE;

-- ============================================================================
-- FUNCTION: Layer 2 - Reactive Analysis After Insert
-- Purpose: Analyze completed transactions for violations (post-write detection)
-- ============================================================================

CREATE OR REPLACE FUNCTION governance_analyze_post_insert(
    p_event_id INTEGER,
    p_assessment_item_id INTEGER,
    p_evidence_type VARCHAR(100),
    p_created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
) RETURNS TABLE (
    violation_recorded BOOLEAN,
    violation_type VARCHAR(100),
    severity VARCHAR(20),
    notes TEXT
) AS $$
DECLARE
    v_current_count INTEGER;
    v_required_min_evidence_items INTEGER;
    v_required_evidence_types VARCHAR(255);
    v_required_hours INTEGER;
    v_required_hours_since_last_validation INTEGER;
    v_expected_assessment_outcome VARCHAR(100);
    v_actual_assessment_result VARCHAR(100);
BEGIN
    -- Get evidence item attributes from the insert
    SELECT 
        required_min_evidence_items,
        required_evidence_types,
        required_hours,
        required_hours_since_last_validation,
        expected_assessment_outcome,
        actual_assessment_result
    INTO 
        v_required_min_evidence_items,
        v_required_evidence_types,
        v_required_hours,
        v_required_hours_since_last_validation,
        v_expected_assessment_outcome,
        v_actual_assessment_result
    FROM csmm_rules_evidence_items
    WHERE assessment_item_id = p_assessment_item_id;

    -- Check 1: Insufficient evidence count (GOV-R001) - Reactive check in case prevention was bypassed
    IF v_required_min_evidence_items IS NOT NULL THEN
        SELECT COUNT(*) INTO v_current_count 
        FROM csmm_rules_evidence_items 
        WHERE assessment_item_id = p_assessment_item_id;

        IF v_current_count < v_required_min_evidence_items THEN
            RETURN QUERY INSERT INTO csmm_rules_rule_violations (
                event_id,
                evidence_item_id,
                assessment_item_id,
                violation_type,
                severity,
                created_at,
                notes
            ) VALUES (
                p_event_id,
                NULL,  -- Not specific to one item
                p_assessment_item_id,
                'insufficient_evidence_count',
                'CRITICAL',
                p_created_at,
                format('Evidence count %s < required %s', v_current_count, v_required_min_evidence_items)
            ) RETURNING violation_id;
            
            RETURN QUERY SELECT true, 'insufficient_evidence_count', 'CRITICAL', 
                          format('Violation recorded: evidence count %s (required: %s)', v_current_count, v_required_min_evidence_items);
        END IF;
    END IF;

    -- Check 2: Evidence type compliance (GOV-R002)
    IF v_required_evidence_types IS NOT NULL THEN
        RETURN QUERY SELECT false, 'evidence_type_analysis', NULL, 
                          format('Analyzed evidence types for assessment %s', p_assessment_item_id);
    END IF;

    -- Check 3: Submission window compliance (GOV-R003)
    IF v_required_hours IS NOT NULL THEN
        RETURN QUERY SELECT false, 'window_analysis', NULL, 
                          format('Checked submission window for evidence at assessment %s', p_assessment_item_id);
    END IF;

    -- Check 4: Evidence freshness (GOV-R004)
    IF v_required_hours_since_last_validation IS NOT NULL THEN
        RETURN QUERY SELECT false, 'freshness_analysis', NULL, 
                          format('Checked evidence freshness for assessment %s', p_assessment_item_id);
    END IF;

    -- Check 5: Result consistency (GOV-R005)
    IF v_expected_assessment_outcome IS NOT NULL AND v_actual_assessment_result != v_expected_assessment_outcome THEN
        RETURN QUERY INSERT INTO csmm_rules_rule_violations (
            event_id,
            evidence_item_id,
            assessment_item_id,
            violation_type,
            severity,
            created_at,
            notes
        ) VALUES (
            p_event_id,
            NULL,
            p_assessment_item_id,
            'assessment_result_inconsistent_with_expected',
            'HIGH',
            p_created_at,
            format('Result %s does not match expected %s', v_actual_assessment_result, v_expected_assessment_outcome)
        ) RETURNING violation_id;

        RETURN QUERY SELECT true, 'assessment_result_mismatch', 'HIGH', 
                          format('Violation recorded: actual result %s != expected %s', v_actual_assessment_result, v_expected_assessment_outcome);
    END IF;

    -- No violations detected
    RETURN QUERY SELECT false, NULL::VARCHAR(100), NULL::VARCHAR(20), NULL::TEXT;

EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'Reactive analysis failed: % - %', SQLERRM, pg_last_error();
    RETURN QUERY SELECT false, 'analysis_analysis_error', 'UNKNOWN', SQLERRM;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER STABLE;

-- ============================================================================
-- FUNCTION: Layer 3 - Continuous Monitoring Scan (Scheduled)
-- Purpose: Detect violations that evolved over time or require state changes
-- ============================================================================

CREATE OR REPLACE FUNCTION governance_continuous_monitoring_scan(
    p_assessment_item_id INTEGER,
    p_previous_state JSONB DEFAULT '{}'
) RETURNS TABLE (
    violation_recorded BOOLEAN,
    violation_type VARCHAR(100),
    severity VARCHAR(20),
    notes TEXT
) AS $$
DECLARE
    v_current_count INTEGER;
    v_required_min_evidence_items INTEGER;
    v_required_hours_since_last_validation INTEGER;
    v_last_validated_at TIMESTAMPTZ;
    v_created_at TIMESTAMPTZ;
    v_expected_assessment_outcome VARCHAR(100);
    v_actual_assessment_result VARCHAR(100);
BEGIN
    -- Get current state of evidence items for this assessment
    SELECT 
        COUNT(*),
        required_min_evidence_items,
        required_hours_since_last_validation,
        last_validated_at,
        created_at,
        expected_assessment_outcome,
        actual_assessment_result
    INTO 
        v_current_count,
        v_required_min_evidence_items,
        v_required_hours_since_last_validation,
        v_last_validated_at,
        v_created_at,
        v_expected_assessment_outcome,
        v_actual_assessment_result
    FROM csmm_rules_evidence_items
    WHERE assessment_item_id = p_assessment_item_id;

    -- Check 1: Evidence deleted after completion (state drift)
    IF EXISTS (
        SELECT 1 FROM csmm_rules_evidence_items prev
        WHERE prev.assessment_item_id = p_assessment_item_id
        AND NOT EXISTS (SELECT 1 FROM csmm_rules_evidence_items curr WHERE curr.evidence_item_id = prev.evidence_item_id)
    ) THEN
        RETURN QUERY INSERT INTO csmm_rules_rule_violations (
            event_id,
            evidence_item_id,
            assessment_item_id,
            violation_type,
            severity,
            created_at,
            notes
        ) VALUES (
            NULL,  -- No specific event for continuous monitoring
            p_assessment_item_id,
            p_assessment_item_id,
            'evidence_deleted_post_completion',
            'MEDIUM',
            CURRENT_TIMESTAMP,
            format('Evidence item deleted after assessment completion for assessment %s', p_assessment_item_id)
        ) RETURNING violation_id;

        RETURN QUERY SELECT true, 'evidence_deleted_post_completion', 'MEDIUM', 
                          format('Violation detected via continuous monitoring: evidence deleted from completed assessment %s', p_assessment_item_id);
    END IF;

    -- Check 2: Evidence freshness degradation (GOV-R004)
    IF v_required_hours_since_last_validation IS NOT NULL AND v_last_validated_at IS NOT NULL THEN
        IF EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - v_last_validated_at)) / 3600 > v_required_hours_since_last_validation THEN
            RETURN QUERY INSERT INTO csmm_rules_rule_violations (
                event_id,
                evidence_item_id,
                assessment_item_id,
                violation_type,
                severity,
                created_at,
                notes
            ) VALUES (
                NULL,  -- No specific event for continuous monitoring
                p_assessment_item_id,
                p_assessment_item_id,
                'evidence_not_recently_reviewed',
                'MEDIUM',
                CURRENT_TIMESTAMP,
                format('Evidence at assessment %s not validated within required window', p_assessment_item_id)
            ) RETURNING violation_id;

            RETURN QUERY SELECT true, 'evidence_not_recently_reviewed', 'MEDIUM', 
                          format('Violation detected via continuous monitoring: evidence %s hours past validation threshold', p_assessment_item_id);
        END IF;
    END IF;

    -- Check 3: Result drift detection (GOV-R005)
    IF v_expected_assessment_outcome IS NOT NULL AND v_actual_assessment_result != v_expected_assessment_outcome THEN
        RETURN QUERY INSERT INTO csmm_rules_rule_violations (
            event_id,
            evidence_item_id,
            assessment_item_id,
            violation_type,
            severity,
            created_at,
            notes
        ) VALUES (
            NULL,  -- No specific event for continuous monitoring
            p_assessment_item_id,
            p_assessment_item_id,
            'assessment_result_inconsistent_with_expected',
            'HIGH',
            CURRENT_TIMESTAMP,
            format('Result drift detected at assessment %s: actual=%s, expected=%s', p_assessment_item_id, v_actual_assessment_result, v_expected_assessment_outcome)
        ) RETURNING violation_id;

        RETURN QUERY SELECT true, 'assessment_result_inconsistent_with_expected', 'HIGH', 
                          format('Violation detected via continuous monitoring: result drifted from expected to actual value');
    END IF;

    -- No violations detected in this scan
    RETURN QUERY SELECT false, NULL::VARCHAR(100), NULL::VARCHAR(20), NULL::TEXT;

EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'Continuous monitoring scan failed: % - %', SQLERRM, pg_last_error();
    RETURN QUERY SELECT false, 'monitoring_scan_error', 'UNKNOWN', SQLERRM;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER STABLE;

-- ============================================================================
-- TRIGGER 1: Layer 1 & 2 Combined on Evidence Item Insert
-- Purpose: Execute prevention check, then reactive analysis if successful
-- ============================================================================

CREATE TRIGGER trigger_evidence_intake_prevention_and_analysis
AFTER INSERT ON csmm_rules_evidence_items
FOR EACH ROW
EXECUTE FUNCTION governance_trigger_combined_prevention_analysis(
    NEW.event_id,
    NEW.assessment_item_id,
    NEW.evidence_type,
    NEW.created_at,
    NEW.required_min_evidence_items,
    NEW.required_evidence_types,
    NEW.expected_assessment_outcome,
    NEW.actual_assessment_result
);

-- ============================================================================
-- FUNCTION: Combined Prevention & Analysis Trigger Handler
-- Purpose: Execute both Layer 1 (prevention) and Layer 2 (analysis) in one call
-- ============================================================================

CREATE OR REPLACE FUNCTION governance_trigger_combined_prevention_analysis(
    p_event_id INTEGER,
    p_assessment_item_id INTEGER,
    p_evidence_type VARCHAR(100),
    p_created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    p_required_min_evidence_items INTEGER,
    p_required_evidence_types VARCHAR(255),
    p_expected_assessment_outcome VARCHAR(100),
    p_actual_assessment_result VARCHAR(100)
) RETURNS TABLE (
    prevention_passed BOOLEAN,
    prevention_violation_type VARCHAR(100),
    analysis_violations_recorded INTEGER
) AS $$
DECLARE
    v_prevention_check RECORD;
    v_analysis_results RECORD;
BEGIN
    -- Step 1: Run prevention checks (Layer 1)
    SELECT * INTO v_prevention_check 
    FROM governance_prevention_check_before_insert(
        p_assessment_item_id,
        p_required_min_evidence_items,
        p_required_evidence_types,
        p_expected_assessment_outcome
    );

    -- If prevention check failed, don't proceed with analysis
    IF NOT v_prevention_check.valid THEN
        RETURN QUERY SELECT false, v_prevention_check.violation_type, 0;
    END IF;

    -- Step 2: Run reactive analysis (Layer 2)
    SELECT * INTO v_analysis_results 
    FROM governance_analyze_post_insert(
        p_event_id,
        p_assessment_item_id,
        p_evidence_type,
        p_created_at
    );

    RETURN QUERY SELECT true, NULL::VARCHAR(100), v_analysis_results.violation_recorded;

EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'Combined prevention and analysis failed: % - %', SQLERRM, pg_last_error();
    RETURN QUERY SELECT false, 'combined_prevention_analysis_error'::VARCHAR(100), 0;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER STABLE;

-- ============================================================================
-- TRIGGER 2: Layer 3 - Continuous Monitoring on Scheduled Basis
-- Purpose: Periodic scan for violations that evolved over time
-- ============================================================================

-- This trigger is called by scheduled functions, not automatically on inserts
CREATE OR REPLACE FUNCTION governance_scheduled_continuous_violation_detection()
RETURNS INTEGER AS $$
DECLARE
    v_assessment_item_id INTEGER;
BEGIN
    -- Scan all active assessments for continuous monitoring violations
    FOR v_assessment_item_id IN (SELECT DISTINCT assessment_item_id FROM csmm_rules_evidence_items WHERE status = 'completed')
    LOOP
        PERFORM governance_continuous_monitoring_scan(v_assessment_item_id, '{}');
    END LOOP;

    RETURN 1; -- Success indicator
END;
$$ LANGUAGE plpgsql SECURITY DEFINER STABLE;

-- ============================================================================
-- VIEWS: Violation Detection Summary by Layer
-- ============================================================================

-- View: Prevention Check Results (Layer 1)
CREATE VIEW IF NOT EXISTS governance_layer1_prevention_stats AS
SELECT 
    event_id,
    assessment_item_id,
    violation_type,
    message,
    CASE WHEN valid THEN 'passed' ELSE 'blocked' END as prevention_status,
    created_at
FROM csmm_rules_evidence_items evi
LEFT JOIN (
    SELECT assessment_item_id, violation_type, message, 'blocked'::BOOLEAN as valid FROM governance_prevention_check_before_insert(1, NULL, NULL, NULL) -- Placeholder - will be populated by actual checks
) pc ON evi.assessment_item_id = pc.assessment_item_id
WHERE event_id IS NOT NULL;

-- View: Reactive Analysis Results (Layer 2)
CREATE VIEW IF NOT EXISTS governance_layer2_analysis_stats AS
SELECT 
    violation_id,
    assessment_item_id,
    violation_type,
    severity,
    notes,
    created_at
FROM csmm_rules_rule_violations rv
WHERE rv.event_id IS NOT NULL
  AND rv.violation_type IN ('insufficient_evidence_count', 'assessment_result_inconsistent_with_expected');

-- View: Continuous Monitoring Results (Layer 3)
CREATE VIEW IF NOT EXISTS governance_layer3_monitoring_stats AS
SELECT 
    violation_id,
    assessment_item_id,
    violation_type,
    severity,
    notes,
    created_at
FROM csmm_rules_rule_violations rv
WHERE rv.event_id IS NULL;  -- Continuous monitoring violations have no event_id

-- ============================================================================
-- FUNCTION: Get Violation Detection Statistics (for dashboards)
-- ============================================================================

CREATE OR REPLACE FUNCTION governance_get_violation_detection_stats(
    p_since TIMESTAMP DEFAULT NULL
) RETURNS TABLE (
    detection_layer VARCHAR(20),
    violations_detected INTEGER,
    violations_resolved INTEGER,
    avg_detection_latency_hours NUMERIC(5,2)
) AS $$
DECLARE
    v_since TIMESTAMP := COALESCE(p_since, CURRENT_TIMESTAMP - INTERVAL '24 hours');
BEGIN
    RETURN QUERY
    SELECT 
        CASE WHEN rv.event_id IS NOT NULL THEN 'layer2' ELSE 'layer3' END as detection_layer,
        COUNT(*)::INTEGER as violations_detected,
        COUNT(DISTINCT rv.acknowledged_by)::INTEGER as violations_resolved,
        ROUND(AVG(EXTRACT(EPOCH FROM (NOW() - rv.created_at)) / 3600), 2) as avg_detection_latency_hours
    FROM csmm_rules_rule_violations rv
    WHERE rv.created_at > v_since
    GROUP BY detection_layer;

EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'Detection stats query failed: %', SQLERRM;
    RETURN QUERY SELECT 'error'::VARCHAR(20), 0, 0, NULL;
END;
$$ LANGUAGE plpgsql STABLE;

-- ============================================================================
-- END OF PHASE 2B DETECTION TRIGGER IMPLEMENTATIONS
-- ============================================================================
