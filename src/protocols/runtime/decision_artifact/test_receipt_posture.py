"""Tests for receipt posture helpers (WQ-UNI-3256)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.decision_artifact.receipt_posture import enrich_receipt_posture
from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    TrustReceipt,
    generate_trust_receipt,
)
from src.protocols.runtime.governance.override_request import OverrideRequest, OverrideStatus
from src.protocols.runtime.prism.contestability.workflow import Contestation, ContestationStatus


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def base_receipt():
    """TrustReceipt with default posture fields (all unknown/none)."""
    return generate_trust_receipt(
        receipt_id="rct-base-001",
        decision_id="dec-001",
        action_id="act-001",
        trace_id="trc-001",
        boundary_state=BoundaryState.approve,
        production_event=True,
        simulated=False,
        action_type="api_call",
        reason_code="policy_permit",
        decision_outcome="allowed",
        artifact_content_hash="abc123",
    )


@pytest.fixture
def filed_contestation():
    return Contestation(
        contestation_id="con-001",
        trace_id="trc-001",
        decision_id="dec-001",
        filed_by="subject-1",
        evidence="Disagree with decision",
        status=ContestationStatus.FILED,
        arbiter_id=None,
        filed_at="2026-05-10T00:00:00Z",
        deadline=(datetime.now(timezone.utc) + timedelta(days=14)).isoformat(),
    )


@pytest.fixture
def upheld_contestation():
    return Contestation(
        contestation_id="con-002",
        trace_id="trc-001",
        decision_id="dec-001",
        filed_by="subject-1",
        evidence="Evidence attached",
        status=ContestationStatus.UPHELD,
        arbiter_id="arbiter-1",
        filed_at="2026-05-01T00:00:00Z",
        deadline="2026-05-15T00:00:00Z",
        resolved_at="2026-05-10T00:00:00Z",
        resolution_reason="Original decision was correct",
    )


@pytest.fixture
def pending_override():
    return OverrideRequest(
        requesting_actor_id="operator-1",
        reason="Emergency access required",
        target_trace_id="trc-001",
        target_workflow_id="wf-001",
        target_state_id="state-001",
        expires_at=(datetime.now(timezone.utc) + timedelta(hours=4)).isoformat(),
        original_decision_id="dec-001",
        override_id="ovr_test_001",
        status=OverrideStatus.PENDING,
    )


@pytest.fixture
def rejected_override():
    return OverrideRequest(
        requesting_actor_id="operator-1",
        reason="Override request for denied action",
        target_trace_id="trc-001",
        target_workflow_id="wf-001",
        target_state_id="state-001",
        expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        original_decision_id="dec-001",
        override_id="ovr_test_002",
        status=OverrideStatus.REJECTED,
    )


# ===========================================================================
# No contestation tests
# ===========================================================================

class TestNoContestation:
    """When no contestation or override data is provided."""

    def test_contestation_status_unknown(self, base_receipt):
        """contestation_status is 'unknown' when no contestation."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.contestation_status == "unknown"

    def test_remedy_status_preserved(self, base_receipt):
        """remedy_status stays 'unknown' when no remedy provided."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.remedy_status == "unknown"

    def test_next_action_none(self, base_receipt):
        """next_action is None when no contestation or override."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.next_action is None

    def test_contestation_id_none(self, base_receipt):
        """contestation_id is None when no contestation."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.contestation_id is None

    def test_override_request_id_none(self, base_receipt):
        """override_request_id is None when no override."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.override_request_id is None

    def test_appeal_deadline_none(self, base_receipt):
        """appeal_deadline is None when no contestation."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.appeal_deadline is None

    def test_sovereignty_unknown(self, base_receipt):
        """Existing fields like sovereignty_status remain unchanged."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.sovereignty_status == "unknown"

    def test_receipt_id_preserved(self, base_receipt):
        """Core receipt identity is preserved after enrichment."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.receipt_id == "rct-base-001"
        assert enriched.decision_id == "dec-001"


# ===========================================================================
# Active contestation tests
# ===========================================================================

class TestActiveContestation:
    """Contestation is FILED or UNDER_REVIEW."""

    def test_filed_sets_status(self, base_receipt, filed_contestation):
        """Filed contestation sets contestation_status to 'filed'."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=filed_contestation,
        )
        assert enriched.contestation_status == "filed"

    def test_filed_sets_contestation_id(self, base_receipt, filed_contestation):
        """Filed contestation sets contestation_id."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=filed_contestation,
        )
        assert enriched.contestation_id == "con-001"

    def test_filed_sets_appeal_deadline(self, base_receipt, filed_contestation):
        """Filed contestation sets appeal_deadline from deadline."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=filed_contestation,
        )
        assert enriched.appeal_deadline == filed_contestation.deadline

    def test_filed_sets_next_action(self, base_receipt, filed_contestation):
        """Filed contestation sets next_action to 'awaiting_review'."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=filed_contestation,
        )
        assert enriched.next_action == "awaiting_review"

    def test_filed_sets_notification_notified(self, base_receipt, filed_contestation):
        """Filed contestation sets subject_notification_status to 'notified'."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=filed_contestation,
        )
        assert enriched.subject_notification_status == "notified"

    def test_under_review_sets_next_action(self, base_receipt, filed_contestation):
        """UNDER_REVIEW contestation sets next_action to 'awaiting_resolution'."""
        from types import SimpleNamespace

        under_review = Contestation(
            contestation_id="con-ur",
            trace_id="trc-001",
            decision_id="dec-001",
            filed_by="subject-1",
            evidence="Evidence",
            status=ContestationStatus.UNDER_REVIEW,
            arbiter_id="arbiter-1",
            filed_at="2026-05-10T00:00:00Z",
            deadline="2026-05-24T00:00:00Z",
        )
        enriched = enrich_receipt_posture(
            base_receipt, contestation=under_review,
        )
        assert enriched.contestation_status == "under_review"
        assert enriched.next_action == "awaiting_resolution"


