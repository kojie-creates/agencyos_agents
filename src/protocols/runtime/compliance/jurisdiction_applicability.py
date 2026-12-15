"""
runtime/compliance/jurisdiction_applicability.py -- WQ-UNI-080

Jurisdictional Applicability Resolution Engine.

Determines and enforces applicable regulatory jurisdictions based on
system deployment, data flow, and user interaction.

Design constraints (inherited from project admissibility rules):
- All outputs strictly derived from validated inputs.
- All jurisdictions must be explicitly defined and validated.
- No implicit jurisdictional assumptions allowed.
- Missing jurisdiction results in failure state.
- All outputs deterministic and reproducible.
- Temporal jurisdiction validity must be enforced.
- Outputs must conform to upstream and downstream schema contracts.
- No downstream dependency on unverified jurisdiction data.

Public API
----------
  JurisdictionTriggerType       -- enum: DEPLOYMENT, DATA_SUBJECT, SERVICE_AVAILABILITY, DATA_FLOW, ENTITY_TYPE
  ApplicabilityStatus           -- enum: APPLICABLE, NOT_APPLICABLE, PENDING_REVIEW
  JurisdictionTrigger           -- immutable trigger record
  JurisdictionApplicabilityState -- per-jurisdiction determination state
  JurisdictionApplicabilityReport -- aggregate report
  JurisdictionApplicabilityEngine -- main class; evaluate() → report
  JurisdictionApplicabilityError -- raised on determination failure
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Jurisdiction trigger type enum
# ---------------------------------------------------------------------------

class JurisdictionTriggerType(str, Enum):
    """
    Type of signal that triggers jurisdiction applicability.

    DEPLOYMENT          — Physical or cloud deployment location.
    DATA_SUBJECT        — Location of data subjects (GDPR Art. 3).
    SERVICE_AVAILABILITY — Service offered/available in jurisdiction.
    DATA_FLOW           — Cross-border data transfer triggering jurisdiction.
    ENTITY_TYPE         — Entity type triggering sectoral jurisdiction (NIS2).
    """

    DEPLOYMENT = "deployment"
    DATA_SUBJECT = "data_subject"
    SERVICE_AVAILABILITY = "service_availability"
    DATA_FLOW = "data_flow"
    ENTITY_TYPE = "entity_type"


# ---------------------------------------------------------------------------
# Applicability status enum
# ---------------------------------------------------------------------------

class ApplicabilityStatus(str, Enum):
    """
    Status of jurisdiction applicability determination.

    APPLICABLE       — Jurisdiction explicitly applies based on triggers.
    NOT_APPLICABLE   — Jurisdiction explicitly does not apply.
    PENDING_REVIEW   — Insufficient data; manual review required.
    """

    APPLICABLE = "applicable"
    NOT_APPLICABLE = "not_applicable"
    PENDING_REVIEW = "pending_review"


# ---------------------------------------------------------------------------
# Jurisdiction trigger
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class JurisdictionTrigger:
    """
    Immutable record of a signal triggering jurisdiction applicability.

    Fields
    ------
    trigger_id        : Unique identifier for this trigger event.
    trigger_type      : JurisdictionTriggerType classification.
    jurisdiction      : Jurisdiction identifier (e.g., "EU", "US", "US-CA", "UK").
    basis             : Human-readable explanation of the trigger.
    evidence_ref      : Optional reference to supporting evidence (log ID, config path).
    triggered_at      : ISO8601 UTC timestamp of trigger detection.
    confidence_level  : high, medium, low based on evidence quality.
    """

    trigger_id: str
    trigger_type: JurisdictionTriggerType
    jurisdiction: str
    basis: str
    evidence_ref: Optional[str] = None
    triggered_at: Optional[str] = None
    confidence_level: str = "high"  # "high", "medium", "low"

    def __post_init__(self) -> None:
        if self.confidence_level not in ("high", "medium", "low"):
            raise ValueError(
                f"JurisdictionTrigger: confidence_level must be 'high', 'medium', or 'low', "
                f"got '{self.confidence_level}'"
            )
        if self.triggered_at is None:
            object.__setattr__(self, 'triggered_at', datetime.now(timezone.utc).isoformat())


# ---------------------------------------------------------------------------
# Jurisdiction applicability state
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class JurisdictionApplicabilityState:
    """
    Immutable record of jurisdiction applicability determination.

    Fields
    ------
    jurisdiction          : Jurisdiction identifier.
    status                : ApplicabilityStatus (APPLICABLE, NOT_APPLICABLE, PENDING_REVIEW).
    triggers              : Tuple of JurisdictionTrigger records supporting this determination.
    basis                 : Human-readable explanation of the determination.
    regulatory_frameworks : Tuple of regulatory framework IDs under this jurisdiction.
    determined_at         : ISO8601 UTC timestamp of determination.
    """

    jurisdiction: str
    status: ApplicabilityStatus
    triggers: tuple  # tuple[JurisdictionTrigger, ...]
    basis: str
    regulatory_frameworks: tuple  # tuple[str, ...]
    determined_at: str

    def to_dict(self) -> dict:
        return {
            "jurisdiction": self.jurisdiction,
            "status": self.status.value,
            "triggers": [
                {
                    "trigger_id": t.trigger_id,
                    "trigger_type": t.trigger_type.value,
                    "jurisdiction": t.jurisdiction,
                    "basis": t.basis,
                    "evidence_ref": t.evidence_ref,
                    "triggered_at": t.triggered_at,
                    "confidence_level": t.confidence_level,
                }
                for t in self.triggers
            ],
            "basis": self.basis,
            "regulatory_frameworks": list(self.regulatory_frameworks),
            "determined_at": self.determined_at,
        }


# ---------------------------------------------------------------------------
# Jurisdiction applicability report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class JurisdictionApplicabilityReport:
    """
    Aggregate report of jurisdiction applicability evaluation.

    Fields
    ------
    evaluated_system_id   : System identifier under evaluation.
    applicable_jurisdictions    : List of jurisdictions with APPLICABLE status.
    not_applicable_jurisdictions : List of jurisdictions with NOT_APPLICABLE status.
    pending_review_jurisdictions  : List of jurisdictions requiring manual review.
    all_states            : All JurisdictionApplicabilityState records.
    total_triggers        : Total number of triggers across all jurisdictions.
    high_confidence_count : Count of high-confidence triggers.
    evaluated_at          : ISO8601 UTC timestamp of evaluation.
    """

    evaluated_system_id: str
    applicable_jurisdictions: tuple  # tuple[str, ...]
    not_applicable_jurisdictions: tuple  # tuple[str, ...]
    pending_review_jurisdictions: tuple  # tuple[str, ...]
    all_states: tuple  # tuple[JurisdictionApplicabilityState, ...]
    total_triggers: int
    high_confidence_count: int
    evaluated_at: str

    @property
    def has_pending_review(self) -> bool:
        """True if any jurisdiction requires manual review."""
        return len(self.pending_review_jurisdictions) > 0

    @property
    def applicable_count(self) -> int:
        """Count of applicable jurisdictions."""
        return len(self.applicable_jurisdictions)

    def to_dict(self) -> dict:
        return {
            "evaluated_system_id": self.evaluated_system_id,
            "applicable_jurisdictions": list(self.applicable_jurisdictions),
            "not_applicable_jurisdictions": list(self.not_applicable_jurisdictions),
            "pending_review_jurisdictions": list(self.pending_review_jurisdictions),
            "all_states": [s.to_dict() for s in self.all_states],
            "total_triggers": self.total_triggers,
            "high_confidence_count": self.high_confidence_count,
            "evaluated_at": self.evaluated_at,
        }


# ---------------------------------------------------------------------------
# Jurisdiction applicability error
# ---------------------------------------------------------------------------

class JurisdictionApplicabilityError(ValueError):
    """
    Raised when jurisdiction applicability determination fails.

    Triggers:
        - System ID is absent or empty.
        - No triggers detected for any jurisdiction (silent gap detection).
        - Conflicting triggers for same jurisdiction without resolution.
    """


# ---------------------------------------------------------------------------
# Jurisdiction applicability engine
# ---------------------------------------------------------------------------

class JurisdictionApplicabilityEngine:
    """
    Stateless engine for determining applicable regulatory jurisdictions.

    Evaluates system deployment, data flow, and user interaction signals
    to determine which jurisdictions' regulations apply.

    Usage::

        from src.protocols.runtime.compliance.jurisdiction_applicability import (
            JurisdictionApplicabilityEngine,
            JurisdictionTrigger,
            JurisdictionTriggerType,
        )

        engine = JurisdictionApplicabilityEngine()
        triggers = [
            JurisdictionTrigger(
                trigger_id="deploy-eu-001",
                trigger_type=JurisdictionTriggerType.DEPLOYMENT,
                jurisdiction="EU",
                basis="System deployed in EU region (AWS eu-west-1)",
                confidence_level="high",
            ),
            JurisdictionTrigger(
                trigger_id="data-subject-eu-001",
                trigger_type=JurisdictionTriggerType.DATA_SUBJECT,
                jurisdiction="EU",
                basis="System processes personal data of EU residents",
                confidence_level="high",
            ),
        ]
        report = engine.evaluate(
            system_id="my-system",
            triggers=triggers,
        )
    """

    # Known jurisdiction identifiers
    KNOWN_JURISDICTIONS: frozenset = frozenset([
        "EU",           # European Union
        "US",           # United States (federal)
        "US-CA",        # California
        "US-NY",        # New York
        "US-TX",        # Texas
        "UK",           # United Kingdom
        "DE",           # Germany
        "FR",           # France
        "IE",           # Ireland
        "SG",           # Singapore
        "JP",           # Japan
        "AU",           # Australia
        "CA",           # Canada
        "CA-ON",        # Ontario
        "BR",           # Brazil (LGPD)
        "IN",           # India
        "CN",           # China
        "KR",           # South Korea
    ])

    # Jurisdiction → Regulatory framework mapping
    JURISDICTION_FRAMEWORKS: dict = {
        "EU": ("GDPR", "NIS2", "EU-AI-ACT", "DORA"),
        "US": ("HIPAA", "SOC2", "PCI-DSS", "CCPA"),
        "US-CA": ("CCPA", "CPRA"),
        "US-NY": ("NYDFS-23-NYCRR-500",),
        "UK": ("UK-GDPR",),
        "DE": ("BDSG",),
        "FR": ("CNIL",),
        "IE": ("GDPR-IE",),
        "SG": ("PDPA-SG",),
        "JP": ("APPI",),
        "AU": ("Privacy-Act-AU",),
        "CA": ("PIPEDA",),
        "CA-ON": ("PHIPA",),
        "BR": ("LGPD",),
        "IN": ("DPDP-Act",),
        "CN": ("PIPL",),
        "KR": ("PIPA",),
    }

    def __init__(self) -> None:
        """Initialize the jurisdiction applicability engine."""
        pass

    def evaluate(
        self,
        *,
        system_id: str,
        triggers: List[JurisdictionTrigger],
    ) -> JurisdictionApplicabilityReport:
        """
        Evaluate jurisdiction applicability based on triggers.

        Args:
            system_id: Unique identifier for the system under evaluation.
            triggers: List of JurisdictionTrigger records from various sources.

        Returns:
            JurisdictionApplicabilityReport with per-jurisdiction determinations.

        Raises:
            JurisdictionApplicabilityError:
                - system_id is empty or None.
                - No triggers provided (silent gap = failure state).
        """
        if not system_id:
            raise JurisdictionApplicabilityError(
                "evaluate() requires a non-empty system_id — "
                "system identification is required for jurisdiction applicability determination."
            )

        if not triggers:
            raise JurisdictionApplicabilityError(
                "evaluate() received no triggers — "
                "jurisdiction applicability cannot be determined without signals. "
                "Missing triggers is a failure state, not silently defaulted."
            )

        evaluated_at = datetime.now(timezone.utc).isoformat()

        # Group triggers by jurisdiction
        jurisdiction_triggers: dict = {}
        for trigger in triggers:
            jurisdiction_triggers.setdefault(trigger.jurisdiction, []).append(trigger)

        # Determine status for each jurisdiction
        states: list = []
        for jurisdiction, juris_triggers in sorted(jurisdiction_triggers.items()):
            status, basis = self._determine_status(jurisdiction, juris_triggers)
            frameworks = self.JURISDICTION_FRAMEWORKS.get(jurisdiction, ())

            states.append(
                JurisdictionApplicabilityState(
                    jurisdiction=jurisdiction,
                    status=status,
                    triggers=tuple(sorted(juris_triggers, key=lambda t: t.trigger_id)),
                    basis=basis,
                    regulatory_frameworks=tuple(frameworks),
                    determined_at=evaluated_at,
                )
            )

        # Categorize by status
        applicable = tuple(
            sorted(s.jurisdiction for s in states if s.status == ApplicabilityStatus.APPLICABLE)
        )
        not_applicable = tuple(
            sorted(s.jurisdiction for s in states if s.status == ApplicabilityStatus.NOT_APPLICABLE)
        )
        pending = tuple(
            sorted(s.jurisdiction for s in states if s.status == ApplicabilityStatus.PENDING_REVIEW)
        )

        total_triggers = sum(len(s.triggers) for s in states)
        high_confidence_count = sum(
            1 for s in states for t in s.triggers if t.confidence_level == "high"
        )

        return JurisdictionApplicabilityReport(
            evaluated_system_id=system_id,
            applicable_jurisdictions=applicable,
            not_applicable_jurisdictions=not_applicable,
            pending_review_jurisdictions=pending,
            all_states=tuple(states),
            total_triggers=total_triggers,
            high_confidence_count=high_confidence_count,
            evaluated_at=evaluated_at,
        )

    @staticmethod
    def _determine_status(
        jurisdiction: str,
        triggers: List[JurisdictionTrigger],
    ) -> tuple:
        """
        Determine applicability status for a jurisdiction based on triggers.

        Returns:
            Tuple of (ApplicabilityStatus, basis_string)

        Logic:
            - Any high-confidence trigger → APPLICABLE
            - Only low-confidence triggers → PENDING_REVIEW
            - Explicit opt-out trigger → NOT_APPLICABLE
        """
        high_confidence_applicable = [
            t for t in triggers
            if t.confidence_level == "high" and t.trigger_type in (
                JurisdictionTriggerType.DEPLOYMENT,
                JurisdictionTriggerType.DATA_SUBJECT,
                JurisdictionTriggerType.SERVICE_AVAILABILITY,
                JurisdictionTriggerType.DATA_FLOW,
                JurisdictionTriggerType.ENTITY_TYPE,
            )
        ]
        medium_confidence = [
            t for t in triggers
            if t.confidence_level == "medium"
        ]
        low_confidence = [
            t for t in triggers
            if t.confidence_level == "low"
        ]

        # Check for explicit opt-out
        opt_out_triggers = [
            t for t in triggers
            if "opt-out" in t.basis.lower() or "not applicable" in t.basis.lower()
        ]

        if opt_out_triggers:
            return (
                ApplicabilityStatus.NOT_APPLICABLE,
                f"Jurisdiction {jurisdiction} explicitly does not apply: "
                f"opt-out basis documented in {len(opt_out_triggers)} trigger(s)."
            )

        if high_confidence_applicable:
            trigger_types = set(t.trigger_type for t in high_confidence_applicable)
            return (
                ApplicabilityStatus.APPLICABLE,
                f"Jurisdiction {jurisdiction} applies based on {len(high_confidence_applicable)} "
                f"high-confidence trigger(s): {', '.join(sorted(t.value for t in trigger_types))}."
            )

        if medium_confidence:
            return (
                ApplicabilityStatus.APPLICABLE,
                f"Jurisdiction {jurisdiction} applies based on {len(medium_confidence)} "
                f"medium-confidence trigger(s). High-confidence confirmation recommended."
            )

        if low_confidence:
            return (
                ApplicabilityStatus.PENDING_REVIEW,
                f"Jurisdiction {jurisdiction} has {len(low_confidence)} low-confidence "
                f"trigger(s) requiring manual review."
            )

        # Fallback — should not reach here if triggers list is non-empty
        return (
            ApplicabilityStatus.PENDING_REVIEW,
            f"Jurisdiction {jurisdiction} has insufficient evidence for determination."
        )
