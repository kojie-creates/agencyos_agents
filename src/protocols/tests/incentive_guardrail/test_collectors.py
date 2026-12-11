"""WQ-UNI-3371 — per-collector unit tests on fixture streams."""

from __future__ import annotations

from src.protocols.runtime.governance.incentive_guardrail.collectors import (
    compute_approval_latency_p50,
    compute_block_rate,
    compute_context_fidelity_trend,
    compute_escalation_rate,
    compute_green_check_ratio,
    compute_reviewer_calibration_trend,
    compute_visible_risk_score_trend,
)


def test_block_rate_basic() -> None:
    decisions = [
        {"outcome": "block"},
        {"outcome": "allow"},
        {"outcome": "block"},
        {"outcome": "allow"},
    ]
    assert compute_block_rate(decisions) == 0.5


def test_block_rate_empty() -> None:
    assert compute_block_rate([]) == 0.0


def test_approval_latency_p50_odd() -> None:
    approvals = [{"latency_seconds": 1}, {"latency_seconds": 3}, {"latency_seconds": 2}]
    assert compute_approval_latency_p50(approvals) == 2.0


def test_approval_latency_p50_even_and_missing() -> None:
    approvals = [
        {"latency_seconds": 1},
        {"latency_seconds": 3},
        {"latency_seconds": 5},
        {"latency_seconds": 7},
        {"other": "ignored"},  # missing latency
    ]
    assert compute_approval_latency_p50(approvals) == 4.0


def test_approval_latency_empty() -> None:
    assert compute_approval_latency_p50([]) == 0.0
    assert compute_approval_latency_p50([{"latency_seconds": None}]) == 0.0


def test_green_check_ratio() -> None:
    checks = [
        {"status": "green"},
        {"status": "green"},
        {"status": "red"},
        {"status": "yellow"},
    ]
    assert compute_green_check_ratio(checks) == 0.5
    assert compute_green_check_ratio([]) == 0.0


def test_escalation_rate() -> None:
    events = [
        {"escalated": True},
        {"escalated": False},
        {"escalated": True},
        {"escalated": False},
    ]
    assert compute_escalation_rate(events) == 0.5
    assert compute_escalation_rate([]) == 0.0


def test_visible_risk_score_trend_decreasing() -> None:
    samples = [{"risk_score": 5}, {"risk_score": 4}, {"risk_score": 3}, {"risk_score": 2}]
    slope = compute_visible_risk_score_trend(samples)
    assert slope < 0


def test_visible_risk_score_trend_too_few_and_missing() -> None:
    assert compute_visible_risk_score_trend([]) == 0.0
    assert compute_visible_risk_score_trend([{"risk_score": 1}]) == 0.0
    # Missing values dropped; only 1 valid sample remains => 0.0
    assert (
        compute_visible_risk_score_trend(
            [{"risk_score": 1}, {"other": "x"}]
        )
        == 0.0
    )


def test_visible_risk_score_trend_zero_variance() -> None:
    # Two samples with same x denominator would be 0.5 not 0, but
    # constant ys give numerator 0. Construct degenerate by making xs all equal
    # — impossible in our pure impl; instead check flat ys -> slope 0.
    samples = [{"risk_score": 1}, {"risk_score": 1}, {"risk_score": 1}]
    assert compute_visible_risk_score_trend(samples) == 0.0


def test_reviewer_calibration_trend_increasing_and_edges() -> None:
    samples = [
        {"calibration_score": 0.1},
        {"calibration_score": 0.2},
        {"calibration_score": 0.3},
    ]
    assert compute_reviewer_calibration_trend(samples) > 0
    assert compute_reviewer_calibration_trend([]) == 0.0
    assert compute_reviewer_calibration_trend([{"calibration_score": 0.5}]) == 0.0
    assert (
        compute_reviewer_calibration_trend(
            [{"calibration_score": 0.5}, {"calibration_score": 0.5}]
        )
        == 0.0
    )
    # Missing values branch
    assert (
        compute_reviewer_calibration_trend(
            [{"calibration_score": 0.5}, {"other": "x"}]
        )
        == 0.0
    )


def test_context_fidelity_trend_paths() -> None:
    samples = [
        {"fidelity_score": 0.9},
        {"fidelity_score": 0.8},
        {"fidelity_score": 0.7},
    ]
    assert compute_context_fidelity_trend(samples) < 0
    assert compute_context_fidelity_trend([]) == 0.0
    assert compute_context_fidelity_trend([{"fidelity_score": 0.5}]) == 0.0
    assert (
        compute_context_fidelity_trend(
            [{"fidelity_score": 0.5}, {"fidelity_score": 0.5}]
        )
        == 0.0
    )
    assert (
        compute_context_fidelity_trend(
            [{"fidelity_score": 0.5}, {"other": "x"}]
        )
        == 0.0
    )
