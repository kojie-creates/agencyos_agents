"""
Boundary enforcement reporter — WQ-268.

Reads boundary_check events from an ImmutableEventLog and groups
them by decision_id, returning a summary per decision.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from src.protocols.runtime.boundary.schema import BoundaryCheckRecord, BoundaryVerdict
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

_log = logging.getLogger(__name__)

_EVENT_TYPE = "boundary_check"


@dataclass(frozen=True)
class BoundaryDecisionSummary:
    """
    Aggregated boundary enforcement summary for a single decision_id.

    Fields:
        decision_id:      str
        total_checks:     int           — total boundary checks recorded
        enforced_count:   int
        violated_count:   int
        not_applicable_count: int
        overall_verdict:  str           — "enforced" | "violated" | "not_applicable" | "unknown"
        checks:           list[BoundaryCheckRecord]  — all checks, ordered by checked_at
    """

    decision_id: str
    total_checks: int
    enforced_count: int
    violated_count: int
    not_applicable_count: int
    overall_verdict: str
    checks: tuple  # tuple of BoundaryCheckRecord (frozen)


class BoundaryReporter:
    """
    Reads boundary_check events from an ImmutableEventLog and produces
    per-decision summaries.

    Constructor injection: caller supplies the event log instance.
    """

    def __init__(self, event_log: ImmutableEventLog) -> None:
        self._event_log = event_log

    def _parse_record(self, payload: dict, event_timestamp: str) -> BoundaryCheckRecord | None:
        """Convert a raw boundary_check event payload into a BoundaryCheckRecord."""
        try:
            verdict_raw = payload.get("verdict", "")
            verdict = BoundaryVerdict(verdict_raw)
            checked_at_raw = payload.get("checked_at", event_timestamp)
            checked_at = datetime.fromisoformat(checked_at_raw)
            return BoundaryCheckRecord(
                decision_id=str(payload["decision_id"]),
                boundary_type=str(payload["boundary_type"]),
                verdict=verdict,
                detail=payload.get("detail"),
                checked_at=checked_at,
            )
        except Exception:
            _log.exception("BoundaryReporter: failed to parse boundary_check payload: %r", payload)
            return None

    def get_summary(self, decision_id: str) -> BoundaryDecisionSummary:
        """
        Return an aggregated boundary enforcement summary for decision_id.

        Reads all boundary_check events with matching decision_id from the log.
        If no checks exist, returns a summary with total_checks=0 and
        overall_verdict="unknown".

        Args:
            decision_id: The decision identifier to look up.

        Returns:
            BoundaryDecisionSummary
        """
        try:
            events = self._event_log.get_events(trace_id=decision_id)
        except Exception:
            _log.exception(
                "BoundaryReporter: failed to read events for decision_id=%r", decision_id
            )
            events = []

        boundary_events = [e for e in events if e.event_type == _EVENT_TYPE]
        records: list[BoundaryCheckRecord] = []
        for ev in boundary_events:
            rec = self._parse_record(ev.payload, ev.timestamp)
            if rec is not None:
                records.append(rec)

        records.sort(key=lambda r: r.checked_at)

        enforced = sum(1 for r in records if r.verdict == BoundaryVerdict.enforced)
        violated = sum(1 for r in records if r.verdict == BoundaryVerdict.violated)
        not_applicable = sum(1 for r in records if r.verdict == BoundaryVerdict.not_applicable)

        if len(records) == 0:
            overall = "unknown"
        elif violated > 0:
            overall = BoundaryVerdict.violated.value
        elif enforced > 0:
            overall = BoundaryVerdict.enforced.value
        else:
            overall = BoundaryVerdict.not_applicable.value

        return BoundaryDecisionSummary(
            decision_id=decision_id,
            total_checks=len(records),
            enforced_count=enforced,
            violated_count=violated,
            not_applicable_count=not_applicable,
            overall_verdict=overall,
            checks=tuple(records),
        )

    def get_all_decision_ids(self) -> list[str]:
        """
        Return a list of distinct decision_ids that have boundary_check events.
        """
        try:
            all_events = self._event_log.get_events()
        except Exception:
            _log.exception("BoundaryReporter: failed to read all events")
            return []

        seen: set[str] = set()
        result: list[str] = []
        for ev in all_events:
            if ev.event_type == _EVENT_TYPE:
                did = ev.payload.get("decision_id", "")
                if did and did not in seen:
                    seen.add(did)
                    result.append(did)
        return result