# ===========================================================================
# Contestation resolved (UPHELD / OVERTURNED)
# ===========================================================================

class TestContestationResolved:
    """Contestation has been resolved."""

    def test_upheld_sets_status(self, base_receipt, upheld_contestation):
        """Upheld contestation sets contestation_status to 'upheld'."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=upheld_contestation,
        )
        assert enriched.contestation_status == "upheld"

    def test_upheld_next_action_none(self, base_receipt, upheld_contestation):
        """Upheld contestation leaves next_action as None (no pending action)."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=upheld_contestation,
        )
        assert enriched.next_action is None

    def test_upheld_notification_acknowledged(self, base_receipt, upheld_contestation):
        """Upheld contestation sets notification to 'acknowledged'."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=upheld_contestation,
        )
        assert enriched.subject_notification_status == "acknowledged"

    def test_overturned_sets_status(self, base_receipt):
        """Overturned contestation sets contestation_status to 'overturned'."""
        overturned = Contestation(
            contestation_id="con-ovr",
            trace_id="trc-001",
            decision_id="dec-001",
            filed_by="subject-1",
            evidence="Counter-evidence provided",
            status=ContestationStatus.OVERTURNED,
            arbiter_id="arbiter-1",
            filed_at="2026-05-01T00:00:00Z",
            deadline="2026-05-15T00:00:00Z",
            resolved_at="2026-05-10T00:00:00Z",
            resolution_reason="New evidence changed outcome",
        )
        enriched = enrich_receipt_posture(
            base_receipt, contestation=overturned,
        )
        assert enriched.contestation_status == "overturned"

    def test_overturned_next_action_none(self, base_receipt):
        """Overturned contestation leaves next_action None (resolved)."""
        overturned = Contestation(
            contestation_id="con-ovr2",
            trace_id="trc-001",
            decision_id="dec-001",
            filed_by="subject-1",
            evidence="Evidence",
            status=ContestationStatus.OVERTURNED,
            arbiter_id="arbiter-1",
            filed_at="2026-05-01T00:00:00Z",
            deadline="2026-05-15T00:00:00Z",
        )
        enriched = enrich_receipt_posture(
            base_receipt, contestation=overturned,
        )
        assert enriched.next_action is None


# ===========================================================================
# Override present
# ===========================================================================

class TestOverridePresent:
    """Override request exists alongside or without contestation."""

    def test_pending_override_sets_id(self, base_receipt, pending_override):
        """Pending override sets override_request_id."""
        enriched = enrich_receipt_posture(
            base_receipt, override_request=pending_override,
        )
        assert enriched.override_request_id == "ovr_test_001"

    def test_pending_override_next_action(self, base_receipt, pending_override):
        """Pending override sets next_action to 'awaiting_override_approval'."""
        enriched = enrich_receipt_posture(
            base_receipt, override_request=pending_override,
        )
        assert enriched.next_action == "awaiting_override_approval"

    def test_approved_override_next_action(self, base_receipt):
        """Approved override sets next_action to 'apply_override'."""
        approved_ovr = OverrideRequest(
            requesting_actor_id="operator-1",
            reason="Approved emergency",
            target_trace_id="trc-001",
            target_workflow_id="wf-001",
            target_state_id="state-001",
            expires_at="2026-05-11T00:00:00Z",
            original_decision_id="dec-001",
            override_id="ovr_app_001",
            status=OverrideStatus.APPROVED,
        )
        enriched = enrich_receipt_posture(
            base_receipt, override_request=approved_ovr,
        )
        assert enriched.next_action == "apply_override"

    def test_override_with_contestation(self, base_receipt, filed_contestation, pending_override):
        """Contestation next_action takes priority over override."""
        enriched = enrich_receipt_posture(
            base_receipt,
            contestation=filed_contestation,
            override_request=pending_override,
        )
        # Contestation is more specific than override
        assert enriched.next_action == "awaiting_review"
        assert enriched.contestation_id == "con-001"
        assert enriched.override_request_id == "ovr_test_001"


# ===========================================================================
# Denial with appeal available
# ===========================================================================

class TestDenialWithAppeal:
    """Decision was denied but contestation provides appeal path."""

    @pytest.fixture
    def denied_receipt(self):
        return generate_trust_receipt(
            receipt_id="rct-deny-001",
            decision_id="dec-deny",
            action_id="act-deny",
            trace_id="trc-deny",
            boundary_state=BoundaryState.deny,
            production_event=True,
            simulated=False,
            action_type="api_call",
            reason_code="policy_deny",
            decision_outcome="denied",
            artifact_content_hash="def456",
        )

    def test_denied_with_contestation_status(self, denied_receipt, filed_contestation):
        """Denied action with contestation shows contestation_status filed."""
        enriched = enrich_receipt_posture(
            denied_receipt, contestation=filed_contestation,
        )
        assert enriched.contestation_status == "filed"
        assert enriched.boundary_state == BoundaryState.deny

    def test_denied_with_appeal_deadline(self, denied_receipt, filed_contestation):
        """Denied action with contestation shows appeal_deadline."""
        enriched = enrich_receipt_posture(
            denied_receipt, contestation=filed_contestation,
        )
        assert enriched.appeal_deadline == filed_contestation.deadline
        assert enriched.next_action == "awaiting_review"

    def test_denied_with_rejected_override(self, denied_receipt, rejected_override):
        """Denied action with rejected override shows override id."""
        enriched = enrich_receipt_posture(
            denied_receipt, override_request=rejected_override,
        )
        assert enriched.override_request_id == "ovr_test_002"
        # Rejected override doesn't produce a next_action hint
        # (no positive action for operator to take)

    def test_denied_no_remedy(self, denied_receipt):
        """Denied action without contestation/override shows unknown remedy."""
        enriched = enrich_receipt_posture(denied_receipt)
        assert enriched.remedy_status == "unknown"
        assert enriched.contestation_status == "unknown"


# ===========================================================================
# Remedy overdue / complete
# ===========================================================================

class TestRemedyStatus:
    """Explicit remedy status override."""

    def test_remedy_overdue(self, base_receipt):
        """Explicit remedy_status 'overdue' is set correctly."""
        enriched = enrich_receipt_posture(
            base_receipt, remedy_status="overdue",
        )
        assert enriched.remedy_status == "overdue"

    def test_remedy_completed(self, base_receipt):
        """Explicit remedy_status 'completed' is set correctly."""
        enriched = enrich_receipt_posture(
            base_receipt, remedy_status="completed",
        )
        assert enriched.remedy_status == "completed"

    def test_remedy_in_progress(self, base_receipt):
        """Explicit remedy_status 'in_progress' is set correctly."""
        enriched = enrich_receipt_posture(
            base_receipt, remedy_status="in_progress",
        )
        assert enriched.remedy_status == "in_progress"

    def test_remedy_overdue_with_deadline(self, base_receipt):
        """Remedy overdue with deadline sets both fields."""
        enriched = enrich_receipt_posture(
            base_receipt,
            remedy_status="overdue",
            remedy_deadline="2026-05-01T00:00:00Z",
        )
        assert enriched.remedy_status == "overdue"
        assert enriched.remedy_deadline == "2026-05-01T00:00:00Z"

    def test_remedy_completed_deadline_preserved(self, base_receipt):
        """Completed remedy with deadline keeps both fields."""
        enriched = enrich_receipt_posture(
            base_receipt,
            remedy_status="completed",
            remedy_deadline="2026-05-05T00:00:00Z",
        )
        assert enriched.remedy_status == "completed"
        assert enriched.remedy_deadline == "2026-05-05T00:00:00Z"

    def test_remedy_preserves_existing(self, base_receipt):
        """remedy_status stays 'unknown' when not explicitly set."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.remedy_status == "unknown"
        assert enriched.remedy_deadline is None


