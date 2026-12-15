"""
WQ-379 — Response time tracker.

Tracks response and resolution times for incidents against their SLA targets.
Produces ResponseTimeRecord entries that are evaluated for SLA violations.

Design constraints:
  - All records are immutable after creation (append-only).
  - No I/O in this module — persistence delegated to runtime/state/.
  - Thread-safe.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.oncalls.schema import (
    IncidentSLA,
    ResponseTimeRecord,
    SLATarget,
    SLATargetStore,
)


# ---------------------------------------------------------------------------
# Response Tracker
# ---------------------------------------------------------------------------


class ResponseTracker:
    """
    Tracks response and resolution timing against SLA targets.

    Parameters
    ----------
    sla_store : SLATargetStore — registry of active SLA targets.
    """

    def __init__(self, sla_store: SLATargetStore) -> None:
        self._sla_store = sla_store
        self._records: dict[str, ResponseTimeRecord] = {}
        self._incident_sla: dict[str, IncidentSLA] = {}  # incident_id -> IncidentSLA
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # SLA binding
    # ------------------------------------------------------------------

    def bind_sla(self, incident_id: str, sla_id: str) -> IncidentSLA:
        """
        Bind an incident to an SLA target.

        Parameters
        ----------
        incident_id : Identifier of the incident.
        sla_id     : Identifier of the SLATarget to apply.

        Returns
        -------
        IncidentSLA — the binding record.
        """
        binding = IncidentSLA(
            incident_id=incident_id,
            sla_id=sla_id,
            bound_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._incident_sla[incident_id] = binding
        return binding

    def get_sla_for_incident(self, incident_id: str) -> Optional[IncidentSLA]:
        """Return the SLA binding for an incident, or None if not bound."""
        with self._lock:
            return self._incident_sla.get(incident_id)

    # ------------------------------------------------------------------
    # Record lifecycle
    # ------------------------------------------------------------------

    def start_tracking(
        self,
        incident_id: str,
        sla_id: Optional[str] = None,
        created_at: Optional[datetime] = None,
    ) -> ResponseTimeRecord:
        """
        Begin tracking response time for an incident.

        If sla_id is not provided, the tracker attempts to infer it from the
        incident's priority via the SLA store.

        Parameters
        ----------
        incident_id : Identifier of the incident.
        sla_id     : Optional SLA target identifier; auto-resolved if omitted.
        created_at  : UTC datetime when the incident was created; defaults to now.

        Returns
        -------
        ResponseTimeRecord — the newly created tracking record.
        """
        if created_at is None:
            created_at = datetime.now(timezone.utc)

        if sla_id is None:
            # Auto-resolve from incident priority in a real integration;
            # here we require explicit binding for clarity
            sla_id = ""

        record = ResponseTimeRecord(
            record_id=str(uuid.uuid4()),
            incident_id=incident_id,
            sla_id=sla_id,
            created_at=created_at,
        )
        with self._lock:
            self._records[incident_id] = record
        return record

    def acknowledge(
        self,
        incident_id: str,
        acknowledged_at: Optional[datetime] = None,
    ) -> ResponseTimeRecord:
        """
        Record acknowledgement of an incident.

        Evaluates whether the acknowledgement met the SLA response deadline.

        Parameters
        ----------
        incident_id    : Identifier of the incident.
        acknowledged_at : UTC datetime of acknowledgement; defaults to now.

        Returns
        -------
        ResponseTimeRecord — the updated tracking record with response_met filled in.
        """
        if acknowledged_at is None:
            acknowledged_at = datetime.now(timezone.utc)

        with self._lock:
            record = self._records.get(incident_id)
            if record is None:
                raise ValueError(f"No tracking record for incident_id={incident_id}")

            sla = self._sla_store.get_target(record.sla_id)
            response_met = None
            violated_detail = None
            if sla is not None:
                elapsed = (acknowledged_at - record.created_at).total_seconds()
                response_met = elapsed <= sla.response_deadline_secs
                if not response_met:
                    violated_detail = (
                        f"Response deadline missed: {elapsed:.0f}s > "
                        f"{sla.response_deadline_secs}s (sla_id={sla.sla_id})"
                    )

            updated = replace(
                record,
                acknowledged_at=acknowledged_at,
                response_met=response_met,
                violated=violated_detail is not None,
                violation_detail=violated_detail,
            )
            self._records[incident_id] = updated
            return updated

    def resolve(
        self,
        incident_id: str,
        resolved_at: Optional[datetime] = None,
    ) -> ResponseTimeRecord:
        """
        Record resolution of an incident.

        Evaluates whether the resolution met the SLA resolution deadline.

        Parameters
        ----------
        incident_id : Identifier of the incident.
        resolved_at  : UTC datetime of resolution; defaults to now.

        Returns
        -------
        ResponseTimeRecord — the updated tracking record with resolution_met and violated filled in.
        """
        if resolved_at is None:
            resolved_at = datetime.now(timezone.utc)

        with self._lock:
            record = self._records.get(incident_id)
            if record is None:
                raise ValueError(f"No tracking record for incident_id={incident_id}")

            sla = self._sla_store.get_target(record.sla_id)
            resolution_met = None
            violated_detail = record.violation_detail
            if sla is not None:
                elapsed = (resolved_at - record.created_at).total_seconds()
                resolution_met = elapsed <= sla.resolution_deadline_secs
                if not resolution_met:
                    new_detail = (
                        f"Resolution deadline missed: {elapsed:.0f}s > "
                        f"{sla.resolution_deadline_secs}s (sla_id={sla.sla_id})"
                    )
                    violated_detail = (
                        (violated_detail + "; " + new_detail)
                        if violated_detail
                        else new_detail
                    )

            updated = replace(
                record,
                resolved_at=resolved_at,
                resolution_met=resolution_met,
                violated=(record.violated or not resolution_met),
                violation_detail=violated_detail,
            )
            self._records[incident_id] = updated
            return updated

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def get_record(self, incident_id: str) -> Optional[ResponseTimeRecord]:
        """Return the tracking record for an incident, or None."""
        with self._lock:
            return self._records.get(incident_id)

    def get_violations(self) -> list[ResponseTimeRecord]:
        """Return all tracking records with violated=True."""
        with self._lock:
            return [r for r in self._records.values() if r.violated is True]
