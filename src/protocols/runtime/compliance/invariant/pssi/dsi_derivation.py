"""
OBEXGATE PSSI — DSI Derivation Function
WQ-UNI-403 Phase 1 — Deliverable 1

Pure transform: signal vector in → DSI scalar out.

Requirements:
  - Idempotent (same input → same output)
  - No side effects
  - Pure function, no I/O
  - Weighting model as configurable params dict (not hardcoded)

Input schema:
  {
    "hesitation_latency_ms": int,
    "revision_count": int,
    "revision_density": float,  # edits per character typed
    "confidence_score": float   # 0.0 to 1.0
  }

Output: DSI scalar (0.0 to 1.0)

Architect guidance: DSI is advisory — low DSI triggers clarification or
elevated monitoring, not a hard gate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# ---------------------------------------------------------------------------
# Input / Output types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DSISignalVector:
    """
    Raw signal vector from PSSI capture hooks.

    All fields required. Captured via browser instrumentation / UI event hooks
    (Phase 2, blocked on WQ-UNI-402).

    Fields:
        hesitation_latency_ms:  Milliseconds between page load and submission.
        revision_count:         Number of distinct edit operations before submission.
        revision_density:       Ratio of edits to characters typed (edits/char).
        confidence_score:       User-declared certainty, 0.0 (no confidence) to 1.0 (fully confident).
    """
    hesitation_latency_ms: int
    revision_count: int
    revision_density: float
    confidence_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "hesitation_latency_ms": self.hesitation_latency_ms,
            "revision_count": self.revision_count,
            "revision_density": self.revision_density,
            "confidence_score": self.confidence_score,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DSISignalVector:
        """Validated constructor from dict — raises ValueError on invalid input."""
        missing = [k for k in ("hesitation_latency_ms", "revision_count", "revision_density", "confidence_score") if k not in data]
        if missing:
            raise ValueError(f"DSISignalVector.from_dict: missing required fields: {missing}")
        return cls(
            hesitation_latency_ms=int(data["hesitation_latency_ms"]),
            revision_count=int(data["revision_count"]),
            revision_density=float(data["revision_density"]),
            confidence_score=float(data["confidence_score"]),
        )


@dataclass(frozen=True)
class DSIWeights:
    """
    Configurable weighting parameters for DSI derivation.

    All weights must be non-negative. Weights are normalised internally so
    their sum does not need to equal 1.0.

    Default weights are calibrated for a deployment where confidence_score
    is the strongest indicator of decision stability.

    Fields:
        hesitation_weight:      Weight for hesitation_latency_ms.
        revision_weight:       Weight for revision_count.
        revision_density_weight: Weight for revision_density.
        confidence_weight:      Weight for confidence_score.
        hesitation_latency_baseline_ms: Baseline latency (ms) above which score is penalised.
        latency_penalty_max:    Maximum penalty fraction from latency alone (0.0–1.0).
        revision_penalty_max:   Maximum penalty fraction from revision signals alone (0.0–1.0).
        confidence_floor:       Minimum DSI regardless of other signals (0.0–1.0).
    """
    hesitation_weight: float
    revision_weight: float
    revision_density_weight: float
    confidence_weight: float
    hesitation_latency_baseline_ms: int
    latency_penalty_max: float
    revision_penalty_max: float
    confidence_floor: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "hesitation_weight": self.hesitation_weight,
            "revision_weight": self.revision_weight,
            "revision_density_weight": self.revision_density_weight,
            "confidence_weight": self.confidence_weight,
            "hesitation_latency_baseline_ms": self.hesitation_latency_baseline_ms,
            "latency_penalty_max": self.latency_penalty_max,
            "revision_penalty_max": self.revision_penalty_max,
            "confidence_floor": self.confidence_floor,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DSIWeights:
        """Validated constructor from dict."""
        required = [
            "hesitation_weight", "revision_weight", "revision_density_weight",
            "confidence_weight", "hesitation_latency_baseline_ms",
            "latency_penalty_max", "revision_penalty_max", "confidence_floor",
        ]
        missing = [k for k in required if k not in data]
        if missing:
            raise ValueError(f"DSIWeights.from_dict: missing required fields: {missing}")
        return cls(
            hesitation_weight=float(data["hesitation_weight"]),
            revision_weight=float(data["revision_weight"]),
            revision_density_weight=float(data["revision_density_weight"]),
            confidence_weight=float(data["confidence_weight"]),
            hesitation_latency_baseline_ms=int(data["hesitation_latency_baseline_ms"]),
            latency_penalty_max=float(data["latency_penalty_max"]),
            revision_penalty_max=float(data["revision_penalty_max"]),
            confidence_floor=float(data["confidence_floor"]),
        )


@dataclass(frozen=True)
class DSIOutput:
    """
    Immutable DSI derivation result.

    Fields:
        score:           DSI scalar in [0.0, 1.0].
        factors:         List of signal names that contributed to the score.
        latency_ms:     Raw hesitation latency — forwarded for audit.
        weights_used:   Snapshot of weights used for this derivation.
    """
    score: float
    factors: tuple[str, ...]
    latency_ms: int
    weights_used: DSIWeights

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "factors": list(self.factors),
            "latency_ms": self.latency_ms,
            "weights_used": self.weights_used.to_dict(),
        }


# ---------------------------------------------------------------------------
# Default weights — advisory deployment defaults
# ---------------------------------------------------------------------------

# Default weights calibrated for IDA deployment:
#   - confidence_score is the strongest signal (weight 0.50)
#   - hesitation latency is a secondary signal (weight 0.25)
#   - revision_count and revision_density are tertiary (weight 0.15, 0.10)
DEFAULT_DSI_WEIGHTS = DSIWeights(
    hesitation_weight=0.25,
    revision_weight=0.15,
    revision_density_weight=0.10,
    confidence_weight=0.50,
    hesitation_latency_baseline_ms=5000,   # 5 s baseline
    latency_penalty_max=0.30,               # max 30 % penalty from latency alone
    revision_penalty_max=0.25,              # max 25 % penalty from revisions alone
    confidence_floor=0.10,                  # minimum DSI floor regardless of other signals
)


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------

def _normalise_latency_penalty(
    latency_ms: int,
    *,
    baseline_ms: int,
    penalty_max: float,
) -> float:
    """
    Compute normalised latency penalty.

    Penalty grows as a logistic curve from 0 at baseline_ms to penalty_max
    at 5x baseline, capping at penalty_max.
    """
    if latency_ms <= baseline_ms:
        return 0.0
    # logistic parameter: k = 4 / (2 * baseline) → 90 % of max at 3x baseline
    import math
    k = 4.0 / (2.0 * baseline_ms)
    raw = penalty_max / (1.0 + math.exp(-k * (latency_ms - baseline_ms)))
    return max(0.0, min(penalty_max, raw))


def _normalise_revision_penalty(
    revision_count: int,
    revision_density: float,
    *,
    revision_weight: float,
    revision_density_weight: float,
    penalty_max: float,
) -> float:
    """
    Compute normalised penalty from revision signals.

    revision_count and revision_density are combined into a single revision
    penalty, capped at penalty_max.
    """
    # Count penalty: logistic growth from 0 at 0 to 1 at 10 revisions
    import math
    k = 0.8  # ~90 % of max at 10 revisions
    count_component = 1.0 / (1.0 + math.exp(-k * (revision_count - 5.0)))

    # Density penalty: proportional to density above 0.1 edits/char
    density_threshold = 0.1
    density_component = max(0.0, min(1.0, (revision_density - density_threshold) / density_threshold))

    # Weighted combination
    combined = (revision_weight * count_component + revision_density_weight * density_component)
    total_weight = revision_weight + revision_density_weight
    if total_weight == 0.0:
        return 0.0

    normalised = (combined / total_weight) * penalty_max
    return max(0.0, min(penalty_max, normalised))


# ---------------------------------------------------------------------------
# Pure derivation function
# ---------------------------------------------------------------------------


def derive_dsi(
    signal: DSISignalVector,
    *,
    weights: DSIWeights | None = None,
) -> DSIOutput:
    """
    Derive DSI scalar from a signal vector.

    Pure function — idempotent, no side effects, no I/O.

    Algorithm:
      1. Compute latency penalty (hesitation_signal).
      2. Compute revision penalty (revision_signal).
      3. Compute confidence bonus (confidence_signal).
      4. Combine: DSI = max(confidence_floor,
                            1.0 - latency_penalty - revision_penalty
                            + confidence_bonus_capped)
      5. Clamp to [0.0, 1.0].

    The confidence bonus is computed as:
        confidence_weight * confidence_score
    But is only applied to offset penalties; it cannot push DSI above 1.0.

    Args:
        signal:   The signal vector to derive DSI from.
        weights:  Optional custom weights. Defaults to DEFAULT_DSI_WEIGHTS.

    Returns:
        DSIOutput with score in [0.0, 1.0], factors list, and weight snapshot.
    """
    if weights is None:
        weights = DEFAULT_DSI_WEIGHTS

    # Validate score bounds (fail-closed on bad input — treat as minimum DSI)
    if not (0.0 <= signal.confidence_score <= 1.0):
        # Out-of-range confidence is treated as minimum — fail-closed
        return DSIOutput(
            score=weights.confidence_floor,
            factors=tuple(),
            latency_ms=signal.hesitation_latency_ms,
            weights_used=weights,
        )

    factors: list[str] = []

    # --- Latency penalty ---
    latency_penalty = _normalise_latency_penalty(
        signal.hesitation_latency_ms,
        baseline_ms=weights.hesitation_latency_baseline_ms,
        penalty_max=weights.latency_penalty_max,
    )
    if latency_penalty > 0.001:
        factors.append("hesitation_latency")
    else:
        latency_penalty = 0.0  # zero out tiny floating-point residuals

    # --- Revision penalty ---
    revision_penalty = _normalise_revision_penalty(
        signal.revision_count,
        signal.revision_density,
        revision_weight=weights.revision_weight,
        revision_density_weight=weights.revision_density_weight,
        penalty_max=weights.revision_penalty_max,
    )
    if revision_penalty > 0.001:
        factors.append("revision_behavior")
    else:
        revision_penalty = 0.0

    # --- Confidence bonus ---
    # Bonus is proportional to confidence weight and score, capped so it cannot
    # push DSI above 1.0 when combined with penalties.
    confidence_bonus = weights.confidence_weight * signal.confidence_score
    if confidence_bonus > 0.001:
        factors.append("confidence_score")
    else:
        confidence_bonus = 0.0

    # --- Combine ---
    raw_dsi = (
        1.0
        - latency_penalty
        - revision_penalty
        + confidence_bonus
    )

    # Enforce floor
    score = max(weights.confidence_floor, raw_dsi)

    # Clamp to [0.0, 1.0]
    score = max(0.0, min(1.0, score))

    return DSIOutput(
        score=score,
        factors=tuple(factors),
        latency_ms=signal.hesitation_latency_ms,
        weights_used=weights,
    )
