# ISO 42001 Requirement-to-Artifact Map

Generated: 2026-05-22
Tickets: WQ-UNI-3533

Every ISO 42001 clause and Annex A control mapped to its evidence
artifact(s). Status reflects the honest coverage classification from
the canonical requirement matrix.

## Clause 4 -- Context of the Organization

| Clause | Title | Status | Evidence |
|--------|-------|--------|----------|
| 4.1 | Understanding the organization and its context | DOCUMENTED | `knowledge/docs/iso42001/clause_4_context_of_organization.md` |
| 4.2 | Needs and expectations of interested parties | DOCUMENTED | `knowledge/docs/iso42001/clause_4_context_of_organization.md` |
| 4.3 | Determining the scope of the AIMS | DOCUMENTED | `knowledge/docs/iso42001/clause_4_context_of_organization.md` |
| 4.4 | AI management system | DOCUMENTED | `knowledge/docs/iso42001/clause_4_context_of_organization.md`, `runtime/compliance/iso_42001/engine.py` |

## Clause 5 -- Leadership

| Clause | Title | Status | Evidence |
|--------|-------|--------|----------|
| 5.1 | Leadership and commitment | DOCUMENTED | `knowledge/docs/iso42001/clause_5_leadership_and_policy.md` |
| 5.2 | AI policy | DOCUMENTED | `knowledge/docs/iso42001/clause_5_leadership_and_policy.md` |
| 5.3 | Roles, responsibilities and authorities | DOCUMENTED | `knowledge/docs/iso42001/clause_5_leadership_and_policy.md`, `context/agents/execution_flow.md` |

## Clause 6 -- Planning

| Clause | Title | Status | Evidence |
|--------|-------|--------|----------|
| 6.1 | Actions to address risks and opportunities | PARTIAL | `runtime/compliance/iso_42001/risk_assessment.py` |
| 6.2 | AI objectives and planning | DOCUMENTED | `runtime/compliance/iso_42001/ai_objectives.py` |
| 6.3 | Planning of changes | DOCUMENTED | `runtime/compliance/iso_42001/change_planning.py` |

## Clause 7 -- Support

| Clause | Title | Status | Evidence |
|--------|-------|--------|----------|
| 7.1 | Resources | DOCUMENTED | `runtime/compliance/iso_42001/resources.py` |
| 7.2 | Competence | IMPLEMENTED | `runtime/compliance/iso_42001/personnel_competence.py` |
| 7.3 | Awareness | IMPLEMENTED | `runtime/compliance/iso_42001/personnel_competence.py` |
| 7.4 | Communication | DOCUMENTED | `runtime/compliance/iso_42001/communication.py` |
| 7.5 | Documented information | DOCUMENTED | `runtime/compliance/iso_42001/documented_info.py` |

## Clause 8 -- Operation

| Clause | Title | Status | Evidence |
|--------|-------|--------|----------|
| 8.1 | Operational planning and control | DOCUMENTED | `runtime/compliance/iso_42001/operational_controls.py` |
| 8.2 | AI risk assessment | PARTIAL | `runtime/compliance/iso_42001/risk_assessment.py` |
| 8.3 | AI risk treatment | PARTIAL | `runtime/compliance/iso_42001/risk_assessment.py` |
| 8.4 | AI system impact assessment | DOCUMENTED | `runtime/compliance/iso_42001/impact_assessment.py` |

## Clause 9 -- Performance Evaluation

| Clause | Title | Status | Evidence |
|--------|-------|--------|----------|
| 9.1 | Monitoring, measurement, analysis and evaluation | DOCUMENTED | `runtime/compliance/iso_42001/monitoring.py` |
| 9.2 | Internal audit | DOCUMENTED | `runtime/compliance/iso_42001/internal_audit.py` |
| 9.3 | Management review | DOCUMENTED | `runtime/compliance/iso_42001/management_review.py` |

## Clause 10 -- Improvement

| Clause | Title | Status | Evidence |
|--------|-------|--------|----------|
| 10.1 | Continual improvement | DOCUMENTED | `runtime/compliance/iso_42001/improvement.py` |
| 10.2 | Nonconformity and corrective action | DOCUMENTED | `runtime/compliance/iso_42001/improvement.py` |

## Annex A.5 -- AI Policies

| Control | Title | Status | Evidence |
|---------|-------|--------|----------|
| A.5.1 | AI policy documentation and approval | DOCUMENTED | `knowledge/docs/iso42001/clause_5_leadership_and_policy.md` |
| A.5.2 | AI policy alignment with org objectives | DOCUMENTED | `knowledge/docs/iso42001/clause_5_leadership_and_policy.md`, `runtime/compliance/iso_42001/ai_objectives.py` |
| A.5.3 | AI policy review and updates | GAP | None |
| A.5.4 | Communication of AI policies | PARTIAL | `runtime/compliance/iso_42001/communication.py` |
| A.5.5 | AI policy compliance monitoring | PARTIAL | `runtime/compliance/iso_42001/engine.py`, `runtime/compliance/iso_42001/monitoring.py` |

