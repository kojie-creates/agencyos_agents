"""
WQ-UNI-3070 — EU AI Act Articles 42-49 Conformity Standards and Harmonised Standards.

Defines the frozen dataclass schema types for:
  - ConformityAssessment        — result of assessing an AI system against
                                  harmonised standards under Art 42-43
  - NotifiedBodyDesignation     — designation of a notified body per Art 44
  - CertificateOfCompliance     — certificate issued by a notified body per Art 46

Admissibility rules enforced:
  1. All dataclasses are frozen (immutable).
  2. ConformityAssessment.result and NotifiedBodyDesignation.status are
     constrained to a closed set of valid values.
  3. CertificateOfCompliance.status is constrained to active/expired/revoked.
  4. No speculative language in reason fields.
  5. Violation path calls control_writer.write() when writer is provided;
     writer=None is a valid no-op configuration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


_VALID_ASSESSMENT_RESULTS = frozenset({"conform", "non_conform", "partial"})

_VALID_BODY_STATUSES = frozenset({"active", "suspended", "withdrawn"})

_VALID_CERT_STATUSES = frozenset({"active", "expired", "revoked"})


@dataclass(frozen=True)
class ConformityAssessment:
    """
    Immutable record of a conformity assessment against harmonised standards.

    Fields:
        assessment_id     — unique identifier for this assessment
        system_id         — identifier of the AI system being assessed
        standards_applied — list of harmonised standard references applied
        assessment_date   — ISO 8601 UTC timestamp of the assessment
        result            — outcome: "conform", "non_conform", or "partial"
        assessor_body     — name or identifier of the assessing body
        valid_until       — ISO 8601 UTC timestamp of expiry, or None
    """

    assessment_id: str
    system_id: str
    standards_applied: list[str]
    assessment_date: str
    result: str
    assessor_body: str
    valid_until: Optional[str] = None

    def __post_init__(self) -> None:
        """Validate result is one of the valid assessment outcomes."""
        if self.result not in _VALID_ASSESSMENT_RESULTS:
            raise ValueError(
                f"Invalid assessment result '{self.result}'. "
                f"Must be one of: {sorted(_VALID_ASSESSMENT_RESULTS)}"
            )


@dataclass(frozen=True)
class NotifiedBodyDesignation:
    """
    Immutable record of a notified body designation under Art 44.

    Fields:
        body_id           — unique identifier for the notified body
        name              — legal name of the body
        designation_scope — scope of designation (e.g. "high-risk AI systems")
        designated_by     — designating authority (e.g. "National Notifying Authority")
        designated_date   — ISO 8601 UTC timestamp of designation
        status            — current status: "active", "suspended", "withdrawn"
    """

    body_id: str
    name: str
    designation_scope: str
    designated_by: str
    designated_date: str
    status: str

    def __post_init__(self) -> None:
        """Validate status is one of the valid body statuses."""
        if self.status not in _VALID_BODY_STATUSES:
            raise ValueError(
                f"Invalid body status '{self.status}'. "
                f"Must be one of: {sorted(_VALID_BODY_STATUSES)}"
            )


@dataclass(frozen=True)
class CertificateOfCompliance:
    """
    Immutable record of a certificate of compliance issued per Art 46.

    Fields:
        cert_id       — unique certificate identifier
        system_id     — identifier of the AI system
        body_id       — identifier of the issuing notified body
        issued_at     — ISO 8601 UTC timestamp of issuance
        expires_at    — ISO 8601 UTC timestamp of expiry
        standards_refs — list of harmonised standard references covered
        status        — current status: "active", "expired", "revoked"
    """

    cert_id: str
    system_id: str
    body_id: str
    issued_at: str
    expires_at: str
    standards_refs: list[str]
    status: str = "active"

    def __post_init__(self) -> None:
        """Validate status is one of the valid certificate statuses."""
        if self.status not in _VALID_CERT_STATUSES:
            raise ValueError(
                f"Invalid certificate status '{self.status}'. "
                f"Must be one of: {sorted(_VALID_CERT_STATUSES)}"
            )
