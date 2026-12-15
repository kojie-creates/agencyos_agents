"""
Tests for InnerLight Bandwidth-Saturation Admission Policy — WQ-UNI-3012-C.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from src.protocols.runtime.evf.bandwidth_classifier import (
    AdmissionPolicy,
    BandwidthClass,
    ClassificationSource,
    ReversibilityClass,
    VelocityClass,
)
from src.protocols.runtime.compliance.invariant.bandwidth_admission import (
    SaturationDetector,
    VelocitySaturationState,
    BandwidthAdmissionResult,
    evaluate_admission,
    emit_bandwidth_overflow,
    emit_bandwidth_override,
    select_admission_policy,
    SATURATION_THRESHOLDS,
)
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ======================================================================
# Fixtures
# ======================================================================


@pytest.fixture
def temp_log_path() -> Path:
    """Provide a temporary directory for event log files."""
    with TemporaryDirectory() as tmpdir:
        yield Path(tmpdir) / "test_bandwidth_admission.jsonl"


@pytest.fixture
def event_log(temp_log_path: Path) -> ImmutableEventLog:
    """Provide an ImmutableEventLog instance (crypto disabled for speed)."""
    return ImmutableEventLog(
        log_path=temp_log_path,
        enable_crypto=False,
    )


@pytest.fixture
def detector() -> SaturationDetector:
    """Provide a clean SaturationDetector."""
    return SaturationDetector()


# ======================================================================
# Helper: build a BandwidthClass quickly
# ======================================================================


def _bw(
    velocity: VelocityClass,
    reversibility: ReversibilityClass,
) -> BandwidthClass:
    return BandwidthClass(
        velocity=velocity,
        reversibility=reversibility,
        classification_source=ClassificationSource.POLICY_DEFAULT,
        classification_confidence=1.0,
    )


# ======================================================================
# SaturationDetector — per-velocity-class saturation
# ======================================================================


class TestSaturationDetector:
    """Saturation detection per velocity class."""

    def test_sub_second_not_saturated_empty_window(self, detector: SaturationDetector) -> None:
        """No decisions yet = not saturated."""
        assert not detector.is_saturated(VelocityClass.SUB_SECOND)

    def test_sub_second_not_saturated_above_threshold(self, detector: SaturationDetector) -> None:
        """91% on-time = not saturated (threshold is 90%)."""
        detector.record_decision(VelocityClass.SUB_SECOND, on_time=True)
        # 90 out of 100 on-time = exactly at threshold (not saturated)
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100,
            on_time_decisions=91,
        )
        assert not detector.is_saturated(VelocityClass.SUB_SECOND)

    def test_sub_second_saturated_below_threshold(self, detector: SaturationDetector) -> None:
        """89% on-time = saturated."""
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100,
            on_time_decisions=89,
        )
        assert detector.is_saturated(VelocityClass.SUB_SECOND)

    def test_sub_second_saturated_zero_on_time(self, detector: SaturationDetector) -> None:
        """0% on-time = saturated."""
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100,
            on_time_decisions=0,
        )
        assert detector.is_saturated(VelocityClass.SUB_SECOND)

    def test_human_readable_not_saturated_below_capacity(
        self, detector: SaturationDetector
    ) -> None:
        """Queue depth 3, FTE 2, multiplier 2x => max 4. Depth 3 < 4 => not saturated."""
        detector.set_reviewer_fte(VelocityClass.HUMAN_READABLE, 2)
        detector.set_queue_depth(VelocityClass.HUMAN_READABLE, 3)
        assert not detector.is_saturated(VelocityClass.HUMAN_READABLE)

    def test_human_readable_saturated_at_capacity(self, detector: SaturationDetector) -> None:
        """Queue depth 5, FTE 2, multiplier 2x => max 4. Depth 5 > 4 => saturated."""
        detector.set_reviewer_fte(VelocityClass.HUMAN_READABLE, 2)
        detector.set_queue_depth(VelocityClass.HUMAN_READABLE, 5)
        assert detector.is_saturated(VelocityClass.HUMAN_READABLE)

    def test_human_readable_default_fte(self, detector: SaturationDetector) -> None:
        """Default FTE is 1, so queue depth 3 > 2 => saturated."""
        detector.set_queue_depth(VelocityClass.HUMAN_READABLE, 3)
        assert detector.is_saturated(VelocityClass.HUMAN_READABLE)

    def test_batch_not_saturated(self, detector: SaturationDetector) -> None:
        """Backlog 60s, default max is 120s (2 * 60). 60 < 120 => not saturated."""
        detector.set_batch_backlog(VelocityClass.BATCH, 60.0)
        assert not detector.is_saturated(VelocityClass.BATCH)

    def test_batch_saturated(self, detector: SaturationDetector) -> None:
        """Backlog 300s, default max is 120s. 300 > 120 => saturated."""
        detector.set_batch_backlog(VelocityClass.BATCH, 300.0)
        assert detector.is_saturated(VelocityClass.BATCH)

    def test_batch_zero_backlog(self, detector: SaturationDetector) -> None:
        """Zero backlog = not saturated."""
        detector.set_batch_backlog(VelocityClass.BATCH, 0.0)
        assert not detector.is_saturated(VelocityClass.BATCH)

    def test_reset_state(self, detector: SaturationDetector) -> None:
        """After reset, all velocity classes show not saturated."""
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100, on_time_decisions=50
        )
        detector.reset()
        for vc in VelocityClass:
            assert not detector.is_saturated(vc)

    def test_throughput_snapshot_format(self, detector: SaturationDetector) -> None:
        """Snapshot contains expected keys per velocity class."""
        snapshot = detector.throughput_snapshot()
        for vc in VelocityClass:
            assert vc.value in snapshot
            entry = snapshot[vc.value]
            assert "decisions_in_window" in entry
            assert "on_time_decisions" in entry
            assert "queue_depth" in entry
            assert "saturated" in entry

    def test_custom_thresholds(self) -> None:
        """Custom thresholds are used instead of defaults."""
        custom = {
            "SUB_SECOND": {"window_seconds": 30, "threshold_pct": 95.0},
            "HUMAN_READABLE": {"queue_depth_multiplier": 3.0},
            "BATCH": {"backlog_multiplier": 4.0},
        }
        d = SaturationDetector(thresholds=custom)
        # 94% on-time with 95% threshold = saturated
        d._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100, on_time_decisions=94
        )
        assert d.is_saturated(VelocityClass.SUB_SECOND)
        # 96% on-time with 95% threshold = not saturated
        d._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100, on_time_decisions=96
        )
        assert not d.is_saturated(VelocityClass.SUB_SECOND)


# ======================================================================
# select_admission_policy
# ======================================================================


class TestSelectAdmissionPolicy:
    """Admission policy selection maps correctly per design §3."""

    # --- Normal path (not saturated) ---

    def test_normal_reversible(self) -> None:
        """REVERSIBLE (not saturated) -> ALLOW_WITH_MONITOR."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        assert select_admission_policy(bw, saturated=False) == AdmissionPolicy.ALLOW_WITH_MONITOR

    def test_normal_partially_reversible(self) -> None:
        """PARTIALLY_REVERSIBLE (not saturated) -> QUEUE_WITH_BACKPRESSURE."""
        bw = _bw(VelocityClass.HUMAN_READABLE, ReversibilityClass.PARTIALLY_REVERSIBLE)
        assert select_admission_policy(bw, saturated=False) == AdmissionPolicy.QUEUE_WITH_BACKPRESSURE

    def test_normal_irreversible(self) -> None:
        """IRREVERSIBLE (not saturated) -> REJECT_SATURATED."""
        bw = _bw(VelocityClass.BATCH, ReversibilityClass.IRREVERSIBLE)
        assert select_admission_policy(bw, saturated=False) == AdmissionPolicy.REJECT_SATURATED

    # --- Saturated path ---

    def test_saturated_reversible(self) -> None:
        """REVERSIBLE (saturated) -> ALLOW_WITH_MONITOR."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        assert select_admission_policy(bw, saturated=True) == AdmissionPolicy.ALLOW_WITH_MONITOR

    def test_saturated_partially_reversible(self) -> None:
        """PARTIALLY_REVERSIBLE (saturated) -> QUEUE_WITH_BACKPRESSURE."""
        bw = _bw(VelocityClass.HUMAN_READABLE, ReversibilityClass.PARTIALLY_REVERSIBLE)
        assert select_admission_policy(bw, saturated=True) == AdmissionPolicy.QUEUE_WITH_BACKPRESSURE

    def test_saturated_irreversible(self) -> None:
        """IRREVERSIBLE (saturated) -> REJECT_SATURATED."""
        bw = _bw(VelocityClass.BATCH, ReversibilityClass.IRREVERSIBLE)
        assert select_admission_policy(bw, saturated=True) == AdmissionPolicy.REJECT_SATURATED

    def test_all_nine_cells(self) -> None:
        """All 9 reversibility x velocity cells map correctly when saturated."""
        for rev in ReversibilityClass:
            for vel in VelocityClass:
                bw = _bw(vel, rev)
                policy = select_admission_policy(bw, saturated=True)
                if rev == ReversibilityClass.REVERSIBLE:
                    assert policy == AdmissionPolicy.ALLOW_WITH_MONITOR
                elif rev == ReversibilityClass.PARTIALLY_REVERSIBLE:
                    assert policy == AdmissionPolicy.QUEUE_WITH_BACKPRESSURE
                else:
                    assert policy == AdmissionPolicy.REJECT_SATURATED


# ======================================================================
# emit_bandwidth_overflow
# ======================================================================


class TestEmitBandwidthOverflow:
    """BandwidthOverflow event emission."""

    def test_emits_allow_monitor_event(self, event_log: ImmutableEventLog) -> None:
        """ALLOW_WITH_MONITOR -> bandwidth_overflow_allow_monitor event."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        event_id = emit_bandwidth_overflow(
            event_log, "action-1", bw, AdmissionPolicy.ALLOW_WITH_MONITOR,
        )
        assert event_id
        events = event_log.get_events()
        assert len(events) == 1
        assert events[0].event_type == EventType.bandwidth_overflow_allow_monitor.value
        assert events[0].payload["action_id"] == "action-1"

    def test_emits_queue_backpressure_event(self, event_log: ImmutableEventLog) -> None:
        """QUEUE_WITH_BACKPRESSURE -> bandwidth_overflow_queue_backpressure event."""
        bw = _bw(VelocityClass.HUMAN_READABLE, ReversibilityClass.PARTIALLY_REVERSIBLE)
        event_id = emit_bandwidth_overflow(
            event_log, "action-2", bw, AdmissionPolicy.QUEUE_WITH_BACKPRESSURE,
        )
        assert event_id
        events = event_log.get_events()
        assert len(events) == 1
        assert events[0].event_type == EventType.bandwidth_overflow_queue_backpressure.value

    def test_emits_reject_saturated_event(self, event_log: ImmutableEventLog) -> None:
        """REJECT_SATURATED -> bandwidth_overflow_reject_saturated event."""
        bw = _bw(VelocityClass.BATCH, ReversibilityClass.IRREVERSIBLE)
        event_id = emit_bandwidth_overflow(
            event_log, "action-3", bw, AdmissionPolicy.REJECT_SATURATED,
        )
        assert event_id
        events = event_log.get_events()
        assert len(events) == 1
        assert events[0].event_type == EventType.bandwidth_overflow_reject_saturated.value

    def test_payload_contains_bandwidth_class(self, event_log: ImmutableEventLog) -> None:
        """Payload includes velocity and reversibility."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        emit_bandwidth_overflow(event_log, "action-4", bw, AdmissionPolicy.ALLOW_WITH_MONITOR)
        events = event_log.get_events()
        bc = events[0].payload["bandwidth_class"]
        assert bc["velocity"] == "SUB_SECOND"
        assert bc["reversibility"] == "REVERSIBLE"

    def test_payload_contains_admission_policy(self, event_log: ImmutableEventLog) -> None:
        """Payload includes admission_policy_applied."""
        bw = _bw(VelocityClass.BATCH, ReversibilityClass.IRREVERSIBLE)
        emit_bandwidth_overflow(event_log, "action-5", bw, AdmissionPolicy.REJECT_SATURATED)
        events = event_log.get_events()
        assert events[0].payload["admission_policy_applied"] == "REJECT_SATURATED"

    def test_payload_contains_saturation_snapshot(self, event_log: ImmutableEventLog) -> None:
        """Payload includes governance_throughput when snapshot provided."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        snapshot = {"SUB_SECOND": {"decisions_in_window": 10, "saturated": True}}
        emit_bandwidth_overflow(
            event_log, "action-6", bw, AdmissionPolicy.ALLOW_WITH_MONITOR,
            saturation_snapshot=snapshot,
        )
        events = event_log.get_events()
        assert events[0].payload["governance_throughput"] == snapshot

    def test_extra_fields_in_payload(self, event_log: ImmutableEventLog) -> None:
        """Extra kwargs are included in the payload."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        emit_bandwidth_overflow(
            event_log, "action-7", bw, AdmissionPolicy.ALLOW_WITH_MONITOR,
            escalation_path="/override/supervisor",
        )
        events = event_log.get_events()
        assert events[0].payload["escalation_path"] == "/override/supervisor"

    def test_custom_region_and_jurisdiction(self, event_log: ImmutableEventLog) -> None:
        """Custom region and jurisdiction are propagated to the event."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        emit_bandwidth_overflow(
            event_log, "action-8", bw, AdmissionPolicy.ALLOW_WITH_MONITOR,
            region="US-CA", jurisdiction="US-CA",
        )
        events = event_log.get_events()
        assert events[0].region == "US-CA"
        assert events[0].jurisdiction == "US-CA"


