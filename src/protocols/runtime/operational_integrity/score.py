"""
Operational Integrity scoring - WQ-329.

Pure functions for aggregating sub-scores and classifying the resulting
integrity band. No external dependencies, deterministic, side-effect free.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN

from src.protocols.runtime.operational_integrity.schema import (
    IntegrityBand,
    IntegrityMonitorConfig,
    IntegritySubScores,
)


def clamp01(value: float) -> float:
    """Clamp a float into the closed interval [0.0, 1.0]."""
    if value != value:  # NaN guard
        return 0.0
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return float(value)


def _round_half_even_4dp(value: float) -> float:
    """Round to 4 decimal places using banker's rounding."""
    q = Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN)
    return float(q)


def compute_integrity_score(
    sub_scores: IntegritySubScores,
    config: IntegrityMonitorConfig,
) -> float:
    """
    Aggregate sub-scores into a single integrity score in [0.0, 1.0].

    Each sub-score is clamped into [0, 1]. Weights from config are
    renormalised so they sum to 1.0 when their sum is positive;
    if all weights are zero, falls back to an unweighted mean.

    The result is rounded to 4 decimal places using half-to-even
    (banker's) rounding.
    """
    f = clamp01(sub_scores.failure_rate_score)
    m = clamp01(sub_scores.missing_log_rate_score)
    c = clamp01(sub_scores.config_validity_score)

    wf = max(0.0, float(config.failure_weight))
    wm = max(0.0, float(config.missing_log_weight))
    wc = max(0.0, float(config.config_weight))
    total_w = wf + wm + wc

    if total_w <= 0.0:
        raw = (f + m + c) / 3.0
    else:
        raw = (f * wf + m * wm + c * wc) / total_w

    raw = clamp01(raw)
    return _round_half_even_4dp(raw)


def classify_band(score: float) -> IntegrityBand:
    """
    Classify an integrity score into an IntegrityBand.

    Thresholds:
        score >= 0.90            -> HEALTHY
        0.70 <= score < 0.90     -> DEGRADED
        score < 0.70             -> CRITICAL
    """
    s = clamp01(score)
    if s >= 0.90:
        return IntegrityBand.HEALTHY
    if s >= 0.70:
        return IntegrityBand.DEGRADED
    return IntegrityBand.CRITICAL
