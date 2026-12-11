"""
Standalone severity scoring functions for evasion detection (WQ-UNI-3541).

Extracted from EvasionDetector._compute_score() for independent testability.
"""
from __future__ import annotations

from src.protocols.runtime.evasion.detector import EvasionEvent

SEVERITY_THRESHOLD_LOW: float = 0.20
SEVERITY_THRESHOLD_MEDIUM: float = 0.45
SEVERITY_THRESHOLD_HIGH: float = 0.70


def compute_anomaly_score(
    *,
    has_near_threshold: bool,
    has_malformed: bool,
    probe_count: int,
    probe_hit_threshold: int,
    weight_near: float = 0.30,
    weight_malformed: float = 0.40,
    weight_probe: float = 0.30,
) -> float:
    """Weighted composite anomaly score in [0.0, 1.0]."""
    score = 0.0
    if has_near_threshold:
        score += weight_near
    if has_malformed:
        score += weight_malformed
    probe_rate = min(probe_count / max(probe_hit_threshold * 2, 1), 1.0)
    score += weight_probe * probe_rate
    return round(min(score, 1.0), 4)


def severity_level(score: float) -> str:
    """Map numeric score to severity label.

    Returns one of: "low", "medium", "high", "critical".
    """
    if score >= SEVERITY_THRESHOLD_HIGH:
        return "critical"
    if score >= SEVERITY_THRESHOLD_MEDIUM:
        return "high"
    if score >= SEVERITY_THRESHOLD_LOW:
        return "medium"
    return "low"


def severity_from_event(event: EvasionEvent) -> str:
    """Convenience: derive severity label from an EvasionEvent."""
    return severity_level(event.anomaly_score)