## Annex A.6 -- Internal Organization

| Control | Title | Status | Evidence |
|---------|-------|--------|----------|
| A.6.1 | AI roles, responsibilities, and authorities | DOCUMENTED | `knowledge/docs/iso42001/clause_5_leadership_and_policy.md` |
| A.6.2 | AI competency requirements | IMPLEMENTED | `runtime/compliance/iso_42001/personnel_competence.py` |
| A.6.3 | AI awareness and training program | IMPLEMENTED | `runtime/compliance/iso_42001/personnel_competence.py` |
| A.6.4 | AI communication protocols | PARTIAL | `runtime/compliance/iso_42001/communication.py` |
| A.6.5 | AI documentation and record management | PARTIAL | `runtime/compliance/iso_42001/documented_info.py` |
| A.6.6 | AI resource allocation and management | PARTIAL | `runtime/compliance/iso_42001/resources.py` |

## Annex A.7 -- Resources for AI Systems

| Control | Title | Status | Evidence |
|---------|-------|--------|----------|
| A.7.1 | AI system resource identification | PARTIAL | `runtime/compliance/iso_42001/resources.py` |
| A.7.2 | AI human resource management | PARTIAL | `runtime/compliance/iso_42001/personnel_competence.py` |
| A.7.3 | AI infrastructure and environment | PARTIAL | `dashboard/` |
| A.7.4 | AI system dev and deployment environment | PARTIAL | `dashboard/`, `context/agents/execution_flow.md` |
| A.7.5 | AI data management | PARTIAL | `runtime/compliance/aku_oku/` |
| A.7.6 | AI tooling and framework management | PARTIAL | `requirements.lock` |

## Annex A.8 -- Assessing Impacts of AI Systems

| Control | Title | Status | Evidence |
|---------|-------|--------|----------|
| A.8.1 | AI system impact assessment process | DOCUMENTED | `runtime/compliance/iso_42001/impact_assessment.py` |
| A.8.2 | AI risk assessment methodology | PARTIAL | `runtime/compliance/iso_42001/risk_assessment.py` |
| A.8.3 | AI system categorization and inventory | GAP | None |
| A.8.4 | AI system documentation and specification | PARTIAL | `runtime/compliance/iso_42001/lifecycle_documentation.py` |
| A.8.5 | AI fairness and bias assessment | GAP | None |
| A.8.6 | AI transparency and explainability | PARTIAL | `runtime/prism/` |
| A.8.7 | AI security assessment and controls | PARTIAL | `runtime/compliance/security_training/` |
| A.8.8 | AI privacy and data protection assessment | PARTIAL | `runtime/compliance/aku_oku/` |

## Annex A.9 -- Use of AI Systems

| Control | Title | Status | Evidence |
|---------|-------|--------|----------|
| A.9.1 | AI system operational procedures | PARTIAL | `runtime/compliance/iso_42001/operational_controls.py` |
| A.9.2 | AI system monitoring and measurement | DOCUMENTED | `runtime/compliance/iso_42001/monitoring.py` |
| A.9.3 | AI system maintenance and updates | GAP | None |
| A.9.4 | AI system change management | DOCUMENTED | `runtime/compliance/iso_42001/change_planning.py`, `context/agents/execution_flow.md` |
| A.9.5 | AI incident management | PARTIAL | `runtime/compliance/iso_42001/operational_controls.py`, `runtime/compliance/iso_42001/improvement.py` |
| A.9.6 | AI system decommissioning and retirement | DOCUMENTED | `runtime/compliance/iso_42001/operational_controls.py` |
| A.9.7 | AI system procurement and acquisition | NOT_APPLICABLE | None -- internal development only |

## Annex A.10 -- Relationships with Third Parties and Customers

| Control | Title | Status | Evidence |
|---------|-------|--------|----------|
| A.10.1 | Third-party AI risk assessment | NOT_APPLICABLE | None -- no third-party AI |
| A.10.2 | Third-party AI agreements and contracts | NOT_APPLICABLE | None -- no third-party AI |
| A.10.3 | Third-party AI monitoring and oversight | NOT_APPLICABLE | None -- no third-party AI |
| A.10.4 | Third-party AI incident response | NOT_APPLICABLE | None -- no third-party AI |
| A.10.5 | AI supply chain governance | NOT_APPLICABLE | None -- open-source deps only |
| A.10.6 | Third-party AI audit and compliance | NOT_APPLICABLE | None -- no third-party AI |
| A.10.7 | Customer and stakeholder AI transparency | PARTIAL | `docs/inda/` |
| A.10.8 | AI service level agreements | GAP | None |
