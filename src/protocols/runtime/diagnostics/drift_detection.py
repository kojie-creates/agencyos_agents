"""
WQ-UNI-041 — Runtime Behavioral Drift Detection: Core Engine

Implements drift detection by comparing observed execution outcomes
against established baselines.

Drift detection operates on:
  - Outcome hashes (detect semantic drift in outputs)
  - Numeric metrics (latency, token counts, etc.)

Drift is detected when:
  - Hash mismatch: expected != actual (any difference)
  - Threshold exceeded: |actual - expected| / expected > threshold

This module does NOT:
  - Block execution (drift detection is observability, not enforcement)
  - Validate correctness (that's QA's role)
  - Enforce thresholds (only signals when exceeded)
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Optional, Union

from .drift_events import DriftCondition, DriftEvent, DriftReport
from .drift_baseline import (
    BaselineRecord,
    create_baseline,
    get_active_baseline,
    detect_stale_baselines,
)


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def sha256_value(value: Union[str, dict, list]) -> str:
    """Compute hex sha256 of a value (string or JSON-serializable object)."""
    if isinstance(value, str):
        data = value.encode("utf-8")
    else:
        data = json.dumps(value, sort_keys=True).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def numeric_drift_magnitude(expected: float, actual: float) -> float:
    """
    Compute drift magnitude as relative difference.

    Returns |actual - expected| / |expected| (0 if expected is 0).
    """
    if expected == 0:
        return abs(actual)
    return abs(actual - expected) / abs(expected)


# ---------------------------------------------------------------------------
# Core drift detection
# ---------------------------------------------------------------------------

def compare_against_baseline(
    *,
    trace_id: str,
    metric_type: str,
    actual_value: Union[str, float, int, dict, list],
    baseline: Optional[BaselineRecord] = None,
) -> DriftReport:
    """
    Compare an observed value against a baseline.

    Args:
        trace_id: Correlation to causal trace
        metric_type: Type of metric being compared
        actual_value: The observed value (hash, numeric, or structured)
        baseline: Optional baseline record (if None, creates BASELINE_GAP event)

    Returns:
        DriftReport with drift_detected and any drift_events
    """
    report_id = str(uuid.uuid4())
    timestamp = datetime.now(timezone.utc).isoformat()
    events = []

    if baseline is None:
        # No baseline exists — emit BASELINE_GAP
        events.append(DriftEvent(
            event_id=f"gap_{report_id}",
            trace_id=trace_id,
            baseline_id=None,
            metric_type=metric_type,
            condition=DriftCondition.BASELINE_GAP,
            expected_value=None,
            actual_value=sha256_value(actual_value) if not isinstance(actual_value, (int, float)) else str(actual_value),
            drift_magnitude=None,
            detected_at=timestamp,
            actor="drift_detection",
        ))
        return DriftReport(
            report_id=report_id,
            trace_id=trace_id,
            baseline_id=None,
            drift_detected=True,
            drift_events=events,
            comparison_timestamp=timestamp,
        )

    # Compare against baseline
    actual_hash = sha256_value(actual_value) if not isinstance(actual_value, (int, float)) else str(actual_value)
    expected_hash = baseline.expected_value

    # Determine comparison mode based on metric_type
    if metric_type.endswith("_hash") or metric_type == "outcome_hash":
        # Hash comparison — any difference is drift
        if actual_hash != expected_hash:
            events.append(DriftEvent(
                event_id=f"drift_{report_id}",
                trace_id=trace_id,
                baseline_id=baseline.baseline_id,
                metric_type=metric_type,
                condition=DriftCondition.DRIFT_CONDITION,
                expected_value=expected_hash,
                actual_value=actual_hash,
                drift_magnitude=None,
                detected_at=timestamp,
                actor="drift_detection",
            ))
    else:
        # Numeric comparison — check threshold
        try:
            expected_num = float(baseline.expected_value)
            actual_num = float(actual_value) if not isinstance(actual_value, (int, float)) else actual_value
            magnitude = numeric_drift_magnitude(expected_num, actual_num)

            if magnitude > baseline.threshold:
                events.append(DriftEvent(
                    event_id=f"drift_{report_id}",
                    trace_id=trace_id,
                    baseline_id=baseline.baseline_id,
                    metric_type=metric_type,
                    condition=DriftCondition.DRIFT_THRESHOLD,
                    expected_value=expected_hash,
                    actual_value=actual_hash,
                    drift_magnitude=magnitude,
                    detected_at=timestamp,
                    actor="drift_detection",
                ))
        except (ValueError, TypeError):
            # Can't parse as numeric — fall back to hash comparison
            if actual_hash != expected_hash:
                events.append(DriftEvent(
                    event_id=f"drift_{report_id}",
                    trace_id=trace_id,
                    baseline_id=baseline.baseline_id,
                    metric_type=metric_type,
                    condition=DriftCondition.DRIFT_CONDITION,
                    expected_value=expected_hash,
                    actual_value=actual_hash,
                    drift_magnitude=None,
                    detected_at=timestamp,
                    actor="drift_detection",
                ))

    return DriftReport(
        report_id=report_id,
        trace_id=trace_id,
        baseline_id=baseline.baseline_id,
        drift_detected=len(events) > 0,
        drift_events=events,
        comparison_timestamp=timestamp,
    )


def establish_baseline(
    *,
    trace_id: str,
    metric_type: str,
    expected_value: Union[str, float, int, dict, list],
    threshold: float = 0.05,
    ttl_days: int = 30,
    created_by: str,
    runpack_id: Optional[str] = None,
    workflow_version_id: Optional[str] = None,
) -> BaselineRecord:
    """
    Establish a new baseline for future drift comparison.

    Args:
        trace_id: Correlation to causal trace
        metric_type: Type of metric
        expected_value: The expected value (will be hashed if not numeric)
        threshold: Drift threshold (default 5%)
        ttl_days: Time-to-live in days
        created_by: Actor establishing the baseline
        runpack_id: Optional associated runpack
        workflow_version_id: Optional workflow version

    Returns:
        Created BaselineRecord
    """
    # Normalize expected value
    if isinstance(expected_value, (int, float)):
        value_str = str(expected_value)
    else:
        value_str = sha256_value(expected_value)

    return create_baseline(
        trace_id=trace_id,
        metric_type=metric_type,
        expected_value=value_str,
        threshold=threshold,
        ttl_days=ttl_days,
        created_by=created_by,
        runpack_id=runpack_id,
        workflow_version_id=workflow_version_id,
    )


def run_drift_scan(
    trace_id: str,
    metric_type: str,
    actual_value: Union[str, float, int, dict, list],
) -> DriftReport:
    """
    High-level drift detection: get active baseline and compare.

    This is the main entry point for drift detection.

    Args:
        trace_id: Correlation to causal trace
        metric_type: Type of metric
        actual_value: Observed value

    Returns:
        DriftReport with comparison results
    """
    baseline = get_active_baseline(trace_id=trace_id, metric_type=metric_type)
    return compare_against_baseline(
        trace_id=trace_id,
        metric_type=metric_type,
        actual_value=actual_value,
        baseline=baseline,
    )


def get_stale_baseline_events() -> list[DriftEvent]:
    """
    Scan for all stale baselines and emit events.

    Returns:
        List of DriftEvent with condition=STALE_BASELINE
    """
    return detect_stale_baselines()
