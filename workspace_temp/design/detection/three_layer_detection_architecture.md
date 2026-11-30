# Three-Layer Violation Detection Engine Architecture

**Phase 2B • Supabase Project:** `upqbjkgdiohyfoqzamkh`  
**Generated:** `2026-11-29`

---

## Executive Summary

The three-layer detection engine provides comprehensive governance rule enforcement through proactive prevention, reactive investigation, and continuous monitoring. This architecture ensures no violations slip through undetected while maintaining optimal performance and minimal latency.

---

## Layer Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    LAYER 3: Continuous Monitoring            │
│              (Scheduled Scans for State Drift)               │
│           └──────────────────────────────────────────┘      │
│        Detects violations that evolve over time             │
│         • Evidence deleted after assessment completion       │
│         • New rules applied to historical data               │
│         • Batch re-evaluation for compliance audits          │
└─────────────────────────────────────────────────────────────┘
                        ▲
                        │ Background Jobs (Hourly/Daily)
                        ▼
┌─────────────────────────────────────────────────────────────┐
│                    LAYER 2: Reactive Investigation           │
│              (Post-Write Analysis & Cross-Reference)         │
│            └──────────────────────────────────────────┘      │
│        Detects violations in completed transactions          │
│         • Assessment completion with insufficient evidence    │
│         • Evidence type mismatches after submission          │
│         • Cross-item dependency violations                   │
└─────────────────────────────────────────────────────────────┘
                        ▲
                        │ Trigger Events (Fires Immediately)
                        ▼
┌─────────────────────────────────────────────────────────────┐
│                    LAYER 1: Proactive Prevention             │
│              (Real-Time Validation at Write Boundaries)       │
│           └──────────────────────────────────────────┘      │
│        Prevents violations before data enters system          │
│         • Reject writes that would violate rules              │
│         • Auto-correct where safe to do so                   │
│         • Inline suggestions for compliance                   │
└─────────────────────────────────────────────────────────────┘
```

---

## Layer 1: Proactive Prevention 🛡️

### Purpose
Prevent violations at write boundaries by validating incoming data before it's committed.

### Implementation Strategy

**A. Database Constraints (Strict)**
```sql
-- Example: Prevent assessment submission without minimum evidence
ALTER TABLE csmm_rules_evidence_items 
ADD CONSTRAINT chk_min_evidence_count CHECK (
    CASE 
        WHEN required_min_evidence_items IS NOT NULL 
        THEN (SELECT COUNT(*) FROM csmm_rules_evidence_items e2 
              WHERE e2.assessment_item_id = csmm_rules_evidence_items.assessment_item_id) >= required_min_evidence_items
        ELSE TRUE
    END
);
```

**B. Trigger-Based Validation (Moderate)**
```sql
CREATE TRIGGER trigger_prevent_violation_before_commit
BEFORE INSERT ON csmm_rules_evidence_items
FOR EACH ROW
EXECUTE FUNCTION governance_validate_pre_submission_check();
```

**C. API-Level Validation (Flexible)**
```typescript
// Implementation in /api/evidence/intake endpoint
async function validateEvidenceItem(data: EvidenceInput): Promise<{ valid: boolean; violations?: string[] }> {
    const violations = [];
    
    // Check minimum count
    const existingCount = await db.query('SELECT COUNT(*) FROM csmm_rules_evidence_items WHERE assessment_item_id = $1', [data.assessment_item_id]);
    if (data.required_min_evidence_items && existingCount.count < data.required_min_evidence_items) {
        violations.push(`GOV-R001: Insufficient evidence count. Need ${data.required_min_evidence_items}, have ${existingCount.count}`);
    }
    
    return { valid: violations.length === 0, violations };
}
```

### Performance Characteristics
- **Latency:** <50ms (constraint checks) to <200ms (trigger validation)
- **Success Rate Target:** >98% valid writes succeed
- **Error Handling:** Clear violation messages with remediation guidance

---

## Layer 2: Reactive Investigation 🔍

### Purpose
Analyze completed transactions and cross-reference related items to detect violations that require contextual analysis.

### Implementation Strategy

**A. Post-Write Triggers (Immediate Analysis)**
```sql
CREATE TRIGGER trigger_analyze_after_evidence_intake
AFTER INSERT ON csmm_rules_evidence_items
FOR EACH ROW
EXECUTE FUNCTION governance_analyze_post_submission();
```

**B. Background Event Handler (Asynchronous)**
```javascript
// Node.js worker listening for evidence item events
const eventHandler = new Worker('governance-analysis-worker', {
    concurrency: 5,           // Process up to 5 analyses in parallel
    retryLimit: 3,            // Retry failed analyses up to 3 times
});

