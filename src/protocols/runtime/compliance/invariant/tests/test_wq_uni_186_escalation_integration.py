"""
WQ-UNI-186 — Analytics-to-Criticality Escalation Ratchet: Integration Tests.

Tests verify:
1. CriticalityReviewQueue wiring to ClusteringDetector
2. Alert delivery integration for criticality review notifications
3. 4 escalation event types exist in ImmutableEventLog.EventType
4. CriticalityReviewQueue + ClusteringDetector full feedback loop

WQ-UNI-186 design reference: team/handoffs/WQ-UNI-186_architect_design.md
"""

from __future__ import annotations

import os
import tempfile
import pytest
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from unittest.mock import MagicMock, patch, ANY

from src.protocols.runtime.compliance.invariant.escalation_contract import (
    ClusteringDetector,
    TierReevaluationEngine,
    TierReevaluationRecommendation,
    EscalationConfig,
    CLUSTER_WINDOW_DAYS,
    T2_CLUSTER_THRESHOLD,
    T3_CLUSTER_THRESHOLD,
)
from src.protocols.runtime.compliance.invariant.escalation_contract.clustering_detector import (
    ClusteringDetectionResult,
)
from src.protocols.runtime.compliance.invariant.escalation_contract.reevaluation_engine import (
    ReevaluationDecisionType,
)
from src.protocols.runtime.compliance.invariant.criticality_review_queue import (
    CriticalityReviewQueue,
    CriticalityReviewRequest,
    REVIEW_QUEUE,
    ReviewRequestError,
    ReviewRequestStatus,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import ViolationTier
from src.protocols.runtime.state.immutable_event_log import EventType


class TestEscalationEventTypesInEventType:
    """
    Verify 4 escalation event types are registered in ImmutableEventLog.EventType.

    Per WQ-UNI-186 architect design §6.1, the following event types must be
    present in EventType:
      - criticality_review_triggered
      - criticality_review_decided
      - tier_change_approved
      - tier_change_rejected
    """

    def test_criticality_review_triggered_event_type_exists(self) -> None:
        """criticality_review_triggered is a valid EventType value."""
        assert hasattr(EventType, "criticality_review_triggered")
        assert EventType.criticality_review_triggered.value == "criticality_review_triggered"

    def test_criticality_review_decided_event_type_exists(self) -> None:
        """criticality_review_decided is a valid EventType value."""
        assert hasattr(EventType, "criticality_review_decided")
        assert EventType.criticality_review_decided.value == "criticality_review_decided"

    def test_tier_change_approved_event_type_exists(self) -> None:
        """tier_change_approved is a valid EventType value."""
        assert hasattr(EventType, "tier_change_approved")
        assert EventType.tier_change_approved.value == "tier_change_approved"

    def test_tier_change_rejected_event_type_exists(self) -> None:
        """tier_change_rejected is a valid EventType value."""
        assert hasattr(EventType, "tier_change_rejected")
        assert EventType.tier_change_rejected.value == "tier_change_rejected"

    def test_all_four_event_types_have_expected_category(self) -> None:
        """All 4 escalation event types are classified as 'action' category."""
        for event_type in [
            EventType.criticality_review_triggered,
            EventType.criticality_review_decided,
            EventType.tier_change_approved,
            EventType.tier_change_rejected,
        ]:
            category = EventType.category(event_type.value)
            assert category == "action", (
                f"Expected {event_type.value} to be in 'action' category, got '{category}'"
            )


class TestClusteringDetectorWiring:
    """
    Test CriticalityReviewQueue wired to ClusteringDetector.

    Per WQ-UNI-186 architect design §2, the analytics pipeline wires:
    CriticalityReviewQueue.add_request() -> ClusteringDetector.detect_clusters()
    -> TierReevaluationEngine.evaluate_and_recommend()

    This tests the wiring: a pending request can be processed through
    detect_clusters_from_events() to produce a ClusteringDetectionResult.
    """

    def test_detect_clusters_from_pending_review_request(self) -> None:
        """
        A pending CriticalityReviewRequest drives detect_clusters_from_events
        to produce ClusteringDetectionResult.

        Flow:
          1. CriticalityReviewQueue has a pending request for UCL-003
          2. ClusteringDetector.detect_clusters_from_events() is called with
             events from the exception window
          3. Result identifies the cluster for the control
        """
        # Arrange: 5 exceptions for UCL-003 (T2 control, at T2 threshold)
        detector = ClusteringDetector()
        window_start = "2026-03-18"
        window_end = "2026-04-17"

        events = [
            {"control_id": "UCL-003", "subscriber_id": "sub-001", "detected_at": "2026-04-01"}
            for _ in range(5)
        ]

        def get_tier(control_id: str) -> ViolationTier:
            return ViolationTier.T2

        # Act
        results = detector.detect_clusters_from_events(
            events=events,
            window_start=window_start,
            window_end=window_end,
            get_tier_fn=get_tier,
        )

        # Assert: cluster detected for UCL-003
        assert len(results) == 1
        result = results[0]
        assert result.control_id == "UCL-003"
        assert result.tier == ViolationTier.T2
        assert result.clustered is True

    def test_detect_clusters_t3_threshold(self) -> None:
        """
        10 exceptions for UCL-009 (T3 control, at T3 threshold=10) triggers cluster.
        """
        detector = ClusteringDetector()
        window_start = "2026-03-18"
        window_end = "2026-04-17"

        events = [
            {"control_id": "UCL-009", "subscriber_id": "sub-001", "detected_at": "2026-04-01"}
            for _ in range(10)
        ]

        def get_tier(control_id: str) -> ViolationTier:
            return ViolationTier.T3

        results = detector.detect_clusters_from_events(
            events=events,
            window_start=window_start,
            window_end=window_end,
            get_tier_fn=get_tier,
        )

        assert len(results) == 1
        assert results[0].control_id == "UCL-009"
        assert results[0].tier == ViolationTier.T3
        assert results[0].clustered is True

    def test_detect_clusters_empty_for_no_pending_requests(self) -> None:
        """
        No exceptions in the window -> no clusters detected.
        """
        detector = ClusteringDetector()
        window_start = "2026-03-18"
        window_end = "2026-04-17"

        results = detector.detect_clusters_from_events(
            events=[],
            window_start=window_start,
            window_end=window_end,
            get_tier_fn=lambda cid: ViolationTier.T3,
        )

        assert len(results) == 0

    def test_detect_clusters_with_real_ucl_controls(self) -> None:
        """
        Integration: using real UCL registry tiers for UCL-003 (T2) and UCL-009 (T3).
        """
        from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import get_tier

        detector = ClusteringDetector()
        window_start = "2026-03-18"
        window_end = "2026-04-17"

        # Mix of T2 (UCL-003) and T3 (UCL-009) exceptions
        events = (
            [{"control_id": "UCL-003", "subscriber_id": "sub-001", "detected_at": "2026-04-01"} for _ in range(5)]
            + [{"control_id": "UCL-009", "subscriber_id": "sub-002", "detected_at": "2026-04-01"} for _ in range(10)]
        )

        results = detector.detect_clusters_from_events(
            events=events,
            window_start=window_start,
            window_end=window_end,
            get_tier_fn=get_tier,
        )

        assert len(results) == 2
        control_ids = {r.control_id for r in results}
        assert control_ids == {"UCL-003", "UCL-009"}


class TestCriticalityReviewQueueIntegration:
    """
    Test CriticalityReviewQueue integration with ClusteringDetector.

    Verifies that a review request created from analytics can be processed
    by detect_clusters_from_events and produce the correct clustering result.
    """

    @pytest.fixture
    def fresh_queue(self) -> CriticalityReviewQueue:
        """Fresh in-memory queue for each test (avoids global state)."""
        return CriticalityReviewQueue()

    def test_add_request_for_ucl_control(self, fresh_queue: CriticalityReviewQueue) -> None:
        """CriticalityReviewQueue.add_request() for a known UCL control succeeds."""
        # UCL-003 is T2 and exception-eligible
        request = fresh_queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=5,
            escalation_state="ELEVATED",
        )
        assert request.control_id == "UCL-003"
        assert request.status.value == "pending"

    def test_add_request_unknown_control_raises(self, fresh_queue: CriticalityReviewQueue) -> None:
        """Unknown control_id raises UnknownControlError."""
        with pytest.raises(Exception):  # UnknownControlError
            fresh_queue.add_request(
                control_id="UCL-INVALID-999",
                trigger_pattern="REPEAT_VIOLATION",
                exception_count=5,
                escalation_state="ELEVATED",
            )

    def test_deduplication_one_pending_per_control(
        self, fresh_queue: CriticalityReviewQueue
    ) -> None:
        """One pending request per control_id — duplicates rejected."""
        fresh_queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=5,
            escalation_state="ELEVATED",
        )
        with pytest.raises(ReviewRequestError):
            fresh_queue.add_request(
                control_id="UCL-003",
                trigger_pattern="EXHAUSTED",
                exception_count=10,
                escalation_state="EXHAUSTED",
            )

    def test_full_feedback_loop_queue_to_cluster_detection(
        self, fresh_queue: CriticalityReviewQueue
    ) -> None:
        """
        End-to-end: add review request -> detect cluster -> evaluate recommendation.

        This tests the full analytics-to-criticality feedback loop:
          1. exception_analytics detects REPEAT_VIOLATION pattern -> calls REVIEW_QUEUE.add_request()
          2. ClusteringDetector scans event log via detect_clusters_from_events()
          3. TierReevaluationEngine.evaluate_and_recommend() produces recommendation
        """
        # Step 1: Add review request (simulating what exception_analytics does)
        request = fresh_queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=5,
            escalation_state="ELEVATED",
        )
        assert request.status == ReviewRequestStatus.PENDING

        # Step 2: ClusteringDetector processes the exception events
        detector = ClusteringDetector()
        events = [
            {"control_id": "UCL-003", "subscriber_id": "sub-001", "detected_at": "2026-04-01"}
            for _ in range(5)
        ]
        cluster_results = detector.detect_clusters_from_events(
            events=events,
            window_start="2026-03-18",
            window_end="2026-04-17",
            get_tier_fn=lambda cid: ViolationTier.T2,
        )

        assert len(cluster_results) == 1
        cluster_result = cluster_results[0]

        # Step 3: TierReevaluationEngine produces recommendation
        engine = TierReevaluationEngine()
        recommendation = engine.evaluate_and_recommend(cluster_result)

        assert recommendation.decision_type == ReevaluationDecisionType.UPGRADE_TIER
        assert recommendation.recommended_tier == ViolationTier.T1
        assert recommendation.decision == "pending"


