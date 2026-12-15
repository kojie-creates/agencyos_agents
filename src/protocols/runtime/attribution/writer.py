"""
AttributionWriter — WQ-269.

Writes actor_attribution events to the ImmutableEventLog.
Constructor-injected log; fire-and-forget on all writes.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.attribution.schema import ActorAttribution, AttributionRecord
from src.protocols.runtime.compliance.audit_markers import must_emit
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

logger = logging.getLogger(__name__)

_EVENT_TYPE = "actor_attribution"


class AttributionWriter:
    """
    Writes AttributionRecord instances to an ImmutableEventLog as
    actor_attribution events.

    All exceptions during writes are caught and logged — never re-raised.
    This follows the fire-and-forget pattern used throughout the trace layer.

    Usage:
        log = ImmutableEventLog(path)
        writer = AttributionWriter(event_log=log)
        writer.write(record)
    """

    def __init__(self, event_log: ImmutableEventLog) -> None:
        self._log = event_log

    @must_emit("actor_attribution")
    def write(self, record: AttributionRecord) -> Optional[str]:
        """
        Append an AttributionRecord to the event log.

        Returns the event_id on success, or None on failure.
        All exceptions are caught and logged — never re-raised.

        The payload stored in the log matches AttributionRecord.to_dict():
            decision_id, actors (list of actor dicts), recorded_at
        """
        try:
            payload = record.to_dict()
            event_id = self._log.append_event(
                trace_id=record.decision_id,
                turn_number=0,
                sequence=0,
                event_type=_EVENT_TYPE,
                payload=payload,
                region="global",
                jurisdiction="internal",
                ai_system_id="obexgate",
            )
            return event_id
        except Exception as exc:
            logger.warning(
                "AttributionWriter.write failed for decision_id=%r: %s",
                record.decision_id,
                exc,
            )
            return None

    def write_actors(
        self,
        decision_id: str,
        actors: list[ActorAttribution],
        recorded_at: Optional[datetime] = None,
    ) -> Optional[str]:
        """
        Convenience method: construct an AttributionRecord and write it.

        Returns the event_id on success, or None on failure.
        """
        try:
            record = AttributionRecord.create(
                decision_id=decision_id,
                actors=actors,
                recorded_at=recorded_at,
            )
            return self.write(record)
        except Exception as exc:
            logger.warning(
                "AttributionWriter.write_actors failed for decision_id=%r: %s",
                decision_id,
                exc,
            )
            return None

    def get_attribution(self, decision_id: str) -> Optional[AttributionRecord]:
        """
        Retrieve the most recent AttributionRecord for a decision_id.

        Returns None if no attribution event exists for this decision_id.
        All exceptions are caught and logged — never re-raised.
        """
        try:
            events = self._log.get_events(trace_id=decision_id)
            attribution_events = [
                e for e in events if e.event_type == _EVENT_TYPE
            ]
            if not attribution_events:
                return None
            # Most recent by timestamp
            latest = max(attribution_events, key=lambda e: e.timestamp)
            return AttributionRecord.from_dict(latest.payload)
        except Exception as exc:
            logger.warning(
                "AttributionWriter.get_attribution failed for decision_id=%r: %s",
                decision_id,
                exc,
            )
            return None