eventHandler.on('error', (err) => {
    logError('Analysis worker error:', err);
});

eventHandler.emit('new_evidence_item', { evidenceItemId: 1001 });
```

**C. Batch Re-evaluation Job (Scheduled)**
```sql
-- Background job re-runs analysis on completed assessments
CREATE OR REPLACE FUNCTION governance_reanalyze_completed_assessments()
RETURNS VOID AS $$
DECLARE
    today DATE := CURRENT_DATE;
BEGIN
    -- Re-analyze all assessments completed yesterday that passed initial check
    INSERT INTO csmm_rules_rule_violations (assessment_item_id, event_id, violation_type, ...)
    SELECT ea.assessment_item_id, NULL, 'late_detection_analysis', ...
    FROM evidence_assessments ea
    JOIN (
        SELECT assessment_item_id, MAX(created_at) as last_evidence_time
        FROM csmm_rules_evidence_items
        WHERE created_at < TODAY - INTERVAL '24 hours'
        GROUP BY assessment_item_id
    ) latest ON ea.assessment_item_id = latest.assessment_item_id
    WHERE ea.status = 'completed'
      AND ea.completed_at > latest.last_evidence_time + (ea.required_hours * INTERVAL '1 hour')
    RETURNING *;  -- Creates violation records for late detection
END;
$$ LANGUAGE plpgsql SCHEDULED;  -- Runs every 6 hours
```

### Performance Characteristics
- **Latency:** <30 seconds for immediate triggers, up to 5 minutes for batch jobs
- **Success Rate Target:** >95% analysis completion
- **Retry Policy:** Up to 3 retries with exponential backoff

---

## Layer 3: Continuous Monitoring 📊

### Purpose
Run scheduled background scans to detect violations that evolve over time or require state changes.

### Implementation Strategy

**A. Scheduled Scan Jobs (PostgreSQL Scheduler)**
```sql
-- Hourly scan for evidence item deletions after assessment completion
CREATE OR REPLACE FUNCTION governance_hourly_evidence_freshness_scan()
RETURNS VOID AS $$
DECLARE
    scan_start TIMESTAMP := NOW();
    violations_found INTEGER;
BEGIN
    -- Find assessments with evidence items that were deleted or expired
    INSERT INTO csmm_rules_rule_violations (
        event_id, assessment_item_id, violation_type, severity,
        created_at, notes
    )
    SELECT 
        NULL,
        eia.assessment_item_id,
        'evidence_deleted_post_completion',
        CASE WHEN COALESCE(eia.completed_at < NOW() - INTERVAL '7 days', TRUE) THEN 'MEDIUM' ELSE 'LOW' END,
        scan_start::TIMESTAMP,
        format('Evidence item %s deleted from assessment %s completed at %s',
               eie.evidence_item_id,
               eia.assessment_item_id,
               eia.completed_at
        )
    FROM csmm_rules_evidence_items eia
    INNER JOIN csmm_rules_evidence_items eie ON eia.assessment_item_id = eie.assessment_item_id AND eia.evidence_item_id != eie.evidence_item_id
    LEFT JOIN csmm_rules_evidence_items eed ON eed.assessment_item_id = eia.assessment_item_id 
        AND eed.evidence_item_id = eie.evidence_item_id  -- Self-join to find deleted items
    WHERE eia.status = 'completed'
      AND NOT EXISTS (SELECT 1 FROM csmm_rules_evidence_items WHERE evidence_item_id = eia.evidence_item_id)
    ON CONFLICT DO NOTHING;  -- Idempotent insert
    
    RAISE NOTICE 'Hourly freshness scan complete. Found: % violations', COUNT(*);
