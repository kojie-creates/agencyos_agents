# ISO 42001 Clause 6 -- Planning

Documented: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3527
Status: DOCUMENTED (not certified)

## 6.1 Actions to Address Risks and Opportunities

### Risk Assessment Integration

OBEXGATE maintains a RiskAssessmentEngine (`runtime/compliance/iso_42001/risk_assessment.py`)
covering AI-specific risks: identification (6.1.2), assessment with likelihood × impact matrix
(6.1.3), treatment planning with UCL control linkage (6.1.4), and documented treatment plans
(6.1.5). This engine has been extended with organizational risk and opportunity tracking
(OrgRiskAndOpportunity) and risk acceptance criteria (RiskAcceptanceCriteria).

### Risk Acceptance Criteria

| Risk Level | Max Retention Days | Management Signoff Required | Justification Required |
|-----------|-------------------|---------------------------|----------------------|
| very_low | 730 | No | No |
| low | 365 | No | Yes |
| medium | 180 | Yes | Yes |
| high | 90 | Yes | Yes |
| critical | 30 | Yes | Yes |

### Organizational Risks and Opportunities

Organizational items affecting AIMS effectiveness are tracked via:
- `identify_organizational_risk()` -- risks external to AI systems (regulatory changes, resource constraints, stakeholder conflicts)
- `identify_opportunity()` -- opportunities to improve AIMS (new tooling, process improvements, framework alignment)
- `define_acceptance_criteria()` -- risk acceptance thresholds with management signoff gates

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Risk assessment engine | `runtime/compliance/iso_42001/risk_assessment.py` | EXTENDED |
| Organizational risk tracking | `runtime/compliance/iso_42001/risk_assessment.py` (OrgRiskAndOpportunity) | DOCUMENTED |
| Risk acceptance criteria | `runtime/compliance/iso_42001/risk_assessment.py` (RiskAcceptanceCriteria) | DOCUMENTED |
| AI risk catalogue | `runtime/compliance/iso_42001/risk_assessment.py` (AIRiskCatalogue) | IMPLEMENTED |

## 6.2 AI Objectives and Planning to Achieve Them

### Objectives Framework

AI objectives are managed through the AIObjectivesEngine (`runtime/compliance/iso_42001/ai_objectives.py`).
Each objective specifies:
- Measurable target with evaluation method
- Responsible role assignment
- Resource requirements
- Timeline for achievement
- Linkage to risks and opportunities

### Current AI Objectives

| Objective ID | Title | Target | Responsible | Timeline | Status |
|-------------|-------|--------|------------|----------|--------|
| OBJ-ENFORCE-001 | Enforcement Integrity | 100% governed decisions pass EVF gate | Engineering | Q3 2026 | draft |
| OBJ-EVIDENCE-001 | Evidence Immutability | Zero repudiated Witness deeds | Truth Keeper | Q3 2026 | draft |
| OBJ-COVERAGE-001 | Honest ISO Coverage | All ISO clauses have truthful status (no false IMPLEMENTED) | Product Steward | Ongoing | draft |
| OBJ-SOVEREIGNTY-001 | Sovereignty Respect | Aku/Oku pre-gate blocks 100% out-of-scope Indigenous data access | Engineering | Q4 2026 | draft |
| OBJ-DRIFT-001 | Continuous Drift Detection | Authority drift detector alerts within 5 min of scope expansion | Engineering | Q4 2026 | draft |
| OBJ-LIFECYCLE-001 | Lifecycle Integrity | Zero lifecycle stage skips across all tickets | Product Steward | Ongoing | draft |

### Planning Elements

Each objective includes:
- **Resources required:** Personnel, infrastructure, and tooling assigned per objective
- **Timeline:** Start date, target completion, and milestone checkpoints
- **Evaluation method:** How achievement is measured (metrics, audit, test pass rate, etc.)
- **Status tracking:** draft -> approved -> in_progress -> achieved -> revised

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| AI objectives engine | `runtime/compliance/iso_42001/ai_objectives.py` | DOCUMENTED |
| Objective definitions | This document (§6.2 table) | DOCUMENTED |

## 6.3 Planning of Changes

### Change Planning Process

Changes to the AIMS are managed through the ChangePlanningEngine
(`runtime/compliance/iso_42001/change_planning.py`). All changes require:

1. **Planning:** Change documented with affected clauses, risk assessment, and approver
2. **Impact Assessment:** Changes linked to AI system impact assessment (8.4)
3. **Approval:** Formal approval gate (pending -> approved/rejected)
4. **Risk Re-evaluation:** Risk level assessed before and after change

### Change Types

| Type | Scope | Example |
|------|-------|---------|
| process | Lifecycle workflow changes | New gate validation step |
| system | Runtime engine changes | New sub-engine integration |
| policy | Governance policy changes | AI policy update |
| scope | AIMS scope boundary changes | New regulatory framework added |

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Change planning engine | `runtime/compliance/iso_42001/change_planning.py` | DOCUMENTED |
| Approval workflow | `runtime/compliance/iso_42001/change_planning.py` (approve_change, reject_change) | DOCUMENTED |

## 8.4 AI System Impact Assessment

### Impact Assessment Methodology

AI system impact assessments are conducted through the ImpactAssessmentEngine
(`runtime/compliance/iso_42001/impact_assessment.py`). Each assessment evaluates:

- **Individual impact:** Effects on individual persons subject to AI decisions
- **Group impact:** Effects on protected groups, communities, or demographic categories
- **Societal impact:** Broader societal consequences including rights, equality, and trust

### Impact Levels

| Level | Description | Required Action |
|-------|-------------|----------------|
| negligible | No material impact | Document and monitor |
| minor | Limited, reversible impact | Mitigation recommended |
| moderate | Notable impact on affected parties | Mitigation required |
| significant | Serious impact requiring intervention | Treatment plan required |
| severe | Critical impact, potential for harm | Immediate action; escalate |

### Assessment Triggers

Impact assessments are required:
- Before deployment of new governed AI systems
- After significant changes to governed AI systems (linked via change planning 6.3)
- At scheduled annual review (review_date enforcement)

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Impact assessment engine | `runtime/compliance/iso_42001/impact_assessment.py` | DOCUMENTED |
| Impact level classification | `runtime/compliance/iso_42001/impact_assessment.py` (ImpactLevel enum) | DOCUMENTED |
| Change linkage | `link_to_change()` bridging 6.3 and 8.4 | DOCUMENTED |

## Clause 6 Summary

| Sub-clause | Title | Coverage Status |
|-----------|-------|----------------|
| 6.1 | Actions to address risks and opportunities | PARTIAL (AI risks IMPLEMENTED; organizational risks DOCUMENTED) |
| 6.2 | AI objectives and planning | DOCUMENTED |
| 6.3 | Planning of changes | DOCUMENTED |
| 8.4 | AI system impact assessment | DOCUMENTED |

**Overall Clause 6 status: DOCUMENTED (not certified).** All sub-clauses have
verifiable artifacts. 6.1 remains PARTIAL -- organizational risk/opportunity
tracking is documented but not yet runtime-wired with control violation
integration.
