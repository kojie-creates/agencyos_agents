"""continuity.drift.metrics_guardrail — re-export of runtime.governance.incentive_guardrail (WQ-UNI-3371).

Goodhart-style incentive-distortion detector (drift in what the system
optimises for). Surface re-exported verbatim; no behavior duplication.
"""
from __future__ import annotations

from src.protocols.runtime.governance.incentive_guardrail import (  # noqa: F401
    DriftPattern,
    GuardrailMetric,
    GuardrailMetricStore,
    IncentiveDriftAlert,
    MetricId,
    Severity,
    detect_drift,
)

__all__ = [
    "GuardrailMetric",
    "IncentiveDriftAlert",
    "MetricId",
    "Severity",
    "GuardrailMetricStore",
    "DriftPattern",
    "detect_drift",
]
