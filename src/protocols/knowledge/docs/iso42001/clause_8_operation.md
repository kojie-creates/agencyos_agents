# ISO 42001 Clause 8 -- Operation

Documented: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3529
Status: DOCUMENTED (not certified)

## 8.1 Operational Planning and Control

### Lifecycle Control Framework

OBEXGATE operational controls are managed through the OperationalControlsEngine
(`runtime/compliance/iso_42001/operational_controls.py`). The organization plans,
implements, and controls the processes needed for the AI system lifecycle by:

- Establishing criteria for each lifecycle stage
- Implementing controls in accordance with those criteria
- Documenting information to confirm processes were carried out as planned
- Managing incidents when controls are breached

### AI Lifecycle Stages

| Stage | Scope | Control Criteria | Responsible |
|-------|-------|-----------------|-------------|
| Design | System architecture, data flow, governance boundaries | Architecture review, IP boundary verification | Architect |
| Development | Code implementation, testing, integration | Test coverage, code review, lifecycle gates | Engineering |
| Deployment | Release to production environments | Deployment checklist, rollback plan, smoke tests | Engineering |
| Operation | Runtime enforcement, monitoring, incident response | Monitoring thresholds, incident SLAs, drift detection | Engineering |
| Decommissioning | System retirement, data archival, model retirement | Archival plan, stakeholder notification, verification | Product Steward |

### Incident Management

Incidents are tracked through the OperationalControlsEngine with defined
severity levels and resolution workflows:

| Severity | Description | Response Expectation |
|----------|-------------|---------------------|
| minor | Limited impact, reversible | Document and monitor |
| moderate | Notable impact on operations | Investigate within 24h |
| critical | System-wide impact or harm risk | Immediate response; escalate |

### Decommissioning Controls

System decommissioning follows the OBEXGATE lifecycle:
1. Stakeholder notification (documented date)
2. Data archival plan (where and how data is preserved)
3. Model retirement plan (disposition of AI models)
4. Independent verification of decommissioning completion

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Operational controls engine | `runtime/compliance/iso_42001/operational_controls.py` | DOCUMENTED |
| Lifecycle stage registry | `runtime/compliance/iso_42001/operational_controls.py` (LifecycleStage enum) | DOCUMENTED |
| Incident management | `runtime/compliance/iso_42001/operational_controls.py` (report_control_breach, resolve_incident) | DOCUMENTED |
| Decommissioning records | `runtime/compliance/iso_42001/operational_controls.py` (DecommissioningRecord) | DOCUMENTED |

## 8.2 AI Risk Assessment

**Status: PARTIAL.**

AI risk assessment is performed by the RiskAssessmentEngine
(`runtime/compliance/iso_42001/risk_assessment.py`). Covers:

- AI-specific risk identification with likelihood x impact matrix
- Risk register with UCL control traceability
- Risk catalogue (AIRiskCatalogue) with defined risk types
- Organizational risk and opportunity tracking (OrgRiskAndOpportunity)

Missing from full 8.2 coverage: periodic reassessment cycle automation
and documented risk acceptance criteria signoff workflow.

Not modified in this ticket -- Clause 8.2 coverage is from prior work
(WQ-UNI-3527 risk assessment extensions).

## 8.3 AI Risk Treatment

**Status: PARTIAL.**

AI risk treatment is performed by the RiskAssessmentEngine
(`runtime/compliance/iso_42001/risk_assessment.py`). Covers:

- Treatment plan support with risk level-based actions
- Risk acceptance criteria for all 5 severity levels
- Control linkage (UCL mapping)

Missing from full 8.3 coverage: residual risk evaluation after treatment,
treatment effectiveness monitoring loop, and treatment option comparison.

Not modified in this ticket -- Clause 8.3 coverage is from prior work
(WQ-UNI-3527 risk assessment extensions).

## 8.4 AI System Impact Assessment

**Status: DOCUMENTED.**

AI system impact assessments are conducted through the ImpactAssessmentEngine
(`runtime/compliance/iso_42001/impact_assessment.py`). Covers:

- Pre-deployment and post-change assessment
- Individual, group, and societal impact evaluation
- 5 impact levels (negligible through severe)
- Change linkage via `link_to_change()` bridging 6.3 and 8.4
- Assessment triggers: pre-deployment, post-change, annual review

Initially implemented in WQ-UNI-3527 (Clause 6). Not modified in this ticket.

## Clause 8 Summary

| Sub-clause | Title | Coverage Status |
|-----------|-------|----------------|
| 8.1 | Operational planning and control | DOCUMENTED |
| 8.2 | AI risk assessment | PARTIAL |
| 8.3 | AI risk treatment | PARTIAL |
| 8.4 | AI system impact assessment | DOCUMENTED |

**Overall Clause 8 status: DOCUMENTED (not certified).** 8.1 now has
a documented operational controls engine covering all five lifecycle stages
with incident management and decommissioning controls. 8.2 and 8.3 remain
PARTIAL with runtime risk assessment code; full treatment effectiveness
monitoring is deferred. 8.4 is DOCUMENTED from prior clause 6 work.
