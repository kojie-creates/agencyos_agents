"""
WQ-UNI-3084 -- Right to Know (1798.100, 1798.110, 1798.115).

Checks: categories of PI collected, sources, business purposes,
third parties, specific pieces.

SLA: 45 days (90 day extension), 10 business days for specific pieces.
Verification: must verify identity to "reasonably high degree of certainty".

GDPR cross-ref: Art 15 (Right of Access).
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


# Default SLA: 45 calendar days
_DEFAULT_SLA_DAYS = 45
# Extension maximum: 90 calendar days
_EXTENDED_SLA_DAYS = 90
# Specific pieces SLA: 10 business days (approximated as 14 calendar days)
_SPECIFIC_PIECES_SLA_DAYS = 14


def _compute_sla_deadline(
    requested_at: str,
    extension_applied: bool = False,
    is_specific_pieces: bool = False,
) -> str:
    """
    Compute the SLA deadline for a Right to Know request.

    Args:
        requested_at: ISO8601 UTC timestamp of the request.
        extension_applied: Whether the 45-day extension was invoked.
        is_specific_pieces: True if requesting specific pieces of PI.

    Returns:
        ISO8601 UTC deadline string.
    """
    dt = datetime.fromisoformat(requested_at.replace("Z", "+00:00"))
    if is_specific_pieces:
        delta = timedelta(days=_SPECIFIC_PIECES_SLA_DAYS)
    elif extension_applied:
        delta = timedelta(days=_EXTENDED_SLA_DAYS)
    else:
        delta = timedelta(days=_DEFAULT_SLA_DAYS)
    deadline = dt + delta
    return deadline.strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_expired(deadline: str) -> bool:
    """Check if a deadline has passed relative to system clock."""
    now = datetime.now(timezone.utc)
    deadline_dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    return now > deadline_dt


def check_right_to_know(
    entity_id: str,
    *,
    categories_disclosed: bool = False,
    sources_disclosed: bool = False,
    business_purposes_disclosed: bool = False,
    third_parties_disclosed: bool = False,
    specific_pieces_provided: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Check an entity's compliance with the Right to Know.

    Args:
        entity_id: Entity under assessment.
        categories_disclosed: Whether categories of PI collected were disclosed.
        sources_disclosed: Whether categories of sources were disclosed.
        business_purposes_disclosed: Whether business purposes were disclosed.
        third_parties_disclosed: Whether categories of third parties were disclosed.
        specific_pieces_provided: Whether specific pieces of PI were provided.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord with status and evidence reference.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Determine compliance status based on disclosure states
    if not (categories_disclosed or sources_disclosed or business_purposes_disclosed or third_parties_disclosed or specific_pieces_provided):
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_KNOW,
            status=CCPAComplianceStatus.not_applicable,
            evidence_ref="no_data_available",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_KNOW),
        )

    all_disclosed = (
        categories_disclosed
        and sources_disclosed
        and business_purposes_disclosed
        and third_parties_disclosed
        and specific_pieces_provided
    )

    if all_disclosed:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_KNOW,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="all_categories_disclosed",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_KNOW),
        )

    # Partial if at least one disclosure is present but not all
    at_least_one = (
        categories_disclosed
        or sources_disclosed
        or business_purposes_disclosed
        or third_parties_disclosed
        or specific_pieces_provided
    )

    if at_least_one:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_KNOW,
            status=CCPAComplianceStatus.partial,
            evidence_ref="partial_categories_disclosed",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_KNOW),
        )

    return CCPAComplianceRecord(
        entity_id=entity_id,
        right=CCPARight.RIGHT_TO_KNOW,
        status=CCPAComplianceStatus.non_compliant,
        evidence_ref="no_disclosures_made",
        assessed_at=assessed_at,
        gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_KNOW),
    )


def assess_right_to_know_request(
    request: CCPARequest,
    *,
    categories_disclosed: bool = False,
    sources_disclosed: bool = False,
    business_purposes_disclosed: bool = False,
    third_parties_disclosed: bool = False,
    specific_pieces_provided: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Evaluate a specific Right to Know consumer request.

    Includes SLA and verification checks.

    Args:
        request: The CCPARequest being evaluated.
        categories_disclosed: Whether categories of PI collected were disclosed.
        sources_disclosed: Whether categories of sources were disclosed.
        business_purposes_disclosed: Whether business purposes were disclosed.
        third_parties_disclosed: Whether categories of third parties were disclosed.
        specific_pieces_provided: Whether specific pieces of PI were provided.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord with SLA/verification considerations.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Verification check: unverified request must not be processed
    if request.verification_method == CCPAVerificationMethod.NOT_VERIFIED:
        return CCPAComplianceRecord(
            entity_id=request.consumer_id,
            right=CCPARight.RIGHT_TO_KNOW,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="verification_failure_unverified_request",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_KNOW),
        )

    # SLA check: has the deadline passed?
    if _is_expired(request.sla_deadline):
        return CCPAComplianceRecord(
            entity_id=request.consumer_id,
            right=CCPARight.RIGHT_TO_KNOW,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="sla_deadline_missed",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_KNOW),
        )

    # Delegate to the standard check
    return check_right_to_know(
        entity_id=request.consumer_id,
        categories_disclosed=categories_disclosed,
        sources_disclosed=sources_disclosed,
        business_purposes_disclosed=business_purposes_disclosed,
        third_parties_disclosed=third_parties_disclosed,
        specific_pieces_provided=specific_pieces_provided,
        assessed_at=assessed_at,
    )
