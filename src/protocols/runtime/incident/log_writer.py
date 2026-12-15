"""
Governance incident log writer — WQ-275.

Writes governance_incident events to the persistent ImmutableEventLog.
The log is fully injected; no storage path is hardcoded here.

Usage
-----
    from src.protocols.runtime.state.causal_trace_log import ImmutableEventLog  # or your log impl
    from src.protocols.runtime.incident.log_writer import IncidentLogWriter

    writer = IncidentLogWriter(log=my_log)
    writer.write_opened(incident)
    writer.write_resolved(resolved_incident)
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from typing import Protocol

from src.protocols.runtime.compliance.audit_markers import must_emit


# ---------------------------------------------------------------------------
# ImmutableEventLog protocol — matches the append_trace_events surface
# ---------------------------------------------------------------------------


class ImmutableEventLog(Protocol):
    """
    Minimal protocol for an append-only event log.

    Matches the structural shape of runtime.state.causal_trace_log so that
    the real log can be injected directly without an adapter.
    """

    def append_trace_events(self, events: list[dict]) -> None:
        """Append one or more event dicts to the persistent log."""
        ...


# ---------------------------------------------------------------------------
# Log writer
# ---------------------------------------------------------------------------

_EVENT_TYPE = "governance_incident"


class IncidentLogWriter:
    """
    Writes governance_incident lifecycle events to an ImmutableEventLog.

    Two lifecycle states are supported:
        opened   — incident was just classified and is unresolved.
        resolved — incident was resolved; resolved_at and resolution_note are set.

    All events use event_type="governance_incident" so they are query-distinct
    from causal trace events while remaining in the same audit trail.

    Args:
        log: An ImmutableEventLog implementation (injected; no default).
    """

    def __init__(self, log: ImmutableEventLog) -> None:
        self._log = log

    @must_emit("governance_incident")
    def write_opened(self, incident) -> None:
        """
        Record the opening of a governance incident.

        Args:
            incident: An IncidentRecord in the open state (resolved_at=None).
        """
        self._log.append_trace_events([self._to_event(incident, lifecycle="opened")])

    @must_emit("governance_incident")
    def write_resolved(self, incident) -> None:
        """
        Record the resolution of a governance incident.

        Args:
            incident: An IncidentRecord with resolved_at and resolution_note populated.
        """
        self._log.append_trace_events([self._to_event(incident, lifecycle="resolved")])

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_event(incident, lifecycle: str) -> dict:
        """
        Serialise an IncidentRecord into a loggable event dict.

        The resulting dict is shaped to be compatible with the causal trace log
        schema while carrying the full incident payload in output_state.
        """
        now = datetime.now(timezone.utc).isoformat()
        return {
            "trace_id": f"incident_{incident.incident_id}",
            "turn_number": 0,
            "sequence": 1,
            "timestamp": now,
            "event_type": _EVENT_TYPE,
            "actor": "IncidentLogWriter",
            "input_state": {
                "rule_id": incident.rule_id,
                "decision_id": incident.decision_id,
            },
            "output_state": {
                "incident_id": incident.incident_id,
                "severity": incident.severity.value,
                "escalation_action": incident.escalation_action.value,
                "detail": incident.detail,
                "created_at": incident.created_at.isoformat(),
                "resolved_at": (
                    incident.resolved_at.isoformat()
                    if incident.resolved_at is not None
                    else None
                ),
                "resolution_note": incident.resolution_note,
                "lifecycle": lifecycle,
            },
            "verdict": "pass" if lifecycle == "resolved" else "block",
            "cause": None if lifecycle == "resolved" else "governance_violation",
            "rule_version_id": None,
        }
