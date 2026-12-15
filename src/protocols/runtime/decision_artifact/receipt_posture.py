"""
Receipt posture helpers for WQ-UNI-3256.

Maps contestation, override, appeal, and remedy data onto TrustReceipt
review/remedy fields. Missing data stays explicit as "unknown" / None.
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.governance.override_request import OverrideRequest, OverrideStatus
from src.protocols.runtime.prism.contestability.workflow import Contestation, ContestationStatus

from .trust_receipt import TrustReceipt, generate_trust_receipt


# ---------------------------------------------------------------------------
# WQ-UNI-3367: Caveat library for ValueReceipt
# ---------------------------------------------------------------------------

# Canonical caveat phrasing keyed by slug. Reused by ValueReceipt to ensure
# that public value claims surface a vetted caveat rather than ad-hoc
# disclaimer text. Adding a new caveat requires a new slug here.
CAVEAT_LIBRARY: dict[str, str] = {
    "estimate_not_measured":
        "Figure is an estimate, not a directly measured outcome.",
    "modeled_from_proxy":
        "Figure is modeled from a proxy signal; direct measurement was not available.",
    "single_customer_sample":
        "Derived from a single customer engagement; not yet generalized.",
    "scoped_to_engagement_window":
        "Scoped to the engagement window stated in method_ref; long-tail effects excluded.",
    "excludes_indirect_cost":
        "Excludes indirect operational costs not attributable to this control.",
    "subject_to_review_calibration":
        "Subject to the reviewer-calibration posture recorded on the underlying receipts.",
    "no_counterfactual_baseline":
        "No counterfactual baseline; quantity is conditional on policy in force.",
    "evidence_partial":
        "Underlying evidence set is partial; see evidence_refs for the included items.",
}


def get_caveat_phrase(slug: str) -> str:
    """Return the canonical phrasing for a caveat slug.

    Raises KeyError when the slug is not registered in CAVEAT_LIBRARY.
    """
    return CAVEAT_LIBRARY[slug]


def _derive_contestation_status(contestation: Contestation | None) -> str:
    """Map ContestationStatus enum to receipt-safe status string."""
    if contestation is None:
        return "unknown"
    return contestation.status.value


def _derive_next_action(
    contestation: Contestation | None,
    override_request: OverrideRequest | None,
) -> str | None:
    """Derive next_action hint from contestation + override state."""
    if contestation is not None:
        if contestation.status == ContestationStatus.FILED:
            return "awaiting_review"
        if contestation.status == ContestationStatus.UNDER_REVIEW:
            return "awaiting_resolution"
        if contestation.status == ContestationStatus.DEADLINE_EXPIRED:
            return "escalate"
    if override_request is not None:
        if override_request.status == OverrideStatus.PENDING:
            return "awaiting_override_approval"
        if override_request.status == OverrideStatus.APPROVED:
            return "apply_override"
    return None


def _derive_subject_notification_status(
    contestation: Contestation | None,
) -> str | None:
    """Derive notification status from contestation state."""
    if contestation is None:
        return None
    if contestation.status == ContestationStatus.FILED:
        return "notified"
    if contestation.status in (
        ContestationStatus.UPHELD,
        ContestationStatus.OVERTURNED,
    ):
        return "acknowledged"
    return "notified"


def enrich_receipt_posture(
    receipt: TrustReceipt,
    *,
    contestation: Optional[Contestation] = None,
    override_request: Optional[OverrideRequest] = None,
    remedy_status: Optional[str] = None,
    remedy_deadline: Optional[str] = None,
    subject_notification_status_override: Optional[str] = None,
) -> TrustReceipt:
    """Return new TrustReceipt with review/remedy posture fields populated.

    Parameters
    ----------
    receipt:
        Source TrustReceipt. Not mutated (frozen dataclass).
    contestation:
        Optional Contestation instance. When provided, contestation_status,
        contestation_id, appeal_deadline, next_action, and
        subject_notification_status are derived from its state.
    override_request:
        Optional OverrideRequest instance. When provided, override_request_id
        and next_action are derived from its state.
    remedy_status:
        Optional explicit remedy status string. When None, falls back to
        existing receipt.remedy_status (default ``"unknown"``).
    remedy_deadline:
        Optional ISO8601 deadline for remedy completion.
    subject_notification_status_override:
        Optional explicit subject notification status. Takes precedence over
        auto-derivation from contestation.

    Returns
    -------
    TrustReceipt
        New receipt with enriched posture fields. Original is unchanged.

    Notes
    -----
    Missing data fields remain explicit as None or ``"unknown"`` (never
    silently omitted).
    """
    # Derive contestation fields
    c_status = _derive_contestation_status(contestation)
    c_id = contestation.contestation_id if contestation is not None else None
    appeal_deadline = contestation.deadline if contestation is not None else None

    # Derive override fields
    ovr_id = (
        override_request.override_id
        if override_request is not None
        else None
    )

    # Derive next_action from state
    derived_next = _derive_next_action(contestation, override_request)
    effective_next = derived_next or receipt.next_action

    # Derive notification status (explicit override takes precedence)
    if subject_notification_status_override is not None:
        notification_status = subject_notification_status_override
    else:
        notification_status = _derive_subject_notification_status(contestation)

    # Effective remedy status: explicit arg > existing receipt value
    effective_remedy = remedy_status if remedy_status is not None else receipt.remedy_status

    return generate_trust_receipt(
        receipt_id=receipt.receipt_id,
        decision_id=receipt.decision_id,
        action_id=receipt.action_id,
        trace_id=receipt.trace_id,
        boundary_state=receipt.boundary_state,
        production_event=receipt.production_event,
        simulated=receipt.simulated,
        action_type=receipt.action_type,
        reason_code=receipt.reason_code,
        decision_outcome=receipt.decision_outcome,
        artifact_content_hash=receipt.artifact_content_hash,
        truth_record_hash=receipt.truth_record_hash,
        consent_record_hash=receipt.consent_record_hash,
        accountability_hash=receipt.accountability_hash,
        evidence_bundle_id=receipt.evidence_bundle_id,
        evidence_bundle_hash=receipt.evidence_bundle_hash,
        policy_pack_id=receipt.policy_pack_id,
        policy_pack_version=receipt.policy_pack_version,
        sovereignty_status=receipt.sovereignty_status,
        resource_pressure_status=receipt.resource_pressure_status,
        contestation_status=c_status,
        remedy_status=effective_remedy,
        next_action=effective_next,
        contestation_id=c_id,
        override_request_id=ovr_id,
        appeal_deadline=appeal_deadline,
        remedy_deadline=remedy_deadline,
        subject_notification_status=notification_status,
    )


# ---------------------------------------------------------------------------
# WQ-UNI-3375: Reviewer calibration enrichment
# ---------------------------------------------------------------------------

CALIBRATION_STATUS_FIELD = "reviewer_calibration_status"


def enrich_receipt_with_calibration(
    receipt: TrustReceipt,
    calibration_status: str | None = None,
    *,
    has_review_occurred: bool = False,
) -> TrustReceipt:
    """Return new TrustReceipt with reviewer calibration status populated.

    Distinguishes ``review_occurred`` from ``review_calibrated``:
      - ``has_review_occurred=True`` + ``calibration_status=None``
        → review happened but calibration unknown → set to ``"unknown"``.
      - ``has_review_occurred=True`` + ``calibration_status="current"``
        → review happened AND reviewer was current → ``"current"``.
      - ``has_review_occurred=True`` + ``calibration_status="stale"``
        → review happened but reviewer was stale → ``"stale"``.
      - ``has_review_occurred=False`` → calibration_status left as-is
        (no human review involved).

    Parameters
    ----------
    receipt:
        Source TrustReceipt. Not mutated (frozen dataclass).
    calibration_status:
        Explicit calibration status from ReviewerCalibrationStore.
        If None and has_review_occurred is True, defaults to ``"unknown"``.
    has_review_occurred:
        Whether a human review actually occurred. When True and
        calibration_status is None, the receipt is marked ``"unknown"``
        to avoid conflating "no review needed" with "review but no
        calibration info."

    Returns
    -------
    TrustReceipt
        New receipt with reviewer_calibration_status populated.
        Original is unchanged.
    """
    resolved = calibration_status
    if has_review_occurred and calibration_status is None:
        resolved = "unknown"

    return generate_trust_receipt(
        receipt_id=receipt.receipt_id,
        decision_id=receipt.decision_id,
        action_id=receipt.action_id,
        trace_id=receipt.trace_id,
        boundary_state=receipt.boundary_state,
        production_event=receipt.production_event,
        simulated=receipt.simulated,
        action_type=receipt.action_type,
        reason_code=receipt.reason_code,
        decision_outcome=receipt.decision_outcome,
        artifact_content_hash=receipt.artifact_content_hash,
        truth_record_hash=receipt.truth_record_hash,
        consent_record_hash=receipt.consent_record_hash,
        accountability_hash=receipt.accountability_hash,
        evidence_bundle_id=receipt.evidence_bundle_id,
        evidence_bundle_hash=receipt.evidence_bundle_hash,
        policy_pack_id=receipt.policy_pack_id,
        policy_pack_version=receipt.policy_pack_version,
        sovereignty_status=receipt.sovereignty_status,
        resource_pressure_status=receipt.resource_pressure_status,
        contestation_status=receipt.contestation_status,
        remedy_status=receipt.remedy_status,
        next_action=receipt.next_action,
        contestation_id=receipt.contestation_id,
        override_request_id=receipt.override_request_id,
        appeal_deadline=receipt.appeal_deadline,
        remedy_deadline=receipt.remedy_deadline,
        subject_notification_status=receipt.subject_notification_status,
        mode=receipt.mode,
        coverage_mode=receipt.coverage_mode,
        would_have_blocked=receipt.would_have_blocked,
        delivery_confirmed=receipt.delivery_confirmed,
        overdue_observe=receipt.overdue_observe,
        claim_entitlements=receipt.claim_entitlements,
        outcome_reason=receipt.outcome_reason,
        provider_visibility=receipt.provider_visibility,
        reviewer_calibration_status=resolved,
    )
