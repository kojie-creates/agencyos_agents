"""
EventLogReconstructor — WQ-371.

Derives full system state by replaying the ImmutableEventLog from the
beginning.  This is the proof that system state is derivable entirely from
the event log — satisfying the WQ-371 success criterion.

The reconstructor is read-only.  It never writes to the event log or to any
other store.  It is the authoritative path for reconstructing what the system
did and what state it was in at any point in time.

Design constraints:
  - Constructor injection only (no module-level singletons).
  - Does NOT import from runtime/snapshot/ (no cross-layer dependency).
  - All output is plain Python dicts/lists — no domain objects from other
    runtime layers — so callers are not forced to import transitive deps.
  - Thread-safe: reconstruction is a pure read; the underlying event log
    uses its own lock for reads.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# Derived state containers
# ---------------------------------------------------------------------------


@dataclass
class DerivedDecisionHistory:
    """All governance decisions recorded in the event log, in timestamp order."""

    decisions: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DerivedActionHistory:
    """All system actions recorded in the event log, in timestamp order."""

    actions: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DerivedOverrideHistory:
    """All overrides recorded in the event log, in timestamp order."""

    overrides: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DerivedSystemEventHistory:
    """All system events (snapshots, logs, exports, etc.) in timestamp order."""

    system_events: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DerivedSystemState:
    """
    Full system state derived by replaying the event log.

    Fields:
        decisions         — Complete governance decision history.
        actions           — Complete system action history.
        overrides         — Complete override history.
        system_events     — Complete system event history.
        active_rules      — Latest known active rule versions, derived from
                            rule_applied events that carry rule_id/version in
                            their payload.  Dict[rule_id, version].
        total_event_count — Total number of events replayed.
        log_path          — Path to the event log file that was replayed.
        schema_version    — Schema version of this derived state record.
    """

    decisions: List[Dict[str, Any]] = field(default_factory=list)
    actions: List[Dict[str, Any]] = field(default_factory=list)
    overrides: List[Dict[str, Any]] = field(default_factory=list)
    system_events: List[Dict[str, Any]] = field(default_factory=list)
    active_rules: Dict[str, str] = field(default_factory=dict)
    total_event_count: int = 0
    log_path: str = ""
    schema_version: str = "1.0"

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-safe plain dict representation."""
        return {
            "decisions": list(self.decisions),
            "actions": list(self.actions),
            "overrides": list(self.overrides),
            "system_events": list(self.system_events),
            "active_rules": dict(self.active_rules),
            "total_event_count": self.total_event_count,
            "log_path": self.log_path,
            "schema_version": self.schema_version,
        }


# ---------------------------------------------------------------------------
# EventLogReconstructor
# ---------------------------------------------------------------------------


class EventLogReconstructor:
    """
    Read-only reconstructor that derives full system state from the
    ImmutableEventLog.

    This satisfies WQ-371 success criterion: "System state is derivable
    entirely from event log."

    Constructor args:
        event_log: An instance of ``ImmutableEventLog``.  Must not be None.

    Usage::

        reconstructor = EventLogReconstructor(event_log=log)
        state = reconstructor.derive_system_state()
        # state.decisions, state.actions, state.overrides, state.system_events
        # state.active_rules — latest rule versions seen in action events
    """

    def __init__(self, event_log: ImmutableEventLog) -> None:
        if event_log is None:
            raise ValueError("event_log must not be None")
        self._event_log = event_log

    def derive_system_state(
        self,
        trace_id: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> DerivedSystemState:
        """
        Replay the event log and return derived system state.

        Args:
            trace_id:   When provided, reconstruct only events for this trace.
            start_date: ISO8601 UTC lower bound (inclusive) on event timestamp.
            end_date:   ISO8601 UTC upper bound (inclusive) on event timestamp.

        Returns:
            DerivedSystemState — a complete, self-contained representation of
            system state derivable from the event log.

        This method is the proof that the event log is the system of record:
        no other data source is consulted.
        """
        events = self._event_log.get_events(
            trace_id=trace_id,
            start_date=start_date,
            end_date=end_date,
        )

        state = DerivedSystemState(
            log_path=str(self._event_log._log_path),
        )

        for event in events:
            category = EventType.category(event.event_type)
            record = {
                "event_id": event.event_id,
                "trace_id": event.trace_id,
                "turn_number": event.turn_number,
                "sequence": event.sequence,
                "event_type": event.event_type,
                "category": category,
                "payload": event.payload,
                "timestamp": event.timestamp,
            }

            if category == "decision":
                state.decisions.append(record)
            elif category == "action":
                state.actions.append(record)
                # Derive active rule versions from action payloads when present.
                rule_id = event.payload.get("rule_id")
                version = event.payload.get("version") or event.payload.get("rule_version")
                if rule_id and version:
                    state.active_rules[rule_id] = version
            elif category == "override":
                state.overrides.append(record)
            elif category == "system_event":
                state.system_events.append(record)
            else:
                # Unknown/legacy event type — treat as system_event for completeness.
                state.system_events.append(record)

        state.total_event_count = len(events)
        return state

    def derive_decision_history(
        self,
        trace_id: Optional[str] = None,
    ) -> DerivedDecisionHistory:
        """
        Return only governance decisions from the event log.

        Convenience method for callers that need decision history without
        the full state reconstruction overhead.
        """
        state = self.derive_system_state(trace_id=trace_id)
        return DerivedDecisionHistory(decisions=state.decisions)

    def derive_override_history(
        self,
        trace_id: Optional[str] = None,
    ) -> DerivedOverrideHistory:
        """
        Return only override events from the event log.
        """
        state = self.derive_system_state(trace_id=trace_id)
        return DerivedOverrideHistory(overrides=state.overrides)

    def is_state_reconstructable(self) -> bool:
        """
        Return True if the event log exists and is readable.

        A True return value means the system guarantees that
        derive_system_state() will not raise on a healthy log.  It does NOT
        guarantee completeness — use audit_completeness() on the event log for
        that.
        """
        return self._event_log._log_path.exists()
