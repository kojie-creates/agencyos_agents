"""ISO 42001 Clause 8.1 -- Operational planning and control.

WQ-UNI-3529: Operational controls for AI lifecycle operations covering
design, development, deployment, monitoring, incident response, change
control, and decommissioning per ISO 42001 8.1.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class LifecycleStage(str, enum.Enum):
    design = "design"
    development = "development"
    deployment = "deployment"
    operation = "operation"
    decommissioning = "decommissioning"


class ControlStatus(str, enum.Enum):
    planned = "planned"
    active = "active"
    breached = "breached"
    remediated = "remediated"
    retired = "retired"


class IncidentSeverity(str, enum.Enum):
    minor = "minor"
    moderate = "moderate"
    critical = "critical"


class IncidentStatus(str, enum.Enum):
    detected = "detected"
    investigating = "investigating"
    contained = "contained"
    resolved = "resolved"
    closed = "closed"


@dataclass(frozen=True)
class OperationalControl:
    control_id: str
    lifecycle_stage: LifecycleStage
    criterion: str
    control_description: str
    responsible_role: str
    status: ControlStatus
    evidence_ref: Optional[str]
    created_at: str
    last_reviewed_at: str

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "lifecycle_stage": self.lifecycle_stage.value,
            "criterion": self.criterion,
            "control_description": self.control_description,
            "responsible_role": self.responsible_role,
            "status": self.status.value,
            "evidence_ref": self.evidence_ref,
            "created_at": self.created_at,
            "last_reviewed_at": self.last_reviewed_at,
        }


@dataclass(frozen=True)
class OperationalIncident:
    incident_id: str
    lifecycle_stage: LifecycleStage
    description: str
    severity: IncidentSeverity
    status: IncidentStatus
    detected_at: str
    resolved_at: Optional[str]
    control_refs: List[str]
    root_cause: Optional[str]

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "lifecycle_stage": self.lifecycle_stage.value,
            "description": self.description,
            "severity": self.severity.value,
            "status": self.status.value,
            "detected_at": self.detected_at,
            "resolved_at": self.resolved_at,
            "control_refs": self.control_refs,
            "root_cause": self.root_cause,
        }


@dataclass(frozen=True)
class DecommissioningRecord:
    record_id: str
    system_name: str
    reason: str
    data_archival_plan: str
    model_retirement_plan: str
    stakeholder_notification_date: Optional[str]
    decommissioned_at: str
    verified_by: str

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "system_name": self.system_name,
            "reason": self.reason,
            "data_archival_plan": self.data_archival_plan,
            "model_retirement_plan": self.model_retirement_plan,
            "stakeholder_notification_date": self.stakeholder_notification_date,
            "decommissioned_at": self.decommissioned_at,
            "verified_by": self.verified_by,
        }


class OperationalControlsStore:
    """In-memory, thread-safe store for operational controls and incidents."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._controls: dict[str, OperationalControl] = {}
        self._incidents: dict[str, OperationalIncident] = {}
        self._decommissions: dict[str, DecommissioningRecord] = {}

    def add_control(self, control: OperationalControl) -> None:
        with self._lock:
            self._controls[control.control_id] = control

    def get_control(self, control_id: str) -> Optional[OperationalControl]:
        with self._lock:
            return self._controls.get(control_id)

    def list_controls(self) -> List[OperationalControl]:
        with self._lock:
            return list(self._controls.values())

    def list_controls_by_stage(self, stage: LifecycleStage) -> List[OperationalControl]:
        with self._lock:
            return [c for c in self._controls.values() if c.lifecycle_stage == stage]

    def add_incident(self, incident: OperationalIncident) -> None:
        with self._lock:
            self._incidents[incident.incident_id] = incident

    def get_incident(self, incident_id: str) -> Optional[OperationalIncident]:
        with self._lock:
            return self._incidents.get(incident_id)

    def list_incidents(self) -> List[OperationalIncident]:
        with self._lock:
            return list(self._incidents.values())

    def add_decommissioning(self, record: DecommissioningRecord) -> None:
        with self._lock:
            self._decommissions[record.record_id] = record

    def list_decommissions(self) -> List[DecommissioningRecord]:
        with self._lock:
            return list(self._decommissions.values())


