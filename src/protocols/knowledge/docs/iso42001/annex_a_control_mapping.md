# ISO 42001 Annex A -- Control Mapping

Documented: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3532
Status: DOCUMENTED (not certified)

## Purpose

This document maps each ISO 42001 Annex A control to existing OBEXGATE
evidence. Controls are classified honestly: IMPLEMENTED (runtime-wired,
tests pass), DOCUMENTED (artifact exists, not runtime-wired), PARTIAL
(some coverage, gaps remain), GAP (no coverage), or NOT_APPLICABLE (does
not apply to OBEXGATE scope).

No certification-ready claims are made. Gaps and partials are visible.

---

## A.5 -- AI Policies (5 controls)

### A.5.1 AI policy documentation and approval
**Status: DOCUMENTED**

OBEXGATE AI policy is documented in `knowledge/docs/iso42001/clause_5_leadership_and_policy.md`
(WQ-UNI-3526). Covers policy objectives, scope, ownership, and review triggers.
The Product Steward serves as policy approval authority.

- Evidence: `knowledge/docs/iso42001/clause_5_leadership_and_policy.md`
- Evidence: `runtime/compliance/iso_42001/ai_objectives.py`

### A.5.2 AI policy alignment with organizational objectives
**Status: DOCUMENTED**

AI policy objectives are mapped to organizational purpose via the OBEXGATE
competitive moat, six dimensions of governance, and mission documentation.
Six AI objectives defined in AIObjectivesEngine align policy with
organizational strategic direction.

- Evidence: `knowledge/docs/iso42001/clause_5_leadership_and_policy.md`
- Evidence: `runtime/compliance/iso_42001/ai_objectives.py`
- Reference: `context/governance/` (competitive moat, six dimensions)

### A.5.3 AI policy review and updates
**Status: GAP**

No formal AI policy review cycle exists. Management review (9.3) provides
a mechanism but A.5.3 specifically requires planned-interval policy review
with documented update history.

- Rationale: ManagementReviewEngine could host policy review scheduling.
- Gap: No documented review interval, no update history records.

### A.5.4 Communication of AI policies
**Status: PARTIAL**

CommunicationEngine (`runtime/compliance/iso_42001/communication.py`)
provides communication infrastructure. AIMS communication process (7.4)
covers what/when/whom/how. AI-policy-specific communication documentation
is implicit rather than explicit per A.5.4.

- Evidence: `runtime/compliance/iso_42001/communication.py`
- Gap: No documented policy-specific communication plan with distribution evidence.

### A.5.5 AI policy compliance monitoring
**Status: PARTIAL**

OBEXGATE compliance engine can detect policy violations at runtime.
MonitoringEngine provides metric tracking with warning/breach thresholds.
Missing: formal compliance monitoring methodology linking specific policy
requirements to monitoring metrics with documented reporting cadence.

- Evidence: `runtime/compliance/iso_42001/engine.py` (ControlViolationWriter)
- Evidence: `runtime/compliance/iso_42001/monitoring.py`
- Gap: No formal compliance monitoring methodology or compliance metrics dashboard.

---

## A.6 -- Internal Organization (6 controls)

### A.6.1 AI roles, responsibilities, and authorities
**Status: DOCUMENTED**

OBEXGATE lifecycle roles (Product Steward, Architect, Engineering, QA,
Truth Keeper) are documented in `context/agents/execution_flow.md`.
AIMS-specific role assignments are documented in clause 5.3 with six
AIMS roles mapped to responsibilities, authorities, and evidence.

- Evidence: `knowledge/docs/iso42001/clause_5_leadership_and_policy.md`
- Evidence: `context/agents/execution_flow.md`

### A.6.2 AI competency requirements
**Status: IMPLEMENTED**

PersonnelCompetenceEngine defines and enforces competency requirements
at runtime. Competency matrix, gap analysis, and training curriculum are
runtime-wired with passing tests.

- Evidence: `runtime/compliance/iso_42001/personnel_competence.py`

### A.6.3 AI awareness and training program
**Status: IMPLEMENTED**

PersonnelCompetenceEngine includes awareness communications and training
curriculum. Coverage includes AI policy awareness, AIMS contribution,
and nonconformity implications.

- Evidence: `runtime/compliance/iso_42001/personnel_competence.py`

### A.6.4 AI communication protocols
**Status: PARTIAL**

