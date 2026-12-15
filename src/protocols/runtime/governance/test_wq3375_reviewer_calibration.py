"""
WQ-UNI-3375 tests: Reviewer Calibration and Competence Currency.
"""

import pytest
from datetime import datetime, timezone, timedelta
from src.protocols.runtime.governance.reviewer_calibration import (
    CalibrationState,
    DecisionClass,
    ReviewerCalibrationStore,
    ReviewerCalibrationProfile,
    CalibrationCheckResult,
    CalibrationRecord,
    calibration_state_to_evidence_origin,
)


class TestCalibrationState:
    def test_six_states(self):
        assert len(CalibrationState) == 6

    def test_current_is_current(self):
        assert CalibrationState.CURRENT.value == "current"

    def test_stale_is_stale(self):
        assert CalibrationState.STALE.value == "stale"

    def test_out_of_scope_not_current(self):
        assert CalibrationState.OUT_OF_SCOPE.value == "out_of_scope"


class TestCalibrationStateToEvidenceOrigin:
    def test_current_maps_to_human_attested(self):
        assert calibration_state_to_evidence_origin(CalibrationState.CURRENT) == "human_attested"

    def test_stale_maps_to_unknown(self):
        assert calibration_state_to_evidence_origin(CalibrationState.STALE) == "unknown"

    def test_disputed_maps_to_disputed(self):
        assert calibration_state_to_evidence_origin(CalibrationState.DISPUTED) == "disputed"

    def test_unknown_maps_to_unknown(self):
        assert calibration_state_to_evidence_origin(CalibrationState.UNKNOWN) == "unknown"


class TestReviewerCalibrationStore:
    def test_record_calibration_creates_current_profile(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        profile = store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            now_fn=lambda: now,
        )

        assert profile.actor_id == "reviewer-1"
        assert profile.state == CalibrationState.CURRENT
        assert len(profile.records) == 1
        assert profile.records[0].method == "exam"

    def test_check_calibration_unknown_returns_not_current(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        result = store.check_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            now_fn=lambda: now,
        )

        assert result.state == CalibrationState.UNKNOWN
        assert not result.is_current
        assert not result.can_review

    def test_check_calibration_current_returns_current(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            now_fn=lambda: now,
        )

        result = store.check_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            now_fn=lambda: now,
        )

        assert result.is_current
        assert result.can_review

    def test_calibration_expiry_detected(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            expiry_days=1,  # Expires in 1 day
            now_fn=lambda: now,
        )

        # 2 days later — calibration expired
        later = now + timedelta(days=2)
        result = store.check_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            now_fn=lambda: later,
        )

        assert not result.is_current
        assert result.state == CalibrationState.STALE

    def test_tick_staleness_detects_expired(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            expiry_days=1,
            now_fn=lambda: now,
        )

        later = now + timedelta(days=2)
        transitioned = store.tick_staleness(now_fn=lambda: later)

        assert len(transitioned) == 1
        assert transitioned[0][0] == "reviewer-1"
        assert transitioned[0][1] == DecisionClass.HIGH_RISK_AUTOMATED.value
        assert transitioned[0][2] == CalibrationState.CURRENT

        # Profile should now be stale
        result = store.check_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            now_fn=lambda: later,
        )
        assert result.state == CalibrationState.STALE

    def test_out_of_scope_cannot_review(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            now_fn=lambda: now,
        )
        store.mark_out_of_scope(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            notes="Reviewer reassigned",
        )

        result = store.check_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            now_fn=lambda: now,
        )
        assert not result.can_review
        assert result.state == CalibrationState.OUT_OF_SCOPE

    def test_disputed_cannot_review(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            now_fn=lambda: now,
        )
        store.mark_disputed(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            notes="Calibration claim contested",
        )

        result = store.check_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            now_fn=lambda: now,
        )
        assert not result.can_review
        assert result.state == CalibrationState.DISPUTED

    def test_stale_reviewers_list(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        # Current
        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            now_fn=lambda: now,
        )
        # Stale
        store.record_calibration(
            actor_id="reviewer-2",
            decision_class=DecisionClass.OVERRIDE_APPROVAL.value,
            calibrated_by="admin-1",
            method="exam",
            expiry_days=1,
            now_fn=lambda: now,
        )
        # Unknown — no recording

        later = now + timedelta(days=2)
        store.tick_staleness(now_fn=lambda: later)

        stale = store.get_stale_reviewers()
        stale_ids = [p.actor_id for p in stale]

        assert "reviewer-2" in stale_ids
        # reviewer-1 should not be in stale list
        assert "reviewer-1" not in stale_ids

    def test_get_profiles_for_actor(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            now_fn=lambda: now,
        )
        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.OVERRIDE_APPROVAL.value,
            calibrated_by="admin-1",
            method="supervised_review",
            now_fn=lambda: now,
        )

        profiles = store.get_profiles_for_actor("reviewer-1")
        assert len(profiles) == 2

    def test_get_profile_returns_copy(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            now_fn=lambda: now,
        )

        profile = store.get_profile("reviewer-1", DecisionClass.HIGH_RISK_AUTOMATED.value)
        assert profile is not None
        assert profile.state == CalibrationState.CURRENT

    def test_mark_recalibration_required(self):
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            now_fn=lambda: now,
        )
        store.mark_recalibration_required(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            notes="Theater pattern detected",
        )

        result = store.check_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            now_fn=lambda: now,
        )
        assert result.state == CalibrationState.RECALIBRATION_REQUIRED

    def test_stale_reviewer_still_can_review(self):
        """Stale reviewers can still review (advisory). Only out_of_scope and disputed block."""
        store = ReviewerCalibrationStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            calibrated_by="admin-1",
            method="exam",
            expiry_days=1,
            now_fn=lambda: now,
        )

        later = now + timedelta(days=2)
        result = store.check_calibration(
            actor_id="reviewer-1",
            decision_class=DecisionClass.HIGH_RISK_AUTOMATED.value,
            now_fn=lambda: later,
        )

        assert result.state == CalibrationState.STALE
        assert not result.is_current
        # Stale reviewers can still review — state is advisory, not blocking
        assert result.can_review
