"""
GDPR Art 22 Automated Decision-Making Schema — WQ-UNI-367.

Defines core data structures for the Art 22 enforcement engine:
  - GateVerdict: APPROVED | BLOCKED | CONDITIONAL_APPROVED
  - ExceptionType: 4 exception categories
  - ExceptionResult: per-exception evaluator output
  - Art22Attestation: composite attestation consumed by downstream gates
  - Art22Schema: EVF v2 10-domain compatible wrapper

Regulatory basis:
  - Regulation (EU) 2016/679 (GDPR), Article 22
  - Art 22(1): automated decisions producing legal/significant effects
  - Art 22(2)(a)-(c): exception conditions
  - Art 5(1)(a)-(b): legitimacy basis as hard precondition for Art 22
"""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class GateVerdict(str, enum.Enum):
    """
    Three-tier gate verdict for Art 22 decisions.

    APPROVED:
        Automated decision is permissible. Art 22 does not apply (threshold
        not met) or one or more exception conditions apply.

    BLOCKED:
        Automated decision is not permissible. Decision is in scope, no
        exception applies, and human review is required before proceeding.

    CONDITIONAL_APPROVED:
        Automated decision may proceed only with a valid HumanReviewSubmission
        recorded and the gate re-evaluated.
    """
    APPROVED = "approved"
    BLOCKED = "blocked"
    CONDITIONAL_APPROVED = "conditional_approved"


class ExceptionType(str, enum.Enum):
    """
    Four exception conditions under Art 22(2).

    Each exception is independently evaluated. If ANY exception applies,
    the gate may pass to APPROVED (subject to Art 5 precondition).
    """
    EXPLICIT_CONSENT = "explicit_consent"          # Art 22(2)(a)
    CONTRACT_PERFORMANCE = "contract_performance"   # Art 22(2)(b)
    LEGAL_AUTHORITY = "legal_authority"             # Art 22(2)(c)
    VITAL_INTERESTS = "vital_interests"             # Art 22(2)(c)


# ---------------------------------------------------------------------------
# ExceptionResult
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ExceptionResult:
    """
    Result of a single exception evaluator.

    Fields:
        exception_type: Which exception was evaluated.
        applies: True if the exception condition is satisfied.
        reason: Human-readable explanation of the determination.
        evidence_refs: Optional list of attestation references used.
    """
    exception_type: ExceptionType
    applies: bool
    reason: str
    evidence_refs: tuple = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "exception_type": self.exception_type.value,
            "applies": self.applies,
            "reason": self.reason,
            "evidence_refs": list(self.evidence_refs),
        }


# ---------------------------------------------------------------------------
# Art22Attestation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art22Attestation:
    """
    Composite GDPR Art 22 attestation.

    Produced by Art22Engine.run_assessment(). This is the primary artifact
    persisted to the attestation store and consumed by:
      - ATTESTATION_EXISTS condition evaluators for downstream gates
      - Human review workflow for BLOCKED decisions

    Attestation schema fields compatible with ATTESTATION_EXISTS condition
    evaluator (control_id + system_id on the serialized dict).

    Fields:
        attestation_id:           UUID, unique per assessment cycle.
        decision_id:              Identifier of the decision assessed.
        processing_activity_id:   Processing activity under assessment.
        scope_determination:      dict with in_scope bool and reason str.
        exception_results:        dict[ExceptionType.value -> ExceptionResult].
        gate_verdict:             APPROVED | BLOCKED | CONDITIONAL_APPROVED.
        human_review_submission:  HumanReviewSubmission if human review was completed.
        art5_legitimacy_basis_verified: True iff Art 5 attestation was verified.
        assessed_at:              ISO8601 UTC timestamp of assessment.
        window_end:               ISO8601 UTC — validity boundary.
        instrument_id:            Always "gdpr-art22-v1".
        instrument_version:       Always "1.0".
    """
    attestation_id: str
    decision_id: str
    processing_activity_id: str
    scope_determination: dict
    exception_results: dict
    gate_verdict: GateVerdict
    human_review_submission: Optional["HumanReviewSubmission"] = None
    art5_legitimacy_basis_verified: bool = False
    assessed_at: str = ""
    window_end: str = ""
    instrument_id: str = "gdpr-art22-v1"
    instrument_version: str = "1.0"

    # ---- EVF condition store interface ----

    @property
    def control_id(self) -> str:
        """control_id used in ATTESTATION_EXISTS condition lookups."""
        return "art22_scope_unblocked"

    @property
    def system_id(self) -> str:
        """system_id matching the processing_activity_id."""
        return self.processing_activity_id

    # ---- Serialization ----

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "decision_id": self.decision_id,
            "processing_activity_id": self.processing_activity_id,
            "control_id": self.control_id,
            "system_id": self.system_id,
            "scope_determination": self.scope_determination,
            "exception_results": {
                k: v.to_dict() for k, v in self.exception_results.items()
            },
            "gate_verdict": self.gate_verdict.value,
            "human_review_submission": (
                self.human_review_submission.to_dict()
                if self.human_review_submission else None
            ),
            "art5_legitimacy_basis_verified": self.art5_legitimacy_basis_verified,
            "assessed_at": self.assessed_at,
            "window_end": self.window_end,
            "instrument_id": self.instrument_id,
            "instrument_version": self.instrument_version,
        }


# ---------------------------------------------------------------------------
# Art22Schema — EVF schema wrapper
# ---------------------------------------------------------------------------

class Art22Schema:
    """
    EVF-compatible schema wrapper for Art 22.

    Art 22 maps to the following EVF v2 domains:

      legal_and_liability_exposure     — Art 22 creates legal liability for
                                          non-compliant automated decisions
      execution_boundary_ownership      — purpose limitation and data minimisation
                                          apply to automated decision systems
      gate_integrity_under_pressure    — human review workflow maintains
                                          accountability under Art 22(3)

    The schema exposes these as domain mappings for EVFSubmissionEngine
    compatibility.
    """

    SCHEMA_ID = "gdpr-art22-v1"
    VERSION = "1.0.0"

    # Art 22 maps to EVF v2 domains:
    #   - legal_and_liability_exposure: Art 22 creates legal liability for automated decisions
    #   - execution_boundary_ownership: purpose limitation and data minimisation apply
    #   - gate_integrity_under_pressure: human review workflow maintains accountability
    EVF_DOMAIN_MAP: dict[str, str] = {
        "automated_decision_liability":   "legal_and_liability_exposure",
        "decision_purpose_boundary":       "execution_boundary_ownership",
        "human_review_accountability":     "gate_integrity_under_pressure",
    }

    @classmethod
    def get_evf_domains(cls) -> list[str]:
        return list(cls.EVF_DOMAIN_MAP.values())

    @classmethod
    def get_principle_domains(cls) -> list[str]:
        """Alias for get_evf_domains for schema interface compatibility."""
        return cls.get_evf_domains()
