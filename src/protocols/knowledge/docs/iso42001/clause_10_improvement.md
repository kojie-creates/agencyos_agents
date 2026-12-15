# ISO 42001 Clause 10 -- Improvement

Documented: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3531
Status: DOCUMENTED (not certified)

## 10.1 Continual Improvement

### Improvement Process

Continual improvement of the AIMS is managed through the ImprovementEngine
(`runtime/compliance/iso_42001/improvement.py`). The organization selects
opportunities for improvement and implements actions to achieve intended
outcomes of the AIMS per 10.1.

### Improvement Lifecycle

| Stage | Description | Evidence Required |
|-------|-------------|-------------------|
| Identified | Improvement opportunity recognized from source | Source attribution, description |
| Selected | Opportunity evaluated and selected for action | Implementation plan |
| Implemented | Improvement actions executed | Implementation evidence |
| Measured | Effectiveness evaluated against expected benefit | Measurement result |
| Sustained | Improvement integrated into AIMS operations | Sustained-since date |

### Improvement Sources

Improvements are identified from these sources:

| Source | Description | Linkage |
|--------|-------------|---------|
| Audit findings | Nonconformities from internal audits (9.2) | InternalAuditEngine |
| Management review | Decisions from management reviews (9.3) | ManagementReviewEngine |
| Metrics trends | Monitoring data showing degradation (9.1) | MonitoringEngine |
| Stakeholder feedback | Communications from interested parties (7.4) | CommunicationEngine |
| Nonconformity analysis | Root cause patterns across incidents (10.2) | NonconformityStore |
| Risk and opportunity | Changes from risk reassessment (6.1, 8.2) | RiskAssessmentEngine |

### Continual improvement cycle

OBEXGATE ticket lifecycle provides a structured improvement loop:
1. Identify -- tickets capture improvement needs
2. Select -- Product Steward prioritizes and routes
3. Implement -- Engineering executes scoped changes
4. Measure -- QA Tester validates against requirements
5. Sustain -- Truth Keeper verifies evidence, gate passes

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Improvement engine | `runtime/compliance/iso_42001/improvement.py` | DOCUMENTED |
| Improvement lifecycle | `runtime/compliance/iso_42001/improvement.py` (ImprovementStatus enum) | DOCUMENTED |
| Improvement records | `runtime/compliance/iso_42001/improvement.py` (ImprovementRecord) | DOCUMENTED |

## 10.2 Nonconformity and Corrective Action

### Nonconformity Handling Process

Nonconformities are managed through the ImprovementEngine
(`runtime/compliance/iso_42001/improvement.py`). When a nonconformity occurs,
the organization follows a documented lifecycle per 10.2:

| Step | ISO 42001 Ref | Action | Method |
|------|--------------|--------|--------|
| React | 10.2(a) | Detect and record the nonconformity | `detect_nonconformity()` |
| Evaluate | 10.2(b) | Determine root cause; evaluate need for corrective action | `evaluate_nonconformity()` |
| Implement | 10.2(c) | Define and implement corrective action | `define_corrective_action()` + `implement_corrective_action()` |
| Review | 10.2(d) | Review effectiveness of corrective action | `review_corrective_action_effectiveness()` |
| Update | 10.2(e) | Update risks and opportunities per 6.1 | `update_risk_after_nonconformity()` |
| Close | -- | Close record when all steps complete | `close_nonconformity()` |

### Nonconformity Classification

| Severity | Description | Response Timeline |
|----------|-------------|------------------|
| Minor | Isolated deviation, limited impact | 30-day corrective action |
| Major | Significant deviation affecting AIMS conformance | 14-day corrective action |
| Critical | Systemic failure or harm risk | 7-day corrective action; escalate to management |

### Nonconformity Lifecycle States

Nonconformities progress through six documented states:
detected -> evaluating -> corrective_action_defined ->
corrective_action_implemented -> effectiveness_reviewed -> closed.

### Corrective Action Integration

Corrective actions feed into the continual improvement loop:
- Root cause analysis from nonconformities becomes improvement input
- Effectiveness review results feed back into risk assessment
- Nonconformity patterns trigger preventive action through management review
- Evidence from corrective actions informs the AIMS documentation update cycle

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Nonconformity lifecycle | `runtime/compliance/iso_42001/improvement.py` (NonconformityStatus enum) | DOCUMENTED |
| Nonconformity records | `runtime/compliance/iso_42001/improvement.py` (NonconformityRecord) | DOCUMENTED |
| Corrective action tracking | `detect_nonconformity()` through `close_nonconformity()` with evidence refs | DOCUMENTED |
| Risk/opportunity update | `update_risk_after_nonconformity()` bridging 10.2(e) to 6.1 | DOCUMENTED |

## Clause 10 Summary

| Sub-clause | Title | Coverage Status |
|-----------|-------|----------------|
| 10.1 | Continual improvement | DOCUMENTED |
| 10.2 | Nonconformity and corrective action | DOCUMENTED |

**Overall Clause 10 status: DOCUMENTED (not certified).** Both sub-clauses
now have a documented engine with verifiable artifact paths. 10.1 was
promoted from GAP and 10.2 from PARTIAL. The engine provides the documented
process structure for nonconformity handling (6-step lifecycle), corrective
action tracking, and continual improvement (5-step lifecycle) with evidence
reference attachment at each step. Neither sub-clause is runtime-wired --
both are DOCUMENTED with engine scaffolding. The OBEXGATE ticket lifecycle
provides a structural analogue for the improvement loop (identify ->
select -> implement -> measure -> sustain) but is not itself the 10.1
continual improvement process.
