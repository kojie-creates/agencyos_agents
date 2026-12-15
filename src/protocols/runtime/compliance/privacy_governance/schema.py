# WQ-UNI-108
"""
WQ-UNI-108 — SOC 2 Privacy Governance Schema.

Defines frozen dataclasses and enumerations used throughout the privacy
governance assessment layer (SOC 2 TSC P1.x Privacy Criteria).

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. PrivacyAssessment carries an ISO8601 generated_at timestamp.
  4. Scope determination is explicit — no assumptions about in-scope status.
  5. References existing controls before defining new ones (WQ-UNI-090 HIPAA alignment).

SOC 2 Trust Services Criteria — Privacy (P1.x):
  P1.1  — Notice: Entity provides notice about privacy practices.
  P1.2  — Choice and Consent: Entity obtains consent for collection/use.
  P1.3  — Collection: Personal information collected is relevant.
  P1.4  — Use, Retention, Disposal: PI used for purposes agreed.
  P1.5  — Access: Individuals can access their PI for review/correction.
  P1.6  — Disclosure to Third Parties: PI disclosed only with consent.
  P1.7  — Quality: Entity maintains accurate, complete PI.
  P1.8  — Monitoring: Entity monitors compliance with privacy practices.
  P1.9  — Enforcement: Entity has procedures for addressing concerns.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List, Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class PrivacyScope(str, enum.Enum):
    """
    Enumeration of privacy scope determination outcomes.

    Used to explicitly determine whether a privacy criterion applies to the
    system under assessment. No assumptions are made — scope must be
    explicitly determined as in_scope or out_of_scope.

    Values:
        in_scope      — Criterion applies and requires assessment.
        out_of_scope  — Criterion does not apply (must document rationale).
        undetermined  — Scope not yet determined — requires Product Steward review.
    """
    in_scope = "in_scope"
    out_of_scope = "out_of_scope"
    undetermined = "undetermined"


class PrivacyCriterionId(str, enum.Enum):
    """
    Enumeration of SOC 2 TSC Privacy Criteria identifiers.

    References: AICPA Trust Services Criteria — Privacy (TSP section 100).
    """
    P1_1 = "P1.1"       # Notice
    P1_2 = "P1.2"       # Choice and Consent
    P1_3 = "P1.3"       # Collection
    P1_4 = "P1.4"       # Use, Retention, Disposal
    P1_5 = "P1.5"       # Access
    P1_6 = "P1.6"       # Disclosure to Third Parties
    P1_7 = "P1.7"       # Quality
    P1_8 = "P1.8"       # Monitoring
    P1_9 = "P1.9"       # Enforcement
    P5_1 = "P5.1"       # Use, Retention, Disposal (Privacy — separate from P1.4)
    P5_2 = "P5.2"       # Retention
    P5_3 = "P5.3"       # Disposal


class ControlStatus(str, enum.Enum):
    """
    Compliance status for a privacy control mapping.

    Values:
        compliant       — Control fully satisfies the privacy criterion.
        non_compliant   — Control does not satisfy the privacy criterion.
        partial         — Control partially satisfies the criterion.
        not_applicable  — Control does not apply (scope determined out).
    """
    compliant = "compliant"
    non_compliant = "non_compliant"
    partial = "partial"
    not_applicable = "not_applicable"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PrivacyCriterion:
    """
    Immutable definition of a SOC 2 Privacy Criterion (P1.x).

    Fields:
        criterion_id:   The PrivacyCriterionId (e.g., "P1.1").
        title:          Short title for the criterion (e.g., "Notice").
        description:    Full description of the privacy criterion.
        hipaa_ref:      Optional reference to HIPAA Privacy Rule section
                        (aligns with WQ-UNI-090 HIPAA NPP work).
        existing_control_ref: Optional reference to an existing internal
                        control that addresses this criterion (reference
                        existing controls before defining new ones).
    """
    criterion_id: PrivacyCriterionId
    title: str
    description: str
    hipaa_ref: Optional[str] = None
    existing_control_ref: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "criterion_id": self.criterion_id.value,
            "title": self.title,
            "description": self.description,
            "hipaa_ref": self.hipaa_ref,
            "existing_control_ref": self.existing_control_ref,
        }


@dataclass(frozen=True)
class PrivacyControlMapping:
    """
    Immutable mapping of an internal control to a SOC 2 Privacy Criterion.

    Fields:
        control_id:         Internal identifier for the control.
        criterion:          The PrivacyCriterion this mapping addresses.
        scope:              PrivacyScope determination (explicit, no assumptions).
        status:             ControlStatus for this mapping.
        rationale:          Rationale for scope determination or status.
        hipaa_alignment:    Optional reference to HIPAA alignment (WQ-UNI-090).
    """
    control_id: str
    criterion: PrivacyCriterionId
    scope: PrivacyScope
    status: ControlStatus
    rationale: str
    hipaa_alignment: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "criterion": self.criterion.value,
            "scope": self.scope.value,
            "status": self.status.value,
            "rationale": self.rationale,
            "hipaa_alignment": self.hipaa_alignment,
        }


@dataclass(frozen=True)
class PrivacyScopeAssessment:
    """
    Immutable record of a scope determination for a privacy criterion.

    This is the primary output of assess_scope() — explicitly documents
    whether each P1.x criterion is in or out of scope with rationale.

    Fields:
        criterion_id:       The PrivacyCriterionId being assessed.
        scope:              PrivacyScope determination (in_scope or out_of_scope).
        rationale:          Written justification for the scope determination.
        assessed_at:        ISO8601 UTC timestamp of the assessment.
        assessor_id:        Identifier of the assessor (e.g., agent ID).
    """
    criterion_id: PrivacyCriterionId
    scope: PrivacyScope
    rationale: str
    assessed_at: str
    assessor_id: str

    def to_dict(self) -> dict:
        return {
            "criterion_id": self.criterion_id.value,
            "scope": self.scope.value,
            "rationale": self.rationale,
            "assessed_at": self.assessed_at,
            "assessor_id": self.assessor_id,
        }


@dataclass(frozen=True)
class PrivacyAssessment:
    """
    Immutable report aggregating all privacy control mappings and scope
    assessments for a privacy governance run.

    This is the primary output of generate_assessment() — combines scope
    determinations with control mappings for a complete privacy posture.

    Fields:
        mappings:           Tuple of PrivacyControlMapping records.
        scope_assessments:  Tuple of PrivacyScopeAssessment records.
        generated_at:       ISO8601 UTC timestamp when generated.
        overall_privacy_posture: Aggregate status string derived from mappings:
                                "compliant", "non_compliant", "partial",
                                or "scope_limited" (if most criteria out of scope).
    """
    mappings: tuple[PrivacyControlMapping, ...]
    scope_assessments: tuple[PrivacyScopeAssessment, ...]
    generated_at: str
    overall_privacy_posture: str

    def to_dict(self) -> dict:
        return {
            "mappings": [m.to_dict() for m in self.mappings],
            "scope_assessments": [s.to_dict() for s in self.scope_assessments],
            "generated_at": self.generated_at,
            "overall_privacy_posture": self.overall_privacy_posture,
        }
