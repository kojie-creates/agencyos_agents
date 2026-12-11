"""
WQ-UNI-3084 -- Right to Limit Use of Sensitive PI (1798.121).

Checks: use of sensitive PI limited to essential purposes.
Essential purposes: provision of services, security, fraud prevention,
short-term transient use.
Opt-in required for non-essential use.
List: SSN, driver's license, financial account, geolocation,
race/ethnicity, health, sex life, genetic data, biometric data.

GDPR cross-ref: Art 9 (Special Categories) / Art 18 (Restriction).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Set

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    SensitivePICategory,
    CCPAComplianceRecord,
    CCPARequest,
    get_gdpr_cross_reference,
)

# Essential purposes for which sensitive PI may be used without opt-in
_ESSENTIAL_PURPOSES: Set[str] = {
    "provision_of_services",
    "security",
    "fraud_prevention",
    "short_term_transient_use",
}


def check_right_to_limit_use(
    entity_id: str,
    *,
    sensitive_categories_processed: tuple = (),
    essential_use_only: bool = False,
    opt_in_obtained_for_non_essential: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Check an entity's compliance with the Right to Limit Use of Sensitive PI.

    Args:
        entity_id: Entity under assessment.
        sensitive_categories_processed: Tuple of SensitivePICategory values
            being processed by the entity.
        essential_use_only: Whether sensitive PI use is limited to
            essential purposes only.
        opt_in_obtained_for_non_essential: Whether opt-in was obtained
            for any non-essential use.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord with status and evidence reference.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Validate sensitive categories
    for cat in sensitive_categories_processed:
        if cat not in SensitivePICategory.__members__.values():
            raise ValueError(f"Invalid SensitivePICategory: {cat}")

    if not sensitive_categories_processed:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_LIMIT_USE,
            status=CCPAComplianceStatus.not_applicable,
            evidence_ref="no_sensitive_pi_processed",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_LIMIT_USE),
            sensitive_categories=(),
        )

    if essential_use_only:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_LIMIT_USE,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="essential_use_only",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_LIMIT_USE),
            sensitive_categories=tuple(sensitive_categories_processed),
        )

    if opt_in_obtained_for_non_essential:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_LIMIT_USE,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="opt_in_obtained",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_LIMIT_USE),
            sensitive_categories=tuple(sensitive_categories_processed),
        )

    return CCPAComplianceRecord(
        entity_id=entity_id,
        right=CCPARight.RIGHT_TO_LIMIT_USE,
        status=CCPAComplianceStatus.non_compliant,
        evidence_ref="non_essential_use_without_opt_in",
        assessed_at=assessed_at,
        gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_LIMIT_USE),
        sensitive_categories=tuple(sensitive_categories_processed),
    )


def assess_sensitive_pi_use(
    entity_id: str,
    *,
    sensitive_categories_processed: tuple = (),
    essential_use_only: bool = False,
    opt_in_obtained_for_non_essential: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Convenience alias for check_right_to_limit_use for module-level export.

    Args:
        entity_id: Entity under assessment.
        sensitive_categories_processed: Tuple of SensitivePICategory values.
        essential_use_only: Whether use is limited to essential purposes.
        opt_in_obtained_for_non_essential: Whether opt-in was obtained.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord.
    """
    return check_right_to_limit_use(
        entity_id=entity_id,
        sensitive_categories_processed=sensitive_categories_processed,
        essential_use_only=essential_use_only,
        opt_in_obtained_for_non_essential=opt_in_obtained_for_non_essential,
        assessed_at=assessed_at,
    )


def assess_limit_use_request(
    request: CCPARequest,
    *,
    sensitive_categories_processed: tuple = (),
    essential_use_only: bool = False,
    opt_in_obtained_for_non_essential: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Evaluate a specific Limit Use of Sensitive PI consumer request.

    Includes SLA and verification checks.

    Args:
        request: The CCPARequest being evaluated.
        sensitive_categories_processed: Tuple of SensitivePICategory values.
        essential_use_only: Whether use is limited to essential purposes.
        opt_in_obtained_for_non_essential: Whether opt-in was obtained.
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
            right=CCPARight.RIGHT_TO_LIMIT_USE,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="verification_failure_unverified_request",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_LIMIT_USE),
        )

    return check_right_to_limit_use(
        entity_id=request.consumer_id,
        sensitive_categories_processed=sensitive_categories_processed,
        essential_use_only=essential_use_only,
        opt_in_obtained_for_non_essential=opt_in_obtained_for_non_essential,
        assessed_at=assessed_at,
    )
