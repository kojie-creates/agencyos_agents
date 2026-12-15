"""
GDPR Art 5 Principles Schema — WQ-UNI-365.

Defines the core data structures for the Art 5 enforcement engine:
  - PrincipleStatus / RiskSignal enums
  - PrincipleResult per-validator output
  - Art5Attestation composite attestation
  - Art5PrinciplesSchema (EVF-compatible wrapper)

Regulatory basis:
  - Regulation (EU) 2016/679 (GDPR), Article 5 — principles relating to
    processing of personal data
  - Art 5(1)(a)–(f): lawfulness, fairness, transparency; purpose limitation;
    data minimisation; accuracy; storage limitation; integrity and
    confidentiality; accountability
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

class PrincipleStatus(str, enum.Enum):
    """Outcome of a single principle validator."""
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


class RiskSignal(str, enum.Enum):
    """
    Three-state risk signal per principle.

    Used in the EVF v2 attestation format for per-domain risk signals.
    """
    NOT_PRESENT = "not_present"          # principle satisfied
    INDICATOR_PRESENT = "indicator_present"  # principle NOT satisfied
    PARTIAL_UNCLEAR = "partial_unclear"  # provisionally satisfied, evidence gaps


# ---------------------------------------------------------------------------
# PrincipleResult
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PrincipleResult:
    """
    Result of a single Art 5 principle validator.

    principle_id:   Identifier matching the validator's principle_id.
    status:         PASSED / FAILED / INCONCLUSIVE.
    risk_signal:    NOT_PRESENT / INDICATOR_PRESENT / PARTIAL_UNCLEAR.
    detail:         Human-readable explanation of the assessment.
    breach_events:  List of breach events emitted (StorageLimitationValidator
                    emits StorageLimitationBreach when retention is exceeded).
    """
    principle_id: str
    status: PrincipleStatus
    risk_signal: RiskSignal
    detail: str
    breach_events: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "principle_id": self.principle_id,
            "status": self.status.value,
            "risk_signal": self.risk_signal.value,
            "detail": self.detail,
            "breach_events": [e.to_dict() for e in self.breach_events],
        }


# ---------------------------------------------------------------------------
# Art5Attestation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art5Attestation:
    """
    Composite GDPR Art 5 attestation.

    Produced by Art5PrinciplesAggregator from 7 independent principle results.
    This is the artifact persisted to the attestation store and consumed by
    downstream Articles (Art 22, Art 25) as the legitimacy_basis signal.

    Attestation schema fields compatible with ATTESTATION_EXISTS condition
    evaluator (control_id + system_id on the serialized dict).

    Fields:
      attestation_id:       UUID, unique per assessment cycle.
      processing_activity_id: Identifier of the processing activity assessed.
      principle_results:   dict[principle_id -> PrincipleResult] for all 7.
      composite_pass:      True iff all non-inconclusive principles passed.
      legitimacy_basis:    True iff lawfulness AND purpose_limitation both PASSED.
                           This is the specific flag consumed by Art 22 and Art 25.
      accountability_logged: True iff accountability principle passed.
      assessed_at:         ISO8601 UTC timestamp of assessment.
      window_end:          ISO8601 UTC — validity boundary for ATTESTATION_NONEXPIRED.
    """
    attestation_id: str
    processing_activity_id: str
    principle_results: dict
    composite_pass: bool
    legitimacy_basis: bool
    accountability_logged: bool
    assessed_at: str
    window_end: str

    # ---- EVF condition store interface ----

    @property
    def control_id(self) -> str:
        """control_id used in ATTESTATION_EXISTS condition lookups."""
        return "art5_legitimacy_basis"

    @property
    def system_id(self) -> str:
        """system_id matching the processing_activity_id."""
        return self.processing_activity_id

    # ---- Serialization ----

    def to_dict(self) -> dict:
        return {
            "attestation_id": self.attestation_id,
            "processing_activity_id": self.processing_activity_id,
            "control_id": self.control_id,
            "system_id": self.system_id,
            "composite_pass": self.composite_pass,
            "legitimacy_basis": self.legitimacy_basis,
            "accountability_logged": self.accountability_logged,
            "assessed_at": self.assessed_at,
            "window_end": self.window_end,
            "principle_results": {
                pid: pr.to_dict() for pid, pr in self.principle_results.items()
            },
        }


# ---------------------------------------------------------------------------
# Art5PrinciplesSchema — EVF schema wrapper
# ---------------------------------------------------------------------------

class Art5PrinciplesSchema:
    """
    EVF-compatible schema wrapper for Art 5 principles.

    Art 5 maps to the 10 EVF v2 domains as follows:

      Lawfulness           -> legal_and_liability_exposure
      Purpose Limitation   -> execution_boundary_ownership
      Data Minimisation    -> system_complexity
      Storage Limitation   -> drift_and_continuous_validity
      Accuracy             -> evidence_quality
      Integrity           -> adversarial_robustness
      Accountability       -> gate_integrity_under_pressure

    The schema exposes these as a flat field list for EVFSubmissionEngine
    compatibility, and provides domain-to-principle mapping helpers.
    """

    SCHEMA_ID = "gdpr-art5-v1"
    VERSION = "1.0.0"

    PRINCIPLE_DOMAIN_MAP: dict[str, str] = {
        "lawfulness":          "legal_and_liability_exposure",
        "purpose_limitation":   "execution_boundary_ownership",
        "data_minimisation":   "system_complexity",
        "storage_limitation":  "drift_and_continuous_validity",
        "accuracy":            "evidence_quality",
        "integrity":           "adversarial_robustness",
        "accountability":      "gate_integrity_under_pressure",
    }

    @classmethod
    def get_principle_domains(cls) -> list[str]:
        return list(cls.PRINCIPLE_DOMAIN_MAP.values())

    @classmethod
    def get_evf_domains(cls) -> list[str]:
        """Return the list of EVF domain strings covered by this schema."""
        return list(cls.PRINCIPLE_DOMAIN_MAP.values())

    @property
    def schema_id(self) -> str:
        """EVF schema identifier — required by EVFSubmissionEngine interface."""
        return self.SCHEMA_ID

    @property
    def domains(self) -> list:
        """EVF domains covered by this schema — required by EVFSchema interface."""
        return self.get_evf_domains()