# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/fair_principles_schema.py -- WQ-UNI-390

PIPEDA (Personal Information Protection and Electronic Documents Act)
Fair Information Principles — Schema Definitions.

PIPEDA Schedule 1 contains 10 fair information principles:
  1. Accountability
  2. Identifying Purposes
  3. Consent
  4. Limiting Collection
  5. Limiting Use, Disclosure, Retention
  6. Accuracy
  7. Safeguards
  8. Openness
  9. Individual Access
  10. Challenging Compliance

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - PIPEDA (Personal Information Protection and Electronic Documents Act)
    - Schedule 1: Fair Information Principles
    - In force since 2000, amended 2015
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# PIPEDA Fair Information Principles
# ---------------------------------------------------------------------------

class PIPEDAPrinciple(str, Enum):
    """
    PIPEDA Schedule 1 Fair Information Principles.

    Values:
        ACCOUNTABILITY          -- Principle 1: Accountability
        IDENTIFYING_PURPOSES    -- Principle 2: Identifying Purposes
        CONSENT                 -- Principle 3: Consent
        LIMITING_COLLECTION     -- Principle 4: Limiting Collection
        LIMITING_USE            -- Principle 5: Limiting Use, Disclosure, Retention
        ACCURACY                -- Principle 6: Accuracy
        SAFEGUARDS              -- Principle 7: Safeguards
        OPENNESS                -- Principle 8: Openness
        INDIVIDUAL_ACCESS       -- Principle 9: Individual Access
        CHALLENGING_COMPLIANCE  -- Principle 10: Challenging Compliance
    """
    ACCOUNTABILITY = "accountability"
    IDENTIFYING_PURPOSES = "identifying_purposes"
    CONSENT = "consent"
    LIMITING_COLLECTION = "limiting_collection"
    LIMITING_USE = "limiting_use"
    ACCURACY = "accuracy"
    SAFEGUARDS = "safeguards"
    OPENNESS = "openness"
    INDIVIDUAL_ACCESS = "individual_access"
    CHALLENGING_COMPLIANCE = "challenging_compliance"


# ---------------------------------------------------------------------------
# PIPEDA Compliance Status
# ---------------------------------------------------------------------------

class PIPEDAComplianceStatus(str, Enum):
    """
    PIPEDA compliance status for a principle assessment.

    Values:
        COMPLIANT        — Principle fully satisfied
        NON_COMPLIANT   — Principle not satisfied
        PARTIAL         — Principle partially satisfied
        NOT_APPLICABLE  — Principle does not apply
    """
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    PARTIAL = "partial"
    NOT_APPLICABLE = "not_applicable"


# ---------------------------------------------------------------------------
# PIPEDA Fairness Assessment
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDAFairnessAssessment:
    """
    Immutable record of a PIPEDA fair information principle assessment.

    Fields:
        principle:           The PIPEDAPrinciple being assessed.
        compliant:           True if the principle is satisfied.
        gaps:                Tuple of identified compliance gaps.
        remediation_required: Tuple of remediation actions required.
        assessed_at:         ISO8601 UTC timestamp.
        assessor_id:         Identifier of the assessor.

    Admissibility rules:
        - principle is required from PIPEDAPrinciple enum
        - gaps and remediation_required are non-empty tuples when compliant=False
        - assessed_at must be ISO8601 UTC
    """
    principle: PIPEDAPrinciple
    compliant: bool
    gaps: tuple[str, ...]
    remediation_required: tuple[str, ...]
    assessed_at: str
    assessor_id: str = "PIPEDAFairPrinciplesEngine"

    def to_dict(self) -> dict:
        return {
            "principle": self.principle.value,
            "compliant": self.compliant,
            "gaps": list(self.gaps),
            "remediation_required": list(self.remediation_required),
            "assessed_at": self.assessed_at,
            "assessor_id": self.assessor_id,
        }


# ---------------------------------------------------------------------------
# PIPEDA Individual Access Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PIPEDAIndividualAccessRecord:
    """
    Immutable record of a PIPEDA individual access assessment.

    Fields:
        system_id:       Unique identifier of the system under assessment.
        access_provided: True if individual access is provided.
        access_form:     Form of access: "manual" | "automated" | "portal"
        assessed_at:      ISO8601 UTC timestamp.

    Admissibility rules:
        - assessed_at must be ISO8601 UTC
    """
    system_id: str
    access_provided: bool
    access_form: str
    assessed_at: str

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "access_provided": self.access_provided,
            "access_form": self.access_form,
            "assessed_at": self.assessed_at,
        }