class OperationalControlsEngine:
    """Orchestrates AI lifecycle operational controls per ISO 42001 Clause 8.1."""

    def __init__(self, store: Optional[OperationalControlsStore] = None) -> None:
        self._store = store or OperationalControlsStore()

    def define_lifecycle_control(
        self,
        lifecycle_stage: LifecycleStage,
        criterion: str,
        control_description: str,
        responsible_role: str,
        evidence_ref: Optional[str] = None,
        control_id: Optional[str] = None,
    ) -> OperationalControl:
        control_id = control_id or f"OPCTL-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        control = OperationalControl(
            control_id=control_id,
            lifecycle_stage=lifecycle_stage,
            criterion=criterion,
            control_description=control_description,
            responsible_role=responsible_role,
            status=ControlStatus.planned,
            evidence_ref=evidence_ref,
            created_at=now,
            last_reviewed_at=now,
        )
        self._store.add_control(control)
        return control

    def activate_control(self, control_id: str) -> Optional[OperationalControl]:
        control = self._store.get_control(control_id)
        if control is None:
            return None
        updated = OperationalControl(
            control_id=control.control_id,
            lifecycle_stage=control.lifecycle_stage,
            criterion=control.criterion,
            control_description=control.control_description,
            responsible_role=control.responsible_role,
            status=ControlStatus.active,
            evidence_ref=control.evidence_ref,
            created_at=control.created_at,
            last_reviewed_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.add_control(updated)
        return updated

    def report_control_breach(
        self,
        lifecycle_stage: LifecycleStage,
        description: str,
        severity: IncidentSeverity,
        control_refs: List[str],
        incident_id: Optional[str] = None,
    ) -> OperationalIncident:
        incident_id = incident_id or f"INC-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        incident = OperationalIncident(
            incident_id=incident_id,
            lifecycle_stage=lifecycle_stage,
            description=description,
            severity=severity,
            status=IncidentStatus.detected,
            detected_at=now,
            resolved_at=None,
            control_refs=control_refs,
            root_cause=None,
        )
        self._store.add_incident(incident)
        for ref in control_refs:
            ctl = self._store.get_control(ref)
            if ctl is not None:
                breached = OperationalControl(
                    control_id=ctl.control_id,
                    lifecycle_stage=ctl.lifecycle_stage,
                    criterion=ctl.criterion,
                    control_description=ctl.control_description,
                    responsible_role=ctl.responsible_role,
                    status=ControlStatus.breached,
                    evidence_ref=ctl.evidence_ref,
                    created_at=ctl.created_at,
                    last_reviewed_at=now,
                )
                self._store.add_control(breached)
        return incident

    def resolve_incident(
        self,
        incident_id: str,
        root_cause: str,
    ) -> Optional[OperationalIncident]:
        incident = self._store.get_incident(incident_id)
        if incident is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        resolved = OperationalIncident(
            incident_id=incident.incident_id,
            lifecycle_stage=incident.lifecycle_stage,
            description=incident.description,
            severity=incident.severity,
            status=IncidentStatus.resolved,
            detected_at=incident.detected_at,
            resolved_at=now,
            control_refs=incident.control_refs,
            root_cause=root_cause,
        )
        self._store.add_incident(resolved)
        return resolved

    def record_decommissioning(
        self,
        system_name: str,
        reason: str,
        data_archival_plan: str,
        model_retirement_plan: str,
        verified_by: str,
        record_id: Optional[str] = None,
    ) -> DecommissioningRecord:
        record_id = record_id or f"DCM-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        record = DecommissioningRecord(
            record_id=record_id,
            system_name=system_name,
            reason=reason,
            data_archival_plan=data_archival_plan,
            model_retirement_plan=model_retirement_plan,
            stakeholder_notification_date=now,
            decommissioned_at=now,
            verified_by=verified_by,
        )
        self._store.add_decommissioning(record)
        return record

    def list_controls_by_stage(self, stage: LifecycleStage) -> List[OperationalControl]:
        return self._store.list_controls_by_stage(stage)

    def list_all_controls(self) -> List[OperationalControl]:
        return self._store.list_controls()

    def list_active_controls(self) -> List[OperationalControl]:
        return [c for c in self._store.list_controls() if c.status == ControlStatus.active]

    def list_open_incidents(self) -> List[OperationalIncident]:
        return [
            i for i in self._store.list_incidents()
            if i.status not in (IncidentStatus.resolved, IncidentStatus.closed)
        ]

    def list_all_incidents(self) -> List[OperationalIncident]:
        return self._store.list_incidents()

    def list_decommissions(self) -> List[DecommissioningRecord]:
        return self._store.list_decommissions()

    def get_control(self, control_id: str) -> Optional[OperationalControl]:
        return self._store.get_control(control_id)

    def get_incident(self, incident_id: str) -> Optional[OperationalIncident]:
        return self._store.get_incident(incident_id)
