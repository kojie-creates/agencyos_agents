# ISO 42001 Gap Register

Generated: 2026-05-22
Tickets: WQ-UNI-3533

## Summary

| Status | Count | Definition |
|--------|-------|------------|
| IMPLEMENTED | 4 | Runtime-wired, tests pass |
| DOCUMENTED | 26 | Artifact exists, not runtime-wired |
| PARTIAL | 22 | Some coverage, gaps remain |
| GAP | 5 | No coverage |
| NOT_APPLICABLE | 7 | Does not apply to OBEXGATE scope |
| **Total** | **64** | |

Coverage: 91.2% of applicable entries have some evidence (52 of 57).

---

## GAP Controls (5) -- No Coverage

### A.5.3 -- AI policy review and updates
**What ISO requires:** AI policy must be reviewed at planned intervals
and updated as needed per A.5.3.

**Current state:** No formal policy review cycle exists.
ManagementReviewEngine (9.3) provides a mechanism for periodic review,
but policy-specific review scheduling is not implemented.

**Remediation path:** Add policy review scheduling to
ManagementReviewEngine. Define review interval (suggested: 180 days).
Document update history.

**Risk:** Without a review cycle, AI policy may become stale and fail
to address emerging risks or regulatory changes.

### A.8.3 -- AI system categorization and inventory
**What ISO requires:** Documented inventory of AI systems with
categorization by risk, impact, and criticality per A.8.3.

**Current state:** No formal AI system inventory exists. OBEXGATE
is a single-system AIMS, but the standard requires documented
categorization regardless of system count.

**Remediation path:** Create AI system inventory. For OBEXGATE,
this is a single-system inventory with risk/criticality labels.
Seed content from WQ-UNI-004.

**Risk:** Without an inventory, auditors cannot verify that all AI
systems are within AIMS scope.

### A.8.5 -- AI fairness and bias assessment
**What ISO requires:** Documented fairness and bias assessment
methodology with measurement criteria per A.8.5.

**Current state:** OBEXGATE governance framework acknowledges
fairness conceptually (six dimensions of governance) but has no
formal fairness or bias assessment methodology.

**Remediation path:** Define fairness and bias assessment methodology.
Integrate with EVF intake pipeline and impact assessment (8.4).
Define measurement criteria per decision type.

**Risk:** Fairness is a core regulatory concern (EU AI Act, FTC).
Absence of documented methodology is a significant audit gap.

### A.9.3 -- AI system maintenance and updates
**What ISO requires:** Documented maintenance procedures covering
updates, patches, and system change verification per A.9.3.

**Current state:** OBEXGATE has CI pipeline and deployment process
but no formal AI system maintenance procedures. Software updates are
performed organically through the development lifecycle.

**Remediation path:** Document maintenance procedures. Define update
deployment workflow, patch management policy, and change verification
process. Integrate with change planning (6.3).

**Risk:** Undocumented maintenance procedures reduce audit confidence
in operational controls over the AIMS.

### A.10.8 -- AI service level agreements and commitments
**What ISO requires:** Documented AI service level agreements defining
performance, availability, accuracy, and support commitments per
A.10.8.

**Current state:** OBEXGATE has pricing tiers and commercial structure
but no formal AI SLAs. Performance and availability commitments are
not documented.

**Remediation path:** Define AI SLA framework. Integrate with pricing
tiers and deployment topology options. Specify performance metrics,
availability targets, accuracy commitments, and support response times.

**Risk:** Absence of SLAs limits commercial readiness and prevents
auditor verification of service commitments.

---

## PARTIAL Controls (22)

The following controls have some evidence but incomplete coverage.
Each entry lists what exists and what is missing.

### A.5.4 -- Communication of AI policies
- Exists: CommunicationEngine provides AIMS communication infrastructure (7.4)
- Missing: AI-policy-specific communication plan with distribution evidence

### A.5.5 -- AI policy compliance monitoring
- Exists: ControlViolationWriter detects policy violations; MonitoringEngine provides metrics
- Missing: Formal compliance monitoring methodology with documented reporting cadence

### A.6.4 -- AI communication protocols
- Exists: CommunicationEngine with 5 communication types
- Missing: Formal AI-specific internal communication protocols defining escalation paths

### A.6.5 -- AI documentation and record management
- Exists: DocumentInfoEngine with status lifecycle and retention periods; git-versioned governance docs
- Missing: Formal record management procedure with AIMS-specific retention schedules