CommunicationEngine provides internal AIMS communication infrastructure.
Clause 7.4 covers what/when/whom/how. Missing: formal AI-specific internal
communication protocols defining escalation paths, reporting channels, and
decision communication procedures per A.6.4.

- Evidence: `runtime/compliance/iso_42001/communication.py`
- Gap: No formal AI communication protocol documentation.

### A.6.5 AI documentation and record management
**Status: PARTIAL**

DocumentInfoEngine (`runtime/compliance/iso_42001/documented_info.py`)
provides document status lifecycle (draft/review/approved/archived),
retention periods, and review tracking. Missing: formal record management
procedure with AIMS-specific retention schedules per A.6.5.

- Evidence: `runtime/compliance/iso_42001/documented_info.py`
- Evidence: `context/governance/` (version-controlled governance docs)
- Gap: No formal record retention schedule for AIMS documentation.

### A.6.6 AI resource allocation and management
**Status: PARTIAL**

ResourcesEngine (`runtime/compliance/iso_42001/resources.py`) provides
resource register with allocation tracking and adequacy checking. Five
resource categories documented. Missing: formal AIMS resource allocation
process with periodic adequacy review per A.6.6.

- Evidence: `runtime/compliance/iso_42001/resources.py`
- Gap: No formal resource allocation process or periodic resource review.

---

## A.7 -- Resources for AI Systems (6 controls)

### A.7.1 AI system resource identification
**Status: PARTIAL**

ResourcesEngine covers resource categories and allocation tracking.
Missing: formal identification and documentation of resources needed
across the full AI system lifecycle (design, development, deployment,
operation) per A.7.1.

- Evidence: `runtime/compliance/iso_42001/resources.py`
- Gap: No lifecycle-scoped resource identification.

### A.7.2 AI human resource management
**Status: PARTIAL**

PersonnelCompetenceEngine covers competence requirements. Missing: full
human resource management including personnel selection criteria,
performance evaluation, and succession planning for AIMS roles.

- Evidence: `runtime/compliance/iso_42001/personnel_competence.py`
- Gap: No personnel selection, evaluation, or succession planning.

### A.7.3 AI infrastructure and environment
**Status: PARTIAL**

OBEXGATE runs on Supabase + Fly + Vercel with documented deployment
topology. Infrastructure exists but is not formally managed as AIMS
infrastructure per A.7.3.

- Evidence: `dashboard/` (deployed governance UI)
- Reference: memory: OBEXGATE deployment topology
- Gap: No formal AIMS infrastructure management documentation.

### A.7.4 AI system development and deployment environment
**Status: PARTIAL**

OBEXGATE has a development pipeline (git worktrees, CI, lifecycle runner)
and deployment targets (Fly, Vercel). Not formally documented as
AIMS-controlled environments per A.7.4.

- Evidence: `dashboard/` (deployment targets)
- Evidence: `context/agents/execution_flow.md` (lifecycle pipeline)
- Gap: No formal environment management for dev/test/prod separation.

### A.7.5 AI data management
**Status: PARTIAL**

aku/oku provides Indigenous data sovereignty enforcement at the protocol
level. Data classification and access controls exist. Missing:
comprehensive data management per A.7.5 covering data quality, provenance,
lineage, and full data lifecycle.

- Evidence: `runtime/compliance/aku_oku/`
- Gap: No data quality, provenance, or lineage tracking.

### A.7.6 AI tooling and framework management
**Status: PARTIAL**

OBEXGATE dependencies are locked (requirements.lock, requirements-win.lock).
Model-agnostic architecture documented. Missing: formal tool/framework
selection criteria, version management procedure, and obsolescence planning.

- Evidence: `requirements.lock`
- Evidence: memory: model-agnostic architecture audit
- Gap: No tool selection criteria or obsolescence planning.

---

## A.8 -- Assessing Impacts of AI Systems (8 controls)

### A.8.1 AI system impact assessment process
**Status: DOCUMENTED**

ImpactAssessmentEngine (`runtime/compliance/iso_42001/impact_assessment.py`)
provides a documented impact assessment process with 5 impact levels
(negligible through severe), individual/group/societal assessment, and
pre-deployment/post-change triggers per A.8.1.

- Evidence: `runtime/compliance/iso_42001/impact_assessment.py`
- Evidence: `knowledge/docs/iso42001/clause_8_operation.md`