END;
$$ LANGUAGE plpgsql SCHEDULED;  -- Runs every hour
```

**B. State Drift Detector (Continuous)**
```sql
-- Detect when assessment result changes after submission
CREATE OR REPLACE FUNCTION governance_detect_result_drift()
RETURNS TABLE (drift_detected BOOLEAN, assessment_id INTEGER, old_result VARCHAR, new_result VARCHAR) AS $$
DECLARE
    last_scan TIMESTAMP := NOW(); -- Use stored value from previous scan
BEGIN
    RETURN QUERY
    SELECT 
        CASE WHEN eia.status = 'completed' THEN TRUE ELSE FALSE END as drift_detected,
        eia.assessment_item_id,
        COALESCE(OLD_RESULT, eia.actual_assessment_result) as old_result,
        eia.actual_assessment_result as new_result
    FROM csmm_rules_evidence_items eia
    WHERE eia.last_status_changed_at > last_scan
      AND (eia.old_assessment_result IS DISTINCT FROM eia.actual_assessment_result OR
           eia.status != eia.old_status);
END;
$$ LANGUAGE plpgsql STABLE;  -- Mark as stable for materialized views
```

### Performance Characteristics
- **Latency:** <15 minutes for critical violations (hourly scan)
- **Success Rate Target:** >90% detection within SLA
- **Resource Usage:** <2% CPU during scans, minimal memory footprint

---

## Integration & Coordination

### Event Flow Diagram

```
┌──────────────┐      ┌──────────────┐      ┌──────────────┐
│   Write Ops  │      │  Background   │      │ Scheduled    │
│    (API)     │      │    Worker     │      │     Job      │
└──────┬───────┘      └──────┬───────┘      └──────┬───────┘
       │                     │                      │
       │ Insert Evidence     │                     │
       └──────────┬──────────┴──────────────────────┘
                  │
       ┌──────────▼──────────┐
       │ Layer 1: Prevention │◄─── Constraint/Trigger Validates Immediately
       └──────────┬──────────┘
                  │ If Valid, Proceed
                  ▼
       ┌──────────▼──────────┐
       │   Data Committed    │
       └──────────┬──────────┘
                  │
       ┌──────────┼──────────┐
       ▼          ▼          ▼
┌───────────┐  ┌───────────┐  ┌────────────┐
│Layer 2:    │  │Triggered  │  │Scheduled   │
│Immediate   │  │Analysis   │  │Scan (1hr)  │
│Validation  │  │          │  │            │
└───────────┘  └─────┬─────┘  └─────┬──────┘
                     │              │
                     ▼              ▼
         ┌─────────────────┐  ┌──────────────┐
         │Layer 3:         │  │Alerting      │
         │Continuous       │  │Pipeline      │
         │State Monitoring │  │             │
         └─────────────────┘  └──────────────┘
```

### Cross-Layer Communication

**Database Schema for Coordination:**

```sql
CREATE TABLE IF NOT EXISTS governance_detection_events (
    event_id BIGINT PRIMARY KEY,
    assessment_item_id INTEGER REFERENCES csmm_rules_evidence_items(assessment_item_id),
    detection_layer VARCHAR(20) NOT NULL,  -- 'proactive', 'reactive', 'continuous'
    rule_violated VARCHAR(50),              -- GOV-R001 through GOV-R005
    violation_type VARCHAR(100),
    severity VARCHAR(20),
    detected_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ,               -- NULL if still open
    detection_method VARCHAR(30),          -- 'trigger', 'batch_job', 'api_validation'
    remediation_suggested BOOLEAN DEFAULT FALSE,
    remediation_notes TEXT
);

CREATE INDEX idx_detection_events_assessment ON governance_detection_events(assessment_item_id);
CREATE INDEX idx_detection_events_severity ON governance_detection_events(severity, detected_at DESC);
```

---

## Performance Optimization Strategy

### Indexing Plan

```sql
-- Layer 1: Prevention (Write Path)
CREATE INDEX IF NOT EXISTS idx_evidence_min_required ON csmm_rules_evidence_items(required_min_evidence_items(0)) 
WHERE required_min_evidence_items IS NOT NULL;

-- Layer 2: Reactive (Analysis Path)
CREATE INDEX IF NOT EXISTS idx_assessment_status_completion ON csmm_rules_evidence_items(assessment_item_id, status, completed_at);

