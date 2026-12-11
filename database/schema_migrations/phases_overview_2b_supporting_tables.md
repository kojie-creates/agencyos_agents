# Phase 2B Supporting Tables - AgencyOS Governance System

**Report Generated (created_at):** `2026-11-30T20:34:30-08:00`  
**Last Updated (updated_at):** `2026-11-30T22:43:22-08:00`

---

## Overview

These supporting tables provide the data foundation for Phase 2B Violation Detection Engine.

---

## Schema Migration Files Created (002 through 006)

### File 002: `csmm_rules.sql` - Rule Definitions
- rule_id, rule_code (e.g., "GOV-R001"), severity_level, category
- Used by ComplianceValidator for active rules fetch

### File 003: `csmm_rules_evidence_items.sql` - Rule-Evidence Mappings  
- Maps evidence sources to compliance rules with validation weights
- Used by EvidenceStore for required proof fetching

### File 004: `csmm_event_domains.sql` - Event Categorization
- Hierarchical domain tree (domain_code, parent_domain_id)
- Used by KnowledgeLinker for artifact classification

### File 005: `governance_event_items.sql` - Governance Events
- Stores all events with processing_stage tracking
- Message Bus writes; RunnerService updates stages
- Fields: event_type (STATE_CHANGE, VALIDATION_RESULT), occurred_at, processed_at

### File 006: `governance_event_assessments.sql` - Event Assessments
- Compliance assessment results with confidence scores
- Fields: rule_id, assessment_result (PASS/FAIL/CONDITIONAL_PASS)

---

## Integration Points

**ComplianceValidator:** Fetches rules from csmm_rules table
**EvidenceStore:** Uses csmm_rules_evidence_items for proof sourcing  
**StateService:** Writes to governance_event_items + assessments after commits

---

## Deployment Order

Run migrations in sequence:

```bash
psql "postgresql://isig_admin:<PASSWORD>@supabase/Orin" \
    -f database/schema_migrations/002_csmm_rules.sql \
    -f database/schema_migrations/003_csmm_rules_evidence_items.sql \
    -f database/schema_migrations/004_csmm_event_domains.sql \
    -f database/schema_migrations/005_governance_event_items.sql \
    -f database/schema_migrations/006_governance_event_assessments.sql
```

**Note:** Tables 001 through 001 exist from Phase 2A.

---

## Phase 2B Completion Checklist

- [x] Supporting tables schema defined
- [ ] Migration scripts applied to Supabase project `upqbjkgdiohyfoqzamkh`
- [ ] Indexes created for performance

---

**Report Generated (created_at):** `2026-11-30T20:34:30-08:00`  
**Last Updated (updated_at):** `2026-11-30T22:43:22-08:00`
