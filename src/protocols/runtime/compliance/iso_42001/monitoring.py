"""ISO 42001 Clause 9.1 -- Monitoring, measurement, analysis and evaluation.

WQ-UNI-3530: AIMS monitoring methodology specifying what is monitored,
methods, timing, analysis criteria, and evaluation per ISO 42001 9.1.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class MetricCategory(str, enum.Enum):
    enforcement = "enforcement"
    evidence = "evidence"
    coverage = "coverage"
    process = "process"
    security = "security"


class MeasurementMethod(str, enum.Enum):
    automated = "automated"
    manual = "manual"
    hybrid = "hybrid"


class MetricStatus(str, enum.Enum):
    within_threshold = "within_threshold"
    warning = "warning"
    breached = "breached"


class EvaluationOutcome(str, enum.Enum):
    effective = "effective"
    needs_improvement = "needs_improvement"
    ineffective = "ineffective"


@dataclass(frozen=True)
class MonitoringMetric:
    metric_id: str
    category: MetricCategory
    name: str
    description: str
    current_value: float
    threshold_warning: float
    threshold_breach: float
    method: MeasurementMethod
    status: MetricStatus
    last_measured_at: str
    measurement_frequency_days: int

    def to_dict(self) -> dict:
        return {
            "metric_id": self.metric_id,
            "category": self.category.value,
            "name": self.name,
            "description": self.description,
            "current_value": self.current_value,
            "threshold_warning": self.threshold_warning,
            "threshold_breach": self.threshold_breach,
            "method": self.method.value,
            "status": self.status.value,
            "last_measured_at": self.last_measured_at,
            "measurement_frequency_days": self.measurement_frequency_days,
        }


@dataclass(frozen=True)
class EvaluationRecord:
    evaluation_id: str
    metric_ids: List[str]
    outcome: EvaluationOutcome
    rationale: str
    performed_by: str
    performed_at: str
    recommendations: List[str]

    def to_dict(self) -> dict:
        return {
            "evaluation_id": self.evaluation_id,
            "metric_ids": self.metric_ids,
            "outcome": self.outcome.value,
            "rationale": self.rationale,
            "performed_by": self.performed_by,
            "performed_at": self.performed_at,
            "recommendations": self.recommendations,
        }


class MonitoringStore:
    """In-memory, thread-safe store for monitoring metrics and evaluations."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._metrics: dict[str, MonitoringMetric] = {}
        self._evaluations: dict[str, EvaluationRecord] = {}

    def add_metric(self, metric: MonitoringMetric) -> None:
        with self._lock:
            self._metrics[metric.metric_id] = metric

    def get_metric(self, metric_id: str) -> Optional[MonitoringMetric]:
        with self._lock:
            return self._metrics.get(metric_id)

    def list_metrics(self) -> List[MonitoringMetric]:
        with self._lock:
            return list(self._metrics.values())

    def list_metrics_by_category(self, category: MetricCategory) -> List[MonitoringMetric]:
        with self._lock:
            return [m for m in self._metrics.values() if m.category == category]

    def add_evaluation(self, evaluation: EvaluationRecord) -> None:
        with self._lock:
            self._evaluations[evaluation.evaluation_id] = evaluation

    def list_evaluations(self) -> List[EvaluationRecord]:
        with self._lock:
            return list(self._evaluations.values())


class MonitoringEngine:
    """Orchestrates AIMS monitoring, measurement, analysis, and evaluation
    per ISO 42001 Clause 9.1."""

    def __init__(self, store: Optional[MonitoringStore] = None) -> None:
        self._store = store or MonitoringStore()

    def define_metric(
        self,
        category: MetricCategory,
        name: str,
        description: str,
        threshold_warning: float,
        threshold_breach: float,
        method: MeasurementMethod,
        measurement_frequency_days: int = 30,
        metric_id: Optional[str] = None,
    ) -> MonitoringMetric:
        metric_id = metric_id or f"METRIC-{uuid.uuid4().hex[:8].upper()}"
        metric = MonitoringMetric(
            metric_id=metric_id,
            category=category,
            name=name,
            description=description,
            current_value=0.0,
            threshold_warning=threshold_warning,
            threshold_breach=threshold_breach,
            method=method,
            status=MetricStatus.within_threshold,
            last_measured_at=datetime.now(timezone.utc).isoformat(),
            measurement_frequency_days=measurement_frequency_days,
        )
        self._store.add_metric(metric)
        return metric

    def record_measurement(
        self,
        metric_id: str,
        value: float,
    ) -> Optional[MonitoringMetric]:
        metric = self._store.get_metric(metric_id)
        if metric is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        if value >= metric.threshold_breach:
            status = MetricStatus.breached
        elif value >= metric.threshold_warning:
            status = MetricStatus.warning
        else:
            status = MetricStatus.within_threshold
        updated = MonitoringMetric(
            metric_id=metric.metric_id,
            category=metric.category,
            name=metric.name,
            description=metric.description,
            current_value=value,
            threshold_warning=metric.threshold_warning,
            threshold_breach=metric.threshold_breach,
            method=metric.method,
            status=status,
            last_measured_at=now,
            measurement_frequency_days=metric.measurement_frequency_days,
        )
        self._store.add_metric(updated)
        return updated

    def evaluate_metrics(
        self,
        metric_ids: List[str],
        performed_by: str,
        evaluation_id: Optional[str] = None,
    ) -> EvaluationRecord:
        evaluation_id = evaluation_id or f"EVAL-{uuid.uuid4().hex[:8].upper()}"
        metrics = [self._store.get_metric(mid) for mid in metric_ids]
        metrics = [m for m in metrics if m is not None]

        breached = sum(1 for m in metrics if m.status == MetricStatus.breached)
        warnings = sum(1 for m in metrics if m.status == MetricStatus.warning)

        if breached > 0:
            outcome = EvaluationOutcome.ineffective
            rationale = (
                f"{breached} metric(s) breached threshold, {warnings} warning(s). "
                "AIMS performance requires corrective action."
            )
        elif warnings > 0:
            outcome = EvaluationOutcome.needs_improvement
            rationale = (
                f"{warnings} metric(s) at warning level. AIMS performance is "
                "adequate but improvement is recommended."
            )
        else:
            outcome = EvaluationOutcome.effective
            rationale = (
                f"All {len(metrics)} metric(s) within thresholds. "
                "AIMS performance is effective."
            )

        record = EvaluationRecord(
            evaluation_id=evaluation_id,
            metric_ids=metric_ids,
            outcome=outcome,
            rationale=rationale,
            performed_by=performed_by,
            performed_at=datetime.now(timezone.utc).isoformat(),
            recommendations=[],
        )
        self._store.add_evaluation(record)
        return record

    def list_breached_metrics(self) -> List[MonitoringMetric]:
        return [m for m in self._store.list_metrics() if m.status == MetricStatus.breached]

    def list_metrics_by_category(self, category: MetricCategory) -> List[MonitoringMetric]:
        return self._store.list_metrics_by_category(category)

    def list_all_metrics(self) -> List[MonitoringMetric]:
        return self._store.list_metrics()

    def list_evaluations(self) -> List[EvaluationRecord]:
        return self._store.list_evaluations()

    def get_metric(self, metric_id: str) -> Optional[MonitoringMetric]:
        return self._store.get_metric(metric_id)
