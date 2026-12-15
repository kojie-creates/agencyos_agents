"""
WQ-UNI-3084 -- Right to Correct Inaccurate PI (1798.106).

Checks: correction of inaccurate PI.
Burden: business must consider "nature of PI and purposes"
when evaluating accuracy.
SLA: 10 business days for correction.

GDPR cross-ref: Art 16 (Right to Rectification).
CCPA narrower -- corrections only, no completion right.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    CCPAComplianceRecord,
    CCPARequest,
    get_gdpr_cross_reference,
)

# SLA: 10 business days (approximated as 14 calendar days)
_CORRECTION_SLA_DAYS = 14

# Extension: 45 calendar days
_EXTENDED_SLA_DAYS = 45


def _compute_sla_deadline(
    requested_at: str,
    extension_applied: bool = False,
) -> str:
    """
    Compute the SLA deadline for a Right to Correct request.

    Args:
        requested_at: ISO8601 UTC timestamp of the request.
        extension_applied: Whether the 45-day extension was invoked.

    Returns:
        ISO8601 UTC deadline string.
    """
    dt = datetime.fromisoformat(requested_at.replace("Z", "+00:00"))
    if extension_applied:
        delta = timedelta(days=_EXTENDED_SLA_DAYS)
    else:
        delta = timedelta(days=_CORRECTION_SLA_DAYS)
    deadline = dt + delta
    return deadline.strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_expired(deadline: str) -> bool:
    """Check if a deadline has passed relative to system clock."""
    now = datetime.now(timezone.utc)
    deadline_dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    return now > deadline_dt


def check_right_to_correct(
    entity_id: str,
    *,
    inaccuracy_identified: bool = False,
    correction_applied: bool = False,
    accuracy_evaluation_performed: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Check an entity's compliance with the Right to Correct.

    Args:
        entity_id: Entity under assessment.
        inaccuracy_identified: Whether an inaccuracy was identified.
        correction_applied: Whether the correction was applied.
        accuracy_evaluation_performed: Whether the nature/PI/purposes
            evaluation was performed.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord with status and evidence reference.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if not inaccuracy_identified:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_CORRECT,
            status=CCPAComplianceStatus.not_applicable,
            evidence_ref="no_inaccuracy_identified",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_CORRECT),
        )

    if correction_applied:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_CORRECT,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="correction_applied",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_CORRECT),
        )

    if accuracy_evaluation_performed and not correction_applied:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_CORRECT,
            status=CCPAComplianceStatus.partial,
            evidence_ref="evaluated_not_corrected",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_CORRECT),
        )

    return CCPAComplianceRecord(
        entity_id=entity_id,
        right=CCPARight.RIGHT_TO_CORRECT,
        status=CCPAComplianceStatus.non_compliant,
        evidence_ref="inaccuracy_not_corrected",
        assessed_at=assessed_at,
        gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_CORRECT),
    )


def assess_right_to_correct_request(
    request: CCPARequest,
    *,
    inaccuracy_identified: bool = False,
    correction_applied: bool = False,
    accuracy_evaluation_performed: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Evaluate a specific Right to Correct consumer request.

    Includes SLA and verification checks.

    Args:
        request: The CCPARequest being evaluated.
        inaccuracy_identified: Whether an inaccuracy was identified.
        correction_applied: Whether the correction was applied.
        accuracy_evaluation_performed: Whether the accuracy evaluation
            was performed.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord with SLA/verification considerations.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Verification check
    if request.verification_method == CCPAVerificationMethod.NOT_VERIFIED:
        return CCPAComplianceRecord(
            entity_id=request.consumer_id,
            right=CCPARight.RIGHT_TO_CORRECT,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="verification_failure_unverified_request",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_CORRECT),
        )

    # SLA check
    if _is_expired(request.sla_deadline):
        return CCPAComplianceRecord(
            entity_id=request.consumer_id,
            right=CCPARight.RIGHT_TO_CORRECT,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="sla_deadline_missed",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_CORRECT),
        )

    return check_right_to_correct(
        entity_id=request.consumer_id,
        inaccuracy_identified=inaccuracy_identified,
        correction_applied=correction_applied,
        accuracy_evaluation_performed=accuracy_evaluation_performed,
        assessed_at=assessed_at,
    )
