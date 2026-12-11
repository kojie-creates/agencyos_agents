"""WQ-299: Bias & Fairness Monitoring + Remediation Loop.

Provides:
- BiasMetric: outcome distribution and disparity measurement
- BiasAlert: generated when disparity_ratio breaches threshold
- BiasMetricStore: per-workflow bias metric persistence
- compute_bias_metric(): calculates disparity from outcome counts
- trigger_remediation(): logs alert and fires optional handler

Design constraints:
- No demographic data required — group_attribute is any categorical field
- No fairness model selection enforced — detection and alerting only
- Additive monitoring layer — does not alter decision logic

WQ-UNI-177 Integration:
- trigger_remediation() now accepts optional control_writer parameter
- Writes governance_bias_violation (UCL-018 / VALIDITY) when handler is called
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

# Import control violation writer from WQ-UNI-073
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

# Default disparity threshold: disparity_ratio >= 2.0 triggers a breach.
# Threshold is configurable per call to compute_bias_metric().
DEFAULT_DISPARITY_THRESHOLD: float = 2.0


# ---------------------------------------------------------------------------
# BiasMetric
# ---------------------------------------------------------------------------

@dataclass
class BiasMetric:
    """Records outcome distribution and disparity for a workflow group analysis.

    group_attribute: The categorical field used to define groups (e.g., "outcome_type").
                     No demographic data required.
    group_counts:    Raw counts per group value.
    group_rates:     Proportion of each group value relative to sample_size.
    disparity_ratio: max_rate / min_rate. 1.0 = perfect parity.
                     Values >= threshold indicate potential bias.
    threshold_breached: True when disparity_ratio >= threshold_value.
    """

    workflow_id: str
    group_attribute: str
    group_counts: Dict[str, int]
    group_rates: Dict[str, float]
    disparity_ratio: float
    sample_size: int
    threshold_breached: bool
    threshold_value: float

    metric_id: str = field(default_factory=lambda: f"bm_{uuid.uuid4().hex[:16]}")
    computed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "metric_id": self.metric_id,
            "workflow_id": self.workflow_id,
            "computed_at": self.computed_at,
            "group_attribute": self.group_attribute,
            "group_counts": dict(self.group_counts),
            "group_rates": {k: round(v, 6) for k, v in self.group_rates.items()},
            "disparity_ratio": round(self.disparity_ratio, 6),
            "sample_size": self.sample_size,
            "threshold_breached": self.threshold_breached,
            "threshold_value": self.threshold_value,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BiasMetric":
        return cls(
            metric_id=data["metric_id"],
            workflow_id=data["workflow_id"],
            computed_at=data["computed_at"],
            group_attribute=data["group_attribute"],
            group_counts=dict(data["group_counts"]),
            group_rates=dict(data["group_rates"]),
            disparity_ratio=float(data["disparity_ratio"]),
            sample_size=int(data["sample_size"]),
            threshold_breached=bool(data["threshold_breached"]),
            threshold_value=float(data["threshold_value"]),
        )


# ---------------------------------------------------------------------------
# BiasAlert
# ---------------------------------------------------------------------------

@dataclass
class BiasAlert:
    """Generated when a BiasMetric's disparity_ratio breaches the threshold.

    Carries enough context to trigger and track remediation actions.
    """

    metric_id: str
    workflow_id: str
    disparity_ratio: float
    group_attribute: str

    alert_id: str = field(default_factory=lambda: f"ba_{uuid.uuid4().hex[:16]}")
    triggered_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    remediation_triggered: bool = False
    remediation_ref: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "alert_id": self.alert_id,
            "metric_id": self.metric_id,
            "workflow_id": self.workflow_id,
            "disparity_ratio": round(self.disparity_ratio, 6),
            "group_attribute": self.group_attribute,
            "triggered_at": self.triggered_at,
            "remediation_triggered": self.remediation_triggered,
            "remediation_ref": self.remediation_ref,
        }


# ---------------------------------------------------------------------------
# compute_bias_metric
# ---------------------------------------------------------------------------

def compute_bias_metric(
    workflow_id: str,
    group_attribute: str,
    group_counts: Dict[str, int],
    threshold: float = DEFAULT_DISPARITY_THRESHOLD,
) -> BiasMetric:
    """Compute a BiasMetric from raw outcome counts.

    Args:
        workflow_id:     Identifier for the workflow being analysed.
        group_attribute: The categorical field defining groups (no demographic data).
        group_counts:    Mapping of group value -> count of occurrences.
        threshold:       disparity_ratio threshold to mark as breached.

    Returns:
        BiasMetric with computed rates and disparity_ratio.

    Raises:
        ValueError: if group_counts is empty.
    """
    if not group_counts:
        raise ValueError("group_counts must be non-empty to compute bias metrics")

    sample_size = sum(group_counts.values())
    if sample_size == 0:
        raise ValueError("sample_size (sum of group_counts) must be > 0")

    group_rates: Dict[str, float] = {
        k: v / sample_size for k, v in group_counts.items()
    }

    rates = list(group_rates.values())
    max_rate = max(rates)
    min_rate = min(rates)

    # Avoid division by zero: if min_rate == 0, disparity is effectively infinite
    if min_rate == 0.0:
        disparity_ratio = float("inf") if max_rate > 0 else 1.0
    else:
        disparity_ratio = max_rate / min_rate

    threshold_breached = disparity_ratio >= threshold

    return BiasMetric(
        workflow_id=workflow_id,
        group_attribute=group_attribute,
        group_counts=dict(group_counts),
        group_rates=group_rates,
        disparity_ratio=disparity_ratio,
        sample_size=sample_size,
        threshold_breached=threshold_breached,
        threshold_value=threshold,
    )


# ---------------------------------------------------------------------------
# trigger_remediation
# ---------------------------------------------------------------------------

def trigger_remediation(
    alert: BiasAlert,
    handler: Optional[Callable[[BiasAlert], None]] = None,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> str:
    """Trigger a remediation action for a BiasAlert.

    Logs the trigger event and optionally calls the injected handler.
    The handler is responsible for the actual remediation logic.
    This function does not execute remediation itself.

    WQ-UNI-177: Writes governance_bias_violation when handler is called.

    Args:
        alert:   The BiasAlert that triggered remediation.
        handler: Optional callable accepting a BiasAlert. If provided,
                 it is called with the alert. If None, trigger is logged only.
        control_writer: Optional ControlViolationWriter for violation reporting.

    Returns:
        remediation_ref: A unique reference string for this trigger event.
    """
    remediation_ref = f"rem_{uuid.uuid4().hex[:16]}"
    alert.remediation_triggered = True
    alert.remediation_ref = remediation_ref

    if handler is not None:
        handler(alert)
        # WQ-UNI-177: Write control violation when remediation is triggered
        if control_writer is not None:
            detected_at = datetime.now(timezone.utc).isoformat()
            record = ControlViolationRecord(
                control_id="UCL-018",
                rule_id="governance-bias-remediation-triggered",
                actor_id=alert.workflow_id,
                violation_type="governance_bias_violation",
                detected_at=detected_at,
                blocked=False,
                consequence_owner="Engineering",
                accountable_role="Architect",
                ownership_basis="role_descriptions.md: Engineering §Owns — implementation; bias monitor remediation",
            )
            trace_id = f"bias-remediation-{uuid.uuid4().hex[:8]}"
            control_writer.write(
                violation=record,
                trace_id=trace_id,
                turn_number=1,
                sequence=1,
            )

    return remediation_ref


# ---------------------------------------------------------------------------
# BiasMetricStore
# ---------------------------------------------------------------------------

class BiasMetricStore:
    """Thread-safe in-memory store for BiasMetric records.

    Keyed by metric_id. Supports per-workflow retrieval.
    """

    def __init__(self) -> None:
        self._metrics: Dict[str, BiasMetric] = {}
        self._alerts: Dict[str, BiasAlert] = {}
        self._lock = threading.Lock()

    def record(self, metric: BiasMetric) -> Optional[BiasAlert]:
        """Store a metric. If threshold_breached, generate and store a BiasAlert.

        Returns the BiasAlert if one was generated, otherwise None.
        """
        with self._lock:
            self._metrics[metric.metric_id] = metric

        alert = None
        if metric.threshold_breached:
            alert = BiasAlert(
                metric_id=metric.metric_id,
                workflow_id=metric.workflow_id,
                disparity_ratio=metric.disparity_ratio,
                group_attribute=metric.group_attribute,
            )
            with self._lock:
                self._alerts[alert.alert_id] = alert

        return alert

    def get_latest(self, workflow_id: str) -> Optional[BiasMetric]:
        """Return the most recently recorded metric for a workflow."""
        with self._lock:
            wf_metrics = [
                m for m in self._metrics.values()
                if m.workflow_id == workflow_id
            ]
        if not wf_metrics:
            return None
        return max(wf_metrics, key=lambda m: m.computed_at)

    def list_by_workflow(self, workflow_id: str) -> List[BiasMetric]:
        """Return all metrics for a workflow, sorted by computed_at ascending."""
        with self._lock:
            return sorted(
                [m for m in self._metrics.values() if m.workflow_id == workflow_id],
                key=lambda m: m.computed_at,
            )

    def list_alerts(self, workflow_id: Optional[str] = None) -> List[BiasAlert]:
        """Return all alerts, optionally filtered by workflow_id."""
        with self._lock:
            alerts = list(self._alerts.values())
        if workflow_id:
            alerts = [a for a in alerts if a.workflow_id == workflow_id]
        return alerts