### A.8.2 AI risk assessment methodology
**Status: PARTIAL**

RiskAssessmentEngine implements an AI risk assessment methodology.
Artifact at `context/artifacts/iso42001/ai_risk_methodology.md` documents
approach. Missing: periodic methodology review cycle and documented
stakeholder approval.

- Evidence: `runtime/compliance/iso_42001/risk_assessment.py`
- Gap: No methodology review cycle or stakeholder sign-off.

### A.8.3 AI system categorization and inventory
**Status: GAP**

OBEXGATE has no formal AI system inventory or categorization scheme.
WQ-UNI-004 provided seed content but was never completed.

- Gap: No AI system inventory with risk/impact/criticality categorization.
- Reference: WQ-UNI-004 (incomplete)

### A.8.4 AI system documentation and specification
**Status: PARTIAL**

LifecycleDocumentationEngine provides AI system documentation support
covering specification, design, and operational documentation. Missing:
full lifecycle documentation for all AI systems in scope.

- Evidence: `runtime/compliance/iso_42001/lifecycle_documentation.py`
- Gap: Incomplete lifecycle documentation coverage.

### A.8.5 AI fairness and bias assessment
**Status: GAP**

OBEXGATE governance framework acknowledges fairness but has no formal
fairness or bias assessment methodology per A.8.5.

- Gap: No fairness/bias assessment methodology or measurement criteria.

### A.8.6 AI transparency and explainability
**Status: PARTIAL**

PRISM module provides decision explanation and regulatory context mapping.
Partial coverage of transparency and explainability per A.8.6.

- Evidence: `runtime/prism/`
- Gap: Comprehensive transparency documentation for all AI decisions.

### A.8.7 AI security assessment and controls
**Status: PARTIAL**

Security training engine and compliance security controls exist. Missing:
comprehensive AI-specific security assessment covering adversarial
robustness, model security, and data protection per A.8.7.

- Evidence: `runtime/compliance/security_training/`
- Gap: AI-specific threat coverage (adversarial inputs, model extraction, data poisoning).

### A.8.8 AI privacy and data protection assessment
**Status: PARTIAL**

aku/oku enforces data sovereignty at the protocol level. Privacy and data
protection partial via data classification. Missing: comprehensive privacy
impact assessment and integration with broader data protection frameworks.

- Evidence: `runtime/compliance/aku_oku/`
- Gap: Privacy impact assessment methodology, broader DP framework integration.

---

## A.9 -- Use of AI Systems (7 controls)

### A.9.1 AI system operational procedures
**Status: PARTIAL**

OperationalControlsEngine covers lifecycle stage controls. Incident
management with defined severity levels exists. Missing: formal documented
operational procedures covering startup, shutdown, monitoring, and error
handling per A.9.1.

- Evidence: `runtime/compliance/iso_42001/operational_controls.py`
- Gap: No formal operational procedure documentation.

### A.9.2 AI system monitoring and measurement
**Status: DOCUMENTED**

MonitoringEngine provides documented monitoring methodology with 5
metric categories, per-metric frequency, warning/breach thresholds,
and evaluation outcomes (effective/needs improvement/ineffective).

- Evidence: `runtime/compliance/iso_42001/monitoring.py`
- Evidence: `knowledge/docs/iso42001/clause_9_performance_evaluation.md`

### A.9.3 AI system maintenance and updates
**Status: GAP**

OBEXGATE has a CI pipeline and deployment process but no documented AI
system maintenance procedures per A.9.3 covering updates, patches, and
system change verification.

- Gap: No documented maintenance procedures or patch management.

### A.9.4 AI system change management
**Status: DOCUMENTED**

ChangePlanningEngine (`runtime/compliance/iso_42001/change_planning.py`)
provides documented change planning with approval workflow. OBEXGATE
lifecycle enforces staged changes through gates. Git history and ticket
lifecycle provide change tracking.

- Evidence: `runtime/compliance/iso_42001/change_planning.py`
- Evidence: `context/agents/execution_flow.md` (gated lifecycle)

### A.9.5 AI incident management
**Status: PARTIAL**

OperationalControlsEngine includes incident management with severity
levels (minor/moderate/critical) and status lifecycle (detected through
closed). Missing: formal documented incident response procedure covering
full detection through reporting cycle per A.9.5.