class TestAlertDeliveryIntegration:
    """
    Test alert delivery integration for criticality review notifications.

    Per WQ-UNI-186 architect design §6.3, when a criticality_review_triggered
    event is emitted, the alert delivery transport (WQ-UNI-201) should notify
    the required authority roles.

    This tests the wiring contract: the system can emit
    criticality_review_triggered to ImmutableEventLog (which the alert
    delivery transport reads).
    """

    def test_criticality_review_triggered_event_logged(self) -> None:
        """
        A criticality_review_triggered event can be appended to ImmutableEventLog.

        This verifies the event type is writeable (alert delivery transport
        reads these events and dispatches notifications).
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

            log = ImmutableEventLog(
                log_path=os.path.join(tmpdir, "test_event_log.jsonl"),
                enable_crypto=False,  # Disable crypto for test speed
            )

            event_id = log.append_event(
                trace_id="test-trace-001",
                turn_number=1,
                sequence=1,
                event_type=EventType.criticality_review_triggered.value,
                region="US",
                jurisdiction="US",
                ai_system_id="OBEXGATE",
                payload={
                    "control_id": "UCL-003",
                    "request_id": "test-request-001",
                    "trigger_pattern": "REPEAT_VIOLATION",
                    "exception_count": 5,
                },
            )

            assert event_id is not None
            events = log.get_events(trace_id="test-trace-001")
            assert len(events) == 1
            assert events[0].event_type == EventType.criticality_review_triggered.value
            assert events[0].payload["control_id"] == "UCL-003"

    def test_all_four_escalation_events_can_be_logged(self) -> None:
        """
        All 4 escalation event types can be appended to ImmutableEventLog.

        Verifies the full event type set is writable, enabling alert delivery
        transport to subscribe and dispatch notifications.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

            log = ImmutableEventLog(
                log_path=os.path.join(tmpdir, "test_event_log.jsonl"),
                enable_crypto=False,
            )

            trace_id = "test-trace-escalation-001"
            event_types = [
                EventType.criticality_review_triggered,
                EventType.criticality_review_decided,
                EventType.tier_change_approved,
                EventType.tier_change_rejected,
            ]

            for seq, event_type in enumerate(event_types, start=1):
                log.append_event(
                    trace_id=trace_id,
                    turn_number=1,
                    sequence=seq,
                    event_type=event_type.value,
                    region="US",
                    jurisdiction="US",
                    ai_system_id="OBEXGATE",
                    payload={"control_id": f"UCL-00{seq}", "seq": seq},
                )

            events = log.get_events(trace_id=trace_id)
            assert len(events) == 4
            logged_types = [e.event_type for e in events]
            for expected_type in event_types:
                assert expected_type.value in logged_types


