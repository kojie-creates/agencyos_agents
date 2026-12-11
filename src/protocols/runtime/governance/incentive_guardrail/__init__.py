"""WQ-UNI-3371 — Incentive Alignment and Metrics Guardrail package.

Read-only metrics collectors, schema, store, and drift detector.
Detects when measurement patterns reward fewer blocks, faster approvals,
more green checks, lower visible risk, or fewer escalations at the
expense of honesty. Observe-only.
"""

from src.protocols.runtime.governance.incentive_guardrail.schema import (
    GuardrailMetric,
    IncentiveDriftAlert,
    MetricId,
    Severity,
)
from src.protocols.runtime.governance.incentive_guardrail.store import GuardrailMetricStore
from src.protocols.runtime.governance.incentive_guardrail.detector import (
    DriftPattern,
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
