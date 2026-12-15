"""
WQ-UNI-3084 -- Right to Opt-Out of Sale/Sharing (1798.120).

Checks: sale of PI to third parties; sharing for cross-context
behavioral advertising.
GPC signal: must honor Global Privacy Control.
Opt-out button/message requirement.
No discrimination for opting out.

No direct GDPR equivalent.
Enforcement mode: Enforce.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.ccpa.schema import (
    CCPARight,
    CCPAComplianceStatus,
    CCPAVerificationMethod,
    CCPAComplianceRecord,
    CCPAOptOutSignal,
    CCPARequest,
    get_gdpr_cross_reference,
)

# Default SLA: 45 calendar days
_DEFAULT_SLA_DAYS = 45


def _compute_sla_deadline(
    requested_at: str,
    extension_applied: bool = False,
) -> str:
    """
    Compute the SLA deadline for a Right to Opt-Out request.

    Args:
        requested_at: ISO8601 UTC timestamp of the request.
        extension_applied: Whether the 45-day extension was invoked.

    Returns:
        ISO8601 UTC deadline string.
    """
    from datetime import timedelta
    dt = datetime.fromisoformat(requested_at.replace("Z", "+00:00"))
    delta = timedelta(days=_DEFAULT_SLA_DAYS * (2 if extension_applied else 1))
    deadline = dt + delta
    return deadline.strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_expired(deadline: str) -> bool:
    """Check if a deadline has passed relative to system clock."""
    now = datetime.now(timezone.utc)
    deadline_dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    return now > deadline_dt


def check_right_to_opt_out(
    entity_id: str,
    *,
    sale_in_progress: bool = False,
    opt_out_mechanism_provided: bool = False,
    gpc_signal_honored: bool = False,
    opt_out_button_displayed: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Check an entity's compliance with the Right to Opt-Out.

    Args:
        entity_id: Entity under assessment.
        sale_in_progress: Whether PI sale/sharing is occurring.
        opt_out_mechanism_provided: Whether an opt-out mechanism exists.
        gpc_signal_honored: Whether Global Privacy Control is honored.
        opt_out_button_displayed: Whether opt-out button/link is displayed.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord with status and evidence reference.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if not sale_in_progress:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_OPT_OUT,
            status=CCPAComplianceStatus.not_applicable,
            evidence_ref="no_sale_or_sharing",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
        )

    if not opt_out_mechanism_provided:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_OPT_OUT,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="no_opt_out_mechanism",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
        )

    if not gpc_signal_honored:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_OPT_OUT,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="gpc_signal_not_honored",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
        )

    if not opt_out_button_displayed:
        return CCPAComplianceRecord(
            entity_id=entity_id,
            right=CCPARight.RIGHT_TO_OPT_OUT,
            status=CCPAComplianceStatus.partial,
            evidence_ref="opt_out_button_not_displayed",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
        )

    return CCPAComplianceRecord(
        entity_id=entity_id,
        right=CCPARight.RIGHT_TO_OPT_OUT,
        status=CCPAComplianceStatus.compliant,
        evidence_ref="opt_out_requirements_met",
        assessed_at=assessed_at,
        gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
    )


def assess_opt_out_signal(
    signal: CCPAOptOutSignal,
    *,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Assess an opt-out signal for compliance.

    Args:
        signal: The CCPAOptOutSignal to evaluate.
        assessed_at: ISO8601 UTC timestamp (defaults to now).

    Returns:
        CCPAComplianceRecord indicating whether the signal was honored.
    """
    if assessed_at is None:
        assessed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if signal.honored:
        return CCPAComplianceRecord(
            entity_id=signal.consumer_id,
            right=CCPARight.RIGHT_TO_OPT_OUT,
            status=CCPAComplianceStatus.compliant,
            evidence_ref=f"opt_out_signal_honored:{signal.signal_type}",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
        )

    return CCPAComplianceRecord(
        entity_id=signal.consumer_id,
        right=CCPARight.RIGHT_TO_OPT_OUT,
        status=CCPAComplianceStatus.non_compliant,
        evidence_ref=f"opt_out_signal_not_honored:{signal.signal_type}",
        assessed_at=assessed_at,
        gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
    )


def assess_opt_out_request(
    request: CCPARequest,
    *,
    sale_in_progress: bool = False,
    opt_out_mechanism_provided: bool = False,
    gpc_signal_honored: bool = False,
    opt_out_button_displayed: bool = False,
    assessed_at: Optional[str] = None,
) -> CCPAComplianceRecord:
    """
    Evaluate a specific Right to Opt-Out consumer request.

    Includes SLA and verification checks.

    Args:
        request: The CCPARequest being evaluated.
        sale_in_progress: Whether PI sale/sharing is occurring.
        opt_out_mechanism_provided: Whether an opt-out mechanism exists.
        gpc_signal_honored: Whether Global Privacy Control is honored.
        opt_out_button_displayed: Whether opt-out button/link is displayed.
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
            right=CCPARight.RIGHT_TO_OPT_OUT,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="verification_failure_unverified_request",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
        )

    # SLA check
    if _is_expired(request.sla_deadline):
        return CCPAComplianceRecord(
            entity_id=request.consumer_id,
            right=CCPARight.RIGHT_TO_OPT_OUT,
            status=CCPAComplianceStatus.non_compliant,
            evidence_ref="sla_deadline_missed",
            assessed_at=assessed_at,
            gdpr_cross_ref=get_gdpr_cross_reference(CCPARight.RIGHT_TO_OPT_OUT),
        )

    return check_right_to_opt_out(
        entity_id=request.consumer_id,
        sale_in_progress=sale_in_progress,
        opt_out_mechanism_provided=opt_out_mechanism_provided,
        gpc_signal_honored=gpc_signal_honored,
        opt_out_button_displayed=opt_out_button_displayed,
        assessed_at=assessed_at,
    )