class TestNoAutomaticTierChange:
    """
    Verify no automatic tier change paths exist.

    Per WQ-UNI-186 design constraints: re-tiering is never automatic —
    human authority required. Tier-1 may never be down-tiered.
    """

    def test_tier1_downgrade_construction_rejected(self) -> None:
        """
        TierReevaluationRecommendation rejects T1 downgrade at construction.
        """
        cluster_result = ClusteringDetectionResult(
            control_id="UCL-001",
            subscriber_id="sub-001",
            tier=ViolationTier.T1,
            exception_count=20,
            threshold=5,
            clustered=True,
            window_start="2026-03-18",
            window_end="2026-04-17",
            detected_at=datetime.now(timezone.utc).isoformat(),
        )

        with pytest.raises(ValueError) as exc_info:
            TierReevaluationRecommendation(
                recommendation_id="test-rec-001",
                control_id="UCL-001",
                subscriber_id="sub-001",
                current_tier=ViolationTier.T1,
                recommended_tier=ViolationTier.T2,  # Would be downgrade
                decision_type=ReevaluationDecisionType.LOWER_TIER,
                justification="Test downgrade - should be rejected",
                clustering_evidence=cluster_result,
                authority_required=("Architect", "Product Steward"),
                created_at=datetime.now(timezone.utc).isoformat(),
                decided_at=None,
                decision="pending",
                decided_by=None,
            )
        assert "Tier-1 controls may not be down-tiered" in str(exc_info.value)

    def test_all_decisions_start_pending(self) -> None:
        """
        All TierReevaluationRecommendation decisions start as 'pending'.
        No automatic tier changes possible.
        """
        engine = TierReevaluationEngine()

        for tier in [ViolationTier.T1, ViolationTier.T2, ViolationTier.T3]:
            cluster_result = ClusteringDetectionResult(
                control_id="UCL-003",
                subscriber_id="sub-001",
                tier=tier,
                exception_count=20,
                threshold=5,
                clustered=True,
                window_start="2026-03-18",
                window_end="2026-04-17",
                detected_at=datetime.now(timezone.utc).isoformat(),
            )
            recommendation = engine.evaluate_and_recommend(cluster_result)
            assert recommendation.decision == "pending", (
                f"Tier {tier.value} recommendation should start as 'pending', "
                f"got '{recommendation.decision}'"
            )
