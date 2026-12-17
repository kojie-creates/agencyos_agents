# AgencyOS Database Migration Guide - Phase 2B: Supporting Tables

## Executive Summary

**Deployment Date:** November 30, 2026  
**System Version:** v4.0.0  
**Phase Purpose:** Canonical State Machine Model (CSMM) supporting tables for governance foundation  
**Total Tables:** 5 tables

---

## Table List - Phase 2B

| # | Table Name | Purpose | Status |
|---|------------|---------|--------|
| 1 | csmm_rules | Rule definitions with severity levels and categories | ✅ Applied |
| 2 | csmm_rules_evidence_items | Rule-evidence mappings for validation support | ✅ Applied |
| 3 | csmm_event_domains | Event categorization domains (hierarchical) | ✅ Applied |
| 4 | governance_event_items | Governance events ledger with processing stage tracking | ✅ Applied |
| 5 | governance_event_assessments | Event assessments with compliance checks and risk analysis | ✅ Applied |

---

## Table Definitions - Phase 2B

### 1. csmm_rules

**Purpose:** Rule definitions with severity levels and categories for the Canonical State Machine Model.

**Columns:**
- rule_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- rule_code (VARCHAR(50), NOT NULL, UNIQUE) - e.g., "GOV-R0001"
- rule_name (VARCHAR(255), NOT NULL)
- description (TEXT)
- severity_level (SMALLINT, CHECK 1-4) - 1=INFO, 2=WARNING, 3=ERROR, 4=CRITICAL
- category (VARCHAR(100))
- rule_type (VARCHAR(50), DEFAULT 'STATIC') - STATIC or DYNAMIC
- is_active (BOOLEAN, DEFAULT TRUE)
- created_at, updated_at (TIMESTAMP WITH TIME ZONE)

**Indexes:**
- idx_csmm_rules_severity ON csmm_rules(severity_level)
- idx_csmm_rules_category ON csmm_rules(category)
- idx_csmm_rules_active ON csmm_rules(is_active)

**Comments:**
- TABLE: 'Canonical State Machine Model rule definitions'
- COLUMN rule_code: 'Short code (e.g., GOV-R0001) - 3 letters + dash + 4 digits'

### 2. csmm_rules_evidence_items

**Purpose:** Evidence sources mapped to rules for validation support.

**Columns:**
- mapping_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- rule_id (UUID, NOT NULL, REFERENCES csmm_rules(rule_id) ON DELETE CASCADE)
- evidence_source (VARCHAR(255), NOT NULL) - External source name or ID
- evidence_type (VARCHAR(100)) - DOCUMENT, API_RESPONSE, FILE, etc.
- evidence_format (VARCHAR(100)) - PDF, JSON, XML, IMAGE, etc.
- required_for_validation (BOOLEAN, DEFAULT FALSE)
- validation_weight (DECIMAL(5,2), DEFAULT 0.0) - Weight in compliance scoring (0-100)
- description (TEXT)
- created_at, updated_at (TIMESTAMP WITH TIME ZONE)

**Indexes:**
- idx_csmm_rules_evidence_rule_id ON csmm_rules_evidence_items(rule_id)
- idx_csmm_rules_evidence_source ON csmm_rules_evidence_items(evidence_source)
- idx_csmm_rules_evidence_required ON csmm_rules_evidence_items(required_for_validation)

**Comments:**
- TABLE: 'Evidence sources mapped to rules for validation'

### 3. csmm_event_domains

**Purpose:** Event categorization domains for event classification (hierarchical structure).

**Columns:**
- domain_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- domain_code (VARCHAR(50), NOT NULL, UNIQUE) - e.g., STATE_CHANGE, VALIDATION_RESULT
- domain_name (VARCHAR(255), NOT NULL)
- parent_domain_id (UUID, REFERENCES csmm_event_domains(domain_id)) - Hierarchical support
- description (TEXT)
- category (VARCHAR(100))
- severity_level (SMALLINT, CHECK 1-4)
- is_active (BOOLEAN, DEFAULT TRUE)
- created_at, updated_at (TIMESTAMP WITH TIME ZONE)

**Indexes:**
- idx_csmm_event_domains_code ON csmm_event_domains(domain_code)
- idx_csmm_event_domains_category ON csmm_event_domains(category)
- idx_csmm_event_domains_parent ON csmm_event_domains(parent_domain_id)
- idx_csmm_event_domains_active ON csmm_event_domains(is_active)