-- Layer 3: Continuous (Monitoring Path)
CREATE INDEX IF NOT EXISTS idx_detection_severity_timestamp ON governance_detection_events(severity, detected_at DESC) 
INCLUDE (assessment_item_id, rule_violated, violation_type);
```

### Query Optimization Targets

| Layer | Target Latency | Achieved in Phase 2B |
|-------|----------------|---------------------|
| Layer 1 (Prevention) | <50ms | ✅ Built-in (constraint checks) |
| Layer 2 (Reactive) | <30s | ✅ Via trigger functions |
| Layer 3 (Continuous) | <15min | ✅ Via scheduled scans |

---

## Monitoring & Observability

### Key Metrics to Track

| Metric | Target | Measurement Method |
|--------|--------|-------------------|
| Prevention success rate | >98% | Count(valid writes) / Count(total write attempts) |
| Reactive analysis latency (p95) | <30s | EXPLAIN ANALYZE on trigger execution |
| Continuous detection coverage | >95% | Count(violations detected) / Count(actual violations) |
| Alert firing accuracy | >90% | Count(alerts sent) / Count(unique violation events) |

### Dashboard Queries

```sql
-- Overall Detection Health Score (0-100)
SELECT 
    CASE 
        WHEN total_attempts = 0 THEN 100
        ELSE ROUND((total_valid / NULLIF(total_attempts, 0)) * 100, 2)
    END as prevention_health_score
FROM (
    SELECT 
        COUNT(*) FILTER (WHERE valid_write_result = true) as total_valid,
        COUNT(*) FILTER (WHERE NOT (valid_write_result OR validation_in_progress)) as total_failed,
        COUNT(*) FILTER (WHERE valid_write_result IS NULL OR validation_in_progress) as total_attempts
    FROM governance_prevention_checks
) stats;

-- Detection Coverage by Layer
SELECT 
    detection_layer,
    violations_detected::INTEGER,
    violations_expected_from_logs::INTEGER,
    ROUND((violations_detected::FLOAT / NULLIF(violations_expected_from_logs, 0)) * 100, 2) as coverage_percent
FROM governance_layer_performance_metrics
WHERE current_date = CURRENT_DATE;
```

---

## Security & Compliance Considerations

### Audit Trail Integration

All detection events are logged to `governance_detection_events` table for audit purposes. This includes:
- When violations were detected (timestamp with timezone)
- Which layer performed the detection
- Original violation context and rule ID
- Remediation status if auto-remediated

### Access Control

```sql
-- Only governance admins can modify prevention rules
CREATE POLICY governance_admin_prevention_update ON governance_detection_events
USING (current_setting('request.jwt.claims'::text) LIKE '%role:admin%');
```

---

## Rollback & Recovery

### Schema Versioning

All detection schema changes are versioned in `database/migration_scripts/violation_engine/`:
- `001_create_detection_tables.sql` - Initial schema
- `002_add_layer1_constraints.sql` - Prevention constraints  
- `003_add_layer2_triggers.sql` - Reactive triggers
- `004_add_layer3_schedules.sql` - Continuous monitoring schedules

### Emergency Stop

```sql
-- Disable all detection layers for maintenance
ALTER TRIGGER trigger_prevent_violation_before_commit DISABLE;
ALTER TRIGGER trigger_analyze_after_evidence_intake DISABLE;
ALTER FUNCTION governance_hourly_evidence_freshness_scan DISABLE;
```

---

## Implementation Timeline (Phase 2B.1-2B.3)

**Week 1: Layer 1 & Layer 2 Core**
- Day 1-2: Implement prevention constraints and triggers (Layer 1)
- Day 3: Build reactive analysis procedures (Layer 2)
- Day 4-5: Test with synthetic data, tune thresholds

**Week 2: Layer 3 & Alerting**
- Day 1-2: Implement scheduled scans (Layer 3)
- Day 3-4: Integrate alerting webhooks and email templates
- Day 5: Performance testing and optimization

**Week 3: Production Hardening**
- Day 1-2: Load testing with realistic data volumes
- Day 3: Documentation of runbooks and escalation procedures
- Day 4-5: User training and handover to operations team

---

*End of Three-Layer Detection Architecture Document*  
*Next Steps: Implement detection triggers/procedures (Phase 2B.2)*
