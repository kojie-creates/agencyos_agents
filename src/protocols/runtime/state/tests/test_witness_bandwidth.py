"""
Tests for Witness Bounded-Time-Commit Claim — WQ-UNI-3012-D.

Covers:
    - BandwidthWitnessMetadata payload serialization round-trip
    - DEFAULT_LATENCY_BOUNDS values
    - verify_witness_latency for each velocity class
    - verify_witness_latency with exceeded bound
    - verify_witness_latency with no bound configured
    - verify_witness_latency with custom bounds override
    - AdmissionPolicy inclusion in metadata
    - Governance throughput snapshot in metadata
"""

from __future__ import annotations

from src.protocols.runtime.evf.bandwidth_classifier import (
    AdmissionPolicy,
    BandwidthClass,
    ClassificationSource,
    ReversibilityClass,
    VelocityClass,
)
from src.protocols.runtime.state.witness_bandwidth import (
    DEFAULT_LATENCY_BOUNDS,
    BandwidthWitnessMetadata,
    LatencyVerificationResult,
    WitnessLatencyCommitVerdict,
    verify_witness_latency,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_bw(
    velocity: VelocityClass = VelocityClass.SUB_SECOND,
    reversibility: ReversibilityClass = ReversibilityClass.REVERSIBLE,
) -> BandwidthClass:
    return BandwidthClass(
        velocity=velocity,
        reversibility=reversibility,
        classification_source=ClassificationSource.POLICY_DEFAULT,
    )


# ---------------------------------------------------------------------------
# DEFAULT_LATENCY_BOUNDS
# ---------------------------------------------------------------------------


def test_default_latency_bounds_have_all_velocity_classes() -> None:
    """DEFAULT_LATENCY_BOUNDS must define bounds for all three velocity classes."""
    assert "SUB_SECOND" in DEFAULT_LATENCY_BOUNDS
    assert "HUMAN_READABLE" in DEFAULT_LATENCY_BOUNDS
    assert "BATCH" in DEFAULT_LATENCY_BOUNDS


def test_default_latency_bounds_values() -> None:
    """Default bounds must match the contract: 100ms, 5s, 60s."""
    assert DEFAULT_LATENCY_BOUNDS["SUB_SECOND"] == 100
    assert DEFAULT_LATENCY_BOUNDS["HUMAN_READABLE"] == 5000
    assert DEFAULT_LATENCY_BOUNDS["BATCH"] == 60000


# ---------------------------------------------------------------------------
# BandwidthWitnessMetadata payload round-trip
# ---------------------------------------------------------------------------


def test_bandwidth_metadata_to_payload_round_trip() -> None:
    """to_payload() then from_payload() must preserve all fields."""
    bw = _make_bw(VelocityClass.HUMAN_READABLE, ReversibilityClass.PARTIALLY_REVERSIBLE)
    original = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        admission_policy_applied=AdmissionPolicy.QUEUE_WITH_BACKPRESSURE,
        actual_witness_latency_ms=1200,
        governance_throughput_at_event={
            "HUMAN_READABLE": {
                "decisions_in_window": 10,
                "queue_depth": 3,
                "saturated": False,
            }
        },
    )

    payload = original.to_payload()
    reconstructed = BandwidthWitnessMetadata.from_payload(payload)

    assert reconstructed.bandwidth_class.velocity == VelocityClass.HUMAN_READABLE
    assert reconstructed.bandwidth_class.reversibility == ReversibilityClass.PARTIALLY_REVERSIBLE
    assert reconstructed.admission_policy_applied == AdmissionPolicy.QUEUE_WITH_BACKPRESSURE
    assert reconstructed.actual_witness_latency_ms == 1200
    assert reconstructed.governance_throughput_at_event["HUMAN_READABLE"]["queue_depth"] == 3


def test_bandwidth_metadata_to_payload_admission_policy_none() -> None:
    """admission_policy_applied=None must round-trip correctly (normal path)."""
    bw = _make_bw()
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        admission_policy_applied=None,
        actual_witness_latency_ms=42,
    )

    payload = metadata.to_payload()
    reconstructed = BandwidthWitnessMetadata.from_payload(payload)

    assert reconstructed.admission_policy_applied is None


# ---------------------------------------------------------------------------
# verify_witness_latency — within bound
# ---------------------------------------------------------------------------


def test_verify_witness_latency_sub_second_within_bound() -> None:
    """SUB_SECOND action with latency <= 100ms must return WITHIN_BOUND."""
    bw = _make_bw(VelocityClass.SUB_SECOND)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        actual_witness_latency_ms=50,
    )

    result = verify_witness_latency(metadata)

    assert result.verdict == WitnessLatencyCommitVerdict.WITHIN_BOUND
    assert result.velocity_class == VelocityClass.SUB_SECOND
    assert result.actual_latency_ms == 50
    assert result.bound_ms == 100


