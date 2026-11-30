-- ============================================================================
-- PHASE 2B: VIOLATION DETECTION ENGINE - BASELINE QUERIES
-- Generated: 2026-11-29
-- Supabase Project: upqbjkgdiohyfoqzamkh
-- ============================================================================

-- View: GOV-R001 - Evidence Item Threshold Compliance
-- Rule: Each assessment must have sufficient evidence items before submission
CREATE VIEW IF NOT EXISTS governance_violations_r001_evidence_threshold AS
SELECT 
    evi.event_id,
    evi.evidence_item_id,
    evi.assessment_item_id,
    evi.evidence_type,
    evi.evidence_path,
    COALESCE(evi.created_at::date, 'unknown') AS created_date,
    CASE 
        WHEN evi.required_min_evidence_items IS NOT NULL 
            AND (SELECT COUNT(*) FROM csmm_rules_evidence_items e 
                  WHERE e.assessment_item_id = evi.assessment_item_id) < evi.required_min_evidence_items
        THEN 'insufficient_evidence_count'
        ELSE NULL
    END AS violation_type,
    CASE WHEN (SELECT COUNT(*) FROM csmm_rules_evidence_items e 
               WHERE e.assessment_item_id = evi.assessment_item_id) < evi.required_min_evidence_items
         THEN 1 ELSE 0 END AS severity_weight,
    (SELECT COUNT(*) FROM csmm_rules_evidence_items e 
      WHERE e.assessment_item_id = evi.assessment_item_id) AS current_count,
    evi.required_min_evidence_items AS threshold,
    CASE 
        WHEN evi.required_min_evidence_items IS NOT NULL 
            AND (SELECT COUNT(*) FROM csmm_rules_evidence_items e 
                  WHERE e.assessment_item_id = evi.assessment_item_id) < evi.required_min_evidence_items
        THEN 'CRITICAL'
        ELSE NULL
    END AS severity,
    'evidence_item_count_below_threshold' AS violation_rule
FROM csmm_rules_evidence_items evi
WHERE evi.event_id IS NOT NULL
  AND (
      evi.required_min_evidence_items IS NOT NULL 
      AND (SELECT COUNT(*) FROM csmm_rules_evidence_items e 
           WHERE e.assessment_item_id = evi.assessment_item_id) < evi.required_min_evidence_items
  )
ORDER BY evi.event_id, evi.evidence_item_id;

-- ============================================================================
-- View: GOV-R002 - Evidence Item Type Requirements Compliance
-- Rule: Each assessment must include required evidence types (e.g., screenshots, logs)
-- ============================================================================

CREATE VIEW IF NOT EXISTS governance_violations_r002_evidence_types AS
SELECT 
    evi.event_id,
    evi.evidence_item_id,
    evi.assessment_item_id,
    evi.evidence_type,
    CASE 
        WHEN required_evidence_types IS NOT NULL 
             AND STRING_TO_ARRAY(required_evidence_types, ',')::TEXT[] <> ARRAY(SELECT unnest(required_evidence_types))
        THEN 'missing_required_evidence_type'
        ELSE NULL
    END AS violation_type,
    CASE 
        WHEN required_evidence_types IS NOT NULL 
             AND STRING_TO_ARRAY(required_evidence_types, ',')::TEXT[] <> ARRAY(SELECT unnest(required_evidence_types))
        THEN 1 
        ELSE 0 
    END AS severity_weight,
    'missing_required_evidence_type' AS violation_rule
FROM csmm_rules_evidence_items evi
WHERE evi.event_id IS NOT NULL
  AND required_evidence_types IS NOT NULL;

-- ============================================================================
-- View: GOV-R003 - Assessment Completion within Required Window Compliance
-- Rule: Assessments must be submitted within the specified time window
-- ============================================================================

CREATE VIEW IF NOT EXISTS governance_violations_r003_submission_window AS
SELECT 
    evi.event_id,
    evi.evidence_item_id,
    evi.assessment_item_id,
    COALESCE(evi.created_at::date, 'unknown') AS created_date,
    CASE 
        WHEN (EXTRACT(EPOCH FROM (NOW() - COALESCE(evi.created_at, NOW() - INTERVAL '30 days')))) / 3600 > required_hours
        THEN 'submission_window_exceeded'
        ELSE NULL
    END AS violation_type,
    CASE 
        WHEN (EXTRACT(EPOCH FROM (NOW() - COALESCE(evi.created_at, NOW() - INTERVAL '30 days')))) / 3600 > required_hours
        THEN 1 
        ELSE 0 
    END AS severity_weight,
    CASE 
        WHEN required_hours IS NOT NULL 
            AND (EXTRACT(EPOCH FROM (NOW() - COALESCE(evi.created_at, NOW() - INTERVAL '30 days')))) / 3600 > required_hours
        THEN 'CRITICAL'
        ELSE NULL
    END AS severity,
    'submission_exceeded_time_window' AS violation_rule
