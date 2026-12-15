"""
WQ-379 — SLA Violation Escalator.

Implements the runtime.incident.escalator.Notifier protocol.
Receives incidents that have been classified as SLA violations
and dispatches escalation notifications.

Usage
-----
    from src.protocols.runtime.incident.escalator import IncidentEscalator
    from src.protocols.runtime.oncalls.escalation import SLAViolationEscalator

    sla_escalator = SLAViolationEscalator(
        tracker=tracker,
        sla_store=sla_store,
        on_violation=lambda msg: send_alert(msg),
    )
    escalator = IncidentEscalator(notifier=sla_escalator)
    escalator.escalate(incident)   # dispatches to on_violation callback

Design constraints:
  - Implements runtime.incident.escalator.Notifier protocol exactly.
  - Does not raise on notifier failure — errors are logged internally.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional

from src.protocols.runtime.incident.schema import IncidentRecord
from src.protocols.runtime.oncalls.schema import ResponseTimeRecord, SLATargetStore
from src.protocols.runtime.oncalls.tracker import ResponseTracker

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# SLA Violation Escalator
# ---------------------------------------------------------------------------


class SLAViolationEscalator:
    """
    Notifier implementation that evaluates SLA violations on escalation.

    When an incident arrives via send(), this class:
      1. Looks up the ResponseTimeRecord for the incident.
      2. Checks whether any SLA deadline was missed.
      3. If violated, calls the on_violation callback with a description.
      4. If not violated, calls the on_ack callback (for informational acknowledgement).

    Parameters
    ----------
    tracker    : ResponseTracker instance.
    sla_store  : SLATargetStore instance.
    on_violation : Callable[[str], None] — called with a violation message on SLA miss.
    on_ack     : Callable[[str], None] — called with an informational message on SLA met.
    """

    def __init__(
        self,
        tracker: ResponseTracker,
        sla_store: SLATargetStore,
        on_violation: Callable[[str], None],
        on_ack: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._tracker = tracker
        self._sla_store = sla_store
        self._on_violation = on_violation
        self._on_ack = on_ack

    def send(self, incident: IncidentRecord) -> None:
        """
        Evaluate an incident for SLA violation and dispatch notifications.

        Implements the Notifier protocol.

        Parameters
        ----------
        incident : IncidentRecord — the classified governance incident.
        """
        try:
            self._evaluate_and_dispatch(incident)
        except Exception as exc:
            # Never let a notifier error break escalation dispatch
            logger.error(
                "SLAViolationEscalator.send failed for incident_id=%s: %s",
                incident.incident_id,
                exc,
            )

    def _evaluate_and_dispatch(self, incident: IncidentRecord) -> None:
        """Internal dispatch logic."""
        record = self._tracker.get_record(incident.incident_id)
        if record is None:
            # No tracking record — treat as informational only
            if self._on_ack:
                self._on_ack(
                    f"Incident {incident.incident_id} has no SLA tracking record; "
                    "skipping SLA evaluation."
                )
            return

        violated = record.violated
        if violated:
            msg = self._build_violation_message(incident, record)
            self._on_violation(msg)
        elif self._on_ack:
            self._on_ack(
                f"SLA met for incident {incident.incident_id} "
                f"(response_met={record.response_met}, "
                f"resolution_met={record.resolution_met})."
            )

    def _build_violation_message(
        self,
        incident: IncidentRecord,
        record: ResponseTimeRecord,
    ) -> str:
        """Build a human-readable violation message."""
        sla = self._sla_store.get_target(record.sla_id)
        priority_label = sla.priority.value if sla else "unknown"
        detail = record.violation_detail or "unknown violation"
        return (
            f"SLA VIOLATION — Incident {incident.incident_id} "
            f"(severity={incident.severity.value}, priority={priority_label}): "
            f"{detail}. "
            f"Rule={incident.rule_id}, Decision={incident.decision_id}."
        )
