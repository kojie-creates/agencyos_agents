"""
WQ-UNI-3257 - Policy Pack Contract Schema.

Defines frozen dataclasses and enumerations for representing industry/regulatory
policy packs. A PolicyPackContract describes how a specific industry or regulatory
domain maps governance rules to action types, boundary-state recommendations,
evidence requirements, and authority/consent/accountability expectations.

Design constraints:
  - All dataclasses are frozen (immutable after construction).
  - All types have to_dict() returning a plain dict safe for JSON serialisation.
  - Unknown/unsupported values use explicit UNKNOWN sentinels.
  - No I/O in this module.
  - Additive and backwards compatible with existing schemas.
  - Does not mutate CanonicalDecisionArtifact.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class Industry(str, Enum):
    """Supported industry verticals for policy packs.

    Ground-set industries defined in WQ-UNI-3249. UNKNOWN sentinel for
    unsupported or unspecified industries - new industries added via
    adapters and additional policy packs without core schema changes.
    """

    HEALTHCARE = "healthcare"
    FINANCE = "finance"
    HR = "hr"
    PUBLIC_SECTOR = "public_sector"
    CYBERSECURITY = "cybersecurity"
    INSURANCE = "insurance"
    INFRASTRUCTURE = "infrastructure"
    ENTERPRISE_AUTOMATION = "enterprise_automation"
    UNKNOWN = "unknown"


class ActionType(str, Enum):
    """Types of governed actions that a policy pack may constrain.

    These represent the action surface a policy pack covers. UNKNOWN
    sentinel for action types not yet enumerated.
    """

    ACCESS = "access"
    PROCESS = "process"
    STORE = "store"
    TRANSFER = "transfer"
    SHARE = "share"
    DEPLOY = "deploy"
    TRAIN = "train"
    INFER = "infer"
    AUDIT = "audit"
    OVERRIDE = "override"
    ESCALATE = "escalate"
    CONSENT = "consent"
    UNKNOWN = "unknown"


class BoundaryStateKind(str, Enum):
    """Kind of boundary-state recommendation or requirement.

    RECOMMENDED - suggested boundary state for the action type.
    REQUIRED - mandatory boundary state; policy pack mandates it.
    """

    RECOMMENDED = "recommended"
    REQUIRED = "required"


class EvidenceCategory(str, Enum):
    """Category of evidence required by a policy pack rule.

    LOG - system/audit log entry
    REPORT - generated compliance or assessment report
    CERTIFICATE - external certification or attestation
    CONSENT_RECORD - record of consent grant/revocation
    HUMAN_OVERRIDE - record of human override action
    ASSESSMENT - manual or automated assessment result
    CONTRACT - contractual agreement or SLA
    UNKNOWN - unsupported or unspecified evidence category
    """

    LOG = "log"
    REPORT = "report"
    CERTIFICATE = "certificate"
    CONSENT_RECORD = "consent_record"
    HUMAN_OVERRIDE = "human_override"
    ASSESSMENT = "assessment"
    CONTRACT = "contract"
    UNKNOWN = "unknown"


class AuthorityExpectation(str, Enum):
    """Authority expectation for a rule or action type in a policy pack.

    INDEPENDENT - authority must be independent of the action executor.
    SEGREGATED - authority must be segregated from decision maker.
    SELF - the actor themselves hold the authority.
    DELEGATED - authority may be delegated.
    NOT_SPECIFIED - no authority expectation defined.
    """

    INDEPENDENT = "independent"
    SEGREGATED = "segregated"
    SELF = "self"
    DELEGATED = "delegated"
    NOT_SPECIFIED = "not_specified"


class ConsentExpectation(str, Enum):
    """Consent expectation for a rule or action type in a policy pack.

    REQUIRED - explicit consent must be obtained before action.
    OPT_IN - action requires opt-in consent.
    OPT_OUT - action permitted unless consent revoked.
    NOTIFIED - data subject must be notified; consent not required.
    NOT_SPECIFIED - no consent expectation defined.
    """

    REQUIRED = "required"
    OPT_IN = "opt_in"
    OPT_OUT = "opt_out"
    NOTIFIED = "notified"
    NOT_SPECIFIED = "not_specified"


class AccountabilityExpectation(str, Enum):
    """Accountability expectation for a rule or action type.

    FULL_TRACE - full audit trail required for this action.
    DECISION_LOG - decision outcome must be logged.
    HUMAN_REVIEW - action requires human review.
    PERIODIC_REVIEW - periodic review of actions in this category.
    NOT_SPECIFIED - no accountability expectation defined.
    """

    FULL_TRACE = "full_trace"
    DECISION_LOG = "decision_log"
    HUMAN_REVIEW = "human_review"
    PERIODIC_REVIEW = "periodic_review"
    NOT_SPECIFIED = "not_specified"


# ---------------------------------------------------------------------------
# Frozen dataclasses - leaf types first, then container
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FrameworkReference:
    """Reference to an external compliance framework or jurisdiction.

    Fields:
        framework_id:   Machine-readable framework identifier (e.g. "EU_GDPR",
                        "HIPAA", "ISO_27001", "PCI_DSS").
        jurisdiction:   Regulatory jurisdiction (e.g. "EU", "US", "US-CA",
                        "UK", "GLOBAL").
        clause_ref:     Optional framework-specific clause or article reference
                        (e.g. "Art. 9", "A.9.1.1").
        description:    Optional human-readable description of the reference.
    """

    framework_id: str
    jurisdiction: str
    clause_ref: Optional[str] = None
    description: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "framework_id": self.framework_id,
            "jurisdiction": self.jurisdiction,
            "clause_ref": self.clause_ref,
            "description": self.description,
        }


@dataclass(frozen=True)
class RuleIdentifier:
    """Identifies a governance rule within a policy pack.

    Fields:
        rule_id:     Machine-readable rule identifier (e.g. "GOV-R001",
                     "HIPAA-164-312").
        name:        Human-readable rule name.
        description: Optional human-readable description of the rule.
    """

    rule_id: str
    name: str
    description: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "description": self.description,
        }


@dataclass(frozen=True)
class BoundaryStateRecommendation:
    """Recommended or required boundary state for an action type.

    Fields:
        action_type:  The ActionType this recommendation applies to.
        state:        ExecutionBoundaryState value (e.g. "approve", "block",
                      "hold", "escalate").
        kind:         Whether this is a recommendation or requirement.
        reason:       Optional explanation of why this state is recommended.
    """

    action_type: ActionType
    state: str
    kind: BoundaryStateKind
    reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "action_type": self.action_type.value,
            "state": self.state,
            "kind": self.kind.value,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class EvidenceRequirement:
    """Evidence required for a rule or action type within a policy pack.

    Fields:
        category:     EvidenceCategory describing the kind of evidence.
        description:  Human-readable description of what evidence is needed.
        required:     Whether this evidence is mandatory (True) or recommended.
        rule_refs:    Optional tuple of rule IDs this evidence requirement
                      applies to. Empty tuple means pack-wide.
    """

    category: EvidenceCategory
    description: str
    required: bool = True
    rule_refs: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "category": self.category.value,
            "description": self.description,
            "required": self.required,
            "rule_refs": self.rule_refs,
        }


@dataclass(frozen=True)
class AuthorityConsentAccountability:
    """Authority, consent, and accountability expectations for a rule.

    Fields:
        rule_id:               The rule identifier these expectations apply to.
        authority:             AuthorityExpectation for this rule.
        consent:               ConsentExpectation for this rule.
        accountability:        AccountabilityExpectation for this rule.
        description:           Optional human-readable explanation.
    """

    rule_id: str
    authority: AuthorityExpectation
    consent: ConsentExpectation
    accountability: AccountabilityExpectation
    description: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "authority": self.authority.value,
            "consent": self.consent.value,
            "accountability": self.accountability.value,
            "description": self.description,
        }


@dataclass(frozen=True)
class PolicyPackContract:
    """Immutable contract defining a policy pack for one industry or domain.

    A PolicyPackContract bundles governance rules, framework references,
    boundary-state recommendations, evidence requirements, and authority/
    consent/accountability expectations into a single deployable unit that
    the OBEXGATE runtime can load to govern actions in a specific industry.

    Fields:
        policy_pack_id:             Unique identifier for this policy pack
                                    (e.g. "pp-healthcare-1.0").
        name:                       Human-readable name of the policy pack.
        version:                    Semver string for this pack version.
        industry:                   The Industry this pack targets.
        framework_refs:             Tuple of FrameworkReference - compliance
                                    frameworks and jurisdictions covered.
        rules:                      Tuple of RuleIdentifier - rules defined
                                    in this pack.
        applicable_action_types:    Tuple of ActionType - action types this
                                    pack governs.
        boundary_recommendations:   Tuple of BoundaryStateRecommendation -
                                    per-action-type boundary state guidance.
        evidence_requirements:      Tuple of EvidenceRequirement - evidence
                                    expectations for rules in this pack.
        authority_consent_acct:     Tuple of AuthorityConsentAccountability -
                                    authority, consent, and accountability
                                    expectations per rule.
        metadata:                   Optional dict for extensible metadata
                                    (e.g. {"maintainer": "...", "doc_url": "..."}).
    """

    policy_pack_id: str
    name: str
    version: str
    industry: Industry
    framework_refs: tuple[FrameworkReference, ...]
    rules: tuple[RuleIdentifier, ...]
    applicable_action_types: tuple[ActionType, ...]
    boundary_recommendations: tuple[BoundaryStateRecommendation, ...] = ()
    evidence_requirements: tuple[EvidenceRequirement, ...] = ()
    authority_consent_acct: tuple[AuthorityConsentAccountability, ...] = ()
    metadata: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "policy_pack_id": self.policy_pack_id,
            "name": self.name,
            "version": self.version,
            "industry": self.industry.value,
            "framework_refs": [r.to_dict() for r in self.framework_refs],
            "rules": [r.to_dict() for r in self.rules],
            "applicable_action_types": [a.value for a in self.applicable_action_types],
            "boundary_recommendations": [b.to_dict() for b in self.boundary_recommendations],
            "evidence_requirements": [e.to_dict() for e in self.evidence_requirements],
            "authority_consent_acct": [a.to_dict() for a in self.authority_consent_acct],
            "metadata": self.metadata,
        }
