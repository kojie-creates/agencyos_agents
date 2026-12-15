"""ISO/IEC 42001:2023 requirement matrix and applicability register.

Canonical scope-lock for all ISO 42001 coverage claims. Every clause and
control is classified with a status, evidence path, owner, applicability
rationale, and claim guardrail. No certification claim may be made unless
this register supports it.

WQ-UNI-3524 -- single source of truth for ISO 42001 coverage.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field


class ClauseStatus(enum.Enum):
    IMPLEMENTED = "implemented"           # runtime-wired, tests pass
    DOCUMENTED = "documented"             # artifact exists, not runtime-wired
    RUNTIME_WIRED = "runtime_wired"       # code enforces at runtime, not just doc
    PARTIAL = "partial"                   # some coverage exists, gaps remain
    GAP = "gap"                           # no coverage whatsoever
    NOT_APPLICABLE = "not_applicable"     # does not apply to OBEXGATE scope


@dataclass(frozen=True)
class ClauseEntry:
    """One ISO 42001 clause or control with its coverage status."""

    clause_id: str
    title: str
    status: ClauseStatus
    evidence_path: str | None
    owner: str
    applicability_rationale: str
    claim_guardrail: str
    notes: str = ""


def _build_register() -> list[ClauseEntry]:
    """Build the canonical ISO 42001 requirement register.

    Every entry must have an honest status. IMPLEMENTED requires runtime-wired
    code with passing tests. DOCUMENTED requires a verifiable artifact path.
    GAP entries include a remediation hint in notes -- never a child ticket.
    """
    return [
        # ------------------------------------------------------------------
        # Clause 4 -- Context of the Organization
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="4.1",
            title="Understanding the organization and its context",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_4_context_of_organization.md",
            owner="product_steward",
            applicability_rationale=(
                "OBEXGATE operates as a governance enforcement system; its "
                "organizational context (regulated entities, Indigenous data "
                "authorities, enterprise tenants) must be formally documented "
                "per 4.1."
            ),
            claim_guardrail=(
                "Do not claim 4.1 coverage without a documented context analysis "
                "naming external/Internal issues relevant to AIMS scope."
            ),
            notes="WQ-UNI-3525: Formal context-of-organization document created covering external/internal issues, interested parties, AIMS scope, and AIMS processes.",
        ),
        ClauseEntry(
            clause_id="4.2",
            title="Understanding the needs and expectations of interested parties",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_4_context_of_organization.md",
            owner="product_steward",
            applicability_rationale=(
                "OBEXGATE serves multiple interested parties: regulated entities, "
                "Indigenous data authorities (InDA), enterprise tenants, and "
                "end-users subject to AI decisions. Stakeholder mapping exists "
                "but is not formalized per 4.2 requirements."
            ),
            claim_guardrail=(
                "Do not claim 4.2 coverage without a formal interested-party "
                "register mapping needs/expectations to AIMS scope."
            ),
            notes="WQ-UNI-3525: Interested-party register created with 7 parties mapped to needs, expectations, and OBEXGATE response.",
        ),
        ClauseEntry(
            clause_id="4.3",
            title="Determining the scope of the AI management system",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_4_context_of_organization.md",
            owner="product_steward",
            applicability_rationale=(
                "AIMS scope boundaries are implicit in OBEXGATE architecture "
                "(six dimensions of governance, Witness tetrad) but not formally "
                "declared per 4.3 requirements."
            ),
            claim_guardrail=(
                "Do not claim 4.3 without a formal AIMS scope statement "
                "documenting boundaries, interfaces, and exclusions."
            ),
            notes="WQ-UNI-3525: AIMS scope statement created with in-scope/out-of-scope boundaries, interfaces table, and explicit exclusions.",
        ),
        ClauseEntry(
            clause_id="4.4",
            title="AI management system",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_4_context_of_organization.md",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE has an ISO 42001 scoped engine with sub-engines for "
                "risk, competence, and lifecycle documentation. The AIMS is "
                "partially established but not fully documented per 4.4."
            ),
            claim_guardrail=(
                "Do not claim a fully established AIMS. Current scope is "
                "scoped/partial with three sub-engines, not a complete AIMS."
            ),
            notes="WQ-UNI-3525: AIMS processes (6), interactions (4-stage pipeline), and current status documented. Claim guardrail preserved -- still scoped/partial, not fully operational.",
        ),
        # ------------------------------------------------------------------
        # Clause 5 -- Leadership
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="5.1",
            title="Leadership and commitment",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_5_leadership_and_policy.md",
            owner="product_steward",
            applicability_rationale=(
                "Top management commitment to the AIMS must be demonstrable. "
                "OBEXGATE governance model (Product Steward as authority) maps "
                "conceptually but no formal leadership commitment evidence exists."
            ),
            claim_guardrail=(
                "Do not claim 5.1 without documented top management commitment "
                "to AIMS policy, objectives, and continual improvement."
            ),
            notes="WQ-UNI-3526: Leadership commitment statement created with 7 evidence areas, resource allocation table, and continual improvement mechanism.",
        ),
        ClauseEntry(
            clause_id="5.2",
            title="AI policy",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_5_leadership_and_policy.md",
            owner="product_steward",
            applicability_rationale=(
                "OBEXGATE enforces AI policy at runtime but does not have a "
                "documented organizational AI policy per 5.2. Enforcement "
                "exists; policy documentation does not."
            ),
            claim_guardrail=(
                "Do not claim 5.2 without a documented, approved, and "
                "communicated organizational AI policy."
            ),
            notes="WQ-UNI-3526: AI policy created with 6 objectives, scope statement, ownership table, review triggers. Binds owners to evidence, not aspirational.",
        ),
        ClauseEntry(
            clause_id="5.3",
            title="Roles, responsibilities and authorities",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_5_leadership_and_policy.md",
            owner="architect",
            applicability_rationale=(
                "OBEXGATE has a defined role architecture (Product Steward, "
                "Architect, Engineering, QA, Truth Keeper) with documented "
                "responsibilities. AIMS-specific role assignments are implicit, "
                "not explicit per 5.3."
            ),
            claim_guardrail=(
                "Do not claim 5.3 without explicit AIMS role assignments "
                "documented and communicated across the organization."
            ),
            notes="WQ-UNI-3526: 6 AIMS roles mapped to responsibilities, authorities, and evidence. Authority principles (5) and decision matrix (6 types) documented.",
        ),
        # ------------------------------------------------------------------
        # Clause 6 -- Planning
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="6.1",
            title="Actions to address risks and opportunities",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/risk_assessment.py",
            owner="engineering",
            applicability_rationale=(
                "RiskAssessmentEngine exists with risk register and treatment "
                "plan support. Covers AI-specific risk identification but does "
                "not yet integrate organizational risks and opportunities per "
                "6.1 full scope. Artifacts at context/artifacts/iso42001/ "
                "provide methodology and register scaffolding."
            ),
            claim_guardrail=(
                "Do not claim full 6.1 coverage. Risk assessment covers AI "
                "risks only; organizational risks and opportunities not "
                "integrated. Missing: risk acceptance criteria, opportunity "
                "identification, and planning integration."
            ),
            notes="WQ-UNI-3527: OrgRiskAndOpportunity tracking added; RiskAcceptanceCriteria for all 5 levels; identify_organizational_risk(), identify_opportunity(), define_acceptance_criteria() methods added.",
        ),
        ClauseEntry(
            clause_id="6.2",
            title="AI objectives and planning to achieve them",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/ai_objectives.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE has no documented AI objectives with measurable "
                "targets, resource allocation, timelines, or responsibility "
                "assignments per 6.2."
            ),
            claim_guardrail=(
                "Do not claim 6.2 without documented, measurable AI objectives "
                "with assigned responsibilities, resources, timelines, and "
                "evaluation methods."
            ),
            notes="WQ-UNI-3527: AIObjectivesEngine with 6 objectives defined; measurable targets, responsible roles, resource requirements, timelines, evaluation methods.",
        ),
        # ------------------------------------------------------------------
        # Clause 6.3 -- Planning of changes (added WQ-UNI-3527)
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="6.3",
            title="Planning of changes",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/change_planning.py",
            owner="engineering",
            applicability_rationale=(
                "When changes to the AIMS are necessary, they must be carried "
                "out in a planned manner per 6.3. OBEXGATE now has a change "
                "planning engine with approval workflow and impact assessment "
                "linkage."
            ),
            claim_guardrail=(
                "Do not claim full 6.3 without demonstrated change planning "
                "for all AIMS-affecting modifications."
            ),
            notes="WQ-UNI-3527: ChangePlanningEngine with approval workflow; link_impact_assessment() bridges to 8.4.",
        ),
        # ------------------------------------------------------------------
        # Clause 7 -- Support
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="7.1",
            title="Resources",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/resources.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE determines and provides resources for the AIMS "
                "implicitly through development. No formal resource "
                "determination process or documented resource allocation "
                "per 7.1 exists."
            ),
            claim_guardrail=(
                "Do not claim 7.1 without documented resource determination "
                "process and evidence of resource provision for AIMS."
            ),
            notes="WQ-UNI-3528: ResourcesEngine with resource register, allocation tracking, adequacy checking; 5 resource categories documented.",
        ),
        ClauseEntry(
            clause_id="7.2",
            title="Competence",
            status=ClauseStatus.IMPLEMENTED,
            evidence_path="runtime/compliance/iso_42001/personnel_competence.py",
            owner="engineering",
            applicability_rationale=(
                "PersonnelCompetenceEngine enforces competency requirements "
                "at runtime with CompetencyMatrix, training curriculum, and "
                "competency verification. Tests pass. Covers AI-specific "
                "competence determination and gap remediation."
            ),
            claim_guardrail=(
                "Competence engine is runtime-wired. Do not claim certifier "
                "readiness -- external audit of competency records is a "
                "separate gate."
            ),
            notes="",
        ),
        ClauseEntry(
            clause_id="7.3",
            title="Awareness",
            status=ClauseStatus.IMPLEMENTED,
            evidence_path="runtime/compliance/iso_42001/personnel_competence.py",
            owner="engineering",
            applicability_rationale=(
                "PersonnelCompetenceEngine includes awareness functions "
                "(AwarenessComms, awareness verification). Tests pass. "
                "Covers AI policy awareness, contribution to AIMS "
                "effectiveness, and implications of nonconformity."
            ),
            claim_guardrail=(
                "Awareness functions are runtime-wired. Do not claim "
                "organization-wide awareness without evidence of "
                "communication delivery to all relevant persons."
            ),
            notes="",
        ),
        ClauseEntry(
            clause_id="7.4",
            title="Communication",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/communication.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE must determine internal and external communications "
                "relevant to the AIMS: what, when, with whom, and how. No "
                "formal communication process exists per 7.4."
            ),
            claim_guardrail=(
                "Do not claim 7.4 without a documented AIMS communication "
                "process specifying what, when, with whom, and how."
            ),
            notes="WQ-UNI-3528: CommunicationEngine with 5 communication types; what/when/whom/how fields; delivery tracking and acknowledgment.",
        ),
        ClauseEntry(
            clause_id="7.5",
            title="Documented information",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/documented_info.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE maintains documented governance information "
                "(schemas, execution flow, agent roles, handoff contracts). "
                "ISO 42001 specifically requires documented information "
                "mandated by the standard + that determined necessary for "
                "AIMS effectiveness. Format and control requirements "
                "(creation, update, control) are partially met."
            ),
            claim_guardrail=(
                "Do not claim 7.5 without formal document control procedures "
                "covering creation, update, review, approval, distribution, "
                "and retention of AIMS documentation."
            ),
            notes="WQ-UNI-3528: DocumentInfoEngine with 6 document types, status lifecycle, retention periods, review tracking.",
        ),
        # ------------------------------------------------------------------
        # Clause 8 -- Operation
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="8.1",
            title="Operational planning and control",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/operational_controls.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE now has an OperationalControlsEngine covering all "
                "five AI lifecycle stages (design, development, deployment, "
                "operation, decommissioning) with process criteria, incident "
                "management, and decommissioning controls per 8.1."
            ),
            claim_guardrail=(
                "Do not claim full 8.1 without demonstrated operational "
                "control execution across all lifecycle stages. Current "
                "status is documented, not runtime-wired."
            ),
            notes="WQ-UNI-3529: OperationalControlsEngine with 5 lifecycle stages; incident management and decommissioning records.",
        ),
        ClauseEntry(
            clause_id="8.2",
            title="AI risk assessment",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/risk_assessment.py",
            owner="engineering",
            applicability_rationale=(
                "RiskAssessmentEngine performs AI-specific risk assessment. "
                "Covers risk identification and register but does not fully "
                "implement periodic reassessment, risk criteria review, or "
                "documented risk acceptance per 8.2 full scope."
            ),
            claim_guardrail=(
                "Do not claim full 8.2. Risk assessment is scoped to AI "
                "risks with defined methodology but lacks periodic review "
                "cycle and risk-acceptance documentation."
            ),
            notes="Add periodic reassessment cycle; formalize risk acceptance criteria and documentation.",
        ),
        ClauseEntry(
            clause_id="8.3",
            title="AI risk treatment",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/risk_assessment.py",
            owner="engineering",
            applicability_rationale=(
                "RiskAssessmentEngine includes treatment plan support. "
                "Artifact at context/artifacts/iso42001/6.1_risk_treatment_plan.md "
                "provides documentation scaffolding. Does not yet implement "
                "full treatment option selection, residual risk evaluation, "
                "or treatment effectiveness monitoring."
            ),
            claim_guardrail=(
                "Do not claim full 8.3. Treatment plan exists as scaffold; "
                "missing: residual risk evaluation, treatment effectiveness "
                "monitoring, and treatment option comparison."
            ),
            notes="Complete treatment plan with residual risk evaluation and effectiveness monitoring loop.",
        ),
        ClauseEntry(
            clause_id="8.4",
            title="AI system impact assessment",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/impact_assessment.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE assesses governance impact through EVF but has no "
                "formal AI system impact assessment process per 8.4: "
                "assessing potential consequences of AI systems on "
                "individuals, groups, and society before deployment and "
                "after significant changes."
            ),
            claim_guardrail=(
                "Do not claim 8.4 without documented impact assessment "
                "methodology covering pre-deployment and post-change "
                "assessment of AI system consequences."
            ),
            notes="WQ-UNI-3527: ImpactAssessmentEngine with 5 impact levels; individual/group/societal assessment; change linkage via link_to_change().",
        ),
        # ------------------------------------------------------------------
        # Clause 9 -- Performance Evaluation
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="9.1",
            title="Monitoring, measurement, analysis and evaluation",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/monitoring.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE now has a MonitoringEngine covering what is "
                "monitored, methods (automated/manual/hybrid), timing "
                "(per-metric frequency), and evaluation criteria "
                "(warning/breach thresholds with automated outcomes) "
                "per 9.1."
            ),
            claim_guardrail=(
                "Do not claim 9.1 without demonstrated monitoring data "
                "and evaluation records over at least one full measurement "
                "cycle. Current status is documented, not runtime-wired."
            ),
            notes="WQ-UNI-3530: MonitoringEngine with 5 metric categories; threshold-based evaluation; breach detection.",
        ),
        ClauseEntry(
            clause_id="9.2",
            title="Internal audit",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/internal_audit.py",
            owner="product_steward",
            applicability_rationale=(
                "OBEXGATE now has an InternalAuditEngine providing a "
                "documented internal audit program with defined intervals, "
                "criteria, scope, auditor independence, finding lifecycle, "
                "and management reporting per 9.2. QA Tester and Truth "
                "Keeper roles provide organizational separation from "
                "Engineering."
            ),
            claim_guardrail=(
                "Do not claim 9.2 without at least one completed audit "
                "cycle with documented findings and management reporting. "
                "Current status is documented, not operationally proven."
            ),
            notes="WQ-UNI-3530: InternalAuditEngine with audit programs, findings (3 severities), and resolution lifecycle.",
        ),
        ClauseEntry(
            clause_id="9.3",
            title="Management review",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/management_review.py",
            owner="product_steward",
            applicability_rationale=(
                "OBEXGATE now has a ManagementReviewEngine providing a "
                "documented management review process at planned intervals "
                "covering suitability, adequacy, and effectiveness of the "
                "AIMS with 9 defined review inputs, 5 decision types, and "
                "documented assessments per 9.3."
            ),
            claim_guardrail=(
                "Do not claim 9.3 without at least one completed management "
                "review cycle with documented inputs, decisions, and "
                "suitability/adequacy/effectiveness assessments. Current "
                "status is documented, not operationally proven."
            ),
            notes="WQ-UNI-3530: ManagementReviewEngine with 9 review inputs, 5 decision types, suitability/adequacy/effectiveness assessments.",
        ),
        # ------------------------------------------------------------------
        # Clause 10 -- Improvement
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="10.1",
            title="Continual improvement",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/improvement.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE now has a documented ImprovementEngine providing a "
                "continual improvement process with a 5-step lifecycle "
                "(identify -> select -> implement -> measure -> sustain), "
                "improvement source mapping (audit findings, management "
                "review, metrics, feedback, nonconformity analysis, risk "
                "review), and evidence reference tracking per 10.1."
            ),
            claim_guardrail=(
                "Do not claim 10.1 without demonstrated improvement cycles "
                "showing sustained AIMS suitability, adequacy, and "
                "effectiveness over time. Current status is documented, "
                "not operationally proven."
            ),
            notes="WQ-UNI-3531: ImprovementEngine with 5-step improvement lifecycle, 6 source categories, and evidence tracking.",
        ),
        ClauseEntry(
            clause_id="10.2",
            title="Nonconformity and corrective action",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/improvement.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE now has a documented nonconformity and corrective "
                "action process through the ImprovementEngine providing a "
                "6-step lifecycle (detect -> evaluate -> define corrective "
                "action -> implement -> review effectiveness -> update "
                "risks/opportunities), severity classification (minor/major/"
                "critical with response timelines), and evidence reference "
                "attachment per 10.2(a)-(e)."
            ),
            claim_guardrail=(
                "Do not claim full 10.2. Documented engine exists with full "
                "corrective-action lifecycle. Missing: demonstrated "
                "corrective-action cycles with verified effectiveness "
                "records. Current status is documented, not operationally "
                "proven."
            ),
            notes="WQ-UNI-3531: NonconformityRecord with full 10.2(a)-(e) lifecycle, 3 severity levels, risk/opportunity update bridge to 6.1.",
        ),
        # ==================================================================
        # Annex A -- AI Controls
        # ==================================================================
        # A.5 -- AI policies (5 controls)
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="A.5.1",
            title="AI policy documentation and approval",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_5_leadership_and_policy.md",
            owner="product_steward",
            applicability_rationale=(
                "OBEXGATE AI policy is documented in clause 5.2 with six "
                "objectives, scope, ownership, and review triggers. The "
                "Product Steward serves as policy approval authority. "
                "AIObjectivesEngine codifies policy objectives."
            ),
            claim_guardrail="Do not claim A.5.1 without an approved, communicated AI policy document with documented approval evidence.",
            notes="WQ-UNI-3532: Clause 5.2 AI policy doc + AIObjectivesEngine provide documented policy. Approval evidence is implicit in Product Steward authority.",
        ),
        ClauseEntry(
            clause_id="A.5.2",
            title="AI policy alignment with organizational objectives",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_5_leadership_and_policy.md",
            owner="product_steward",
            applicability_rationale=(
                "Six AI objectives in AIObjectivesEngine align AI policy "
                "with organizational purpose: enforcement integrity, evidence "
                "immutability, coverage honesty, process compliance, security "
                "posture, and stakeholder trust. OBEXGATE mission and "
                "competitive moat provide strategic direction context."
            ),
            claim_guardrail="Do not claim A.5.2 without documented alignment between each AI policy objective and organizational strategic direction.",
            notes="WQ-UNI-3532: AI objectives mapped to org purpose via six dimensions framework.",
        ),
        ClauseEntry(
            clause_id="A.5.3",
            title="AI policy review and updates",
            status=ClauseStatus.GAP,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale="AI policy must be reviewed at planned intervals and updated as needed. No formal policy review cycle exists. ManagementReviewEngine (9.3) provides a mechanism but policy-specific review scheduling is not yet implemented.",
            claim_guardrail="Do not claim A.5.3 without documented policy review cycle and update history.",
            notes="Establish AI policy review interval and update procedure. ManagementReviewEngine could host the scheduling.",
        ),
        ClauseEntry(
            clause_id="A.5.4",
            title="Communication of AI policies",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/communication.py",
            owner="product_steward",
            applicability_rationale=(
                "CommunicationEngine provides AIMS communication infrastructure "
                "(7.4) covering what/when/whom/how. AI-policy-specific "
                "communication documentation is implicit -- the engine can carry "
                "policy communications but no dedicated policy communication "
                "plan with distribution evidence exists per A.5.4."
            ),
            claim_guardrail="Do not claim A.5.4 without documented policy communication plan and evidence of distribution.",
            notes="WQ-UNI-3532: CommunicationEngine provides infrastructure; need explicit policy communication plan.",
        ),
        ClauseEntry(
            clause_id="A.5.5",
            title="AI policy compliance monitoring",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/engine.py",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE compliance engine can detect policy violations "
                "at runtime. MonitoringEngine provides metric tracking with "
                "warning/breach thresholds. Missing: formal compliance "
                "monitoring methodology linking specific policy requirements "
                "to monitoring metrics with documented reporting cadence."
            ),
            claim_guardrail="Do not claim A.5.5 without documented policy compliance monitoring process and metrics.",
            notes="WQ-UNI-3532: Engine detection + monitoring exist; need formal methodology doc.",
        ),
        # A.6 -- Internal organization (6 controls)
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="A.6.1",
            title="AI roles, responsibilities, and authorities",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="knowledge/docs/iso42001/clause_5_leadership_and_policy.md",
            owner="architect",
            applicability_rationale=(
                "Six AIMS roles are documented in clause 5.3 with mapped "
                "responsibilities, authorities, and evidence references. "
                "Authority principles (5) and decision matrix (6 types) "
                "are documented. OBEXGATE lifecycle roles provide "
                "organizational separation."
            ),
            claim_guardrail="Do not claim A.6.1 without explicit AIMS role assignments with documented responsibilities and authorities.",
            notes="WQ-UNI-3532: Clause 5.3 provides 6 AIMS roles with responsibilities, authorities, and decision matrix.",
        ),
        ClauseEntry(
            clause_id="A.6.2",
            title="AI competency requirements",
            status=ClauseStatus.IMPLEMENTED,
            evidence_path="runtime/compliance/iso_42001/personnel_competence.py",
            owner="engineering",
            applicability_rationale=(
                "PersonnelCompetenceEngine defines and enforces competency "
                "requirements for personnel affecting AI performance. "
                "Competency matrix, gap analysis, and training curriculum "
                "are runtime-wired with passing tests."
            ),
            claim_guardrail="Competency engine is runtime-wired. Do not claim certifier readiness without external audit.",
            notes="",
        ),
        ClauseEntry(
            clause_id="A.6.3",
            title="AI awareness and training program",
            status=ClauseStatus.IMPLEMENTED,
            evidence_path="runtime/compliance/iso_42001/personnel_competence.py",
            owner="engineering",
            applicability_rationale=(
                "PersonnelCompetenceEngine includes awareness communications "
                "and training curriculum. Coverage includes AI policy "
                "awareness, AIMS contribution, and nonconformity implications."
            ),
            claim_guardrail="Awareness/training engine is runtime-wired. Delivery evidence to all relevant persons is a separate gate.",
            notes="",
        ),
        ClauseEntry(
            clause_id="A.6.4",
            title="AI communication protocols",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/communication.py",
            owner="product_steward",
            applicability_rationale=(
                "CommunicationEngine provides AIMS communication infrastructure "
                "with 5 communication types and what/when/whom/how fields. "
                "Missing: formal AI-specific internal communication protocols "
                "defining escalation paths, reporting channels, and decision "
                "communication procedures per A.6.4."
            ),
            claim_guardrail="Do not claim A.6.4 without documented AI communication protocols and channels.",
            notes="WQ-UNI-3532: CommunicationEngine infrastructure exists; need formal protocol documentation.",
        ),
        ClauseEntry(
            clause_id="A.6.5",
            title="AI documentation and record management",
            status=ClauseStatus.PARTIAL,
            evidence_path="context/governance/",
            owner="architect",
            applicability_rationale=(
                "OBEXGATE maintains governance documentation with version "
                "control via git. Handoff packets, design docs, and evidence "
                "are preserved. Missing: formal record management procedure "
                "per A.6.5 with retention schedules and disposal rules."
            ),
            claim_guardrail="Do not claim A.6.5 without documented record management procedure including retention and disposal.",
            notes="Formalize record management; define retention schedules for AIMS documentation.",
        ),
        ClauseEntry(
            clause_id="A.6.6",
            title="AI resource allocation and management",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/resources.py",
            owner="engineering",
            applicability_rationale=(
                "ResourcesEngine provides resource register with allocation "
                "tracking and adequacy checking across 5 resource categories. "
                "Missing: formal AIMS resource allocation process with periodic "
                "adequacy review and documented allocation decisions per A.6.6."
            ),
            claim_guardrail="Do not claim A.6.6 without documented resource allocation process and periodic resource review.",
            notes="WQ-UNI-3532: ResourcesEngine exists; need formal allocation process and periodic review.",
        ),
        # A.7 -- Resources for AI systems (6 controls)
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="A.7.1",
            title="AI system resource identification",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/resources.py",
            owner="engineering",
            applicability_rationale=(
                "ResourcesEngine covers 5 resource categories with allocation "
                "tracking. Missing: formal identification of resources needed "
                "across the full AI system lifecycle (design, development, "
                "deployment, operation) per A.7.1."
            ),
            claim_guardrail="Do not claim A.7.1 without documented identification of resources needed across the AI system lifecycle.",
            notes="WQ-UNI-3532: ResourcesEngine provides base; need lifecycle-scoped resource identification.",
        ),
        ClauseEntry(
            clause_id="A.7.2",
            title="AI human resource management",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/personnel_competence.py",
            owner="engineering",
            applicability_rationale=(
                "Competence engine covers personnel competence requirements. "
                "Missing: full human resource management including selection, "
                "performance evaluation, and succession planning for AIMS roles."
            ),
            claim_guardrail="Do not claim A.7.2 without personnel selection, evaluation, and planning processes for AIMS roles.",
            notes="Extend personnel competence to cover selection criteria and performance evaluation for AIMS roles.",
        ),
        ClauseEntry(
            clause_id="A.7.3",
            title="AI infrastructure and environment",
            status=ClauseStatus.PARTIAL,
            evidence_path="dashboard/",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE runs on Supabase + Fly + Vercel with documented "
                "deployment topology. Infrastructure exists but is not "
                "formally managed as AIMS infrastructure per A.7.3."
            ),
            claim_guardrail="Do not claim A.7.3 without documented infrastructure management aligned to AIMS requirements.",
            notes="Document AIMS infrastructure: compute, storage, networking, and environment management.",
        ),
        ClauseEntry(
            clause_id="A.7.4",
            title="AI system development and deployment environment",
            status=ClauseStatus.PARTIAL,
            evidence_path="dashboard/",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE has a development pipeline (git worktrees, CI, "
                "lifecycle runner) and deployment targets (Fly, Vercel). Not "
                "formally documented as AIMS-controlled environments per A.7.4."
            ),
            claim_guardrail="Do not claim A.7.4 without documented environment management for development, testing, and production.",
            notes="Document AIMS development, testing, and production environment controls.",
        ),
        ClauseEntry(
            clause_id="A.7.5",
            title="AI data management",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/aku_oku/",
            owner="engineering",
            applicability_rationale=(
                "aku/oku provides Indigenous data sovereignty enforcement at "
                "the protocol level. Data classification and access controls "
                "exist. Missing: comprehensive data management per A.7.5 "
                "covering data quality, provenance, lineage, and lifecycle."
            ),
            claim_guardrail=(
                "Do not claim A.7.5 without comprehensive data management "
                "covering quality, provenance, lineage, and lifecycle for "
                "all AI system data."
            ),
            notes="Extend data management to cover quality, provenance, lineage, and full data lifecycle.",
        ),
        ClauseEntry(
            clause_id="A.7.6",
            title="AI tooling and framework management",
            status=ClauseStatus.PARTIAL,
            evidence_path="requirements.lock",
            owner="engineering",
            applicability_rationale=(
                "OBEXGATE dependencies are locked (requirements.lock, "
                "requirements-win.lock). Model-agnostic architecture "
                "documented. Missing: formal tool/framework selection "
                "criteria, version management procedure, and obsolescence "
                "planning per A.7.6."
            ),
            claim_guardrail="Do not claim A.7.6 without documented tool/framework selection criteria and lifecycle management.",
            notes="Document tool/framework selection criteria, version management, and obsolescence planning.",
        ),
        # A.8 -- Assessing impacts of AI systems (8 controls)
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="A.8.1",
            title="AI system impact assessment process",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/impact_assessment.py",
            owner="engineering",
            applicability_rationale=(
                "ImpactAssessmentEngine provides a documented impact "
                "assessment process with 5 impact levels (negligible through "
                "severe), individual/group/societal assessment dimensions, "
                "pre-deployment and post-change triggers, and change linkage "
                "via link_to_change() bridging 6.3 and 8.4 per A.8.1."
            ),
            claim_guardrail="Do not claim A.8.1 without a documented AI system impact assessment process with demonstrated execution records.",
            notes="WQ-UNI-3532: ImpactAssessmentEngine from WQ-UNI-3527 provides documented process.",
        ),
        ClauseEntry(
            clause_id="A.8.2",
            title="AI risk assessment methodology",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/risk_assessment.py",
            owner="engineering",
            applicability_rationale=(
                "RiskAssessmentEngine implements an AI risk assessment "
                "methodology. Artifact at context/artifacts/iso42001/"
                "ai_risk_methodology.md documents the approach. Missing: "
                "periodic methodology review and stakeholder sign-off."
            ),
            claim_guardrail="Do not claim A.8.2 without periodic methodology review cycle and documented stakeholder approval.",
            notes="Add methodology review cycle; obtain and document stakeholder approval of risk methodology.",
        ),
        ClauseEntry(
            clause_id="A.8.3",
            title="AI system categorization and inventory",
            status=ClauseStatus.GAP,
            evidence_path=None,
            owner="engineering",
            applicability_rationale="OBEXGATE has no formal AI system inventory or categorization scheme per A.8.3. Model inventory ticket exists (WQ-UNI-004) but was never completed.",
            claim_guardrail="Do not claim A.8.3 without a documented AI system inventory with categorization by risk, impact, and criticality.",
            notes="Create AI system inventory with categorization scheme; WQ-UNI-004 work items provide seed content.",
        ),
        ClauseEntry(
            clause_id="A.8.4",
            title="AI system documentation and specification",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/lifecycle_documentation.py",
            owner="engineering",
            applicability_rationale=(
                "LifecycleDocumentationEngine provides AI system "
                "documentation support covering specification, design, "
                "and operational documentation. Missing: full lifecycle "
                "documentation for all AI systems in scope."
            ),
            claim_guardrail="Do not claim A.8.4 without lifecycle documentation coverage for all in-scope AI systems.",
            notes="Extend lifecycle documentation to cover all in-scope AI systems; close documentation gaps.",
        ),
        ClauseEntry(
            clause_id="A.8.5",
            title="AI fairness and bias assessment",
            status=ClauseStatus.GAP,
            evidence_path=None,
            owner="engineering",
            applicability_rationale="OBEXGATE governance framework acknowledges fairness but has no formal fairness or bias assessment methodology per A.8.5.",
            claim_guardrail="Do not claim A.8.5 without documented fairness and bias assessment methodology with measurement criteria.",
            notes="Define fairness and bias assessment methodology; integrate with EVF intake and risk assessment.",
        ),
        ClauseEntry(
            clause_id="A.8.6",
            title="AI transparency and explainability",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/prism/",
            owner="engineering",
            applicability_rationale=(
                "PRISM module provides decision explanation and regulatory "
                "context mapping. Partial coverage of transparency and "
                "explainability per A.8.6. Missing: comprehensive "
                "transparency documentation for all AI system decisions."
            ),
            claim_guardrail="Do not claim A.8.6 without comprehensive transparency documentation covering all AI system decisions.",
            notes="Extend PRISM to cover full transparency requirements; document explainability methods per decision type.",
        ),
        ClauseEntry(
            clause_id="A.8.7",
            title="AI security assessment and controls",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/security_training/",
            owner="engineering",
            applicability_rationale=(
                "Security training engine and compliance security controls "
                "exist. Missing: comprehensive AI-specific security "
                "assessment covering adversarial robustness, model security, "
                "and data protection per A.8.7."
            ),
            claim_guardrail="Do not claim A.8.7 without comprehensive AI security assessment covering adversarial threats and model security.",
            notes="Extend security assessment to cover AI-specific threats: adversarial inputs, model extraction, data poisoning.",
        ),
        ClauseEntry(
            clause_id="A.8.8",
            title="AI privacy and data protection assessment",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/aku_oku/",
            owner="engineering",
            applicability_rationale=(
                "aku/oku enforces data sovereignty at the protocol level. "
                "Privacy and data protection partial via data classification. "
                "Missing: comprehensive privacy impact assessment per A.8.8 "
                "and integration with data protection frameworks."
            ),
            claim_guardrail="Do not claim A.8.8 without comprehensive privacy impact assessment and data protection integration.",
            notes="Define privacy impact assessment methodology; integrate aku/oku with broader data protection frameworks.",
        ),
        # A.9 -- Use of AI systems (7 controls)
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="A.9.1",
            title="AI system operational procedures",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/operational_controls.py",
            owner="engineering",
            applicability_rationale=(
                "OperationalControlsEngine covers lifecycle stage controls "
                "with defined criteria for all five stages (design through "
                "decommissioning). Missing: formal documented operational "
                "procedures covering startup, shutdown, monitoring, and error "
                "handling per A.9.1."
            ),
            claim_guardrail="Do not claim A.9.1 without documented operational procedures for all AI systems in scope.",
            notes="WQ-UNI-3532: OperationalControlsEngine provides lifecycle controls; need formal procedure docs.",
        ),
        ClauseEntry(
            clause_id="A.9.2",
            title="AI system monitoring and measurement",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/monitoring.py",
            owner="engineering",
            applicability_rationale=(
                "MonitoringEngine provides documented monitoring methodology "
                "with 5 metric categories (enforcement, evidence, coverage, "
                "process, security), per-metric frequency, warning/breach "
                "thresholds, and evaluation outcomes (effective/needs "
                "improvement/ineffective) per A.9.2."
            ),
            claim_guardrail="Do not claim A.9.2 without documented monitoring and measurement procedures with defined metrics and thresholds.",
            notes="WQ-UNI-3532: MonitoringEngine from WQ-UNI-3530 provides documented monitoring.",
        ),
        ClauseEntry(
            clause_id="A.9.3",
            title="AI system maintenance and updates",
            status=ClauseStatus.GAP,
            evidence_path=None,
            owner="engineering",
            applicability_rationale="OBEXGATE has a CI pipeline and deployment process but no documented AI system maintenance procedures per A.9.3.",
            claim_guardrail="Do not claim A.9.3 without documented maintenance procedures covering updates, patches, and system changes.",
            notes="Document maintenance procedures: update deployment, patch management, change verification.",
        ),
        ClauseEntry(
            clause_id="A.9.4",
            title="AI system change management",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/change_planning.py",
            owner="architect",
            applicability_rationale=(
                "ChangePlanningEngine provides documented change planning with "
                "approval workflow and impact assessment linkage. OBEXGATE "
                "lifecycle enforces staged changes through gates (PS -> "
                "Architect -> Engineering -> QA -> Truth Keeper). Git history "
                "and ticket lifecycle provide change tracking per A.9.4."
            ),
            claim_guardrail="Do not claim A.9.4 without documented change management procedure including impact assessment and approval gates.",
            notes="WQ-UNI-3532: ChangePlanningEngine (WQ-UNI-3527) + lifecycle gates provide documented change management.",
        ),
        ClauseEntry(
            clause_id="A.9.5",
            title="AI incident management",
            status=ClauseStatus.PARTIAL,
            evidence_path="runtime/compliance/iso_42001/operational_controls.py",
            owner="engineering",
            applicability_rationale=(
                "OperationalControlsEngine includes incident management with "
                "3 severity levels (minor/moderate/critical) and status "
                "lifecycle (detected through closed). ImprovementEngine "
                "provides nonconformity handling (10.2). Missing: formal "
                "documented incident response procedure covering full "
                "detection-through-reporting cycle per A.9.5."
            ),
            claim_guardrail="Do not claim A.9.5 without documented incident management process covering detection through reporting.",
            notes="WQ-UNI-3532: OperationalControlsEngine + ImprovementEngine provide incident infrastructure; need formal procedure doc.",
        ),
        ClauseEntry(
            clause_id="A.9.6",
            title="AI system decommissioning and retirement",
            status=ClauseStatus.DOCUMENTED,
            evidence_path="runtime/compliance/iso_42001/operational_controls.py",
            owner="engineering",
            applicability_rationale=(
                "OperationalControlsEngine provides decommissioning controls "
                "with DecommissioningRecord covering stakeholder notification, "
                "data archival plan, model retirement plan, and independent "
                "verification of completion per A.9.6. Documented in clause "
                "8.1 operational controls."
            ),
            claim_guardrail="Do not claim A.9.6 without documented decommissioning procedures covering data, models, and stakeholder notification.",
            notes="WQ-UNI-3532: DecommissioningRecord in OperationalControlsEngine provides documented procedure.",
        ),
        ClauseEntry(
            clause_id="A.9.7",
            title="AI system procurement and acquisition",
            status=ClauseStatus.NOT_APPLICABLE,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale=(
                "OBEXGATE builds all AI components in-house. No external AI "
                "system procurement currently. A.9.7 controls do not apply "
                "to internal development. Reassess if external AI procurement "
                "begins."
            ),
            claim_guardrail="Do not claim A.9.7. Currently not applicable; if external AI procurement begins, A.9.7 controls must be established before acquisition.",
            notes="WQ-UNI-3532: Reclassified NOT_APPLICABLE for internal-only development model.",
        ),
        # A.10 -- Relationships with third parties and customers (8 controls)
        # ------------------------------------------------------------------
        ClauseEntry(
            clause_id="A.10.1",
            title="Third-party AI risk assessment",
            status=ClauseStatus.NOT_APPLICABLE,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale="OBEXGATE does not currently integrate third-party AI systems into its AIMS. All AI components are internally developed.",
            claim_guardrail="Do not claim A.10.1. Reassess applicability if third-party AI systems are integrated.",
            notes="Not applicable for current scope. Reassess if third-party AI integration occurs.",
        ),
        ClauseEntry(
            clause_id="A.10.2",
            title="Third-party AI agreements and contracts",
            status=ClauseStatus.NOT_APPLICABLE,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale="OBEXGATE does not currently have agreements with third-party AI providers. Internal development model means no third-party AI contracts exist.",
            claim_guardrail="Do not claim A.10.2. Reassess if third-party AI agreements are established.",
            notes="Not applicable for current scope. A.10.2 controls apply if external AI providers are engaged.",
        ),
        ClauseEntry(
            clause_id="A.10.3",
            title="Third-party AI monitoring and oversight",
            status=ClauseStatus.NOT_APPLICABLE,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale="No third-party AI systems in scope. Monitoring and oversight of external AI providers is not currently required.",
            claim_guardrail="Do not claim A.10.3. Reassess if third-party AI systems enter AIMS scope.",
            notes="Not applicable. Reassess when/if third-party AI monitoring is needed.",
        ),
        ClauseEntry(
            clause_id="A.10.4",
            title="Third-party AI incident response coordination",
            status=ClauseStatus.NOT_APPLICABLE,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale="No third-party AI providers in scope. Coordinated incident response with external parties is not currently required.",
            claim_guardrail="Do not claim A.10.4. Reassess if third-party AI incident coordination becomes relevant.",
            notes="Not applicable. Define coordination procedures if third-party AI providers are engaged.",
        ),
        ClauseEntry(
            clause_id="A.10.5",
            title="AI supply chain governance",
            status=ClauseStatus.NOT_APPLICABLE,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale="OBEXGATE supply chain is limited to open-source dependencies (Python packages). No AI-specific supply chain requiring governance per A.10.5.",
            claim_guardrail="Do not claim A.10.5. Dependency management exists but is not an AI supply chain governance program.",
            notes="Current dependency management (requirements.lock) is not AI supply chain governance. Reassess if AI supply chain expands.",
        ),
        ClauseEntry(
            clause_id="A.10.6",
            title="Third-party AI audit and compliance verification",
            status=ClauseStatus.NOT_APPLICABLE,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale="No third-party AI providers subject to audit. Internal audit capability for own AIMS is covered under 9.2.",
            claim_guardrail="Do not claim A.10.6. Reassess if third-party AI audit rights are needed.",
            notes="Not applicable. Establish third-party audit procedures if external AI providers enter scope.",
        ),
        ClauseEntry(
            clause_id="A.10.7",
            title="Customer and stakeholder AI transparency",
            status=ClauseStatus.PARTIAL,
            evidence_path="docs/inda/",
            owner="product_steward",
            applicability_rationale=(
                "InDA partnership materials, OBEXGATE product documentation, "
                "and InnerLight OS paper provide customer-facing transparency "
                "about AI governance capabilities. Missing: formal transparency "
                "program covering AI system capabilities, limitations, and "
                "impacts for all customers/stakeholders per A.10.7."
            ),
            claim_guardrail="Do not claim A.10.7 without a formal customer transparency program covering AI capabilities, limitations, and impacts.",
            notes="Formalize customer transparency documentation; extend beyond InDA to all customer/stakeholder categories.",
        ),
        ClauseEntry(
            clause_id="A.10.8",
            title="AI service level agreements and commitments",
            status=ClauseStatus.GAP,
            evidence_path=None,
            owner="product_steward",
            applicability_rationale="OBEXGATE has pricing tiers and commercial structure but no formal AI service level agreements defining performance, availability, accuracy, and support commitments.",
            claim_guardrail="Do not claim A.10.8 without documented AI SLAs defining performance, availability, accuracy, and support commitments.",
            notes="Define AI service level commitments; integrate with pricing tiers and deployment topology options.",
        ),
    ]


class ApplicabilityRegister:
    """Queryable register of ISO 42001 clause coverage status.

    Single source of truth for all ISO 42001 coverage claims. Every clause
    and Annex A control is classified. No certification claim may be made
    unless this register supports it.
    """

    def __init__(self) -> None:
        self.entries: list[ClauseEntry] = _build_register()
        self.summary: dict[str, int] = self._compute_summary()

    def _compute_summary(self) -> dict[str, int]:
        counts: dict[str, int] = {s.value: 0 for s in ClauseStatus}
        for entry in self.entries:
            counts[entry.status.value] += 1
        counts["total"] = len(self.entries)
        return counts

    def by_status(self, status: ClauseStatus) -> list[ClauseEntry]:
        return [e for e in self.entries if e.status == status]

    def by_clause(self, clause_prefix: str) -> list[ClauseEntry]:
        return [e for e in self.entries if e.clause_id.startswith(clause_prefix)]

    def implemented_entries(self) -> list[ClauseEntry]:
        return self.by_status(ClauseStatus.IMPLEMENTED)

    def gap_entries(self) -> list[ClauseEntry]:
        return self.by_status(ClauseStatus.GAP)

    def partial_entries(self) -> list[ClauseEntry]:
        return self.by_status(ClauseStatus.PARTIAL)

    def coverage_pct(self) -> float:
        """Percentage of entries with some coverage (not GAP or NOT_APPLICABLE)."""
        covered = (
            self.summary[ClauseStatus.IMPLEMENTED.value]
            + self.summary[ClauseStatus.DOCUMENTED.value]
            + self.summary[ClauseStatus.RUNTIME_WIRED.value]
            + self.summary[ClauseStatus.PARTIAL.value]
        )
        applicable = self.summary["total"] - self.summary[ClauseStatus.NOT_APPLICABLE.value]
        if applicable == 0:
            return 0.0
        return round(covered / applicable * 100, 1)

    def certification_readiness(self) -> dict[str, object]:
        """Honest assessment: is this register certification-ready?

        The canonical promotion gate is at
        runtime/compliance/iso_42001/promotion_gate.py (WQ-UNI-3535).
        This method provides the raw counts; the gate enforces all
        prerequisite checks before any coverage claim is permitted.
        """
        gaps = len(self.gap_entries())
        partials = len(self.partial_entries())
        return {
            "certification_ready": False,
            "promotion_gate": "runtime/compliance/iso_42001/promotion_gate.py",
            "rationale": (
                f"{gaps} gap entries and {partials} partial entries remain. "
                "Certification readiness requires zero gaps and all partials "
                "promoted to implemented or documented with verified evidence."
            ),
            "gap_count": gaps,
            "partial_count": partials,
            "implemented_count": self.summary[ClauseStatus.IMPLEMENTED.value],
            "total_entries": self.summary["total"],
            "coverage_pct": self.coverage_pct(),
        }


# Singleton -- the canonical register for the runtime.
register = ApplicabilityRegister()
