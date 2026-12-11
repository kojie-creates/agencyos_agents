from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from src.protocols.runtime.audit.runner import run_audit
from src.protocols.runtime.audit.schema import WorkflowAuditInput

from .config import MonitoringConfig, OrgMonitoringConfig
from .schema import MonitoringSnapshot, MonitoringAlert, MonitoringEvent, MonitoringEventKind
from .snapshot_store import SnapshotStore
from .alert_engine import AlertEngine


WorkflowFetcher = Callable[[str, str], Optional[WorkflowAuditInput]]


def _detect_drift(
    gap_labels: List[str],
    total_weight: float,
    prior: Optional[MonitoringSnapshot],
):
    if prior is None:
        return [], 0.0, False
    prior_set = set(prior.gap_labels)
    new_gaps = [g for g in gap_labels if g not in prior_set]
    weight_delta = round(total_weight - prior.total_weight, 6)
    drift_detected = bool(new_gaps) or weight_delta > 0
    return new_gaps, weight_delta, drift_detected


class MonitorLoop:
    def __init__(
        self,
        config: MonitoringConfig,
        workflow_fetcher: WorkflowFetcher,
        snapshot_store: Optional[SnapshotStore] = None,
        alert_engine: Optional[AlertEngine] = None,
        alert_sink: Optional[Callable[[MonitoringAlert], None]] = None,
        event_sink: Optional[Callable[[MonitoringEvent], None]] = None,
    ) -> None:
        self._config = config
        self._fetch_workflow = workflow_fetcher
        self._store = snapshot_store or SnapshotStore()
        self._alert_engine = alert_engine or AlertEngine()
        self._alert_sink = alert_sink
        self._event_sink = event_sink
        self._last_run: Dict[str, datetime] = {}

    def _emit_event(self, event: MonitoringEvent) -> None:
        if self._event_sink:
            self._event_sink(event)

    def _is_due(self, org_cfg: OrgMonitoringConfig, workflow_name: str, now: datetime) -> bool:
        key = f"{org_cfg.org_id}::{workflow_name}"
        last = self._last_run.get(key)
        if last is None:
            return True
        elapsed = (now - last).total_seconds()
        return elapsed >= org_cfg.poll_interval_seconds

    def run_once(self, now: Optional[datetime] = None) -> List[MonitoringAlert]:
        if now is None:
            now = datetime.now(timezone.utc)

        all_alerts: List[MonitoringAlert] = []

        for org_cfg in self._config.orgs:
            if not org_cfg.enabled:
                continue

            for workflow_name in org_cfg.workflow_names:
                if not self._is_due(org_cfg, workflow_name, now):
                    continue

                key = f"{org_cfg.org_id}::{workflow_name}"

                self._emit_event(MonitoringEvent(
                    event_id=str(uuid.uuid4()),
                    org_id=org_cfg.org_id,
                    workflow_name=workflow_name,
                    kind=MonitoringEventKind.CYCLE_START,
                    occurred_at=now.isoformat(),
                ))

                try:
                    workflow = self._fetch_workflow(org_cfg.org_id, workflow_name)
                    if workflow is None:
                        self._emit_event(MonitoringEvent(
                            event_id=str(uuid.uuid4()),
                            org_id=org_cfg.org_id,
                            workflow_name=workflow_name,
                            kind=MonitoringEventKind.NO_DATA,
                            occurred_at=now.isoformat(),
                            detail="No workflow data returned by fetcher.",
                        ))
                        self._last_run[key] = now
                        continue

                    report = run_audit(workflow)
                    gap_labels = [entry.gap_label for entry in report.gap_summary]
                    total_weight = round(sum(entry.total_weight for entry in report.gap_summary), 6)

                    prior = self._store.get_latest(org_cfg.org_id, workflow_name)
                    new_gaps, weight_delta, drift_detected = _detect_drift(
                        gap_labels, total_weight, prior
                    )

                    snapshot = MonitoringSnapshot(
                        snapshot_id=str(uuid.uuid4()),
                        org_id=org_cfg.org_id,
                        workflow_name=workflow_name,
                        gap_labels=gap_labels,
                        total_weight=total_weight,
                        assessed_at=report.assessed_at,
                        created_at=now.isoformat(),
                        prior_snapshot_id=prior.snapshot_id if prior else None,
                        new_gaps=new_gaps,
                        weight_delta=weight_delta,
                        drift_detected=drift_detected,
                    )
                    self._store.save(snapshot)

                    if drift_detected:
                        self._emit_event(MonitoringEvent(
                            event_id=str(uuid.uuid4()),
                            org_id=org_cfg.org_id,
                            workflow_name=workflow_name,
                            kind=MonitoringEventKind.DRIFT_DETECTED,
                            occurred_at=now.isoformat(),
                            detail=f"new_gaps={new_gaps}",
                        ))
                        alert = self._alert_engine.evaluate(snapshot)
                        if alert:
                            all_alerts.append(alert)
                            if self._alert_sink:
                                self._alert_sink(alert)

                    self._emit_event(MonitoringEvent(
                        event_id=str(uuid.uuid4()),
                        org_id=org_cfg.org_id,
                        workflow_name=workflow_name,
                        kind=MonitoringEventKind.CYCLE_COMPLETE,
                        occurred_at=now.isoformat(),
                    ))

                except Exception as exc:
                    self._emit_event(MonitoringEvent(
                        event_id=str(uuid.uuid4()),
                        org_id=org_cfg.org_id,
                        workflow_name=workflow_name,
                        kind=MonitoringEventKind.ERROR,
                        occurred_at=now.isoformat(),
                        detail=str(exc),
                    ))

                self._last_run[key] = now

        return all_alerts
