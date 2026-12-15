"""
PSSI LIA Documentation — Legitimate Interest Assessment
======================================================
WQ-UNI-405: Phase 2 — LIA Documentation (pre-activation requirement)

Legal Basis: Art. 6(1)(f) GDPR Legitimate Interest

The LIA must be completed and stored before any PSSI capture hooks are
activated. This is a hard constraint from WQ-UNI-402 (legal clearance).

LIA Documentation Structure:
  1. Purpose test — is the interest legitimate?
  2. Necessity test — is processing necessary for that purpose?
  3. Balancing test — do the data subject's interests override?

HIPAA constraint (from WQ-UNI-402): de-identify trace_id binding before
signal capture if PHI is in scope.

Module provides:
  - LIADocumentation: LIA record with all required sections
  - LIAStatus: lifecycle state machine for LIA completion
  - lia_check(): returns True if LIA is complete and activation is permitted

Admissibility rules:
  1. LIAStatus is an enum — only valid states are allowed.
  2. LIADocumentation is frozen — no mutation after creation.
  3. capture_allowed() returns True only when status == COMPLETE.
  4. All required LIA sections must be non-empty strings.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# LIA Status
# ---------------------------------------------------------------------------

class LIAStatus(str, enum.Enum):
    """
    LIA lifecycle states.

    DRAFT: LIA has been initiated but not finalized.
    IN_REVIEW: LIA is under legal/product review.
    COMPLETE: LIA is finalized and activation is permitted.
    SUPERSEDED: LIA has been replaced by a newer version.
    """
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    COMPLETE = "complete"
    SUPERSEDED = "superseded"


# ---------------------------------------------------------------------------
# LIA Data Structures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LIAComplianceSection:
    """Individual compliance section of the LIA."""
    purpose_test: str
    necessity_test: str
    balancing_test: str
    safeguards: str
    conclusion: str


@dataclass(frozen=True)
class LIADocumentation:
    """
    Legitimate Interest Assessment documentation.

    Required per Art. 6(1)(f) GDPR before PSSI capture hooks activate.
    This is a pre-activation gate — no signal capture may begin until
    LIAStatus == COMPLETE.

    Sections:
      - legal_basis: Citation to Art. 6(1)(f) and Recital 47.
      - compliance: Three-part test (purpose, necessity, balancing).
      - hipaa_note: HIPAA de-identification requirement for PHI scope.
      - consent_surface: Design of the user-facing consent mechanism.
      - data_retention: TTL policy (30-90 day rolling window per WQ-UNI-404).
      - status: Current LIA lifecycle state.
    """
    lia_id: str
    created_at: datetime
    updated_at: datetime
    legal_basis: str
    compliance: LIAComplianceSection
    hipaa_note: Optional[str]
    consent_surface: str
    data_retention_policy: str   # e.g., "30-90 day rolling window"
    status: LIAStatus
    version: str

    @property
    def capture_allowed(self) -> bool:
        """True when LIA is complete and capture hooks may activate."""
        return self.status == LIAStatus.COMPLETE


# ---------------------------------------------------------------------------
# LIA Factory
# ---------------------------------------------------------------------------

class LIADocumentBuilder:
    """
    Builder for LIADocumentation.

    Validates required fields and produces a frozen LIADocumentation.
    """

    def __init__(self, lia_id: str) -> None:
        self._lia_id = lia_id
        self._legal_basis: Optional[str] = None
        self._purpose_test: Optional[str] = None
        self._necessity_test: Optional[str] = None
        self._balancing_test: Optional[str] = None
        self._safeguards: Optional[str] = None
        self._conclusion: Optional[str] = None
        self._hipaa_note: Optional[str] = None
        self._consent_surface: Optional[str] = None
        self._data_retention_policy: Optional[str] = None
        self._status = LIAStatus.DRAFT
        self._version = "1.0"

    def set_legal_basis(self, text: str) -> "LIADocumentBuilder":
        self._legal_basis = text
        return self

    def set_purpose_test(self, text: str) -> "LIADocumentBuilder":
        self._purpose_test = text
        return self

    def set_necessity_test(self, text: str) -> "LIADocumentBuilder":
        self._necessity_test = text
        return self

    def set_balancing_test(self, text: str) -> "LIADocumentBuilder":
        self._balancing_test = text
        return self

    def set_safeguards(self, text: str) -> "LIADocumentBuilder":
        self._safeguards = text
        return self

    def set_conclusion(self, text: str) -> "LIADocumentBuilder":
        self._conclusion = text
        return self

    def set_hipaa_note(self, text: str) -> "LIADocumentBuilder":
        self._hipaa_note = text
        return self

    def set_consent_surface(self, text: str) -> "LIADocumentBuilder":
        self._consent_surface = text
        return self

    def set_data_retention_policy(self, text: str) -> "LIADocumentBuilder":
        self._data_retention_policy = text
        return self

    def set_status(self, status: LIAStatus) -> "LIADocumentBuilder":
        self._status = status
        return self

    def set_version(self, version: str) -> "LIADocumentBuilder":
        self._version = version
        return self

    def build(self) -> LIADocumentation:
        """Build and return the LIADocumentation. Raises ValueError if required fields are missing."""
        required = {
            "legal_basis": self._legal_basis,
            "purpose_test": self._purpose_test,
            "necessity_test": self._necessity_test,
            "balancing_test": self._balancing_test,
            "safeguards": self._safeguards,
            "conclusion": self._conclusion,
            "consent_surface": self._consent_surface,
            "data_retention_policy": self._data_retention_policy,
        }
        missing = [k for k, v in required.items() if not v]
        if missing:
            raise ValueError(
                f"LIA documentation is missing required fields: {missing}"
            )

        compliance = LIAComplianceSection(
            purpose_test=self._purpose_test,
            necessity_test=self._necessity_test,
            balancing_test=self._balancing_test,
            safeguards=self._safeguards,
            conclusion=self._conclusion,
        )

        now = datetime.now(timezone.utc)
        return LIADocumentation(
            lia_id=self._lia_id,
            created_at=now,
            updated_at=now,
            legal_basis=self._legal_basis,
            compliance=compliance,
            hipaa_note=self._hipaa_note,
            consent_surface=self._consent_surface,
            data_retention_policy=self._data_retention_policy,
            status=self._status,
            version=self._version,
        )


# ---------------------------------------------------------------------------
# LIA Check Utility
# ---------------------------------------------------------------------------

def lia_check(lia: Optional[LIADocumentation]) -> bool:
    """
    Returns True if the provided LIA permits signal capture activation.

    Shorthand for: lia is not None and lia.capture_allowed
    """
    return lia is not None and lia.capture_allowed