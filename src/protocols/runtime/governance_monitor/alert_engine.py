from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import List, Optional
from .schema import MonitoringAlert, MonitoringSnapshot, AlertSeverity


def _compute_severity(new_gaps: List[str], weight_delta: float) -> AlertSeverity:
    gap_count = len(new_gaps)
    if gap_count >= 5 or weight_delta >= 2.0:
        return AlertSeverity.CRITICAL
    if gap_count >= 3 or weight_delta >= 1.0:
        return AlertSeverity.HIGH
    if gap_count >= 1 or weight_delta > 0.0:
        return AlertSeverity.MEDIUM
    return AlertSeverity.LOW


class AlertEngine:
    def evaluate(self, snapshot: MonitoringSnapshot) -> Optional[MonitoringAlert]:
        if not snapshot.drift_detected:
            return None

        severity = _compute_severity(snapshot.new_gaps, snapshot.weight_delta)
        now = datetime.now(timezone.utc).isoformat()

        gap_list = ", ".join(snapshot.new_gaps) if snapshot.new_gaps else "none"
        message = (
            f"Governance drift detected in workflow {snapshot.workflow_name!r} "
            f"for org {snapshot.org_id!r}. "
            f"New gaps: [{gap_list}]. "
            f"Weight delta: {snapshot.weight_delta:+.4f}."
        )

        return MonitoringAlert(
            alert_id=str(uuid.uuid4()),
            org_id=snapshot.org_id,
            workflow_name=snapshot.workflow_name,
            severity=severity,
            new_gaps=list(snapshot.new_gaps),
            weight_delta=snapshot.weight_delta,
            snapshot_id=snapshot.snapshot_id,
            triggered_at=now,
            message=message,
        )