def test_verify_witness_latency_human_readable_within_bound() -> None:
    """HUMAN_READABLE action with latency <= 5000ms must return WITHIN_BOUND."""
    bw = _make_bw(VelocityClass.HUMAN_READABLE)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        actual_witness_latency_ms=5000,  # exactly at bound
    )

    result = verify_witness_latency(metadata)

    assert result.verdict == WitnessLatencyCommitVerdict.WITHIN_BOUND
    assert result.bound_ms == 5000


def test_verify_witness_latency_batch_within_bound() -> None:
    """BATCH action with latency <= 60000ms must return WITHIN_BOUND."""
    bw = _make_bw(VelocityClass.BATCH)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        actual_witness_latency_ms=60000,  # exactly at bound
    )

    result = verify_witness_latency(metadata)

    assert result.verdict == WitnessLatencyCommitVerdict.WITHIN_BOUND
    assert result.bound_ms == 60000


# ---------------------------------------------------------------------------
# verify_witness_latency — exceeded bound
# ---------------------------------------------------------------------------


def test_verify_witness_latency_sub_second_exceeded() -> None:
    """SUB_SECOND action with latency > 100ms must return EXCEEDED_BOUND."""
    bw = _make_bw(VelocityClass.SUB_SECOND)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        actual_witness_latency_ms=150,
    )

    result = verify_witness_latency(metadata)

    assert result.verdict == WitnessLatencyCommitVerdict.EXCEEDED_BOUND
    assert result.actual_latency_ms == 150
    assert result.bound_ms == 100


def test_verify_witness_latency_human_readable_exceeded() -> None:
    """HUMAN_READABLE action with latency > 5000ms must return EXCEEDED_BOUND."""
    bw = _make_bw(VelocityClass.HUMAN_READABLE)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        actual_witness_latency_ms=5100,
    )

    result = verify_witness_latency(metadata)

    assert result.verdict == WitnessLatencyCommitVerdict.EXCEEDED_BOUND


# ---------------------------------------------------------------------------
# verify_witness_latency — no bound configured
# ---------------------------------------------------------------------------


def test_verify_witness_latency_no_bound_config() -> None:
    """An unknown velocity class with no bound must return NO_BOUND_CONFIG."""
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=_make_bw(),
        actual_witness_latency_ms=9999,
    )

    # Use empty bounds dict so no class has a bound
    result = verify_witness_latency(metadata, bounds={})

    assert result.verdict == WitnessLatencyCommitVerdict.NO_BOUND_CONFIG
    assert result.bound_ms == 0


# ---------------------------------------------------------------------------
# verify_witness_latency — custom bounds override
# ---------------------------------------------------------------------------


def test_verify_witness_latency_custom_bounds() -> None:
    """Custom bounds must override DEFAULT_LATENCY_BOUNDS."""
    bw = _make_bw(VelocityClass.SUB_SECOND)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        actual_witness_latency_ms=200,
    )

    # Custom bound of 300ms — 200ms is within this bound
    custom_bounds = {"SUB_SECOND": 300}
    result = verify_witness_latency(metadata, bounds=custom_bounds)

    assert result.verdict == WitnessLatencyCommitVerdict.WITHIN_BOUND
    assert result.bound_ms == 300


def test_verify_witness_latency_custom_bounds_strict() -> None:
    """Custom bounds must correctly identify exceeded latency."""
    bw = _make_bw(VelocityClass.SUB_SECOND)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        actual_witness_latency_ms=200,
    )

    # Custom bound of 100ms — 200ms exceeds this
    custom_bounds = {"SUB_SECOND": 100}
    result = verify_witness_latency(metadata, bounds=custom_bounds)

    assert result.verdict == WitnessLatencyCommitVerdict.EXCEEDED_BOUND


# ---------------------------------------------------------------------------
# verify_witness_latency — admission policy preserved in result
# ---------------------------------------------------------------------------


def test_verify_witness_latency_preserves_admission_policy() -> None:
    """The admission policy from metadata must appear in the verification result."""
    bw = _make_bw(VelocityClass.SUB_SECOND)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        admission_policy_applied=AdmissionPolicy.REJECT_SATURATED,
        actual_witness_latency_ms=50,
    )

    result = verify_witness_latency(metadata)

    assert result.admission_policy_applied == AdmissionPolicy.REJECT_SATURATED


def test_verify_witness_latency_admission_policy_none() -> None:
    """None admission policy must be preserved in the result (normal path)."""
    bw = _make_bw(VelocityClass.SUB_SECOND)
    metadata = BandwidthWitnessMetadata(
        bandwidth_class=bw,
        admission_policy_applied=None,
        actual_witness_latency_ms=50,
    )

    result = verify_witness_latency(metadata)

    assert result.admission_policy_applied is None
