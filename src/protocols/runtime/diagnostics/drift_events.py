"""
WQ-UNI-041 — Runtime Behavioral Drift Detection: Event Taxonomy

Defines the closed taxonomy of drift conditions and the DriftEvent dataclass.
This module is the authoritative source for drift event types.

Drift conditions (closed taxonomy — new conditions require WQ item):
  - DRIFT_CONDITION: expected vs actual outcome hash mismatch
  - DRIFT_THRESHOLD: metric exceeded configured threshold (e.g., >5% variance)
  - BASELINE_GAP: no baseline exists for comparison
  - STALE_BASELINE: baseline older than TTL without refresh
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class DriftCondition(str, Enum):
    """Closed taxonomy of drift conditions."""
    DRIFT_CONDITION = "drift_condition"       # hash mismatch
    DRIFT_THRESHOLD = "drift_threshold"       # threshold exceeded
    BASELINE_GAP = "baseline_gap"             # missing baseline
    STALE_BASELINE = "stale_baseline"         # expired baseline


DRIFT_CONDITIONS = frozenset({
    DriftCondition.DRIFT_CONDITION,
    DriftCondition.DRIFT_THRESHOLD,
    DriftCondition.BASELINE_GAP,
    DriftCondition.STALE_BASELINE,
})


@dataclass(frozen=True)
class DriftEvent:
    """
    A single drift detection event.

    Fields:
        event_id: Unique identifier (UUID or trace-scoped)
        trace_id: Correlation to causal trace event
        baseline_id: Baseline record ID (None for BASELINE_GAP)
        metric_type: Type of metric being compared
        condition: Drift condition from closed taxonomy
        expected_value: Expected value (None for BASELINE_GAP)
        actual_value: Actual observed value
        drift_magnitude: Numeric drift amount (None for hash mismatch)
        detected_at: ISO8601 timestamp of detection
        actor: Detection engine identifier
    """
    event_id: str
    trace_id: str
    baseline_id: Optional[str]
    metric_type: str
    condition: DriftCondition
    expected_value: Optional[str]
    actual_value: str
    drift_magnitude: Optional[float]
    detected_at: str
    actor: str


@dataclass(frozen=True)
class DriftReport:
    """
    Aggregated drift detection report for a comparison run.

    Fields:
        report_id: Unique report identifier
        trace_id: Correlation to causal trace
        baseline_id: Baseline record ID (None if no baseline)
        drift_detected: True if any drift events occurred
        drift_events: List of drift events in this run
        comparison_timestamp: ISO8601 timestamp of comparison
    """
    report_id: str
    trace_id: str
    baseline_id: Optional[str]
    drift_detected: bool
    drift_events: list[DriftEvent]
    comparison_timestamp: str

    def __post_init__(self) -> None:
        # Invariant: drift_detected iff drift_events is non-empty
        if self.drift_events:
            object.__setattr__(self, "drift_detected", True)