### A.6.6 -- AI resource allocation and management
- Exists: ResourcesEngine with 5 resource categories and allocation tracking
- Missing: Formal AIMS resource allocation process with periodic adequacy review

### A.7.1 -- AI system resource identification
- Exists: ResourcesEngine covers resource categories
- Missing: Lifecycle-scoped resource identification (design through operation)

### A.7.2 -- AI human resource management
- Exists: PersonnelCompetenceEngine covers competence requirements
- Missing: Personnel selection criteria, performance evaluation, succession planning

### A.7.3 -- AI infrastructure and environment
- Exists: Supabase + Fly + Vercel deployment topology documented
- Missing: Formal AIMS infrastructure management documentation

### A.7.4 -- AI system development and deployment environment
- Exists: Git worktrees, CI pipeline, lifecycle runner, deployment targets
- Missing: Formal dev/test/prod environment management per AIMS requirements

### A.7.5 -- AI data management
- Exists: aku/oku data sovereignty enforcement; data classification
- Missing: Data quality, provenance, lineage, and full lifecycle management

### A.7.6 -- AI tooling and framework management
- Exists: Locked dependencies (requirements.lock); model-agnostic architecture
- Missing: Tool selection criteria, version management procedure, obsolescence planning

### A.8.2 -- AI risk assessment methodology
- Exists: RiskAssessmentEngine with likelihood x impact matrix; risk methodology doc
- Missing: Periodic methodology review cycle; documented stakeholder approval

### A.8.4 -- AI system documentation and specification
- Exists: LifecycleDocumentationEngine covering specification, design, operation docs
- Missing: Full lifecycle documentation for all in-scope AI systems

### A.8.6 -- AI transparency and explainability
- Exists: PRISM module providing decision explanation and regulatory context mapping
- Missing: Comprehensive transparency documentation for all AI system decisions

### A.8.7 -- AI security assessment and controls
- Exists: Security training engine; compliance security controls
- Missing: AI-specific threat coverage (adversarial inputs, model extraction, data poisoning)

### A.8.8 -- AI privacy and data protection assessment
- Exists: aku/oku data sovereignty enforcement; data classification
- Missing: Comprehensive privacy impact assessment; broader DP framework integration

### A.9.1 -- AI system operational procedures
- Exists: OperationalControlsEngine with lifecycle stage controls
- Missing: Formal documented operational procedures (startup, shutdown, monitoring, error handling)

### A.9.5 -- AI incident management
- Exists: OperationalControlsEngine incident severity/status lifecycle; ImprovementEngine nonconformity handling
- Missing: Formal incident response procedure with defined SLAs and escalation paths

### A.10.7 -- Customer and stakeholder AI transparency
- Exists: InDA partnership materials; InnerLight OS paper; OBEXGATE product docs
- Missing: Formal customer transparency program for all customer/stakeholder categories

### 6.1 -- Actions to address risks and opportunities
- Exists: RiskAssessmentEngine with OrgRiskAndOpportunity tracking; risk acceptance criteria
- Missing: Full organizational risk/opportunity integration; opportunity identification methodology

### 8.2 -- AI risk assessment
- Exists: RiskAssessmentEngine with risk register; UCL traceability
- Missing: Periodic reassessment cycle automation; documented risk acceptance signoff

### 8.3 -- AI risk treatment
- Exists: RiskAssessmentEngine treatment plan support; risk acceptance criteria
- Missing: Residual risk evaluation; treatment effectiveness monitoring; treatment option comparison

---

## NOT_APPLICABLE Controls (7)

These controls do not apply to OBEXGATE's current scope and development model.

| Control | Title | Rationale |
|---------|-------|-----------|
| A.9.7 | AI system procurement and acquisition | All AI components built in-house |
| A.10.1 | Third-party AI risk assessment | No third-party AI systems |
| A.10.2 | Third-party AI agreements | No third-party AI providers |
| A.10.3 | Third-party AI monitoring | No third-party AI to monitor |
| A.10.4 | Third-party incident response | No third-party AI providers |
| A.10.5 | AI supply chain governance | Open-source deps only; not AI supply chain |
| A.10.6 | Third-party audit verification | No third-party AI providers |

Reassess all NOT_APPLICABLE classifications if external AI procurement
or third-party AI integration begins.
