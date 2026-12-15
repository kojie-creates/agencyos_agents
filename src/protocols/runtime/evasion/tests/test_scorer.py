"""Tests for runtime.evasion.scorer (WQ-UNI-3541)."""
from __future__ import annotations

import pytest
from src.protocols.runtime.evasion.detector import EvasionEvent
from src.protocols.runtime.evasion.scorer import (
    SEVERITY_THRESHOLD_HIGH,
    SEVERITY_THRESHOLD_LOW,
    SEVERITY_THRESHOLD_MEDIUM,
    compute_anomaly_score,
    severity_from_event,
    severity_level,
)


class TestComputeAnomalyScore:
    def test_no_flags_returns_zero(self):
        score = compute_anomaly_score(
            has_near_threshold=False,
            has_malformed=False,
            probe_count=0,
            probe_hit_threshold=3,
        )
        assert score == 0.0

    def test_all_flags_max_probe_returns_one(self):
        score = compute_anomaly_score(
            has_near_threshold=True,
            has_malformed=True,
            probe_count=100,
            probe_hit_threshold=3,
        )
        assert score == 1.0

    def test_only_near_threshold(self):
        score = compute_anomaly_score(
            has_near_threshold=True,
            has_malformed=False,
            probe_count=0,
            probe_hit_threshold=3,
        )
        assert score == 0.30

    def test_only_malformed(self):
        score = compute_anomaly_score(
            has_near_threshold=False,
            has_malformed=True,
            probe_count=0,
            probe_hit_threshold=3,
        )
        assert score == 0.40

    def test_partial_probe(self):
        score = compute_anomaly_score(
            has_near_threshold=False,
            has_malformed=False,
            probe_count=3,
            probe_hit_threshold=3,
        )
        assert score == 0.15  # 0.30 * (3/6)

    def test_probe_at_threshold(self):
        score = compute_anomaly_score(
            has_near_threshold=False,
            has_malformed=False,
            probe_count=6,
            probe_hit_threshold=3,
        )
        assert score == 0.30  # 0.30 * (6/6)

    def test_probe_exceeds_max(self):
        score = compute_anomaly_score(
            has_near_threshold=False,
            has_malformed=False,
            probe_count=200,
            probe_hit_threshold=3,
        )
        assert score == 0.30  # clamped at 1.0 rate

    def test_mixed_flags(self):
        score = compute_anomaly_score(
            has_near_threshold=True,
            has_malformed=True,
            probe_count=4,
            probe_hit_threshold=3,
        )
        # 0.30 + 0.40 + 0.30*(4/6) = 0.70 + 0.20 = 0.90
        assert score == 0.90

    def test_custom_weights(self):
        score = compute_anomaly_score(
            has_near_threshold=True,
            has_malformed=False,
            probe_count=0,
            probe_hit_threshold=3,
            weight_near=0.50,
            weight_malformed=0.30,
            weight_probe=0.20,
        )
        assert score == 0.50

    def test_score_range_never_negative(self):
        for near in (False, True):
            for mal in (False, True):
                for pc in (0, 1, 5, 10):
                    score = compute_anomaly_score(
                        has_near_threshold=near,
                        has_malformed=mal,
                        probe_count=pc,
                        probe_hit_threshold=3,
                    )
                    assert 0.0 <= score <= 1.0

    def test_rounds_to_four_decimals(self):
        score = compute_anomaly_score(
            has_near_threshold=True,
            has_malformed=True,
            probe_count=1,
            probe_hit_threshold=3,
        )
        # 0.30 + 0.40 + 0.30*(1/6) = 0.70 + 0.05 = 0.75
        assert score == 0.75
        repr_str = repr(score)
        # Should not have more than 4 decimal places
        if "." in repr_str:
            decimals = len(repr_str.split(".")[1])
            assert decimals <= 4

    def test_probe_hit_threshold_zero_does_not_divide_by_zero(self):
        score = compute_anomaly_score(
            has_near_threshold=False,
            has_malformed=False,
            probe_count=10,
            probe_hit_threshold=0,
        )
        # max(0*2, 1) = 1, rate = min(10/1, 1.0) = 1.0, score = 0.30
        assert score == 0.30


class TestSeverityLevel:
    @pytest.mark.parametrize(
        "score, expected",
        [
            (0.0, "low"),
            (0.10, "low"),
            (0.19, "low"),
            (0.20, "medium"),
            (0.30, "medium"),
            (0.44, "medium"),
            (0.45, "high"),
            (0.55, "high"),
            (0.69, "high"),
            (0.70, "critical"),
            (0.85, "critical"),
            (1.0, "critical"),
        ],
    )
    def test_severity_boundaries(self, score, expected):
        assert severity_level(score) == expected


class TestSeverityFromEvent:
    def test_delegates_to_severity_level(self):
        event = EvasionEvent(
            actor_id="test-actor",
            timestamp=1234567890.0,
            pattern="near_threshold",
            anomaly_score=0.625,
            details="test",
        )
        assert severity_from_event(event) == "high"

    def test_low_score_event(self):
        event = EvasionEvent(
            actor_id="test-actor",
            timestamp=1234567890.0,
            pattern="malformed",
            anomaly_score=0.05,
            details="test",
        )
        assert severity_from_event(event) == "low"

    def test_critical_score_event(self):
        event = EvasionEvent(
            actor_id="test-actor",
            timestamp=1234567890.0,
            pattern="probe_burst",
            anomaly_score=0.95,
            details="test",
        )
        assert severity_from_event(event) == "critical"


class TestThresholdConstants:
    def test_thresholds_are_ordered(self):
        assert SEVERITY_THRESHOLD_LOW < SEVERITY_THRESHOLD_MEDIUM < SEVERITY_THRESHOLD_HIGH

    def test_thresholds_in_range(self):
        for t in (
            SEVERITY_THRESHOLD_LOW,
            SEVERITY_THRESHOLD_MEDIUM,
            SEVERITY_THRESHOLD_HIGH,
        ):
            assert 0.0 < t <= 1.0
