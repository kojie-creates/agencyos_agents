"""
WQ-UNI-3371 — Incentive Alignment and Metrics Guardrail.

Detects metrics and measurement patterns that could create perverse
incentives or reward cosmetic compliance over substantive governance.

Design:
  - Anti-metric registry: metrics that are known to misalign behavior.
  - Metric classification: throughput pressure, cosmetic compliance,
    risk suppression, engagement volume.
  - Guardrail evaluation: checks whether a metric or target could
    incentivize governance theater.
  - Advisory only — does not block metric collection, only flags risk.

Anti-metric families:
  - throughput_pressure:    Rewards speed over quality (e.g., decisions/hour).
  - cosmetic_compliance:    Rewards green-check appearance over substance.
  - risk_suppression:       Rewards lower reported risk regardless of actual risk.
  - engagement_volume:      Rewards volume of governance activity regardless of
                            outcome quality.

Dependencies:
  - runtime/governance/human_decision_quality.py (quality signals)
  - runtime/governance/bypass_telemetry.py (friction signals)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Anti-Metric Families
# ---------------------------------------------------------------------------

class AntiMetricFamily(str, Enum):
    """Family of metric that creates incentive risk."""
    THROUGHPUT_PRESSURE = "throughput_pressure"
    COSMETIC_COMPLIANCE = "cosmetic_compliance"
    RISK_SUPPRESSION = "risk_suppression"
    ENGAGEMENT_VOLUME = "engagement_volume"


class GuardrailSeverity(str, Enum):
    """Severity of the incentive misalignment risk."""
    INFO = "info"
    WARN = "warn"
    BLOCK = "block"  # Product Steward review required


# ---------------------------------------------------------------------------
# Anti-Metric Registry — known metrics with incentive risk
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AntiMetricEntry:
    """A known metric with documented incentive risk.

    Fields:
      metric_name:      Name of the metric.
      family:           AntiMetricFamily.
      severity:         GuardrailSeverity.
      risk_description: Why this metric creates incentive misalignment.
      banned:           True if this metric should never be a target.
    """
    metric_name: str
    family: str
    severity: str
    risk_description: str
    banned: bool

    def to_dict(self) -> dict:
        return {
            "metric_name": self.metric_name,
            "family": self.family,
            "severity": self.severity,
            "risk_description": self.risk_description,
            "banned": self.banned,
        }


# Built-in anti-metric registry
_ANTI_METRIC_REGISTRY: dict[str, AntiMetricEntry] = {
    "decisions_per_reviewer": AntiMetricEntry(
        metric_name="decisions_per_reviewer",
        family=AntiMetricFamily.THROUGHPUT_PRESSURE.value,
        severity=GuardrailSeverity.BLOCK.value,
        risk_description="Rewards reviewers for processing decisions quickly "
                         "regardless of review quality. Incentivizes rubber-stamping.",
        banned=True,
    ),
    "compliance_score": AntiMetricEntry(
        metric_name="compliance_score",
        family=AntiMetricFamily.COSMETIC_COMPLIANCE.value,
        severity=GuardrailSeverity.BLOCK.value,
        risk_description="Aggregate compliance score without substantive "
                         "quality weighting. Incentivizes cosmetic fixes that "
                         "improve score without reducing actual risk.",
        banned=True,
    ),
    "approval_rate": AntiMetricEntry(
        metric_name="approval_rate",
        family=AntiMetricFamily.COSMETIC_COMPLIANCE.value,
        severity=GuardrailSeverity.WARN.value,
        risk_description="High approval rate target incentivizes approving "
                         "borderline decisions rather than rejecting them.",
        banned=False,
    ),
    "overrides_blocked": AntiMetricEntry(
        metric_name="overrides_blocked",
        family=AntiMetricFamily.RISK_SUPPRESSION.value,
        severity=GuardrailSeverity.WARN.value,
        risk_description="Target for blocking overrides incentivizes rejecting "
                         "valid override requests to meet the target.",
        banned=False,
    ),
    "time_to_review": AntiMetricEntry(
        metric_name="time_to_review",
        family=AntiMetricFamily.THROUGHPUT_PRESSURE.value,
        severity=GuardrailSeverity.WARN.value,
        risk_description="Fast review time target incentivizes cursory reviews "
                         "and rubber-stamping to meet SLA.",
        banned=False,
    ),
    "escalation_count": AntiMetricEntry(
        metric_name="escalation_count",
        family=AntiMetricFamily.RISK_SUPPRESSION.value,
        severity=GuardrailSeverity.INFO.value,
        risk_description="Low escalation count target incentivizes resolving "
                         "issues informally rather than through governed paths.",
        banned=False,
    ),
    "overrides_per_actor": AntiMetricEntry(
        metric_name="overrides_per_actor",
        family=AntiMetricFamily.ENGAGEMENT_VOLUME.value,
        severity=GuardrailSeverity.WARN.value,
        risk_description="Override volume target incentivizes approving marginal "
                         "overrides to meet activity targets.",
        banned=False,
    ),
    "exceptions_authorized": AntiMetricEntry(
        metric_name="exceptions_authorized",
        family=AntiMetricFamily.ENGAGEMENT_VOLUME.value,
        severity=GuardrailSeverity.INFO.value,
        risk_description="Exception authorization target incentivizes approving "
                         "exceptions that should be denied.",
        banned=False,
    ),
}


# ---------------------------------------------------------------------------
# Metric Evaluation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MetricGuardrailEvaluation:
    """Result of evaluating a metric against the anti-metric registry.

    Fields:
      metric_name:      Name of the metric evaluated.
      entry:            AntiMetricEntry if found, None if unrecognized.
      risk_detected:    True if the metric is in the anti-metric registry.
      severity:         Severity from the registry entry, or INFO if unrecognized.
      recommendation:   Suggested action.
    """
    metric_name: str
    entry: Optional[AntiMetricEntry]
    risk_detected: bool
    severity: str
    recommendation: str

    def to_dict(self) -> dict:
        return {
            "metric_name": self.metric_name,
            "entry": self.entry.to_dict() if self.entry else None,
            "risk_detected": self.risk_detected,
            "severity": self.severity,
            "recommendation": self.recommendation,
        }


# ---------------------------------------------------------------------------
# Incentive Alignment Signal
# ---------------------------------------------------------------------------

@dataclass
class IncentiveAlignmentSignal:
    """Signal that a metric or target may create incentive misalignment.

    Fields:
      signal_id:       Unique identifier.
      metric_name:     Name of the flagged metric.
      family:          AntiMetricFamily value.
      severity:        GuardrailSeverity level.
      description:     Why this is flagged.
      detected_at:     ISO8601 UTC timestamp.
      source:          Where the metric was observed.
    """
    signal_id: str
    metric_name: str
    family: str
    severity: str
    description: str
    detected_at: str = ""
    source: str = ""

    def to_dict(self) -> dict:
        return {
            "signal_id": self.signal_id,
            "metric_name": self.metric_name,
            "family": self.family,
            "severity": self.severity,
            "description": self.description,
            "detected_at": self.detected_at,
            "source": self.source,
        }


# ---------------------------------------------------------------------------
# Incentive Guardrail Evaluator
# ---------------------------------------------------------------------------

class IncentiveGuardrailEvaluator:
    """Evaluates metrics and targets for incentive alignment risks.

    Usage::

        evaluator = IncentiveGuardrailEvaluator()
        evaluation = evaluator.evaluate_metric("decisions_per_reviewer")
        print(evaluation.risk_detected)  # True
        print(evaluation.severity)       # "block"

        # Evaluate multiple metrics at once
        results = evaluator.evaluate_batch([
            "approval_rate",
            "time_to_review",
            "unknown_metric",
        ])
    """

    def __init__(self) -> None:
        self._registry = dict(_ANTI_METRIC_REGISTRY)

    def evaluate_metric(self, metric_name: str) -> MetricGuardrailEvaluation:
        """Evaluate a single metric name against the anti-metric registry.

        Returns:
            MetricGuardrailEvaluation with risk_detected, severity, recommendation.
        """
        entry = self._registry.get(metric_name)

        if entry is None:
            return MetricGuardrailEvaluation(
                metric_name=metric_name,
                entry=None,
                risk_detected=False,
                severity=GuardrailSeverity.INFO.value,
                recommendation="Metric not found in anti-metric registry. "
                               "No known incentive risk.",
            )

        if entry.banned:
            recommendation = (
                f"BANNED METRIC: '{metric_name}' is in the anti-metric registry "
                f"({entry.family}). This metric should never be used as a "
                f"performance target. Product Steward review required if used."
            )
        else:
            recommendation = (
                f"CAUTION: '{metric_name}' is in the anti-metric registry "
                f"({entry.family}). {entry.risk_description} "
                f"Use with explicit quality guardrails."
            )

        return MetricGuardrailEvaluation(
            metric_name=metric_name,
            entry=entry,
            risk_detected=True,
            severity=entry.severity,
            recommendation=recommendation,
        )

    def evaluate_batch(self, metric_names: list[str]) -> list[MetricGuardrailEvaluation]:
        """Evaluate multiple metrics at once."""
        return [self.evaluate_metric(name) for name in metric_names]

    def get_banned_metrics(self) -> list[AntiMetricEntry]:
        """Return all metrics that are banned."""
        return [e for e in self._registry.values() if e.banned]

    def get_metrics_by_family(self, family: str) -> list[AntiMetricEntry]:
        """Return all metrics in a given family."""
        return [e for e in self._registry.values() if e.family == family]

    def register_custom_metric(
        self,
        metric_name: str,
        family: str,
        severity: str,
        risk_description: str,
        banned: bool = False,
    ) -> None:
        """Register a custom anti-metric entry for deployment-specific metrics."""
        self._registry[metric_name] = AntiMetricEntry(
            metric_name=metric_name,
            family=family,
            severity=severity,
            risk_description=risk_description,
            banned=banned,
        )

    def generate_signal(
        self,
        metric_name: str,
        description: str,
        source: str = "",
        *,
        now_fn=None,
    ) -> Optional[IncentiveAlignmentSignal]:
        """Generate an incentive alignment signal for a metric.

        Evaluates the metric first. Only generates a signal if risk is
        detected (i.e., the metric is in the anti-metric registry).

        Parameters:
            metric_name: Name of the metric to flag.
            description: Description of where and how it was observed.
            source:      Source module.
            now_fn:      Optional time source for deterministic testing.

        Returns:
            IncentiveAlignmentSignal, or None if no risk detected.
        """
        import uuid
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))

        evaluation = self.evaluate_metric(metric_name)
        if not evaluation.risk_detected or evaluation.entry is None:
            return None

        return IncentiveAlignmentSignal(
            signal_id=uuid.uuid4().hex,
            metric_name=metric_name,
            family=evaluation.entry.family,
            severity=evaluation.severity,
            description=description,
            detected_at=_now().isoformat(),
            source=source,
        )

    def list_registry(self) -> list[AntiMetricEntry]:
        """Return all entries in the anti-metric registry."""
        return list(self._registry.values())