**Comments:**
- TABLE: 'Event categorization domains for event classification'

### 4. governance_event_items

**Purpose:** Stores all governance events with processing stage tracking. Message Bus writes; RunnerService updates stages.

**Columns:**
- event_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- domain_id (UUID, REFERENCES csmm_event_domains(domain_id))
- event_type (VARCHAR(100), NOT NULL) - STATE_CHANGE, VALIDATION_COMPLETE, VIOLATION_DETECTED, etc.
- event_payload (JSONB, NOT NULL) - Event data as JSON (flexible schema for different event types)
- occurred_at (TIMESTAMP WITH TIME ZONE, NOT NULL, DEFAULT NOW())
- processed_at (TIMESTAMP WITH TIME ZONE) - When Runner Service processes this event
- message_uuid (UUID) - Optional link to external message tracking
- processing_stage (VARCHAR(50)) - RECEIVED, VALIDATING, COMMITTING, COMPLETED
- stage_timestamp (TIMESTAMP WITH TIME ZONE)
- created_at, updated_at (TIMESTAMP WITH TIME ZONE, DEFAULT NOW())

**Indexes:**
- idx_governance_event_type ON governance_event_items(event_type)
- idx_governance_event_processing ON governance_event_items(processing_stage, stage_timestamp)

**Comments:**
- TABLE: 'Stores all governance events with processing stage tracking. Message Bus writes; RunnerService updates stages.'

### 5. governance_event_assessments

**Purpose:** Event assessments with compliance checks and risk analysis.

**Columns:**
- assessment_id (UUID, PRIMARY KEY, DEFAULT gen_random_uuid())
- event_id (UUID, REFERENCES governance_event_items(event_id) ON DELETE CASCADE)
- assessment_type (VARCHAR(100), NOT NULL) - COMPLIANCE_CHECK, RISK_ASSESSMENT, IMPACT_ANALYSIS, etc.
- rule_id (UUID, REFERENCES csmm_rules(rule_id)) - Rule being assessed
- assessment_result (TEXT) - PASS, FAIL, CONDITIONAL_PASS with notes
- confidence_score (DECIMAL(3,2), DEFAULT 1.0) - Confidence in assessment (0-1 scale)
- evidence_items (JSONB, DEFAULT '[]') - List of supporting evidence IDs
- assessed_by (VARCHAR(255)) - User/system that performed assessment
- assessment_method (VARCHAR(255)) - Automated, Manual, Hybrid
- notes (TEXT)
- created_at (TIMESTAMP WITH TIME ZONE, DEFAULT NOW())
- reviewed_at (TIMESTAMP WITH TIME ZONE)
- reviewed_by (VARCHAR(255))

**Indexes:**
- idx_governance_assessments_event ON governance_event_assessments(event_id)
- idx_governance_assessments_type ON governance_event_assessments(assessment_type)
- idx_governance_assessments_rule ON governance_event_assessments(rule_id)
- idx_governance_assessments_result ON governance_event_assessments(assessment_result)

**Comments:**
- TABLE: 'Event assessments with compliance checks and risk analysis'

---

## Migration Status - Phase 2B

| Table | Applied Date | SQL File Location | Status |
|-------|--------------|-------------------|--------|
| csmm_rules | Dec 17, 2026 | schema_migrations/002_csmm_rules.sql | ✅ Active |
| csmm_rules_evidence_items | Dec 17, 2026 | schema_migrations_2026-11-30/003_csmm_rules_evidence_items.sql | ✅ Active |
| csmm_event_domains | Dec 17, 2026 | schema_migrations_2026-11-30/004_csmm_event_domains.sql | ✅ Active |
| governance_event_items | Dec 17, 2026 | schema_migrations_2026-11-30/005_governance_event_items.sql | ✅ Active |
| governance_event_assessments | Dec 17, 2026 | schema_migrations_2026-11-30/006_governance_event_assessments.sql | ✅ Active |

---

## Notes

- All Phase 2B tables were successfully applied to Supabase database `Orin` on December 17, 2026
- Tables are referenced by application services: ComplianceValidator, EvidenceStore, StateService, KnowledgeLinker
- Migration files are version-controlled in `database/schema_migrations/` and `database/schema_migrations_2026-11-30/`
