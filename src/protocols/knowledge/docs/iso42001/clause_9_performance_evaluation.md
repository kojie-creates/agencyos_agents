# ISO 42001 Clause 9 -- Performance Evaluation

Documented: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3530
Status: DOCUMENTED (not certified)

## 9.1 Monitoring, Measurement, Analysis and Evaluation

### Monitoring Methodology

AIMS monitoring is managed through the MonitoringEngine
(`runtime/compliance/iso_42001/monitoring.py`). The organization determines:

- **What is monitored:** Enforcement integrity, evidence immutability, coverage
  honesty, process compliance, and security posture
- **How:** Automated measurement via runtime engines; manual audits for
  qualitative assessments
- **When:** Per-metric measurement frequency (default 30-day cycle)
- **Analysis and evaluation:** Automated threshold comparison with
  warning/breach escalation

### Monitoring Categories

| Category | Key Metric | Warning Threshold | Breach Threshold | Method |
|----------|-----------|-------------------|------------------|--------|
| Enforcement | EVF gate pass rate | < 95% | < 90% | Automated |
| Evidence | Witness deed rejection rate | > 2% | > 5% | Automated |
| Coverage | ISO matrix honesty (false IMPL count) | > 0 | > 2 | Manual |
| Process | Lifecycle stage skip rate | > 0% | > 2% | Automated |
| Security | Open security advisories | > 1 | > 3 | Automated |

### Evaluation Methodology

Evaluations aggregate metric status into one of three outcomes:
- **Effective:** All metrics within thresholds
- **Needs improvement:** One or more metrics at warning level
- **Ineffective:** One or more metrics breached; corrective action required

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Monitoring engine | `runtime/compliance/iso_42001/monitoring.py` | DOCUMENTED |
| Metric definitions | `runtime/compliance/iso_42001/monitoring.py` (MonitoringMetric) | DOCUMENTED |
| Evaluation records | `runtime/compliance/iso_42001/monitoring.py` (EvaluationRecord) | DOCUMENTED |
| Threshold breach detection | `record_measurement()` with warning/breach classification | DOCUMENTED |

## 9.2 Internal Audit

### Audit Program

Internal AIMS audits are managed through the InternalAuditEngine
(`runtime/compliance/iso_42001/internal_audit.py`). The audit program
specifies:

- **Audit intervals:** Planned intervals defined per program (default 180-day cycle)
- **Audit criteria:** ISO 42001 clauses, OBEXGATE requirements matrix, AIMS procedures
- **Audit scope:** AIMS processes, controls, and documented information
- **Auditor independence:** Enforced via `auditor_independent` flag; QA Tester
  and Truth Keeper roles provide organizational separation
- **Management reporting:** Audit results reported to Product Steward

### Finding Classification

| Severity | Description | Response Timeline |
|----------|-------------|------------------|
| Observation | Opportunity for improvement | Next review cycle |
| Minor nonconformity | Partial failure to meet a requirement | 30-day corrective action |
| Major nonconformity | Complete failure or systemic issue | 14-day corrective action |

### Finding Lifecycle

Findings progress: open -> corrective_action_planned -> resolved -> verified.
The QA Tester and Truth Keeper roles serve as internal audit function,
providing organizational separation from Engineering.

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Internal audit engine | `runtime/compliance/iso_42001/internal_audit.py` | DOCUMENTED |
| Audit program definition | `runtime/compliance/iso_42001/internal_audit.py` (AuditProgram) | DOCUMENTED |
| Finding lifecycle | `runtime/compliance/iso_42001/internal_audit.py` (FindingStatus enum) | DOCUMENTED |
| Audit records | `runtime/compliance/iso_42001/internal_audit.py` (AuditRecord) | DOCUMENTED |

## 9.3 Management Review

### Review Process

Top management reviews of the AIMS are managed through the
ManagementReviewEngine (`runtime/compliance/iso_42001/management_review.py`).
Reviews are conducted at planned intervals (default 90-day cycle) to ensure
continuing suitability, adequacy, and effectiveness of the AIMS.

### Review Inputs

The following inputs are collected for each management review:

| Input | Source | Purpose |
|-------|--------|---------|
| Status of actions from previous reviews | Prior review decisions | Verify follow-through |
| Changes in external and internal issues | Requirement matrix, context docs | Assess context relevance |
| AIMS performance information | Monitoring engine, metrics | Evaluate effectiveness |
| Audit results | Internal audit engine | Identify nonconformities |
| Stakeholder feedback | Communication engine | Assess satisfaction |
| Risk and opportunity status | Risk assessment engine | Review treatment effectiveness |
| Nonconformities and corrective actions | Control violations, incident records | Verify resolution |
| Resource adequacy | Resources engine | Assess provision sufficiency |
| Improvement recommendations | All sources | Identify opportunities |

### Decision Types

| Type | Description | Example |
|------|-------------|---------|
| improvement_opportunity | Actions to enhance AIMS performance | Add monitoring metric |
| aims_change | Changes to AIMS scope, processes, or structure | New sub-engine integration |
| resource_allocation | Changes to resource provision | Additional personnel |
| policy_update | Changes to AI policy | Revised threshold values |
| objective_revision | Changes to AI objectives | New or modified objectives |

### Suitability, Adequacy, and Effectiveness Assessment

Each review concludes with documented assessments:
- **Suitability:** Is the AIMS still fit for purpose given current context?
- **Adequacy:** Are AIMS resources, processes, and controls sufficient?
- **Effectiveness:** Is the AIMS achieving its intended outcomes?

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Management review engine | `runtime/compliance/iso_42001/management_review.py` | DOCUMENTED |
| Review inputs collection | `collect_review_inputs()` with 9 input fields | DOCUMENTED |
| Decision tracking | `record_decision()` with 5 decision types | DOCUMENTED |
| Assessment documentation | `complete_review()` with suitability/adequacy/effectiveness | DOCUMENTED |

## Clause 9 Summary

| Sub-clause | Title | Coverage Status |
|-----------|-------|----------------|
| 9.1 | Monitoring, measurement, analysis and evaluation | DOCUMENTED |
| 9.2 | Internal audit | DOCUMENTED |
| 9.3 | Management review | DOCUMENTED |

**Overall Clause 9 status: DOCUMENTED (not certified).** All three
sub-clauses now have documented engines with verifiable artifact paths.
9.1 was promoted from PARTIAL (prior coverage was implicit in engine.py
coverage_summary()). 9.2 and 9.3 were promoted from GAP with dedicated
engine modules. None are runtime-wired (IMPLEMENTED) -- all are DOCUMENTED
with engine scaffolding ready for runtime integration.