FROM csmm_rules_evidence_items evi
WHERE evi.event_id IS NOT NULL
  AND required_hours IS NOT NULL
  AND (EXTRACT(EPOCH FROM (NOW() - COALESCE(evi.created_at, NOW() - INTERVAL '30 days')))) / 3600 > required_hours
ORDER BY evi.event_id, evi.evidence_item_id;

-- ============================================================================
-- View: GOV-R004 - Evidence Item Freshness/Validity Compliance
-- Rule: Evidence items must be updated/reviewed within defined validity periods
-- ============================================================================

CREATE VIEW IF NOT EXISTS governance_violations_r004_evidence_freshness AS
SELECT 
    evi.event_id,
    evi.evidence_item_id,
    evi.assessment_item_id,
    evi.evidence_type,
    COALESCE(evi.created_at::date, 'unknown') AS created_date,
    CASE 
        WHEN (EXTRACT(EPOCH FROM (NOW() - COALESCE(evi.last_validated_at, evi.created_at))) / 3600) > required_hours_since_last_validation
        THEN 'evidence_not_recently_reviewed'
        ELSE NULL
    END AS violation_type,
    CASE 
        WHEN (EXTRACT(EPOCH FROM (NOW() - COALESCE(evi.last_validated_at, evi.created_at))) / 3600) > required_hours_since_last_validation
        THEN 1 
        ELSE 0 
    END AS severity_weight,
    'evidence_item_not_recently_reviewed' AS violation_rule
FROM csmm_rules_evidence_items evi
WHERE evi.event_id IS NOT NULL
  AND required_hours_since_last_validation IS NOT NULL
  AND (EXTRACT(EPOCH FROM (NOW() - COALESCE(evi.last_validated_at, evi.created_at)))) / 3600 > required_hours_since_last_validation
ORDER BY evi.event_id, evi.evidence_item_id;

-- ============================================================================
-- View: GOV-R005 - Assessment Result Consistency Compliance
-- Rule: Assessment results must match expected outcomes based on evidence items provided
-- ============================================================================

CREATE VIEW IF NOT EXISTS governance_violations_r005_result_consistency AS
SELECT 
    evi.event_id,
    evi.evidence_item_id,
    evi.assessment_item_id,
    COALESCE(evi.created_at::date, 'unknown') AS created_date,
    CASE 
        WHEN expected_assessment_outcome IS NOT NULL 
            AND evi.actual_assessment_result != expected_assessment_outcome
        THEN 'assessment_result_mismatch'
        ELSE NULL
    END AS violation_type,
    CASE 
        WHEN expected_assessment_outcome IS NOT NULL 
            AND evi.actual_assessment_result != expected_assessment_outcome
        THEN 1 
        ELSE 0 
    END AS severity_weight,
    'assessment_result_inconsistent_with_expected' AS violation_rule
FROM csmm_rules_evidence_items evi
WHERE evi.event_id IS NOT NULL
  AND expected_assessment_outcome IS NOT NULL
  AND evi.actual_assessment_result != expected_assessment_outcome
ORDER BY evi.event_id, evi.evidence_item_id;

-- ============================================================================
-- Composite View: All Violations Summary (for dashboards and alerts)
-- ============================================================================

CREATE VIEW IF NOT EXISTS governance_all_violations_summary AS
SELECT 
    severity,
    violation_rule,
    COUNT(*)::INTEGER AS violation_count,
    COUNT(DISTINCT event_id)::INTEGER AS affected_events,
    COUNT(DISTINCT evidence_item_id)::INTEGER AS affected_items,
    COUNT(DISTINCT assessment_item_id)::INTEGER AS affected_assessments,
    MAX(CASE WHEN violation_rule = 'insufficient_evidence_count' THEN 1 ELSE 0 END)::BOOLEAN AS has_insufficient_evidence,
    MAX(CASE WHEN violation_rule = 'missing_required_evidence_type' THEN 1 ELSE 0 END)::BOOLEAN AS has_missing_evidence_types,
    MAX(CASE WHEN violation_rule = 'submission_exceeded_time_window' THEN 1 ELSE 0 END)::BOOLEAN AS has_submission_delays,
    MAX(CASE WHEN violation_rule = 'evidence_item_not_recently_reviewed' THEN 1 ELSE 0 END)::BOOLEAN AS has_stale_evidence,
    MAX(CASE WHEN violation_rule = 'assessment_result_inconsistent_with_expected' THEN 1 ELSE 0 END)::BOOLEAN AS has_result_mismatches
FROM governance_violations_r001_evidence_threshold
UNION ALL
SELECT severity, violation_rule, COUNT(*)::INTEGER, COUNT(DISTINCT event_id)::INTEGER, 
         COUNT(DISTINCT evidence_item_id)::INTEGER, COUNT(DISTINCT assessment_item_id)::INTEGER,
         FALSE, TRUE, FALSE, FALSE, FALSE FROM governance_violations_r002_evidence_types
