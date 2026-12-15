# WQ-UNI-105
"""
WQ-UNI-105 — SOC 2 CC9.2 Vendor & Third-Party Risk Management Schema.

Defines frozen dataclasses and enumerations for vendor risk management
procedures satisfying SOC 2 Trust Services Criteria CC9.2.

Admissibility rules enforced:
  1. All types are frozen — no mutation after construction.
  2. All enum values are explicit strings — no inference or defaults.
  3. All records carry recorded_at ISO8601 UTC timestamp.
  4. References external vendor catalog (WQ-UNI-009) — does not enumerate vendors.

SOC 2 CC9.2 Requirements addressed:
  - The entity implements risk mitigation procedures for vendors.
  - Vendor relationships are monitored for risk exposure.
  - High-risk vendors are escalated through defined paths.
  - Review cadence is defined and enforced.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class VendorRiskLevel(str, enum.Enum):
    """
    Risk level classification for vendor assessments.

    Values:
        low       — Minimal risk; standard monitoring cadence.
        medium    — Moderate risk; enhanced monitoring required.
        high      — Elevated risk; requires escalation to security lead.
        critical  — Severe risk; requires immediate executive escalation.
    """
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class ReviewCadence(str, enum.Enum):
    """
    Review cadence frequencies for vendor risk assessments.

    Values:
        monthly    — High-risk vendors; review every 30 days.
        quarterly  — Medium-risk vendors; review every 90 days.
        semiannual — Low-risk vendors; review every 180 days.
        annual     — Minimal-risk vendors; review every 365 days.
    """
    monthly = "monthly"
    quarterly = "quarterly"
    semiannual = "semiannual"
    annual = "annual"


class EscalationStatus(str, enum.Enum):
    """
    Status of an escalation record.

    Values:
        pending   — Escalation created, awaiting response.
        in_review — Under review by escalatee.
        resolved  — Escalation addressed and closed.
    """
    pending = "pending"
    in_review = "in_review"
    resolved = "resolved"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VendorRiskAssessment:
    """
    Immutable vendor risk assessment record.

    Fields:
        vendor_id:        External vendor identifier (references WQ-UNI-009 catalog).
        assessment_id:    Unique identifier for this assessment instance.
        risk_level:       VendorRiskLevel classification result.
        risk_score:       Numeric risk score in range [0.0, 10.0].
        findings:         List of human-readable risk findings.
        mitigations:      List of recommended mitigation actions.
        next_review_date: ISO8601 UTC date for scheduled next review.
        recorded_at:      ISO8601 UTC timestamp when assessment was recorded.
    """
    vendor_id: str
    assessment_id: str
    risk_level: VendorRiskLevel
    risk_score: float
    findings: tuple[str, ...]
    mitigations: tuple[str, ...]
    next_review_date: str
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "vendor_id": self.vendor_id,
            "assessment_id": self.assessment_id,
            "risk_level": self.risk_level.value,
            "risk_score": self.risk_score,
            "findings": list(self.findings),
            "mitigations": list(self.mitigations),
            "next_review_date": self.next_review_date,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class VendorReviewRecord:
    """
    Immutable record of a vendor risk review execution.

    Fields:
        vendor_id:       External vendor identifier (references WQ-UNI-009 catalog).
        review_id:       Unique identifier for this review instance.
        assessment_id:   Reference to the assessment being reviewed.
        cadence:         ReviewCadence that triggered this review.
        reviewer_id:     Identifier of the reviewer (person or system).
        findings:        List of findings from the review.
        action_required: Boolean indicating if follow-up action is needed.
        recorded_at:     ISO8601 UTC timestamp when review was recorded.
    """
    vendor_id: str
    review_id: str
    assessment_id: str
    cadence: ReviewCadence
    reviewer_id: str
    findings: tuple[str, ...]
    action_required: bool
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "vendor_id": self.vendor_id,
            "review_id": self.review_id,
            "assessment_id": self.assessment_id,
            "cadence": self.cadence.value,
            "reviewer_id": self.reviewer_id,
            "findings": list(self.findings),
            "action_required": self.action_required,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class EscalationRecord:
    """
    Immutable escalation record for high-risk vendors.

    Fields:
        escalation_id:   Unique identifier for this escalation instance.
        vendor_id:       External vendor identifier (references WQ-UNI-009 catalog).
        assessment_id:   Reference to the assessment triggering escalation.
        risk_level:      VendorRiskLevel that triggered escalation.
        escalatee_id:    Identifier of the person/system being escalated to.
        reason:          Human-readable reason for escalation.
        status:          Current EscalationStatus.
        recorded_at:     ISO8601 UTC timestamp when escalation was recorded.
    """
    escalation_id: str
    vendor_id: str
    assessment_id: str
    risk_level: VendorRiskLevel
    escalatee_id: str
    reason: str
    status: EscalationStatus
    recorded_at: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "escalation_id": self.escalation_id,
            "vendor_id": self.vendor_id,
            "assessment_id": self.assessment_id,
            "risk_level": self.risk_level.value,
            "escalatee_id": self.escalatee_id,
            "reason": self.reason,
            "status": self.status.value,
            "recorded_at": self.recorded_at,
        }
