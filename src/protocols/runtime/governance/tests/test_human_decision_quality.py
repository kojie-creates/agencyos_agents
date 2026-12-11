"""Tests for Approval Theater Detection — WQ-UNI-3341."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.governance.human_decision_quality import (
    ApprovalTheaterCategory,
    ApprovalTheaterDetector,
    ApprovalTheaterSignal,
    ActorQualityProfile,
    degrade_origin_for_theater,
)


def _ts(offset_seconds: int = 0) -> str:
    """Return ISO8601 UTC timestamp offset from now."""
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)).isoformat()


class TestApprovalTheaterDetector:
    """ApprovalTheaterDetector unit tests."""

    def setup_method(self):
        self.detector = ApprovalTheaterDetector()

    def test_too_fast_approval_detected(self):
        """Approval within 30s of model recommendation triggers SUSPECTED."""
        now = _ts()
        signals = self.detector.check_approval(
            decision_id="dec-001",
            actor_id="user-1",
            decided_at=now,
            model_recommended_at=_ts(-5),  # 5 seconds before
        )
        assert len(signals) == 1
        assert signals[0].category == ApprovalTheaterCategory.SUSPECTED

    def test_normal_approval_no_signal(self):
        """Approval well after model recommendation produces no signal."""
        signals = self.detector.check_approval(
            decision_id="dec-002",
            actor_id="user-1",
            decided_at=_ts(0),
            model_recommended_at=_ts(-120),  # 2 minutes before
        )
        assert len(signals) == 0

    def test_no_evidence_review_high_risk(self):
        """High-risk decision without evidence review triggers NO_EVIDENCE_REVIEW."""
        signals = self.detector.check_approval(
            decision_id="dec-003",
            actor_id="user-1",
            decided_at=_ts(0),
            evidence_viewed_at=None,
            classification="high_risk",
        )
        assert len(signals) == 1
        assert signals[0].category == ApprovalTheaterCategory.NO_EVIDENCE_REVIEW

    def test_no_evidence_review_low_risk_skipped(self):
        """Low-risk decision without evidence review does not trigger."""
        signals = self.detector.check_approval(
            decision_id="dec-004",
            actor_id="user-1",
            decided_at=_ts(0),
            evidence_viewed_at=None,
            classification="low",
        )
        assert len(signals) == 0

    def test_identity_overlap_detected(self):
        """Approving actor matching requesting actor triggers IDENTITY_OVERLAP."""
        signals = self.detector.check_approval(
            decision_id="dec-005",
            actor_id="user-1",
            decided_at=_ts(0),
            requesting_actor_id="user-1",
        )
        assert len(signals) == 1
        assert signals[0].category == ApprovalTheaterCategory.IDENTITY_OVERLAP

    def test_identity_overlap_no_signal_when_different(self):
        """Different approving and requesting actors produce no signal."""
        signals = self.detector.check_approval(
            decision_id="dec-006",
            actor_id="user-1",
            decided_at=_ts(0),
            requesting_actor_id="user-2",
        )
        assert len(signals) == 0

    def test_all_signals_together(self):
        """Multiple theater signals can fire on the same approval."""
        signals = self.detector.check_approval(
            decision_id="dec-007",
            actor_id="user-1",
            decided_at=_ts(5),
            model_recommended_at=_ts(0),
            evidence_viewed_at=None,
            classification="high_risk",
            requesting_actor_id="user-1",
        )
        assert len(signals) >= 2  # timing + evidence + identity

    def test_no_theater_normal_approval(self):
        """Normal approval with evidence review and different actor produces no signals."""
        signals = self.detector.check_approval(
            decision_id="dec-008",
            actor_id="admin-1",
            decided_at=_ts(120),
            model_recommended_at=_ts(0),
            evidence_viewed_at=_ts(60),
            classification="low",
            requesting_actor_id="user-2",
        )
        assert len(signals) == 0

    def test_pattern_detected(self):
        """High approval rate + brief reasons triggers PATTERN."""
        profile = ActorQualityProfile(
            actor_id="user-1",
            total_decisions=10,
            approvals=10,
            rejections=0,
            brief_reason_count=5,
        )
        signals = self.detector.check_actor_pattern("user-1", profile)
        assert len(signals) == 1
        assert signals[0].category == ApprovalTheaterCategory.PATTERN

    def test_pattern_not_detected_low_approvals(self):
        """Few approvals with brief reasons does not trigger PATTERN."""
        profile = ActorQualityProfile(
            actor_id="user-2",
            total_decisions=3,
            approvals=3,
            rejections=0,
            brief_reason_count=3,
        )
        signals = self.detector.check_actor_pattern("user-2", profile)
        assert len(signals) == 0

    def test_signal_to_dict(self):
        """ApprovalTheaterSignal.to_dict() produces serialisable dict."""
        signal = ApprovalTheaterSignal(
            category=ApprovalTheaterCategory.SUSPECTED,
            actor_id="user-1",
            decision_id="dec-001",
            details="test",
        )
        data = signal.to_dict()
        assert data["category"] == "suspected"
        assert data["actor_id"] == "user-1"
        assert data["decision_id"] == "dec-001"


class TestDegradeOriginForTheater:
    """degrade_origin_for_theater unit tests."""

    def test_pattern_degrades_to_disputed(self):
        """PATTERN signal degrades to disputed."""
        signals = [ApprovalTheaterSignal(
            category=ApprovalTheaterCategory.PATTERN,
            actor_id="u1", decision_id="d1", details="",
        )]
        assert degrade_origin_for_theater("human_attested", signals) == "disputed"

    def test_identity_overlap_degrades_to_disputed(self):
        """IDENTITY_OVERLAP signal degrades to disputed."""
        signals = [ApprovalTheaterSignal(
            category=ApprovalTheaterCategory.IDENTITY_OVERLAP,
            actor_id="u1", decision_id="d1", details="",
        )]
        assert degrade_origin_for_theater("human_attested", signals) == "disputed"

    def test_no_evidence_review_degrades_to_unknown(self):
        """NO_EVIDENCE_REVIEW signal degrades to unknown."""
        signals = [ApprovalTheaterSignal(
            category=ApprovalTheaterCategory.NO_EVIDENCE_REVIEW,
            actor_id="u1", decision_id="d1", details="",
        )]
        assert degrade_origin_for_theater("human_attested", signals) == "unknown"

    def test_suspected_no_degradation(self):
        """SUSPECTED signal does not change origin."""
        signals = [ApprovalTheaterSignal(
            category=ApprovalTheaterCategory.SUSPECTED,
            actor_id="u1", decision_id="d1", details="",
        )]
        assert degrade_origin_for_theater("human_attested", signals) == "human_attested"

    def test_empty_signals_no_change(self):
        """No signals returns original origin unchanged."""
        assert degrade_origin_for_theater("system_observed", []) == "system_observed"

    def test_pattern_overrides_other_categories(self):
        """PATTERN wins over NO_EVIDENCE_REVIEW (disputed > unknown)."""
        signals = [
            ApprovalTheaterSignal(
                category=ApprovalTheaterCategory.PATTERN,
                actor_id="u1", decision_id="d1", details="",
            ),
            ApprovalTheaterSignal(
                category=ApprovalTheaterCategory.NO_EVIDENCE_REVIEW,
                actor_id="u1", decision_id="d1", details="",
            ),
        ]
        assert degrade_origin_for_theater("human_attested", signals) == "disputed"

    # ------------------------------------------------------------------
    # WQ-UNI-3375: Reviewer calibration integration tests
    # ------------------------------------------------------------------

    def test_calibration_stale_degrades_to_unknown(self):
        """Stale calibration degrades origin to 'unknown'."""
        signals = [
            ApprovalTheaterSignal(
                category=ApprovalTheaterCategory.CALIBRATION_STALE,
                actor_id="u1", decision_id="d1", details="",
            ),
        ]
        assert degrade_origin_for_theater("human_attested", signals) == "unknown"

    def test_calibration_disputed_degrades_to_disputed(self):
        signals = [
            ApprovalTheaterSignal(
                category=ApprovalTheaterCategory.CALIBRATION_DISPUTED,
                actor_id="u1", decision_id="d1", details="",
            ),
        ]
        assert degrade_origin_for_theater("human_attested", signals) == "disputed"

    def test_pattern_overrides_calibration_unknown(self):
        """PATTERN signal beats calibration unknown (disputed > unknown)."""
        signals = [
            ApprovalTheaterSignal(
                category=ApprovalTheaterCategory.PATTERN,
                actor_id="u1", decision_id="d1", details="",
            ),
            ApprovalTheaterSignal(
                category=ApprovalTheaterCategory.CALIBRATION_UNKNOWN,
                actor_id="u1", decision_id="d1", details="",
            ),
        ]
        assert degrade_origin_for_theater("human_attested", signals) == "disputed"


class TestCalibrationTheaterIntegration:
    """WQ-UNI-3375: calibration_state → ApprovalTheaterDetector integration."""

    def setup_method(self):
        self.detector = ApprovalTheaterDetector()

    def test_calibration_stale_triggers_theater_signal(self):
        """check_approval with stale calibration returns CALIBRATION_STALE."""
        signals = self.detector.check_approval(
            decision_id="d1", actor_id="reviewer1",
            evidence_viewed_at="2026-05-11T10:05:00Z",
            decided_at="2026-05-11T10:06:00Z",
            calibration_state="stale",
        )
        categories = {s.category for s in signals}
        assert ApprovalTheaterCategory.CALIBRATION_STALE in categories
        assert ApprovalTheaterCategory.NO_EVIDENCE_REVIEW not in categories

    def test_calibration_disputed_triggers_theater_signal(self):
        signals = self.detector.check_approval(
            decision_id="d2", actor_id="reviewer1",
            evidence_viewed_at="2026-05-11T10:05:00Z",
            decided_at="2026-05-11T10:06:00Z",
            calibration_state="disputed",
        )
        categories = {s.category for s in signals}
        assert ApprovalTheaterCategory.CALIBRATION_DISPUTED in categories

    def test_calibration_unknown_triggers_theater_signal(self):
        """Unknown calibration produces CALIBRATION_UNKNOWN (not disputed)."""
        signals = self.detector.check_approval(
            decision_id="d3", actor_id="reviewer1",
            evidence_viewed_at="2026-05-11T10:05:00Z",
            decided_at="2026-05-11T10:06:00Z",
            calibration_state="unknown",
        )
        categories = {s.category for s in signals}
        assert ApprovalTheaterCategory.CALIBRATION_UNKNOWN in categories

    def test_calibration_current_no_signal(self):
        """Current calibration = no calibration theater signal."""
        signals = self.detector.check_approval(
            decision_id="d4", actor_id="reviewer1",
            evidence_viewed_at="2026-05-11T10:05:00Z",
            decided_at="2026-05-11T10:06:00Z",
            calibration_state="current",
        )
        cats = {s.category for s in signals}
        for bad in (ApprovalTheaterCategory.CALIBRATION_STALE,
                    ApprovalTheaterCategory.CALIBRATION_DISPUTED,
                    ApprovalTheaterCategory.CALIBRATION_UNKNOWN):
            assert bad not in cats

    def test_calibration_none_no_signal(self):
        """calibration_state=None produces no calibration signal."""
        signals = self.detector.check_approval(
            decision_id="d5", actor_id="reviewer1",
            evidence_viewed_at="2026-05-11T10:05:00Z",
            decided_at="2026-05-11T10:06:00Z",
            calibration_state=None,
        )
        cats = {s.category for s in signals}
        for bad in (ApprovalTheaterCategory.CALIBRATION_STALE,
                    ApprovalTheaterCategory.CALIBRATION_DISPUTED,
                    ApprovalTheaterCategory.CALIBRATION_UNKNOWN):
            assert bad not in cats

    def test_calibration_signal_combined(self):
        """Stale + no-evidence-review produces two distinct signals."""
        signals = self.detector.check_approval(
            decision_id="d6", actor_id="reviewer2",
            evidence_viewed_at=None,
            classification="high_risk",
            decided_at="2026-05-11T10:06:00Z",
            calibration_state="stale",
        )
        cats = {s.category for s in signals}
        assert ApprovalTheaterCategory.CALIBRATION_STALE in cats
        assert ApprovalTheaterCategory.NO_EVIDENCE_REVIEW in cats

    def test_calibration_out_of_scope_triggers_unknown(self):
        """out_of_scope calibration -> CALIBRATION_UNKNOWN signal."""
        signals = self.detector.check_approval(
            decision_id="d7", actor_id="reviewer1",
            evidence_viewed_at="2026-05-11T10:05:00Z",
            decided_at="2026-05-11T10:06:00Z",
            calibration_state="out_of_scope",
        )
        cats = {s.category for s in signals}
        assert ApprovalTheaterCategory.CALIBRATION_UNKNOWN in cats


class TestReviewerCalibrationReceiptIntegration:
    """WQ-UNI-3375: reviewer calibration in TrustReceipt + bundle."""

    def _make_receipt(self):
        """Create a minimal TrustReceipt for testing."""
        from src.protocols.runtime.decision_artifact.trust_receipt import (
            BoundaryState, generate_trust_receipt,
        )
        return generate_trust_receipt(
            receipt_id="test-rec-001",
            decision_id="test-dec-001",
            action_id="act-001",
            trace_id="trace-001",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="approval",
            reason_code="manual_review",
            decision_outcome="approved",
            artifact_content_hash="abc123",
        )

    def test_review_occurred_not_calibrated(self):
        """review_occurred=True + calibration None -> reviewer_calibration_status='unknown'."""
        from src.protocols.runtime.decision_artifact.receipt_posture import (
            enrich_receipt_with_calibration,
        )
        enriched = enrich_receipt_with_calibration(
            self._make_receipt(),
            calibration_status=None,
            has_review_occurred=True,
        )
        assert enriched.reviewer_calibration_status == "unknown"

    def test_stale_reviewer_in_receipt(self):
        from src.protocols.runtime.decision_artifact.receipt_posture import (
            enrich_receipt_with_calibration,
        )
        enriched = enrich_receipt_with_calibration(
            self._make_receipt(),
            calibration_status="stale",
            has_review_occurred=True,
        )
        assert enriched.reviewer_calibration_status == "stale"

    def test_out_of_scope_reviewer_in_receipt(self):
        from src.protocols.runtime.decision_artifact.receipt_posture import (
            enrich_receipt_with_calibration,
        )
        enriched = enrich_receipt_with_calibration(
            self._make_receipt(),
            calibration_status="out_of_scope",
            has_review_occurred=True,
        )
        assert enriched.reviewer_calibration_status == "out_of_scope"

    def test_review_calibrated_current_in_receipt(self):
        from src.protocols.runtime.decision_artifact.receipt_posture import (
            enrich_receipt_with_calibration,
        )
        enriched = enrich_receipt_with_calibration(
            self._make_receipt(),
            calibration_status="current",
            has_review_occurred=True,
        )
        assert enriched.reviewer_calibration_status == "current"

    def test_no_review_no_calibration_flag(self):
        """has_review_occurred=False leaves reviewer_calibration_status unchanged."""
        from src.protocols.runtime.decision_artifact.receipt_posture import (
            enrich_receipt_with_calibration,
        )
        enriched = enrich_receipt_with_calibration(
            self._make_receipt(),
            calibration_status=None,
            has_review_occurred=False,
        )
        assert enriched.reviewer_calibration_status is None