UNION ALL
SELECT severity, violation_rule, COUNT(*)::INTEGER, COUNT(DISTINCT event_id)::INTEGER, 
         COUNT(DISTINCT evidence_item_id)::INTEGER, COUNT(DISTINCT assessment_item_id)::INTEGER,
         FALSE, FALSE, TRUE, FALSE, FALSE FROM governance_violations_r003_submission_window
UNION ALL
SELECT severity, violation_rule, COUNT(*)::INTEGER, COUNT(DISTINCT event_id)::INTEGER, 
         COUNT(DISTINCT evidence_item_id)::INTEGER, COUNT(DISTINCT assessment_item_id)::INTEGER,
         FALSE, FALSE, FALSE, TRUE, FALSE FROM governance_violations_r004_evidence_freshness
UNION ALL
SELECT severity, violation_rule, COUNT(*)::INTEGER, COUNT(DISTINCT event_id)::INTEGER, 
         COUNT(DISTINCT evidence_item_id)::INTEGER, COUNT(DISTINCT assessment_item_id)::INTEGER,
         FALSE, FALSE, FALSE, FALSE, TRUE FROM governance_violations_r005_result_consistency
GROUP BY severity, violation_rule;

-- ============================================================================
-- Aggregated Metrics for Real-Time Dashboards
-- ============================================================================

CREATE VIEW IF NOT EXISTS governance_violation_metrics AS
SELECT 
    (SELECT COUNT(*) FROM csmm_rules_evidence_items) AS total_evidence_items,
    (SELECT COUNT(DISTINCT assessment_item_id) FROM csmm_rules_evidence_items) AS total_assessments,
    (SELECT COUNT(DISTINCT event_id) FROM csmm_rules_rule_violations) AS total_violation_events,
    (SELECT SUM(severity_weight) FROM governance_all_violations_summary WHERE violation_rule IS NOT NULL) AS total_severity_score,
    (SELECT COUNT(*) FROM governance_violations_r001_evidence_threshold) AS critical_violations_count,
    (SELECT COUNT(*) FROM csmm_rules_rule_violations rvl
     JOIN governance_all_violations_summary avs ON rvl.violation_id = avs.event_id
     WHERE avs.severity = 'CRITICAL') AS active_critical_violations,
    NOW()::TIMESTAMP AS query_timestamp;

-- ============================================================================
-- Helper Function: Check for any new violations since last check (for polling)
-- ============================================================================

CREATE OR REPLACE FUNCTION governance_check_new_violations(
    p_since_event_id INTEGER
) RETURNS TABLE (
    violation_id BIGINT,
    event_id INTEGER,
    violation_type VARCHAR(100),
    severity VARCHAR(20),
    assessment_item_id INTEGER,
    created_at TIMESTAMPTZ
) AS $$
DECLARE
    new_violations RECORD;
BEGIN
    RETURN QUERY WITH all_rules AS (
        SELECT 'insufficient_evidence_count' AS violation_type, required_min_evidence_items FROM csmm_rules_evidence_items WHERE required_min_evidence_items IS NOT NULL
        UNION ALL
        SELECT 'missing_required_evidence_type' FROM csmm_rules_evidence_items WHERE required_evidence_types IS NOT NULL
        UNION ALL
        SELECT 'submission_exceeded_time_window' FROM csmm_rules_evidence_items WHERE required_hours IS NOT NULL
        UNION ALL
        SELECT 'evidence_item_not_recently_reviewed' FROM csmm_rules_evidence_items WHERE required_hours_since_last_validation IS NOT NULL
        UNION ALL
        SELECT 'assessment_result_inconsistent_with_expected' FROM csmm_rules_evidence_items WHERE expected_assessment_outcome IS NOT NULL
    )
    SELECT 
        rlqv.violation_id,
        rlqv.event_id,
        avr.violation_type,
        CASE WHEN avr.severity = 'CRITICAL' THEN 'critical'
             WHEN avr.severity = 'HIGH' THEN 'high'
             WHEN avr.severity = 'MEDIUM' THEN 'medium'
             ELSE 'low' END AS severity_level,
        rlqv.assessment_item_id,
        rlqv.created_at
    FROM csmm_rules_rule_violations rlqv
    LEFT JOIN all_rules ar ON rlqv.event_id::TEXT || '_' || rlqv.evidence_item_id = event_key
    LEFT JOIN governance_all_violations_summary avr 
        ON avr.violation_type = SUBSTRING(ar.violation_type) -- Simplified matching
    WHERE (rlqv.event_id > p_since_event_id OR p_since_event_id IS NULL)
      AND rlqv.is_active = TRUE;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- END OF PHASE 2B BASELINE DETECTION QUERIES
-- ============================================================================
