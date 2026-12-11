"""
WQ-UNI-3084 -- Right to Delete (1798.105).

Checks: deletion of PI collected from consumer.
Exceptions (9 grounds): complete transaction, security, debug,
exercise speech, comply with law, research, internal uses,
public interest, contractual obligations.
Notice: must forward delete request to third parties.

GDPR cross-ref: Art 17 (Right to Erasure).
CCPA has narrower exception set and no public-interest override.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional, Set

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    CCPAComplianceRecord,
    CCPARequest,
    get_gdpr_cross_reference,
)


# Default SLA for delete: 45 calendar days
_DEFAULT_SLA_DAYS = 45

# The 9 statutory exception grounds under 1798.105(d)
_STATUTORY_EXCEPTIONS: Set[str] = {
    "complete_transaction",
    "security",
    "debug",
    "exercise_speech",
    "comply_with_law",
    "research",
    "internal_uses",
    "public_interest",
    "contractual_obligations",
}


def _compute_sla_deadline(
    requested_at: str,
    extension_applied: bool = False,
) -> str:
    """
    Compute the SLA deadline for a Right to Delete request.

    Args:
        requested_at: ISO8601 UTC timestamp of the request.
        extension_applied: Whether the 45-day extension was invoked.

    Returns:
        ISO8601 UTC deadline string.
    """
    dt = datetime.fromisoformat(requested_at.replace("Z", "+00:00"))
    delta = timedelta(days=_DEFAULT_SLA_DAYS * (2 if extension_applied else 1))
    deadline = dt + delta
    return deadline.strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_expired(deadline: str) -> bool:
    """Check if a deadline has passed relative to system clock."""
    now = datetime.now(timezone.utc)
    deadline_dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    return now > deadline_dt


def check_right_to_delete(
    entity_id: str,
    *,
    deletion_performed: bool = False,
    forwarded_to_third_parties: bool = False,
    exception_applied: Optional[str] = None,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Check an entity's compliance with the Right to Delete.

    Args:
        entity_id: Entity under assessment.
        deletion_performed: Whether deletion of PI was performed.
        forwarded_to_third_parties: Whether delete request was forwarded
            to third parties.
        exception_applied: If an exception ground was invoked, its key.
            Must be one of the 9 statutory exceptions if provided.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord with status and evidence reference.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Validate exception ground
    if exception_applied is not None and exception_applied not in _STATUTORY_EXCEPTIONS:
        raise ValueError(
            f"Invalid exception ground: {exception_applied}. "
            f"Must be one of: {', '.join(sorted(_STATUTORY_EXCEPTIONS))}"
        )

    # If an exception was validly applied, deletion may not be required
    if exception_applied is not None:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_DELETE,
            status=CCPAComplianceStatus.compliant,
            evidence_ref=f"exception_applied:{exception_applied}",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_DELETE),
        )

    if not deletion_performed and not forwarded_to_third_parties:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_DELETE,
            status=CCPAComplianceStatus.not_applicable,
            evidence_ref="no_deletion_requested",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_DELETE),
        )

    if deletion_performed and forwarded_to_third_parties:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_DELETE,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="deleted_and_forwarded",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_DELETE),
        )

    if deletion_performed and not forwarded_to_third_parties:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_DELETE,
            status=CCPAComplianceStatus.partial,
            evidence_ref="deleted_not_forwarded",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_DELETE),
        )

    return CCPAComplianceRecord(
        entity_id=entity_id,
        right=CCPARight.RIGHT_TO_DELETE,
        status=CCPAComplianceStatus.non_compliant,
        evidence_ref="deletion_not_performed",
        assessed_at=assessed_at,
        gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_DELETE),
    )


def assess_right_to_delete_request(
    request: CCPARequest,
    *,
    deletion_performed: bool = False,
    forwarded_to_third_parties: bool = False,
    exception_applied: Optional[str] = None,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Evaluate a specific Right to Delete consumer request.

    Includes SLA and verification checks.

    Args:
        request: The CCPARequest being evaluated.
        deletion_performed: Whether deletion of PI was performed.
        forwarded_to_third_parties: Whether delete request was forwarded
            to third parties.
        exception_applied: If an exception ground was applied, its key.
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
            right=CCPARight.RIGHT_TO_DELETE,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="verification_failure_unverified_request",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_DELETE),
        )

    # SLA check
    if _is_expired(request.sla_deadline):
        return CCPAComplianceRecord(
            entity_id=request.consumer_id,
            right=CCPARight.RIGHT_TO_DELETE,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="sla_deadline_missed",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_DELETE),
        )

    return check_right_to_delete(
        entity_id=request.consumer_id,
        deletion_performed=deletion_performed,
        forwarded_to_third_parties=forwarded_to_third_parties,
        exception_applied=exception_applied,
        assessed_at=assessed_at,
    )