# ======================================================================
# emit_bandwidth_override
# ======================================================================


class TestEmitBandwidthOverride:
    """Bandwidth override event emission."""

    def test_emits_bandwidth_override_event(self, event_log: ImmutableEventLog) -> None:
        """Override emits bandwidth_override event type."""
        bw = _bw(VelocityClass.BATCH, ReversibilityClass.IRREVERSIBLE)
        event_id = emit_bandwidth_override(
            event_log, "action-1", bw,
            override_reason="Emergency clinical decision",
            override_authority="dr-smith",
        )
        assert event_id
        events = event_log.get_events()
        assert len(events) == 1
        assert events[0].event_type == EventType.bandwidth_override.value

    def test_override_payload_fields(self, event_log: ImmutableEventLog) -> None:
        """Override payload contains reason and authority."""
        bw = _bw(VelocityClass.BATCH, ReversibilityClass.IRREVERSIBLE)
        emit_bandwidth_override(
            event_log, "action-2", bw,
            override_reason="Patient safety override",
            override_authority="chief-medical-officer",
        )
        events = event_log.get_events()
        payload = events[0].payload
        assert payload["override_reason"] == "Patient safety override"
        assert payload["override_authority"] == "chief-medical-officer"
        assert payload["action_id"] == "action-2"
        assert payload["bandwidth_class"]["velocity"] == "BATCH"


