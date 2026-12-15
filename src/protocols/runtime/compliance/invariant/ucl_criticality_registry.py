"""
UCL Control Criticality Tier Registry
======================================
Governed artifact — do not modify without architectural review.

Assigns criticality tiers to all 19 UCL controls using bypass enablement analysis
(three-question test). This registry gates the INVARIANT enforcement transition:
exception eligibility model, escalation states, and enforcement dispatch logic.

Derivation methodology:
  Q1 — Audit bypass: Would bypassing this control make audit trails unverifiable?
  Q2 — Scope bypass: Would bypassing this control allow out-of-scope activity to proceed?
  Q3 — Integrity bypass: Would bypassing this control enable data/signature forgery?

Tier 1 (never-exceptionable): Any YES on Q1, Q2, or Q3.
Tier 2 (exception-eligible, constrained): No bypass question triggered; operational impact.
Tier 3 (exception-eligible, standard): Minimal bypass risk; procedural/advisory controls.
"""

from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable, Dict, List, Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class CriticalityTier(Enum):
    T1 = "T1"  # Never exceptionable — bypass enablement confirmed
    T2 = "T2"  # Exception-eligible, constrained
    T3 = "T3"  # Exception-eligible, standard


class BypassQuestion(Enum):
    Q1 = "Q1"  # Audit bypass: would bypass make audit trail unverifiable?
    Q2 = "Q2"  # Scope bypass: would bypass allow out-of-scope activity?
    Q3 = "Q3"  # Integrity bypass: would bypass enable forgery?


# ---------------------------------------------------------------------------
# Entry dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class UCLCriticalityEntry:
    control_id: str
    title: str
    tier: CriticalityTier
    determining_questions: tuple  # tuple[BypassQuestion, ...]; empty for T2/T3
    derivation: str               # Causal chain — why this tier
    exception_eligible: bool      # False for all T1
    immediate_risk: bool          # True only for UCL-006


# ---------------------------------------------------------------------------
# Registry — all 19 UCL controls, statically defined
# ---------------------------------------------------------------------------

