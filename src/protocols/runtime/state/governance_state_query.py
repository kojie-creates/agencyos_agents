"""
GovernanceStateQuery — WQ-374: Unified Governance State Model.

Provides a stable, named public interface for querying governance state at
any point in time.  State is derived entirely from the immutable event log
via EventLogReconstructor — no other data source is consulted.

Design constraints:
  - Read-only facade over EventLogReconstructor.  Does not write to the event
    log or any other store.
  - No import from runtime/snapshot/ (no cross-layer dependency).
  - All output is plain Python dicts/lists via GovernanceStateProjection.to_dict().
  - Thread-safe: reconstruction delegates to EventLogReconstructor which holds
    its own per-read lock.
  - Constructor injection only (no module-level singletons).

Usage::

    from src.protocols.runtime.state import GovernanceStateQuery, ImmutableEventLog

    log = ImmutableEventLog(log_path="runtime_state/event_log.jsonl")
    query = GovernanceStateQuery(event_log=log)

    # Current state
    state = query.current_state()

    # Historical state at a specific timestamp (ISO8601 UTC)
    state = query.state_at("2026-01-15T12:00:00+00:00")

    # Inspect
    print(state.to_dict())
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .event_log_reconstructor import EventLogReconstructor
from .immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# GovernanceStateProjection
# ---------------------------------------------------------------------------


@dataclass
class GovernanceStateProjection:
    """
    A point-in-time projection of governance state derived from the event log.

    All fields are plain Python primitives (str, int, list, dict) — safe for
    json.dumps without a custom encoder.

    Fields:
        decisions         — All governance decision events up to queried_at.
        actions           — All system action events up to queried_at.
        overrides         — All override events up to queried_at.
        system_events     — All system events up to queried_at.
        active_rules      — Latest rule versions derived from action payloads
                            (rule_id -> version).  Represents rules active as of
                            queried_at.
        total_event_count — Number of events included in this projection.
        queried_at        — The point-in-time timestamp for this projection
                            (ISO8601 UTC).  For current_state() this is the
                            wall-clock time at query execution.
        log_path          — Path to the event log that was replayed.
        schema_version    — Schema version of this projection record.
    """

    decisions: List[Dict[str, Any]] = field(default_factory=list)
    actions: List[Dict[str, Any]] = field(default_factory=list)
    overrides: List[Dict[str, Any]] = field(default_factory=list)
    system_events: List[Dict[str, Any]] = field(default_factory=list)
    active_rules: Dict[str, str] = field(default_factory=dict)
    total_event_count: int = 0
    queried_at: str = ""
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
            "queried_at": self.queried_at,
            "log_path": self.log_path,
            "schema_version": self.schema_version,
        }


# ---------------------------------------------------------------------------
# GovernanceStateQuery
# ---------------------------------------------------------------------------


class GovernanceStateQuery:
    """
    Unified queryable governance state model — WQ-374.

    A read-only facade over EventLogReconstructor that exposes a stable named
    interface for current and historical governance state queries.

    The system of record is the ImmutableEventLog.  State is derived by
    replaying the log up to the requested timestamp — no other store is
    consulted.

    Constructor args:
        event_log: An instance of ``ImmutableEventLog``.  Must not be None.

    Raises:
        ValueError: If event_log is None.
    """

    #: Explicit declaration: this class is read-only.
    READ_ONLY: bool = True

    def __init__(self, event_log: ImmutableEventLog) -> None:
        if event_log is None:
            raise ValueError("event_log must not be None")
        self._reconstructor = EventLogReconstructor(event_log=event_log)

    # -----------------------------------------------------------------------
    # Public query API
    # -----------------------------------------------------------------------

    def current_state(self) -> GovernanceStateProjection:
        """
        Return the current governance state derived from all events in the log.

        ``queried_at`` is set to the wall-clock UTC timestamp at the moment
        this method is called.  All events in the log are included.

        Returns:
            GovernanceStateProjection representing full system state as of now.
        """
        queried_at = datetime.now(timezone.utc).isoformat()
        derived = self._reconstructor.derive_system_state()
        return self._to_projection(derived, queried_at=queried_at)

    def state_at(self, timestamp: str) -> GovernanceStateProjection:
        """
        Return governance state as it was at the given point in time.

        Only events whose ``timestamp`` field is less than or equal to
        ``timestamp`` are included in the projection.  This provides a
        deterministic, consistent view of governance state at time T.

        Args:
            timestamp: ISO8601 UTC string (e.g. "2026-01-15T12:00:00+00:00").
                       Must not be None or empty.

        Returns:
            GovernanceStateProjection containing only events up to timestamp.

        Raises:
            ValueError: If timestamp is None or empty.
        """
        if not timestamp:
            raise ValueError("timestamp must be a non-empty ISO8601 UTC string")

        derived = self._reconstructor.derive_system_state(end_date=timestamp)
        return self._to_projection(derived, queried_at=timestamp)

    def decisions_at(self, timestamp: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Return only governance decisions up to the given timestamp.

        Convenience method for callers that need decision history without the
        full state projection overhead.

        Args:
            timestamp: Optional ISO8601 UTC upper bound.  None means all decisions.

        Returns:
            List of decision event dicts, ordered by timestamp.
        """
        derived = self._reconstructor.derive_system_state(end_date=timestamp)
        return list(derived.decisions)

    def overrides_at(self, timestamp: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Return only override events up to the given timestamp.

        Args:
            timestamp: Optional ISO8601 UTC upper bound.  None means all overrides.

        Returns:
            List of override event dicts, ordered by timestamp.
        """
        derived = self._reconstructor.derive_system_state(end_date=timestamp)
        return list(derived.overrides)

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    @staticmethod
    def _to_projection(derived: Any, queried_at: str) -> GovernanceStateProjection:
        """
        Convert a DerivedSystemState into a GovernanceStateProjection.

        The projection carries the same data but adds ``queried_at`` so
        callers know exactly which point-in-time the projection represents.
        """
        return GovernanceStateProjection(
            decisions=list(derived.decisions),
            actions=list(derived.actions),
            overrides=list(derived.overrides),
            system_events=list(derived.system_events),
            active_rules=dict(derived.active_rules),
            total_event_count=derived.total_event_count,
            queried_at=queried_at,
            log_path=derived.log_path,
            schema_version="1.0",
        )