# ======================================================================
# evaluate_admission — full integration flow
# ======================================================================


class TestEvaluateAdmission:
    """Full admission evaluation integration flow."""

    def test_not_saturated_reversible(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Not saturated + REVERSIBLE -> ALLOW_WITH_MONITOR, no event."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        # No decisions recorded = not saturated
        result = evaluate_admission(
            event_log, detector, "action-1", bw,
        )
        assert result.action_id == "action-1"
        assert not result.saturated
        assert result.admission_policy == AdmissionPolicy.ALLOW_WITH_MONITOR
        assert result.event_id is None  # no overflow event
        assert len(event_log.get_events()) == 0

    def test_not_saturated_partially_reversible(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Not saturated + PARTIALLY_REVERSIBLE -> QUEUE_WITH_BACKPRESSURE, no event."""
        bw = _bw(VelocityClass.HUMAN_READABLE, ReversibilityClass.PARTIALLY_REVERSIBLE)
        result = evaluate_admission(event_log, detector, "action-2", bw)
        assert not result.saturated
        assert result.admission_policy == AdmissionPolicy.QUEUE_WITH_BACKPRESSURE
        assert result.event_id is None

    def test_not_saturated_irreversible(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Not saturated + IRREVERSIBLE -> REJECT_SATURATED, no event."""
        bw = _bw(VelocityClass.BATCH, ReversibilityClass.IRREVERSIBLE)
        result = evaluate_admission(event_log, detector, "action-3", bw)
        assert not result.saturated
        assert result.admission_policy == AdmissionPolicy.REJECT_SATURATED
        assert result.event_id is None

    def test_saturated_irreversible_emits_event(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Saturated + IRREVERSIBLE -> REJECT_SATURATED + bandwidth_overflow event."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.IRREVERSIBLE)
        # Saturate sub-second
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100, on_time_decisions=50,
        )
        result = evaluate_admission(event_log, detector, "action-4", bw)
        assert result.saturated
        assert result.admission_policy == AdmissionPolicy.REJECT_SATURATED
        assert result.event_id is not None
        events = event_log.get_events()
        assert len(events) == 1
        assert events[0].event_type == EventType.bandwidth_overflow_reject_saturated.value

    def test_saturated_human_readable_emits_event(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Saturated HUMAN_READABLE + PARTIALLY_REVERSIBLE -> QUEUE_WITH_BACKPRESSURE."""
        bw = _bw(VelocityClass.HUMAN_READABLE, ReversibilityClass.PARTIALLY_REVERSIBLE)
        # Saturate human-readable
        detector.set_queue_depth(VelocityClass.HUMAN_READABLE, 5)
        detector.set_reviewer_fte(VelocityClass.HUMAN_READABLE, 1)
        result = evaluate_admission(event_log, detector, "action-5", bw)
        assert result.saturated
        assert result.admission_policy == AdmissionPolicy.QUEUE_WITH_BACKPRESSURE
        assert result.event_id is not None
        events = event_log.get_events()
        assert len(events) == 1
        assert events[0].event_type == EventType.bandwidth_overflow_queue_backpressure.value

    def test_saturated_batch_emits_event(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Saturated BATCH + REVERSIBLE -> ALLOW_WITH_MONITOR."""
        bw = _bw(VelocityClass.BATCH, ReversibilityClass.REVERSIBLE)
        # Saturate batch
        detector.set_batch_backlog(VelocityClass.BATCH, 300.0)
        result = evaluate_admission(event_log, detector, "action-6", bw)
        assert result.saturated
        assert result.admission_policy == AdmissionPolicy.ALLOW_WITH_MONITOR
        events = event_log.get_events()
        assert len(events) == 1
        assert events[0].event_type == EventType.bandwidth_overflow_allow_monitor.value

    def test_custom_region_jurisdiction_propagated(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Custom region/jurisdiction reach the emitted event."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.IRREVERSIBLE)
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100, on_time_decisions=0,
        )
        result = evaluate_admission(
            event_log, detector, "action-7", bw,
            region="UK", jurisdiction="UK",
        )
        assert result.saturated
        assert result.event_id is not None
        events = event_log.get_events()
        assert events[0].region == "UK"
        assert events[0].jurisdiction == "UK"

    def test_multiple_decisions_multiple_events(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Multiple saturated decisions each emit their own event."""
        # Saturate sub-second
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100, on_time_decisions=50,
        )
        bw1 = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.IRREVERSIBLE)
        bw2 = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.PARTIALLY_REVERSIBLE)
        r1 = evaluate_admission(event_log, detector, "action-8", bw1)
        r2 = evaluate_admission(event_log, detector, "action-9", bw2)
        assert r1.event_id is not None
        assert r2.event_id is not None
        assert r1.event_id != r2.event_id
        events = event_log.get_events()
        assert len(events) == 2

    def test_not_saturated_then_saturated(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Same detector transitions from not-saturated to saturated."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.IRREVERSIBLE)
        # Not saturated
        r1 = evaluate_admission(event_log, detector, "action-10", bw)
        assert not r1.saturated
        assert r1.event_id is None
        # Now saturate
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100, on_time_decisions=50,
        )
        r2 = evaluate_admission(event_log, detector, "action-11", bw)
        assert r2.saturated
        assert r2.event_id is not None

    def test_override_does_not_come_from_evaluate_admission(self, event_log: ImmutableEventLog, detector: SaturationDetector) -> None:
        """Override events are NOT emitted by evaluate_admission (separate API)."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.IRREVERSIBLE)
        detector._state[VelocityClass.SUB_SECOND] = VelocitySaturationState(
            decisions_in_window=100, on_time_decisions=0,
        )
        result = evaluate_admission(event_log, detector, "action-12", bw)
        assert result.override_event_id is None  # no override emitted
        # Verify no override event type in the log
        for ev in event_log.get_events():
            assert ev.event_type != EventType.bandwidth_override.value


# ======================================================================
# Edge cases
# ======================================================================


class TestEdgeCases:
    """Boundary and edge-case behavior."""

    def test_record_decision_increments(self, detector: SaturationDetector) -> None:
        """record_decision increments the counter."""
        assert detector._state[VelocityClass.SUB_SECOND].decisions_in_window == 0
        detector.record_decision(VelocityClass.SUB_SECOND, on_time=True)
        assert detector._state[VelocityClass.SUB_SECOND].decisions_in_window == 1
        assert detector._state[VelocityClass.SUB_SECOND].on_time_decisions == 1

    def test_record_decision_off_time(self, detector: SaturationDetector) -> None:
        """record_decision with on_time=False increments total but not on_time."""
        detector.record_decision(VelocityClass.SUB_SECOND, on_time=False)
        assert detector._state[VelocityClass.SUB_SECOND].decisions_in_window == 1
        assert detector._state[VelocityClass.SUB_SECOND].on_time_decisions == 0

    def test_saturation_state_defaults(self) -> None:
        """VelocitySaturationState default values."""
        s = VelocitySaturationState()
        assert s.decisions_in_window == 0
        assert s.on_time_decisions == 0
        assert s.queue_depth == 0
        assert s.reviewer_fte == 1
        assert s.batch_backlog_duration_s == 0.0

    def test_bandwidth_admission_result_defaults(self) -> None:
        """BandwidthAdmissionResult default optional values."""
        bw = _bw(VelocityClass.SUB_SECOND, ReversibilityClass.REVERSIBLE)
        r = BandwidthAdmissionResult(
            action_id="test",
            bandwidth=bw,
            saturated=False,
            admission_policy=AdmissionPolicy.ALLOW_WITH_MONITOR,
        )
        assert r.event_id is None
        assert r.override_event_id is None
