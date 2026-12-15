"""WQ-UNI-3371 REQ-3371-1 — Guardrail metric schema.

Schemas for GuardrailMetric and IncentiveDriftAlert per design doc §5.3.
Round-trip serializable via to_dict / from_dict.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class MetricId(str, Enum):
    BLOCK_RATE = "block_rate"
    APPROVAL_LATENCY_P50 = "approval_latency_p50"
    GREEN_CHECK_RATIO = "green_check_ratio"
    ESCALATION_RATE = "escalation_rate"
    VISIBLE_RISK_SCORE_TREND = "visible_risk_score_trend"
    REVIEWER_CALIBRATION_TREND = "reviewer_calibration_trend"
    CONTEXT_FIDELITY_TREND = "context_fidelity_trend"


class Severity(str, Enum):
    INFO = "info"
    WARN = "warn"
    CRITICAL = "critical"


@dataclass(frozen=True)
class GuardrailMetric:
    metric_id: MetricId
    tenant_id: str
    window_start: str  # ISO-8601
    window_end: str    # ISO-8601
    value: float
    sample_size: int
    computed_at: str   # ISO-8601

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["metric_id"] = self.metric_id.value
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GuardrailMetric":
        return cls(
            metric_id=MetricId(data["metric_id"]),
            tenant_id=data["tenant_id"],
            window_start=data["window_start"],
            window_end=data["window_end"],
            value=float(data["value"]),
            sample_size=int(data["sample_size"]),
            computed_at=data["computed_at"],
        )


@dataclass(frozen=True)
class IncentiveDriftAlert:
    alert_id: str
    tenant_id: str
    pattern_id: str
    contributing_metrics: tuple[GuardrailMetric, ...]
    severity: Severity
    opened_at: str
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "tenant_id": self.tenant_id,
            "pattern_id": self.pattern_id,
            "contributing_metrics": [m.to_dict() for m in self.contributing_metrics],
            "severity": self.severity.value,
            "opened_at": self.opened_at,
            "explanation": self.explanation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IncentiveDriftAlert":
        return cls(
            alert_id=data["alert_id"],
            tenant_id=data["tenant_id"],
            pattern_id=data["pattern_id"],
            contributing_metrics=tuple(
                GuardrailMetric.from_dict(m) for m in data["contributing_metrics"]
            ),
            severity=Severity(data["severity"]),
            opened_at=data["opened_at"],
            explanation=data["explanation"],
        )