- Evidence: `runtime/compliance/iso_42001/operational_controls.py`
- Evidence: `runtime/compliance/iso_42001/improvement.py` (nonconformity handling)
- Gap: No formal incident response procedure with defined SLAs and escalation paths.

### A.9.6 AI system decommissioning and retirement
**Status: DOCUMENTED**

OperationalControlsEngine provides decommissioning records
(DecommissioningRecord) and controls covering stakeholder notification,
data archival, model retirement, and independent verification.

- Evidence: `runtime/compliance/iso_42001/operational_controls.py`
- Evidence: `knowledge/docs/iso42001/clause_8_operation.md`

### A.9.7 AI system procurement and acquisition
**Status: NOT_APPLICABLE**

OBEXGATE builds all AI components in-house. No external AI system
procurement currently. This control is not applicable to current scope.
Reassess if external AI procurement begins.

---

## A.10 -- Relationships with Third Parties and Customers (8 controls)

### A.10.1 Third-party AI risk assessment
**Status: NOT_APPLICABLE**

No third-party AI systems in OBEXGATE AIMS scope. All AI components are
internally developed. Reassess if third-party integration occurs.

### A.10.2 Third-party AI agreements and contracts
**Status: NOT_APPLICABLE**

No third-party AI provider agreements exist. Internal development model.

### A.10.3 Third-party AI monitoring and oversight
**Status: NOT_APPLICABLE**

No third-party AI providers to monitor. Reassess if external providers
enter scope.

### A.10.4 Third-party AI incident response coordination
**Status: NOT_APPLICABLE**

No third-party AI incident coordination required.

### A.10.5 AI supply chain governance
**Status: NOT_APPLICABLE**

OBEXGATE supply chain is limited to open-source Python dependencies.
Dependency management (requirements.lock) exists but is not AI supply
chain governance per A.10.5.

### A.10.6 Third-party AI audit and compliance verification
**Status: NOT_APPLICABLE**

No third-party AI providers subject to audit. Internal audit capability
is covered under 9.2.

### A.10.7 Customer and stakeholder AI transparency
**Status: PARTIAL**

InDA partnership materials, OBEXGATE product documentation, and
InnerLight OS paper provide customer-facing transparency about AI
governance capabilities. Missing: formal transparency program covering
AI system capabilities, limitations, and impacts for all customer and
stakeholder categories.

- Evidence: `docs/inda/`
- Reference: InnerLight OS paper (DOI 10.5281/zenodo.19483455)
- Gap: No formal customer transparency program.

### A.10.8 AI service level agreements and commitments
**Status: GAP**

OBEXGATE has pricing tiers and commercial structure but no formal AI
service level agreements defining performance, availability, accuracy,
and support commitments.

- Gap: No documented AI SLAs.

---

## Annex A Summary

| Group | Controls | IMPL | DOC | PARTIAL | GAP | N/A |
|-------|----------|------|-----|---------|-----|-----|
| A.5 AI Policies | 5 | 0 | 2 | 2 | 1 | 0 |
| A.6 Internal Organization | 6 | 2 | 1 | 3 | 0 | 0 |
| A.7 Resources for AI Systems | 6 | 0 | 0 | 6 | 0 | 0 |
| A.8 Assessing Impacts | 8 | 0 | 1 | 5 | 2 | 0 |
| A.9 Use of AI Systems | 7 | 0 | 3 | 2 | 1 | 1 |
| A.10 Third Parties/Customers | 8 | 0 | 0 | 1 | 1 | 6 |
| **Total** | **40** | **2** | **7** | **19** | **5** | **7** |

**Overall Annex A status: PARTIAL (not certified).** 2 controls are
IMPLEMENTED (runtime-wired with passing tests). 7 controls are DOCUMENTED
with verifiable artifact paths. 19 controls are PARTIAL -- evidence exists
but gaps remain. 5 controls are GAP with no coverage. 7 controls are
NOT_APPLICABLE (third-party controls for internal-only development).

The 5 remaining GAPs are:
- A.5.3: AI policy review cycle
- A.8.3: AI system inventory and categorization
- A.8.5: AI fairness and bias assessment
- A.9.3: AI system maintenance and updates
- A.10.8: AI service level agreements

These are real gaps requiring dedicated implementation work -- they
cannot be closed by reference to existing artifacts.