UCL_CRITICALITY_REGISTRY: tuple = (

    # --- Tier 1: Never Exceptionable (9 controls) ---

    UCLCriticalityEntry(
        control_id="UCL-001",
        title="Content Integrity Hashing",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q3,),
        derivation=(
            "Q3 YES: UCL-001 is the primitive integrity layer for UCL-002, UCL-006, and "
            "UCL-014 integrity chains. Bypassing content hashing removes the foundation "
            "upon which all downstream integrity controls operate, enabling silent content "
            "substitution that is undetectable by any dependent control."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-002",
        title="Ed25519 Artifact Signing",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q3,),
        derivation=(
            "Q3 YES: UCL-015 (non-repudiation) is directly dependent on UCL-002. "
            "Without Ed25519 signing, artifact forgery is enabled — any party could "
            "substitute a governed artifact without producing a verifiable signature, "
            "collapsing non-repudiation guarantees entirely."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-006",
        title="HMAC Attestation Integrity",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q3,),
        derivation=(
            "Q3 YES: Attestation integrity is the mechanism that prevents exception fraud. "
            "If attestation records can be forged or altered, then any exception or override "
            "record becomes untrustworthy — authority claims cannot be validated. "
            "Currently in partial status, which means attestation forgery is an active, "
            "unmitigated risk in production. Immediate remediation required."
        ),
        exception_eligible=False,
        immediate_risk=True,
    ),

    UCLCriticalityEntry(
        control_id="UCL-011",
        title="Admissibility Gate",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2,),
        derivation=(
            "Q2 YES: UCL-011 is the scope control that determines whether UCL-012 "
            "(external grounding) and UCL-013 (authority legitimacy) apply to a given "
            "input. Bypassing the admissibility gate allows out-of-scope inputs to "
            "proceed into governance evaluation paths, rendering the entire downstream "
            "control chain inapplicable or misapplied."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-012",
        title="External Grounding",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2, BypassQuestion.Q3),
        derivation=(
            "Q2 YES + Q3 YES: UCL-017 (circular authority prevention) is dependent on "
            "UCL-012. Bypassing external grounding allows self-referential authority "
            "claims — a system or actor can assert its own legitimacy without external "
            "validation, enabling circular authority. Additionally, without grounding, "
            "integrity of the authority chain cannot be verified, enabling forgery of "
            "legitimacy claims."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-013",
        title="Authority Legitimacy Gate",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2, BypassQuestion.Q3),
        derivation=(
            "Q2 YES + Q3 YES: UCL-016 (separation of duties) is unvalidated without "
            "UCL-013. All five governance guarantees — admissibility, grounding, "
            "legitimacy, non-repudiation, audit — collapse if authority legitimacy is "
            "not gated. Bypassing allows unauthorized actors to execute governance "
            "decisions and forge authority claims within the decision chain."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-014",
        title="Immutable Audit Event Log",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q1, BypassQuestion.Q3),
        derivation=(
            "Q1 YES + Q3 YES: UCL-014 is the audit trail itself. UCL-015 "
            "(non-repudiation) and UCL-017 (circular authority detection) are "
            "unverifiable without the audit log. Q1: bypass makes all governance "
            "decisions unverifiable after the fact. Q3: without immutability, audit "
            "records can be forged or deleted, enabling post-hoc falsification of "
            "the governance record."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-018",
        title="Drift Detection",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2, BypassQuestion.Q3),
        derivation=(
            "Q2 YES + Q3 YES: UCL-018 protects the implementation layer of all other "
            "Tier 1 controls. Without drift detection, any T1 control could be silently "
            "degraded at the implementation level — a control could appear active while "
            "its enforcement logic has diverged from its governed specification. "
            "Q2: drift allows out-of-spec behavior to proceed undetected. "
            "Q3: implementation drift can be exploited to introduce forgery pathways "
            "at the enforcement layer."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-019",
        title="Event Type Registration",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2,),
        derivation=(
            "Q2 YES: Unregistered event types are invisible to governance. If an event "
            "type is not registered, all governance controls that operate on event type "
            "classification — admissibility, grounding, authority legitimacy, audit — "
            "cannot apply. This is a scope bypass: activity can proceed without "
            "governance by simply using an unregistered event type."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # --- Tier 2: Exception-Eligible, Constrained (9 controls) ---

    UCLCriticalityEntry(
        control_id="UCL-003",
        title="Key Rotation Policy",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Key rotation is an operational hygiene "
            "control — failure degrades cryptographic strength over time but does not "
            "immediately enable forgery or scope bypass. Exception-eligible under "
            "constrained conditions with compensating controls."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-004",
        title="Certificate Pinning",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Certificate pinning hardens transport-layer "
            "trust but does not directly gate audit trails, scope enforcement, or "
            "artifact integrity. Exception-eligible under constrained conditions "
            "with network-layer compensating controls."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-005",
        title="Replay Attack Prevention",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Replay prevention is a session-integrity "
            "control. While important, replay attacks do not inherently enable audit "
            "bypass, scope bypass, or signature forgery — they exploit valid signatures "
            "in replayed context, which is a distinct threat model. Exception-eligible "
            "under constrained conditions."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-007",
        title="Consent Audit Trail",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Consent audit is a compliance-layer record "
            "distinct from the core governance audit log (UCL-014). Its absence does "
            "not make UCL-014 unverifiable. Exception-eligible under constrained "
            "conditions with compensating consent documentation."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-008",
        title="Data Minimisation Enforcement",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Data minimisation is a privacy-layer control. "
            "Its bypass does not enable audit trail forgery, out-of-scope governance "
            "activity, or integrity violations within the governance control plane. "
            "Exception-eligible under constrained conditions."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-010",
        title="Anomaly Detection",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Anomaly detection is a monitoring control "
            "that identifies suspicious patterns after-the-fact. Its absence degrades "
            "observability but does not directly enable bypass of any governance gate. "
            "Exception-eligible under constrained conditions with enhanced logging."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-015",
        title="Non-Repudiation Binding",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered at this tier. UCL-015 depends on UCL-002 and "
            "UCL-014 (both T1). Non-repudiation binding is a legal-layer enforcement "
            "control — its bypass does not independently enable forgery or scope "
            "violations; those are already gated by the T1 controls it depends upon. "
            "Exception-eligible under constrained conditions."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-016",
        title="Separation of Duties",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered at the control level. UCL-016 SoD enforcement "
            "is Tier 2 (exception-eligible by criticality tier). NOTE: SoD violations "
            "are non-exceptionable by violation type — authority violations cannot be "
            "excepted regardless of exception eligibility at the control tier. This "
            "orthogonality is by design: the registry encodes control criticality, "
            "not violation-type constraints."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    UCLCriticalityEntry(
        control_id="UCL-017",
        title="Circular Authority Prevention",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered at this tier. UCL-017 depends on UCL-012 and "
            "UCL-014 (both T1). Circular authority prevention is an enforcement layer "
            "that operates after UCL-012 external grounding is applied. Its bypass does "
            "not independently create circular authority if UCL-012 is operative. "
            "Exception-eligible under constrained conditions."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # --- Tier 3: Exception-Eligible, Standard (1 control) ---

    UCLCriticalityEntry(
        control_id="UCL-009",
        title="Pseudonymisation Controls",
        tier=CriticalityTier.T3,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Pseudonymisation is a privacy-enhancing "
            "technique that operates below the governance control plane. Its bypass "
            "does not affect audit trail integrity, scope enforcement, or artifact "
            "signing. Lowest risk profile among UCL controls — exception-eligible "
            "under standard conditions."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # --- WQ-UNI-176: Consequence Ownership Binding (Tier 1 — never exceptionable) ---
    UCLCriticalityEntry(
        control_id="UCL-020",
        title="Consequence Ownership Binding",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2,),
        derivation=(
            "Q2 YES: UCL-020 is the authority-scope control that binds every admitted "
            "action and every recorded violation to a named owner. Bypassing consequence-"
            "ownership binding allows actions to cross the runtime boundary, and violations "
            "to be recorded, with no party accountable for their downstream effect — "
            "rendering UCL-013 (Authority Legitimacy) enforcement post-hoc unverifiable "
            "because the actor identity on record cannot be resolved to a role with policy "
            "authority over the consequence. Out-of-scope ownership claims proceed undetected."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # --- WQ-UNI-192: Governance Plane Authorization (Tier 1 — never exceptionable) ---
    UCLCriticalityEntry(
        control_id="UCL-021",
        title="Governance Plane Authorization",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2,),
        derivation=(
            "Q2 YES: Governance-plane bypass allows any actor to mutate UCL registry "
            "entries, violation control mappings, exception registry, and role_descriptions.md "
            "without authorization — invalidating every downstream invariant. No "
            "construction-time authorization check on governance mutations means the entire "
            "invariant surface is mutable by administrative act without consequence tracking."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # --- WQ-UNI-288: Pillar 5 Admission Gate Controls (Tier 1 or 2) ---

    # UCL-030: Region/Jurisdiction Topology Resolution — T1 (never exceptionable)
    UCLCriticalityEntry(
        control_id="UCL-030",
        title="Region/Jurisdiction Topology Resolution",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2,),
        derivation=(
            "Q2 YES: Unresolved topology means the cryptographic constraints for the "
            "declared region/jurisdiction are unknown. Without knowing what constraints "
            "apply, any execution would be operating in an ungoverned scope — out-of-"
            "scope activity cannot be detected or blocked. The topology must be "
            "registered before execution in that jurisdiction is permitted."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # UCL-031: PQC Phase Satisfaction — T1 (never exceptionable)
    UCLCriticalityEntry(
        control_id="UCL-031",
        title="PQC Phase Satisfaction",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2,),
        derivation=(
            "Q2 YES: If the jurisdiction's cryptographic_phase is RESTRICTED or "
            "UNAVAILABLE, executing with PQC algorithms violates the jurisdiction's "
            "current legal framework. Phase mismatch requires system architecture "
            "change (PQC deployment) before execution can proceed in that context."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # UCL-032: PQC Deadline Compliance — T2 (exception-eligible with deadline extension)
    UCLCriticalityEntry(
        control_id="UCL-032",
        title="PQC Deadline Compliance",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. PQC deadline compliance is a temporal "
            "constraint — if the deadline hasn't passed, execution is blocked, but "
            "a formal deadline extension attestation can allow exception. Structural "
            "changes are not required; only temporal resolution."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-033: Algorithm Compliance (Required) — T2 (exception-eligible with alternative approval)
    UCLCriticalityEntry(
        control_id="UCL-033",
        title="Algorithm Compliance — Required",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. The required_algorithm_ids for a jurisdiction "
            "must be ACTIVE before execution in that context is permitted. Exception-"
            "eligible if an alternative algorithm has been formally approved by the "
            "relevant authority."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-034: Forbidden Algorithm Absence — T1 (never exceptionable)
    UCLCriticalityEntry(
        control_id="UCL-034",
        title="Forbidden Algorithm Absence",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q3,),
        derivation=(
            "Q3 YES: Using a forbidden algorithm in a jurisdiction where it is explicitly "
            "prohibited is a regulatory violation at the cryptographic protocol level. "
            "This is an integrity bypass — the actor is using a algorithm that the "
            "jurisdiction has declared invalid for security reasons. Cannot be excepted."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # UCL-035: Key Length Compliance — T2 (exception-eligible with key regen in progress)
    UCLCriticalityEntry(
        control_id="UCL-035",
        title="Key Length Compliance",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Key length non-compliance means the key "
            "material does not meet the minimum cryptographic requirements for the "
            "jurisdiction. Exception-eligible if key regeneration is formally in "
            "progress with a documented timeline."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-036: Topology Version Match — T2 (exception-eligible with version update in progress)
    UCLCriticalityEntry(
        control_id="UCL-036",
        title="Topology Version Match",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Topology version mismatch means the "
            "execution context is using a different cryptographic topology "
            "specification than what is currently registered for that jurisdiction. "
            "Exception-eligible if version update is formally in progress."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # --- eIDAS 2.0 Admission Gate Controls (superseded by WQ-UNI-1000) ---
    # UCL-037 re-assigned to Training Data Governance (T2).
    # UCL-038 re-assigned to Technical Documentation (T2).

    # --- WQ-UNI-289: Pillar 5-8 DeploymentContract Admission Controls (Tier 1) ---

    # UCL-040: DeploymentContract mode consistency — T1 (never exceptionable)
    UCLCriticalityEntry(
        control_id="UCL-040",
        title="DeploymentContract Mode Consistency",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2,),
        derivation=(
            "Q2 YES: A DeploymentContract whose fields are inconsistent with its "
            "declared deployment_mode represents an out-of-scope configuration. "
            "multi_org requires org_isolation=True and data_separation=True; "
            "cross_org_access_allowed must always be False. Violation means the "
            "deployment contract is malformed — no execution may proceed."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # UCL-041: Region Not Permitted by DeploymentContract — T1 (never exceptionable)
    UCLCriticalityEntry(
        control_id="UCL-041",
        title="Region Not Permitted by DeploymentContract",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2,),
        derivation=(
            "Q2 YES: Execution in a region not permitted by the active DeploymentContract "
            "is out-of-scope for this deployment. The contract defines the operational "
            "boundary; operating outside it is an unbounded governance violation."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # UCL-042: Cross-Region Data Movement — T1 (never exceptionable)
    UCLCriticalityEntry(
        control_id="UCL-042",
        title="Cross-Region Data Movement",
        tier=CriticalityTier.T1,
        determining_questions=(BypassQuestion.Q2, BypassQuestion.Q3),
        derivation=(
            "Q2 YES + Q3 YES: Data originating in one region and being processed "
            "in another violates data sovereignty boundaries. Q2: out-of-scope "
            "movement bypasses regional governance controls. Q3: cross-region "
            "data flow enables data exfiltration and integrity violations. The "
            "DeploymentContract must explicitly permit cross-region movement or "
            "the execution is blocked."
        ),
        exception_eligible=False,
        immediate_risk=False,
    ),

    # --- WQ-UNI-1000: EU AI Act Domain Controls (T2/T3) ---

    # UCL-037: Training Data Governance — T2 (exception-eligible, constrained)
    # NOTE: UCL-037 was previously used for eIDAS Qualified Signature Validity (T1).
    # That registration has been superseded by WQ-UNI-1000 which re-assigns UCL-037
    # to Training Data Governance. See architect design WQ-UNI-1000 section 5.1.
    UCLCriticalityEntry(
        control_id="UCL-037",
        title="Training Data Governance",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Training data provenance, bias assessment, "
            "and data governance are operational controls for EU AI Act Art. 10. "
            "Failure degrades model transparency but does not independently enable "
            "audit bypass, scope bypass, or signature forgery. Exception-eligible "
            "under constrained conditions with compensating data documentation."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-038: Technical Documentation — T2 (exception-eligible, constrained)
    # NOTE: UCL-038 was previously used for eIDAS Validation Service Availability (T2).
    # That registration has been superseded by WQ-UNI-1000 which re-assigns UCL-038
    # to Technical Documentation. See architect design WQ-UNI-1000 section 5.1.
    UCLCriticalityEntry(
        control_id="UCL-038",
        title="Technical Documentation",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Annex IV technical documentation "
            "completeness for EU AI Act Art. 11 is a documentation governance "
            "control. Incomplete documentation does not independently enable "
            "forgery or scope bypass. Exception-eligible under constrained "
            "conditions with documented remediation timeline."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-039: Logging/Content Adequacy — T2 (exception-eligible, constrained)
    UCLCriticalityEntry(
        control_id="UCL-039",
        title="Logging/Content Adequacy",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Logging retention, data element coverage, "
            "and audit readiness for EU AI Act Art. 12 are operational monitoring "
            "controls. Inadequate logging degrades audit capability but does not "
            "independently enable forgery or scope bypass. Exception-eligible "
            "under constrained conditions with compensating monitoring."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-043: Provider/Deployer Transparency — T2 (exception-eligible, constrained)
    UCLCriticalityEntry(
        control_id="UCL-043",
        title="Provider/Deployer Transparency",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Provider disclosure, failure modes, and "
            "automation bias documentation for EU AI Act Art. 13 are transparency "
            "controls. Inadequate disclosure degrades oversight but does not "
            "independently enable audit bypass, scope bypass, or forgery. "
            "Exception-eligible under constrained conditions."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-044: Technical Robustness/Cybersecurity — T2 (exception-eligible, constrained)
    UCLCriticalityEntry(
        control_id="UCL-044",
        title="Technical Robustness/Cybersecurity",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Accuracy metrics, adversarial testing, "
            "and AI-layer cybersecurity for EU AI Act Art. 15 are technical "
            "controls. Insufficient robustness degrades system reliability but "
            "does not independently enable governance bypass. Exception-eligible "
            "under constrained conditions with compensating security controls."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-045: AI Literacy — T3 (exception-eligible, standard)
    UCLCriticalityEntry(
        control_id="UCL-045",
        title="AI Literacy",
        tier=CriticalityTier.T3,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. Role-specific AI literacy baselines "
            "and training coverage for EU AI Act Art. 4 are organisational "
            "capability controls. Inadequate literacy does not enable audit "
            "bypass, scope bypass, or signature forgery at the governance "
            "control plane. Lowest risk profile among EU AI Act domain controls. "
            "Exception-eligible under standard conditions."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),

    # UCL-027: FRIA Validity — T2 (exception-eligible, constrained)
    # Registered for GOV-R026 (FRIA validity enforcement via ViolationControlMap).
    UCLCriticalityEntry(
        control_id="UCL-027",
        title="FRIA Validity",
        tier=CriticalityTier.T2,
        determining_questions=(),
        derivation=(
            "No bypass question triggered. FRIA validity is a compliance-layer "
            "control for EU AI Act Art. 29 FRIA completeness and currency. "
            "Invalid or missing FRIA does not independently enable audit bypass, "
            "scope bypass, or signature forgery within the governance control plane. "
            "Exception-eligible under constrained conditions."
        ),
        exception_eligible=True,
        immediate_risk=False,
    ),
)


# ---------------------------------------------------------------------------
# Internal index (built once at module load — read-only after construction)
# ---------------------------------------------------------------------------

_REGISTRY_INDEX: Dict[str, UCLCriticalityEntry] = {
    entry.control_id: entry for entry in UCL_CRITICALITY_REGISTRY
}


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Dynamic-resolver seam — WQ-ARCH-06
# ---------------------------------------------------------------------------
# The static registry above is frozen + authoritative. A control_id that is
# NOT in _REGISTRY_INDEX may still be resolvable through a *registered* dynamic
# resolver (e.g. one backed by the dynamic-framework store). The registry never
# imports the store; a resolver is registered via register_dynamic_resolver and
# consulted as a callback (callback discipline, mirror WQ-ARCH-01/02).
#
# A resolver is Callable[[str], Optional[CriticalityTier]]: it returns a
# CriticalityTier when it can resolve the control_id, or None when it cannot
# (a miss falls through to KeyError — fail-closed preserved).

DynamicTierResolver = Callable[[str], Optional[CriticalityTier]]

_dynamic_resolver: Optional["DynamicTierResolver"] = None


def register_dynamic_resolver(resolver: Optional["DynamicTierResolver"]) -> None:
    """Register (or clear, with None) the module-level dynamic tier resolver.

    The resolver is consulted by get_tier ONLY when control_id is absent from
    the static _REGISTRY_INDEX. Passing None clears the registration, restoring
    pure-static behaviour.
    """
    global _dynamic_resolver
    _dynamic_resolver = resolver


def get_tier(control_id: str) -> CriticalityTier:
    """Return the CriticalityTier for the given control_id.

    Resolution order:
      1. static _REGISTRY_INDEX (frozen authoritative registry);
      2. registered dynamic resolver, if any (WQ-ARCH-06 seam);
      3. otherwise raise KeyError (fail-closed — enforcement cannot proceed).
    """
    entry = _REGISTRY_INDEX.get(control_id)
    if entry is not None:
        return entry.tier

    resolver = _dynamic_resolver
    if resolver is not None:
        dynamic_tier = resolver(control_id)
        if dynamic_tier is not None:
            return dynamic_tier

    raise KeyError(
        f"Control '{control_id}' not found in UCL_CRITICALITY_REGISTRY. "
        f"Known controls: {sorted(_REGISTRY_INDEX.keys())}"
    )


def is_exception_eligible(control_id: str) -> bool:
    """Return True if the control is exception-eligible (Tier 2 or Tier 3).

    Raises KeyError if control_id is not in the registry.
    """
    try:
        return _REGISTRY_INDEX[control_id].exception_eligible
    except KeyError:
        raise KeyError(
            f"Control '{control_id}' not found in UCL_CRITICALITY_REGISTRY."
        )


def get_tier1_controls() -> tuple:
    """Return all Tier 1 (never-exceptionable) entries."""
    return tuple(
        entry for entry in UCL_CRITICALITY_REGISTRY
        if entry.tier is CriticalityTier.T1
    )


def get_immediate_risks() -> tuple:
    """Return all entries flagged as immediate_risk=True."""
    return tuple(
        entry for entry in UCL_CRITICALITY_REGISTRY
        if entry.immediate_risk
    )


# ---------------------------------------------------------------------------
# Format validation — WQ-UNI-178
# ---------------------------------------------------------------------------

_UCL_ID_PATTERN = re.compile(r"^UCL-\d{3}$")


def validate_control_id(control_id: str) -> bool:
    """
    Validate that control_id matches the UCL-NNN convention.

    Per context/governance/ucl_control_id_convention.md:
      - Format: UCL-NNN where NNN is a three-digit, zero-padded integer
      - Valid examples: UCL-001, UCL-019, UCL-020, UCL-999
      - Invalid examples: UCL-CTRL-*, UCL-1, UCL-0001, CTRL-001, UCL-ABC

    Returns True if valid, False otherwise.
    """
    if not isinstance(control_id, str):
        return False
    return bool(_UCL_ID_PATTERN.match(control_id))


def validate_control_id_or_raise(control_id: str) -> None:
    """
    Validate control_id and raise ValueError if it does not match UCL-NNN.

    Convenience wrapper for use at registration time or in test assertions.
    """
    if not validate_control_id(control_id):
        raise ValueError(
            f"Invalid control_id '{control_id}'. "
            f"Must match UCL-NNN format (e.g., UCL-001, UCL-020). "
            f"See context/governance/ucl_control_id_convention.md"
        )


# ---------------------------------------------------------------------------
# Posture Provability Score — WQ-UNI-282
# ---------------------------------------------------------------------------

#: Default threshold below which a control is considered unprovable at bind time.
PROVABILITY_THRESHOLD_DEFAULT: float = float(
    os.environ.get("PROVABILITY_THRESHOLD", "0.6")
)

#: Default freshness window in seconds (24 hours).
PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT: int = int(
    os.environ.get("PROVABILITY_FRESHNESS_WINDOW_SECONDS", str(24 * 3600))
)

#: Default cache TTL in seconds (300 seconds).
PROVABILITY_CACHE_TTL_SECONDS_DEFAULT: int = int(
    os.environ.get("PROVABILITY_CACHE_TTL_SECONDS", "300")
)


class ProvabilityBelowThresholdError(RuntimeError):
    """
    Raised by EnforcementGate when a control's provability score is below
    the configured PROVABILITY_THRESHOLD at bind time.

    Attributes
    ----------
    report:
        The full ProvabilityReport that triggered the error.
    """

    def __init__(self, message: str, report: "ProvabilityReport") -> None:
        super().__init__(message)
        self.report = report


@dataclass(frozen=True)
class ProvabilityReport:
    """
    Composite provability score for a single UCL control.

    Fields
    ------
    control_id:
        The UCL control identifier (e.g. "UCL-001").
    composite_score:
        Weighted average of the five sub-scores, in [0.0, 1.0].
    sub_scores:
        Dict with keys:
          - evidence_freshness
          - authority_currency
          - vendor_attestation_currency
          - audit_invariant_status
          - violation_pressure
    computed_at:
        ISO8601 UTC timestamp of when the score was computed.
    threshold_breach:
        True when composite_score < threshold at compute time.
    threshold:
        The threshold value used at compute time.
    """

    control_id: str
    composite_score: float
    sub_scores: Dict[str, float]
    computed_at: str
    threshold_breach: bool
    threshold: float


@dataclass
class ProvabilityInput:
    """
    Caller-supplied inputs for computing a provability score.

    All fields are optional — missing/None values cause the corresponding
    sub-score to degrade gracefully to the defined fallback (0.5 or computed).

    Parameters
    ----------
    last_rtk_verified_at:
        ISO8601 or datetime of the last RTK verification for this control.
        Used to compute evidence_freshness.
    freshness_window_seconds:
        Override the global freshness window for this control. If None,
        uses PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT.
    authority_expired:
        True if any authority record for this control has expired (WQ-UNI-182).
        If None, authority_currency defaults to 0.5 (unknown).
    vendor_attestation_current:
        True if vendor attestation is current (WQ-UNI-279), False if drifted,
        None if WQ-UNI-279 is not yet landed (defaults to 0.5 unknown).
    audit_invariant_green:
        True if CI audit-invariant is green for this control's must-log
        surfaces (WQ-UNI-185), False if red. None defaults to 0.5.
    open_violation_count:
        Number of open ControlViolationRecords for this control (WQ-UNI-185).
        If None, violation_pressure defaults to 1.0 (no known violations).
    """

    last_rtk_verified_at: Optional[datetime] = None
    freshness_window_seconds: Optional[int] = None
    authority_expired: Optional[bool] = None
    vendor_attestation_current: Optional[bool] = None
    audit_invariant_green: Optional[bool] = None
    open_violation_count: Optional[int] = None


class ProvabilityScorer:
    """
    Computes a composite posture provability score per control.

    The score is a weighted average of five sub-scores:
      (a) evidence_freshness       — how recent the last RTK verification is
      (b) authority_currency       — whether authority records are current
      (c) vendor_attestation_currency — whether upstream vendor attestation is fresh
      (d) audit_invariant_status   — CI audit-invariant status for must-log surfaces
      (e) violation_pressure       — inverse pressure from open violation records

    Fallback semantics
    ------------------
    When a dependency (WQ-UNI-182, WQ-UNI-279, WQ-UNI-185) is not yet landed
    or returns None, the sub-score is 0.5 (unknown state — not penalized, not rewarded).

    Cache
    -----
    Results are cached per control_id with a configurable TTL to avoid repeated
    computation on high-frequency paths. Cache is invalidated after TTL expires.
    """

    def __init__(
        self,
        threshold: float = PROVABILITY_THRESHOLD_DEFAULT,
        cache_ttl_seconds: int = PROVABILITY_CACHE_TTL_SECONDS_DEFAULT,
        weights: Optional[Dict[str, float]] = None,
        now_fn=None,
    ) -> None:
        self.threshold = threshold
        self.cache_ttl_seconds = cache_ttl_seconds
        # Equal weights by default; caller may override
        self.weights: Dict[str, float] = weights or {
            "evidence_freshness": 1.0,
            "authority_currency": 1.0,
            "vendor_attestation_currency": 1.0,
            "audit_invariant_status": 1.0,
            "violation_pressure": 1.0,
        }
        self._now_fn = now_fn or (lambda: datetime.now(tz=timezone.utc))
        self._cache: Dict[str, tuple] = {}  # control_id -> (ProvabilityReport, expiry)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_provability_score(
        self,
        control_id: str,
        inputs: Optional[ProvabilityInput] = None,
    ) -> ProvabilityReport:
        """
        Return a ProvabilityReport for the given control_id.

        Raises KeyError if control_id is not in the UCL registry.

        Results are cached for cache_ttl_seconds. Pass a fresh ProvabilityInput
        to force a recalculation (the cache key does not include inputs — callers
        that need real-time scores should use a short TTL or ttl=0).
        """
        # Validate control_id exists in registry (KeyError if not found)
        get_tier(control_id)

        now = self._now_fn()

        # Check cache
        with self._lock:
            if control_id in self._cache:
                cached_report, expiry = self._cache[control_id]
                if now.timestamp() < expiry:
                    return cached_report

        report = self._compute(control_id, inputs or ProvabilityInput(), now)

        # Store in cache
        with self._lock:
            self._cache[control_id] = (
                report,
                now.timestamp() + self.cache_ttl_seconds,
            )

        return report

    def invalidate_cache(self, control_id: Optional[str] = None) -> None:
        """Invalidate cache for a specific control or all controls."""
        with self._lock:
            if control_id is not None:
                self._cache.pop(control_id, None)
            else:
                self._cache.clear()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _compute(
        self,
        control_id: str,
        inputs: ProvabilityInput,
        now: datetime,
    ) -> ProvabilityReport:
        sub_scores = {
            "evidence_freshness": self._evidence_freshness(inputs, now),
            "authority_currency": self._authority_currency(inputs),
            "vendor_attestation_currency": self._vendor_attestation_currency(inputs),
            "audit_invariant_status": self._audit_invariant_status(inputs),
            "violation_pressure": self._violation_pressure(inputs),
        }

        total_weight = sum(self.weights.get(k, 1.0) for k in sub_scores)
        if total_weight == 0:
            composite = 0.0
        else:
            composite = sum(
                sub_scores[k] * self.weights.get(k, 1.0) for k in sub_scores
            ) / total_weight

        # Clamp to [0.0, 1.0]
        composite = max(0.0, min(1.0, composite))

        return ProvabilityReport(
            control_id=control_id,
            composite_score=round(composite, 6),
            sub_scores={k: round(v, 6) for k, v in sub_scores.items()},
            computed_at=now.isoformat(),
            threshold_breach=composite < self.threshold,
            threshold=self.threshold,
        )

    @staticmethod
    def _evidence_freshness(inputs: ProvabilityInput, now: datetime) -> float:
        """
        1.0 if last RTK verification is within freshness_window.
        Decays linearly to 0.0 at 2x the freshness window.
        0.0 if never verified.
        """
        if inputs.last_rtk_verified_at is None:
            return 0.0
        window = inputs.freshness_window_seconds or PROVABILITY_FRESHNESS_WINDOW_SECONDS_DEFAULT
        verified_at = inputs.last_rtk_verified_at
        # Ensure timezone-aware comparison
        if verified_at.tzinfo is None:
            verified_at = verified_at.replace(tzinfo=timezone.utc)
        age_seconds = (now - verified_at).total_seconds()
        if age_seconds <= 0:
            return 1.0
        if age_seconds <= window:
            return 1.0
        if age_seconds >= 2 * window:
            return 0.0
        # Linear decay from window to 2*window
        return 1.0 - (age_seconds - window) / window

    @staticmethod
    def _authority_currency(inputs: ProvabilityInput) -> float:
        """1.0 if no expired authority records; 0.0 if any expired; 0.5 if unknown."""
        if inputs.authority_expired is None:
            return 0.5
        return 0.0 if inputs.authority_expired else 1.0

    @staticmethod
    def _vendor_attestation_currency(inputs: ProvabilityInput) -> float:
        """1.0 if current; 0.0 if drifted; 0.5 if WQ-UNI-279 not yet landed (None)."""
        if inputs.vendor_attestation_current is None:
            return 0.5
        return 1.0 if inputs.vendor_attestation_current else 0.0

    @staticmethod
    def _audit_invariant_status(inputs: ProvabilityInput) -> float:
        """1.0 if CI audit-invariant green; 0.0 if red; 0.5 if WQ-UNI-185 not landed."""
        if inputs.audit_invariant_green is None:
            return 0.5
        return 1.0 if inputs.audit_invariant_green else 0.0

    @staticmethod
    def _violation_pressure(inputs: ProvabilityInput) -> float:
        """
        1.0 if no open violations; decays as open_violation_count grows.
        Score = 1 / (1 + open_violation_count).
        Returns 1.0 (no pressure) if open_violation_count is None.
        """
        if inputs.open_violation_count is None:
            return 1.0
        count = max(0, inputs.open_violation_count)
        return 1.0 / (1.0 + count)


# ---------------------------------------------------------------------------
# Review Queue Integration — WQ-UNI-186
# ---------------------------------------------------------------------------

# Re-export the review queue singleton for Architect workflow access.
# This provides the entry point for the advisory review queue without
# coupling the registry module to the queue implementation details.
from src.protocols.runtime.compliance.invariant.criticality_review_queue import (
    REVIEW_QUEUE,
    CriticalityReviewQueue,
    CriticalityReviewRequest,
    TierChangeRecord,
    ReviewRequestStatus,
)

__all__ = [
    # Core types
    "CriticalityTier",
    "BypassQuestion",
    "UCLCriticalityEntry",
    # Registry access
    "get_tier",
    "get_entry",
    "is_exception_eligible",
    "validate_control_id",
    "validate_control_id_or_raise",
    # WQ-UNI-186 review queue
    "REVIEW_QUEUE",
    "CriticalityReviewQueue",
    "CriticalityReviewRequest",
    "TierChangeRecord",
    "ReviewRequestStatus",
    # WQ-UNI-282 provability score
    "ProvabilityReport",
    "ProvabilityInput",
    "ProvabilityScorer",
    "ProvabilityBelowThresholdError",
    "PROVABILITY_THRESHOLD_DEFAULT",
]

