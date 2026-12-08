from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional

# Re-export from top-level monitor.schema for import hygiene (WQ-UNI-3057).
# BaselineRecord is defined in the top-level monitor package but imported
# through runtime.governance_monitor.schema to avoid fragile sys.path deps.
from monitor.schema import BaselineRecord  # noqa: F401


class AlertSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MonitoringEventKind(str, Enum):
    CYCLE_START = "cycle_start"
    CYCLE_COMPLETE = "cycle_complete"
    NO_DATA = "no_data"
    DRIFT_DETECTED = "drift_detected"
    ERROR = "error"


@dataclass
class MonitoringSnapshot:
    snapshot_id: str
    org_id: str
    workflow_name: str
    gap_labels: List[str]
    total_weight: float
    assessed_at: str
    created_at: str
    prior_snapshot_id: Optional[str] = None
    new_gaps: List[str] = field(default_factory=list)
    weight_delta: float = 0.0
    drift_detected: bool = False

    def to_dict(self) -> dict:
        return {
            "snapshot_id": self.snapshot_id,
            "org_id": self.org_id,
            "workflow_name": self.workflow_name,
            "gap_labels": self.gap_labels,
            "total_weight": self.total_weight,
            "assessed_at": self.assessed_at,
            "created_at": self.created_at,
            "prior_snapshot_id": self.prior_snapshot_id,
            "new_gaps": self.new_gaps,
            "weight_delta": self.weight_delta,
            "drift_detected": self.drift_detected,
        }


@dataclass
class MonitoringAlert:
    alert_id: str
    org_id: str
    workflow_name: str
    severity: AlertSeverity
    new_gaps: List[str]
    weight_delta: float
    snapshot_id: str
    triggered_at: str
    message: str

    def to_dict(self) -> dict:
        return {
            "alert_id": self.alert_id,
            "org_id": self.org_id,
            "workflow_name": self.workflow_name,
            "severity": self.severity.value,
            "new_gaps": self.new_gaps,
            "weight_delta": self.weight_delta,
            "snapshot_id": self.snapshot_id,
            "triggered_at": self.triggered_at,
            "message": self.message,
        }


@dataclass
class MonitoringEvent:
    event_id: str
    org_id: str
    workflow_name: str
    kind: MonitoringEventKind
    occurred_at: str
    detail: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "org_id": self.org_id,
            "workflow_name": self.workflow_name,
            "kind": self.kind.value,
            "occurred_at": self.occurred_at,
            "detail": self.detail,
        }
