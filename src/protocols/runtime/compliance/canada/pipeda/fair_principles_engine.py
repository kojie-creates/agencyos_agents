# WQ-UNI-390
"""
runtime/compliance/canada/pipeda/fair_principles_engine.py -- WQ-UNI-390

PIPEDA (Personal Information Protection and Electronic Documents Act)
Fair Information Principles Enforcement Engine.

Implements all 10 PIPEDA Schedule 1 fair information principles:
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

from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.canada.pipeda.fair_principles_schema import (
    PIPEDAPrinciple,
    PIPEDAComplianceStatus,
    PIPEDAFairnessAssessment,
    PIPEDAIndividualAccessRecord,
)


# ---------------------------------------------------------------------------
# Principle Keywords — deterministic pattern matching
# ---------------------------------------------------------------------------

# Keywords that indicate accountability mechanisms
_ACCOUNTABILITY_KEYWORDS = (
    "privacy officer", "data protection officer", "accountability",
    "governance", "policy", "compliance", "responsible",
    "designated", "accountable", "oversight",
)

# Keywords that indicate identified purposes
_PURPOSE_KEYWORDS = (
    "purpose", "identified purpose", "specified purpose",
    "stated purpose", "disclosed purpose", "collection purpose",
)

# Keywords that indicate consent mechanisms
_CONSENT_KEYWORDS = (
    "consent", "agreement", "opt-in", "opt in",
    "authorization", "authorised", "permission",
)

# Keywords that indicate limiting collection
_COLLECTION_LIMIT_KEYWORDS = (
    "collection limitation", "data minimization", "minimum necessary",
    "limited collection", "restricted collection", "necessary",
)

# Keywords that indicate use/retention limits
_RETENTION_LIMIT_KEYWORDS = (
    "retention limit", "data retention", "storage limitation",
    "deletion", "purging", "retention period", "time-limited",
)

# Keywords that indicate accuracy mechanisms
_ACCURACY_KEYWORDS = (
    "accuracy", "correct", "up-to-date", "accurate",
    "data quality", "timely", "current",
)

# Keywords that indicate safeguards
_SAFEGUARDS_KEYWORDS = (
    "safeguard", "security", "encryption", "protection",
    "access control", "authentication", "authorization",
    "secure", "protected", "confidential",
)

# Keywords that indicate openness/transparency
_OPENNESS_KEYWORDS = (
    "openness", "transparency", "disclosure", "public policy",
    "public information", "available", "accessible",
)

# Keywords that indicate individual access mechanisms
_ACCESS_KEYWORDS = (
    "access", "individual access", "data access",
    "portability", "right to access", "subject access",
)

# Keywords that indicate challenging compliance mechanisms
_CHALLENGING_COMPLIANCE_KEYWORDS = (
    "challenge", "complaint", "recourse", "remedy",
    "redress", "dispute resolution", "appeal",
)


def _assess_principle_keyword(
    text: str,
    keywords: tuple[str, ...],
    required_count: int = 1,
) -> tuple[bool, list[str]]:
    """
    Assess whether text contains evidence of principle compliance.

    Returns (compliant, matching_keywords).
    """
    t = text.lower()
    matches = [kw for kw in keywords if kw in t]
    return len(matches) >= required_count, matches


# ---------------------------------------------------------------------------
# PIPEDA Fair Principles Engine
# ---------------------------------------------------------------------------

class PIPEDAFairPrinciplesEngine:
    """
    PIPEDA Fair Information Principles enforcement engine.

    Assesses AI systems against all 10 PIPEDA Schedule 1 fair information
    principles using deterministic keyword-based pattern matching.

    AIDA adds AI-specific obligations on top of PIPEDA's privacy baseline.
    PIPEDA is in force and fully enforceable.

    Admissibility rules:
        - All outputs deterministic — keyword matching only, no inference
        - All timestamps ISO8601 UTC
        - All assessments are reproducible for identical inputs
    """

    FRAMEWORK_ID = "PIPEDA"

    def __init__(self) -> None:
        """Initialize the PIPEDA fair principles engine."""
        pass

    def assess_all_principles(
        self,
        system_id: str,
        system_context: dict[str, Any],
    ) -> tuple[PIPEDAFairnessAssessment, ...]:
        """
        Assess a system against all 10 PIPEDA fair information principles.

        Args:
            system_id: Unique identifier of the AI system.
            system_context: Dict with system context fields:
                - privacy_policy: str — privacy policy text
                - data_practices: str — data practices description
                - consent_mechanism: str — consent mechanism description
                - safeguards: str — safeguards description

        Returns:
            Tuple of 10 PIPEDAFairnessAssessment records (one per principle).
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and may not be empty")

        assessments: list[PIPEDAFairnessAssessment] = []

        for principle in PIPEDAPrinciple:
            assessment = self.assess_principle(
                system_id=system_id,
                principle=principle,
                system_context=system_context,
            )
            assessments.append(assessment)

        return tuple(assessments)

    def assess_principle(
        self,
        system_id: str,
        principle: PIPEDAPrinciple,
        system_context: dict[str, Any],
    ) -> PIPEDAFairnessAssessment:
        """
        Assess a specific PIPEDA principle.

        Args:
            system_id: Unique identifier of the AI system.
            principle: PIPEDAPrinciple to assess.
            system_context: Dict with system context fields.

        Returns:
            PIPEDAFairnessAssessment for the specified principle.
        """
        if not system_id or not system_id.strip():
            raise ValueError("system_id is required and may not be empty")

        assessed_at = datetime.now(timezone.utc).isoformat()

        # Combine all text fields for keyword assessment
        text_parts = []
        for val in system_context.values():
            if val:
                text_parts.append(str(val).lower())

        combined_text = " ".join(text_parts)

        compliant, matches = self._assess_principle(combined_text, principle)

        gaps = () if compliant else (f"No evidence of {principle.value} compliance",)
        remediation = () if compliant else (f"Implement {principle.value} controls",)

        return PIPEDAFairnessAssessment(
            principle=principle,
            compliant=compliant,
            gaps=gaps,
            remediation_required=remediation,
            assessed_at=assessed_at,
            assessor_id="PIPEDAFairPrinciplesEngine",
        )

    def get_principle_status(
        self,
        system_id: str,
        principle: PIPEDAPrinciple,
        system_context: dict[str, Any],
    ) -> PIPEDAComplianceStatus:
        """
        Get the compliance status for a specific PIPEDA principle.

        Args:
            system_id: Unique identifier of the AI system.
            principle: PIPEDAPrinciple to check.
            system_context: Dict with system context fields.

        Returns:
            PIPEDAComplianceStatus for the principle.
        """
        assessment = self.assess_principle(
            system_id=system_id,
            principle=principle,
            system_context=system_context,
        )
        return (
            PIPEDAComplianceStatus.COMPLIANT if assessment.compliant
            else PIPEDAComplianceStatus.NON_COMPLIANT
        )

    def _assess_principle(
        self,
        text: str,
        principle: PIPEDAPrinciple,
    ) -> tuple[bool, list[str]]:
        """
        Assess a specific PIPEDA principle against text.

        Returns (compliant, matching_keywords).
        """
        if principle == PIPEDAPrinciple.ACCOUNTABILITY:
            return _assess_principle_keyword(text, _ACCOUNTABILITY_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.IDENTIFYING_PURPOSES:
            return _assess_principle_keyword(text, _PURPOSE_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.CONSENT:
            return _assess_principle_keyword(text, _CONSENT_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.LIMITING_COLLECTION:
            return _assess_principle_keyword(text, _COLLECTION_LIMIT_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.LIMITING_USE:
            return _assess_principle_keyword(text, _RETENTION_LIMIT_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.ACCURACY:
            return _assess_principle_keyword(text, _ACCURACY_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.SAFEGUARDS:
            return _assess_principle_keyword(text, _SAFEGUARDS_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.OPENNESS:
            return _assess_principle_keyword(text, _OPENNESS_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.INDIVIDUAL_ACCESS:
            return _assess_principle_keyword(text, _ACCESS_KEYWORDS, required_count=1)
        elif principle == PIPEDAPrinciple.CHALLENGING_COMPLIANCE:
            return _assess_principle_keyword(text, _CHALLENGING_COMPLIANCE_KEYWORDS, required_count=1)
        return False, []
