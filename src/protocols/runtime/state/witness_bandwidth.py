"""
Witness Bounded-Time-Commit Claim — WQ-UNI-3012-D.

Implements the bounded-time-commit contract defined in
`context/governance/witness_pattern.md` (§ Bounded-Time-Commit Claim).

The claim: for every governed action, Witness commits within a bounded time T
that is specific to the action's velocity class. If Witness cannot commit within
T, the action is either queued or blocked per the admission policy.

Public surface:
    BandwidthWitnessMetadata — payload shape for Witness log entries
    WitnessLatencyCommitVerdict — Arbiter verdict enum
    DEFAULT_LATENCY_BOUNDS — configurable latency bounds per velocity class
    verify_witness_latency — Arbiter verification function
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from src.protocols.runtime.evf.bandwidth_classifier import (
    AdmissionPolicy,
    BandwidthClass,
    VelocityClass,
)


# ---------------------------------------------------------------------------
# Default latency bounds (configurable per deployment)
# ---------------------------------------------------------------------------

DEFAULT_LATENCY_BOUNDS: Dict[str, int] = {
    "SUB_SECOND": 100,       # Witness commits within 100ms
    "HUMAN_READABLE": 5000,  # Witness commits within 5s (5000ms)
    "BATCH": 60000,          # Witness commits within 60s (60000ms)
}

# ---------------------------------------------------------------------------
# BandwidthWitnessMetadata — payload shape for Witness log entries
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BandwidthWitnessMetadata:
    """Metadata carried on every Witness log entry for a governed action.

    Per the bounded-time-commit contract (§4 of operational_reachability.md):

        Every Witness log entry for a governed action carries
        actual_witness_latency_ms and admission_policy_applied.

    Attributes:
        bandwidth_class: The velocity + reversibility classification of
            the governed action.
        admission_policy_applied: The admission policy that was applied
            to this action. None means normal path (no saturation).
        actual_witness_latency_ms: Measured time from action completion
            to Witness commitment, in milliseconds.
        governance_throughput_at_event: Snapshot of governance throughput
            per velocity class at the time of the event (for audit context).
    """

    bandwidth_class: BandwidthClass
    admission_policy_applied: Optional[AdmissionPolicy] = None
    actual_witness_latency_ms: int = 0
    governance_throughput_at_event: Dict[str, Any] = field(default_factory=dict)

    def to_payload(self) -> Dict[str, Any]:
        """Convert to a dict suitable for embedding in an EventRecord payload."""
        bw = self.bandwidth_class
        return {
            "bandwidth_metadata": {
                "velocity": bw.velocity.value,
                "reversibility": bw.reversibility.value,
                "classification_source": bw.classification_source.value,
                "admission_policy_applied": (
                    self.admission_policy_applied.value
                    if self.admission_policy_applied
                    else None
                ),
                "actual_witness_latency_ms": self.actual_witness_latency_ms,
                "governance_throughput": dict(self.governance_throughput_at_event),
            }
        }

    @classmethod
    def from_payload(cls, payload: Dict[str, Any]) -> "BandwidthWitnessMetadata":
        """Reconstruct from a dict previously produced by to_payload()."""
        meta = payload.get("bandwidth_metadata", {})
        bw_data = meta.get("bandwidth_class", meta)
        # Support both nested and flat bandwidth_class shapes
        velocity_str = bw_data.get("velocity", "SUB_SECOND")
        reversibility_str = bw_data.get("reversibility", "REVERSIBLE")
        source_str = bw_data.get("classification_source", "policy_default")

        bw = BandwidthClass(
            velocity=VelocityClass(velocity_str),
            reversibility=(
                __import__("runtime.evf.bandwidth_classifier", fromlist=["ReversibilityClass"])
                .ReversibilityClass(reversibility_str)
            ),
            classification_source=(
                __import__("runtime.evf.bandwidth_classifier", fromlist=["ClassificationSource"])
                .ClassificationSource(source_str)
            ),
        )

        policy_str = meta.get("admission_policy_applied")
        policy = AdmissionPolicy(policy_str) if policy_str else None

        return cls(
            bandwidth_class=bw,
            admission_policy_applied=policy,
            actual_witness_latency_ms=meta.get("actual_witness_latency_ms", 0),
            governance_throughput_at_event=meta.get("governance_throughput", {}),
        )


# ---------------------------------------------------------------------------
# Arbiter Latency Verification
# ---------------------------------------------------------------------------


class WitnessLatencyCommitVerdict(str, enum.Enum):
    """Arbiter verdict for witness latency verification.

    WITHIN_BOUND  — Witness committed within the policy-required latency bound.
    EXCEEDED_BOUND — Witness exceeded the policy-required latency bound.
    NO_BOUND_CONFIG — No latency bound is configured for this velocity class.
    """

    WITHIN_BOUND = "within_bound"
    EXCEEDED_BOUND = "exceeded_bound"
    NO_BOUND_CONFIG = "no_bound_config"


@dataclass(frozen=True)
class LatencyVerificationResult:
    """Result of Arbiter latency verification.

    Attributes:
        verdict: The latency commit verdict.
        velocity_class: The velocity class of the governed action.
        actual_latency_ms: The actual witness latency in milliseconds.
        bound_ms: The policy-required bound in milliseconds (0 if no bound).
        admission_policy_applied: The admission policy that was applied.
    """

    verdict: WitnessLatencyCommitVerdict
    velocity_class: VelocityClass
    actual_latency_ms: int
    bound_ms: int
    admission_policy_applied: Optional[AdmissionPolicy]


def resolve_latency_bound(
    velocity: VelocityClass,
    bounds: Optional[Dict[str, int]] = None,
) -> int:
    """Resolve the latency bound for a given velocity class.

    Args:
        velocity: The velocity class to look up.
        bounds: Optional override of default latency bounds.

    Returns:
        The latency bound in milliseconds, or 0 if no bound is configured.
    """
    effective_bounds = bounds if bounds is not None else DEFAULT_LATENCY_BOUNDS
    return effective_bounds.get(velocity.value, 0)


def verify_witness_latency(
    metadata: BandwidthWitnessMetadata,
    bounds: Optional[Dict[str, int]] = None,
) -> LatencyVerificationResult:
    """Arbiter verification: check that actual witness latency was within bound.

    Per the bounded-time-commit contract:

        The Arbiter primitive verifies that actual latency was within the
        policy-required bound. Can rule action invalid if Witness was outside
        T and admission policy was misapplied.

    Args:
        metadata: The BandwidthWitnessMetadata from the Witness log entry.
        bounds: Optional override of default latency bounds.

    Returns:
        LatencyVerificationResult with the Arbiter's verdict.

    The verdict determines next steps:
        - WITHIN_BOUND: Latency was within policy. No action needed.
        - EXCEEDED_BOUND: Latency exceeded bound. Arbiter must check whether
          admission_policy_applied was correctly applied (i.e., if Witness
          could not commit within T, the action should have been queued or
          blocked per admission policy). If policy was misapplied, the Arbiter
          rules the action invalid.
        - NO_BOUND_CONFIG: No bound configured for this velocity class.
          Treat as advisory only; no enforcement action.
    """
    velocity = metadata.bandwidth_class.velocity
    bound_ms = resolve_latency_bound(velocity, bounds)

    if bound_ms == 0:
        return LatencyVerificationResult(
            verdict=WitnessLatencyCommitVerdict.NO_BOUND_CONFIG,
            velocity_class=velocity,
            actual_latency_ms=metadata.actual_witness_latency_ms,
            bound_ms=0,
            admission_policy_applied=metadata.admission_policy_applied,
        )

    actual = metadata.actual_witness_latency_ms

    if actual <= bound_ms:
        return LatencyVerificationResult(
            verdict=WitnessLatencyCommitVerdict.WITHIN_BOUND,
            velocity_class=velocity,
            actual_latency_ms=actual,
            bound_ms=bound_ms,
            admission_policy_applied=metadata.admission_policy_applied,
        )

    return LatencyVerificationResult(
        verdict=WitnessLatencyCommitVerdict.EXCEEDED_BOUND,
        velocity_class=velocity,
        actual_latency_ms=actual,
        bound_ms=bound_ms,
        admission_policy_applied=metadata.admission_policy_applied,
    )
