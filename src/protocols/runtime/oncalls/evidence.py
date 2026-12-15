"""
WQ-379 — On-Call Evidence Recorder.

Produces evidence records for on-call assignment events and SLA violations.
Extends the runtime.evidence.schema.NormalizedEvent model.

Design constraints:
  - All records are immutable after creation.
  - Produces NormalizedEvent records compatible with runtime.evidence.schema.
  - No I/O in this module — persistence delegated to runtime.evidence/.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.evidence.schema import NormalizedEvent, NORMALIZATION_VERSION
from src.protocols.runtime.oncalls.rotation import OnCallShift
from src.protocols.runtime.oncalls.schema import ResponseTimeRecord, SLATarget


# ---------------------------------------------------------------------------
# Event types
# ---------------------------------------------------------------------------

ONCALL_SHIFT_STARTED = "oncall_shift_started"
ONCALL_SHIFT_ENDED = "oncall_shift_ended"
SLA_VIOLATION = "sla_violation"
SLA_MET = "sla_met"


# ---------------------------------------------------------------------------
# On-Call Evidence Recorder
# ---------------------------------------------------------------------------


class OnCallEvidenceRecorder:
    """
    Produces NormalizedEvent evidence records for on-call lifecycle events.

    Parameters
    ----------
    source : str — identifier of the on-call system (e.g. "oncalls/rotation").
    """

    def __init__(self, source: str = "oncalls") -> None:
        self._source = source

    def record_shift_started(
        self,
        shift: OnCallShift,
        submitted_by: Optional[str] = None,
    ) -> NormalizedEvent:
        """
        Record that an on-call shift has started.

        Parameters
        ----------
        shift       : OnCallShift record for the shift that started.
        submitted_by : Optional actor_id of the person who initiated the shift.

        Returns
        -------
        NormalizedEvent — evidence record for the shift start.
        """
        return NormalizedEvent(
            event_id=str(uuid.uuid4()),
            source=self._source,
            event_type=ONCALL_SHIFT_STARTED,
            occurred_at=shift.started_at.isoformat(),
            received_at=datetime.now(timezone.utc).isoformat(),
            payload={
                "shift_id": shift.shift_id,
                "assignee": shift.assignee,
                "role": shift.role.value,
                "started_at": shift.started_at.isoformat(),
                "rotation_index": shift.rotation_index,
            },
            correlation_id=None,
            submitted_by=submitted_by,
            normalization_version=NORMALIZATION_VERSION,
        )

    def record_shift_ended(
        self,
        shift: OnCallShift,
        submitted_by: Optional[str] = None,
    ) -> NormalizedEvent:
        """
        Record that an on-call shift has ended.

        Parameters
        ----------
        shift       : OnCallShift record for the shift that ended.
        submitted_by : Optional actor_id of the person who ended the shift.

        Returns
        -------
        NormalizedEvent — evidence record for the shift end.
        """
        return NormalizedEvent(
            event_id=str(uuid.uuid4()),
            source=self._source,
            event_type=ONCALL_SHIFT_ENDED,
            occurred_at=datetime.now(timezone.utc).isoformat(),
            received_at=datetime.now(timezone.utc).isoformat(),
            payload={
                "shift_id": shift.shift_id,
                "assignee": shift.assignee,
                "role": shift.role.value,
                "started_at": shift.started_at.isoformat(),
                "ended_at": shift.ended_at.isoformat() if shift.ended_at else None,
                "rotation_index": shift.rotation_index,
            },
            correlation_id=None,
            submitted_by=submitted_by,
            normalization_version=NORMALIZATION_VERSION,
        )

    def record_sla_violation(
        self,
        record: ResponseTimeRecord,
        sla: SLATarget,
        incident_id: Optional[str] = None,
        submitted_by: Optional[str] = None,
    ) -> NormalizedEvent:
        """
        Record an SLA violation.

        Parameters
        ----------
        record       : ResponseTimeRecord with violated=True.
        sla         : SLATarget that was violated.
        incident_id : Optional incident identifier for correlation.
        submitted_by : Optional actor_id of the person who recorded the violation.

        Returns
        -------
        NormalizedEvent — evidence record for the SLA violation.
        """
        return NormalizedEvent(
            event_id=str(uuid.uuid4()),
            source=self._source,
            event_type=SLA_VIOLATION,
            occurred_at=datetime.now(timezone.utc).isoformat(),
            received_at=datetime.now(timezone.utc).isoformat(),
            payload={
                "record_id": record.record_id,
                "incident_id": record.incident_id,
                "sla_id": record.sla_id,
                "priority": sla.priority.value,
                "response_deadline_secs": sla.response_deadline_secs,
                "resolution_deadline_secs": sla.resolution_deadline_secs,
                "acknowledged_at": (
                    record.acknowledged_at.isoformat()
                    if record.acknowledged_at
                    else None
                ),
                "resolved_at": (
                    record.resolved_at.isoformat() if record.resolved_at else None
                ),
                "response_met": record.response_met,
                "resolution_met": record.resolution_met,
                "violation_detail": record.violation_detail,
            },
            correlation_id=incident_id,
            submitted_by=submitted_by,
            normalization_version=NORMALIZATION_VERSION,
        )

    def record_sla_met(
        self,
        record: ResponseTimeRecord,
        sla: SLATarget,
        incident_id: Optional[str] = None,
        submitted_by: Optional[str] = None,
    ) -> NormalizedEvent:
        """
        Record an SLA being met (for audit completeness even when no violation).

        Parameters
        ----------
        record       : ResponseTimeRecord.
        sla         : SLATarget that was applied.
        incident_id : Optional incident identifier for correlation.
        submitted_by : Optional actor_id of the person who recorded the event.

        Returns
        -------
        NormalizedEvent — evidence record for the SLA being met.
        """
        return NormalizedEvent(
            event_id=str(uuid.uuid4()),
            source=self._source,
            event_type=SLA_MET,
            occurred_at=datetime.now(timezone.utc).isoformat(),
            received_at=datetime.now(timezone.utc).isoformat(),
            payload={
                "record_id": record.record_id,
                "incident_id": record.incident_id,
                "sla_id": record.sla_id,
                "priority": sla.priority.value,
                "response_met": record.response_met,
                "resolution_met": record.resolution_met,
            },
            correlation_id=incident_id,
            submitted_by=submitted_by,
            normalization_version=NORMALIZATION_VERSION,
        )