# ===========================================================================
# Subject notification status
# ===========================================================================

class TestSubjectNotification:
    """Subject notification status derivation and override."""

    def test_explicit_override_takes_precedence(self, base_receipt, filed_contestation):
        """Explicit subject_notification_status_override beats auto-derivation."""
        enriched = enrich_receipt_posture(
            base_receipt,
            contestation=filed_contestation,
            subject_notification_status_override="declined",
        )
        assert enriched.subject_notification_status == "declined"

    def test_no_contestation_no_notification(self, base_receipt):
        """Without contestation, subject_notification_status is None."""
        enriched = enrich_receipt_posture(base_receipt)
        assert enriched.subject_notification_status is None


# ===========================================================================
# Original receipt unchanged
# ===========================================================================

class TestImmutability:
    """enrich_receipt_posture returns new receipt; original unchanged."""

    def test_original_unchanged(self, base_receipt, filed_contestation):
        """Original receipt fields are not mutated."""
        original_status = base_receipt.contestation_status
        enrich_receipt_posture(base_receipt, contestation=filed_contestation)
        assert base_receipt.contestation_status == original_status

    def test_new_receipt_has_different_id(self, base_receipt, filed_contestation):
        """Enriched receipt has same receipt_id but different hash."""
        enriched = enrich_receipt_posture(
            base_receipt, contestation=filed_contestation,
        )
        assert enriched.receipt_id == base_receipt.receipt_id
        # Different content (contestation_status) => different receipt_hash
        assert enriched.receipt_hash != base_receipt.receipt_hash
