"""
WQ-UNI-3084 -- Right to Non-Discrimination (1798.125).

Checks: no denial of goods, price differences, quality differences,
or suggested different quality for exercising rights.
Exceptions: loyalty programs (bona fide price difference based on
value of data), financial incentive programs.

GDPR cross-ref: Art 22 (Automated Decisions) -- partial overlap only.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Set

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAComplianceRecord,
    get_gdpr_cross_reference,
)

# Exceptions that are permissible under 1798.125
_PERMISSIBLE_EXCEPTIONS: Set[str] = {
    "loyalty_program_bona_fide_price",
    "financial_incentive_program",
}


def check_non_discrimination(
    entity_id: str,
    *,
    rights_exercised: bool = False,
    denial_of_goods: bool = False,
    price_difference: bool = False,
    quality_difference: bool = False,
    suggested_different_quality: bool = False,
    exception_applied: Optional[str] = None,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Check an entity's compliance with the Right to Non-Discrimination.

    Args:
        entity_id: Entity under assessment.
        rights_exercised: Whether consumer has exercised any CCPA rights.
        denial_of_goods: Whether goods/services were denied.
        price_difference: Whether price differences were applied.
        quality_difference: Whether quality differences were applied.
        suggested_different_quality: Whether different quality was suggested.
        exception_applied: If an exception was invoked, its key.
            Must be one of the permissible exceptions if provided.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord with status and evidence reference.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Validate exception ground
    if exception_applied is not None and exception_applied not in _PERMISSIBLE_EXCEPTIONS:
        raise ValueError(
            f"Invalid exception: {exception_applied}. "
            f"Must be one of: {', '.join(sorted(_PERMISSIBLE_EXCEPTIONS))}"
        )

    if not rights_exercised:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_NON_DISCRIMINATION,
            status=CCPAComplianceStatus.not_applicable,
            evidence_ref="no_rights_exercised",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_NON_DISCRIMINATION),
        )

    # If a permissible exception applies, no violation
    if exception_applied is not None:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_NON_DISCRIMINATION,
            status=CCPAComplianceStatus.compliant,
            evidence_ref=f"exception_applied:{exception_applied}",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_NON_DISCRIMINATION),
        )

    any_discrimination = denial_of_goods or price_difference or quality_difference or suggested_different_quality

    if not any_discrimination:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_NON_DISCRIMINATION,
            status=CCPAComplianceStatus.compliant,
            evidence_ref="no_discrimination",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_NON_DISCRIMINATION),
        )

    return CCPAComplianceRecord(
        entity_id=entity_id,
        right=CCPARight.RIGHT_TO_NON_DISCRIMINATION,
        status=CCPAComplianceStatus.non_compliant,
        evidence_ref="discrimination_detected",
        assessed_at=assessed_at,
        gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_NON_DISCRIMINATION),
    )
