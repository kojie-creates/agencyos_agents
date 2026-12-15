"""WQ-UNI-3371 REQ-3371-3 — Drift detector.

Given a window of GuardrailMetric, emit IncentiveDriftAlert events when
a configured adversarial pattern matches. Read-only — never mutates input.

Built-in adversarial pattern (canonical "gaming" shape from design):
    block_rate ↓  AND  approval_latency_p50 ↓  AND  calibration_trend flat
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from src.protocols.runtime.governance.incentive_guardrail.schema import (
    GuardrailMetric,
    IncentiveDriftAlert,
    MetricId,
    Severity,
)


@dataclass(frozen=True)
class DriftPattern:
    """Adversarial pattern definition.

    `direction` per metric:
       'down' = require strictly decreasing trend
       'up'   = require strictly increasing trend
       'flat' = require |slope-like delta| <= flat_tol
    """

    pattern_id: str
    directions: dict[MetricId, str]
    severity: Severity
    explanation: str
    flat_tol: float = 0.05


# Canonical "gaming" pattern from design doc §4.4.
GAMING_PATTERN = DriftPattern(
    pattern_id="gaming_block_and_latency_down_calibration_flat",
    directions={
        MetricId.BLOCK_RATE: "down",
        MetricId.APPROVAL_LATENCY_P50: "down",
        MetricId.REVIEWER_CALIBRATION_TREND: "flat",
    },
    severity=Severity.WARN,
    explanation=(
        "Block rate and approval latency are both decreasing while reviewer "
        "calibration is flat. This is the canonical 'gaming' shape — faster "
        "approvals with fewer blocks but no improvement in reviewer skill."
    ),
)


def _series_by_id(
    metrics: Sequence[GuardrailMetric],
    metric_id: MetricId,
) -> list[GuardrailMetric]:
    return sorted(
        (m for m in metrics if m.metric_id == metric_id),
        key=lambda m: m.window_end,
    )


def _direction_matches(values: list[float], direction: str, flat_tol: float) -> bool:
    if len(values) < 2:
        return False
    first, last = values[0], values[-1]
    delta = last - first
    if direction == "down":
        return delta < -flat_tol
    if direction == "up":
        return delta > flat_tol
    if direction == "flat":
        return abs(delta) <= flat_tol
    return False


def detect_drift(
    tenant_id: str,
    metrics: Iterable[GuardrailMetric],
    patterns: Iterable[DriftPattern] = (GAMING_PATTERN,),
    *,
    now: str | None = None,
) -> list[IncentiveDriftAlert]:
    """Detect drift patterns across the metric window for a tenant.

    Pure function: does not write to any store. Returns alerts.
    """
    metrics_list = [m for m in metrics if m.tenant_id == tenant_id]
    opened_at = now or datetime.now(timezone.utc).isoformat()
    alerts: list[IncentiveDriftAlert] = []
    for pattern in patterns:
        contributing: list[GuardrailMetric] = []
        all_match = True
        for metric_id, direction in pattern.directions.items():
            series = _series_by_id(metrics_list, metric_id)
            if not _direction_matches(
                [m.value for m in series], direction, pattern.flat_tol
            ):
                all_match = False
                break
            contributing.extend(series)
        if all_match and contributing:
            alerts.append(
                IncentiveDriftAlert(
                    alert_id=str(uuid.uuid4()),
                    tenant_id=tenant_id,
                    pattern_id=pattern.pattern_id,
                    contributing_metrics=tuple(contributing),
                    severity=pattern.severity,
                    opened_at=opened_at,
                    explanation=pattern.explanation,
                )
            )
    return alerts
