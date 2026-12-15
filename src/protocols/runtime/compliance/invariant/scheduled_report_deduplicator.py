"""
Scheduled Report Deduplicator — WQ-UNI-223
==========================================
Governed artifact — do not modify without architectural review.

Authority: context/wq/WQ-UNI-223_structural_design.md §5

Responsibility (contract §5):
  Coordinate with WQ-UNI-222 scheduled reporting to prevent duplicate
  notifications while preserving complete audit records.

Deduplication rule (contract §5.2):
  When WQ-UNI-222 generates a scheduled report, it queries the report
  event log for any report_immediately_triggered events within the same
  window. Violations already reported immediately are marked as "already-reported"
  in the scheduled report summary rather than re-transmitting detail.

Key principle (contract §5.3):
  Deduplication is a NOTIFICATION deduplication, not an EVENT deduplication:
    - The triggered report record is ALWAYS created and audited
    - The scheduled report record is ALWAYS created and audited
    - Both appear in the ImmutableEventLog
    - No violation record is ever deleted or modified

Deduplication key (contract §5.1):
  SHA256(event_id + ":" + violation_id) — stable across report types.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from src.protocols.runtime.compliance.invariant.immediate_report_generator import (
    compute_deduplication_key,
)


# ---------------------------------------------------------------------------
# Deduplication record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DeduplicationRecord:
    """
    Record of a violation that was already reported via an immediate triggered report.

    Returned by check_deduplication() for use by WQ-UNI-222 scheduled reports.
    """

    violation_id: str
    event_id: str
    immediate_report_id: str
    immediate_report_triggered_at: str  # ISO8601 UTC
    deduplication_key: str  # SHA256(event_id + ":" + violation_id)


# ---------------------------------------------------------------------------
# ScheduledReportDeduplicator
# ---------------------------------------------------------------------------


class ScheduledReportDeduplicator:
    """
    Coordinates deduplication between immediate triggered reports and
    WQ-UNI-222 scheduled reports.

    Per WQ-UNI-223 §5.2, the deduplication rule is:
      FOR each violation_id IN scheduled_report.window_violations:
          triggered_match = query_event_log(
              event_type="report_immediately_triggered",
              violation_id=violation_id
          )
          IF triggered_match EXISTS:
              mark_in_scheduled_report(
                  violation_id=violation_id,
                  immediate_report_id=triggered_match.report_id,
                  immediate_report_triggered_at=triggered_match.triggered_at
              )
              # Do NOT include duplicate violation detail in scheduled report body
              # The scheduled report SUMMARY still notes: "N violations also received immediate reports"

    This class provides the query interface used by WQ-UNI-222 to check
    whether violations in a scheduled report window were already reported
    via an immediate triggered report.
    """

    def __init__(
        self,
        query_event_log_fn,  # Callable[[str, Optional[str]], List[Dict]]
        # query_event_log_fn(event_type, violation_id=None) -> List of event records
    ) -> None:
        """
        Initialize with an event log query function.

        Parameters
        ----------
        query_event_log_fn:
            A callable that queries the ImmutableEventLog.
            Signature: (event_type: str, violation_id: Optional[str] = None) -> List[Dict]
            The returned dicts must have keys: event_id, violation_id, report_id,
            triggered_at, payload.
        """
        self._query_event_log = query_event_log_fn

    def check_deduplication(
        self,
        violation_ids: List[str],
        window_start: Optional[str] = None,
        window_end: Optional[str] = None,
    ) -> Dict[str, Optional[DeduplicationRecord]]:
        """
        Check which violations in a scheduled report window were already
        reported via an immediate triggered report.

        Parameters
        ----------
        violation_ids:
            List of violation IDs in the scheduled report window.
        window_start:
            ISO8601 UTC start of the scheduled report window.
            Optional; if None, checks all historical triggered reports.
        window_end:
            ISO8601 UTC end of the scheduled report window.
            Optional; if None, uses current time.

        Returns
        -------
        Dict[str, Optional[DeduplicationRecord]]
            Mapping from violation_id to DeduplicationRecord if the violation
            was already reported immediately, or None if it was not.

        The caller (WQ-UNI-222) uses this to:
            1. Mark "already-reported" violations in the scheduled report summary
            2. Omit duplicate violation detail from the scheduled report body
            3. Include a reference to the immediate report ID and timestamp
        """
        results: Dict[str, Optional[DeduplicationRecord]] = {}

        for violation_id in violation_ids:
            # Query for report_immediately_triggered events with this violation_id
            events = self._query_event_log(
                event_type="report_immediately_triggered",
                violation_id=violation_id,
                window_start=window_start,
                window_end=window_end,
            )

            if not events:
                results[violation_id] = None
                continue

            # Take the most recent triggered report for this violation
            most_recent = max(
                events,
                key=lambda e: e.get("timestamp", ""),
            )

            payload = most_recent.get("payload", {})
            event_id = most_recent.get("event_id", "")
            report_id = payload.get("report_id", "")
            triggered_at = payload.get("triggered_at", most_recent.get("timestamp", ""))

            # Compute the deduplication key to verify stability
            computed_key = compute_deduplication_key(event_id, violation_id)

            results[violation_id] = DeduplicationRecord(
                violation_id=violation_id,
                event_id=event_id,
                immediate_report_id=report_id,
                immediate_report_triggered_at=triggered_at,
                deduplication_key=computed_key,
            )

        return results

    def mark_violations_as_already_reported(
        self,
        violation_ids: List[str],
        window_start: Optional[str] = None,
        window_end: Optional[str] = None,
    ) -> Tuple[List[str], List[Optional[DeduplicationRecord]]]:
        """
        Return the list of violation IDs that were already reported immediately
        and their deduplication records.

        Convenience method for WQ-UNI-222 to get both the list of already-reported
        violations and their deduplication records in one call.

        Returns
        -------
        Tuple[List[str], List[Optional[DeduplicationRecord]]]
            (already_reported_ids, deduplication_records)
            The two lists are parallel: deduplication_records[i] corresponds to
            already_reported_ids[i].
        """
        records = self.check_deduplication(violation_ids, window_start, window_end)
        already_reported_ids: List[str] = []
        deduplication_records: List[Optional[DeduplicationRecord]] = []

        for vid, record in records.items():
            if record is not None:
                already_reported_ids.append(vid)
                deduplication_records.append(record)

        return already_reported_ids, deduplication_records

    def get_scheduled_report_summary_annotation(
        self,
        total_violations: int,
        already_reported_count: int,
        already_reported_records: List[DeduplicationRecord],
    ) -> str:
        """
        Generate the summary annotation for a scheduled report noting
        how many violations also received immediate reports.

        Per WQ-UNI-223 §5.2:
          "The scheduled report SUMMARY still notes: 'N violations also received
          immediate reports'"

        Parameters
        ----------
        total_violations:
            Total number of violations in the scheduled report window.
        already_reported_count:
            Number of violations that were already reported via immediate report.
        already_reported_records:
            The deduplication records for the already-reported violations.

        Returns
        -------
        str
            Summary annotation string for the scheduled report.
        """
        if already_reported_count == 0:
            return (
                f"All {total_violations} violations in this scheduled report window "
                f"are new and have not received immediate triggered reports."
            )

        if already_reported_count == total_violations:
            return (
                f"All {total_violations} violations in this scheduled report window "
                f"already received immediate triggered reports. "
                f"See individual violation references below."
            )

        return (
            f"{already_reported_count} of {total_violations} violations in this "
            f"scheduled report window also received immediate triggered reports. "
            f"See immediate report IDs: {self._format_report_ids(already_reported_records)}"
        )

    @staticmethod
    def _format_report_ids(records: List[DeduplicationRecord]) -> str:
        """Format a list of deduplication records as a comma-separated string."""
        if not records:
            return ""
        return ", ".join(r.immediate_report_id for r in records)


# ---------------------------------------------------------------------------
# Query helper adapter for ImmutableEventLog
# ---------------------------------------------------------------------------


class ImmutableEventLogDeduplicationAdapter:
    """
    Adapter that bridges the ScheduledReportDeduplicator's query function interface
    to the ImmutableEventLog's actual API.

    This allows the deduplicator to work with the ImmutableEventLog without
    needing to know its internal API details.
    """

    def __init__(self, event_log) -> None:
        """
        Initialize with an ImmutableEventLog instance.

        Parameters
        ----------
        event_log:
            An ImmutableEventLog instance.
        """
        self._event_log = event_log

    def query(
        self,
        event_type: str,
        violation_id: Optional[str] = None,
        window_start: Optional[str] = None,
        window_end: Optional[str] = None,
    ) -> List[Dict]:
        """
        Query the ImmutableEventLog for events matching the given criteria.

        Parameters
        ----------
        event_type:
            The event type to query for.
        violation_id:
            Optional violation ID to filter by (from payload.violation_ref).
        window_start:
            Optional ISO8601 UTC start of the time window.
        window_end:
            Optional ISO8601 UTC end of the time window.

        Returns
        -------
        List[Dict]
            List of event records matching the query.
        """
        # Get all events of the specified type within the window
        events = self._event_log.get_events(
            start_date=window_start,
            end_date=window_end,
        )

        # Filter by event_type
        filtered = [e for e in events if e.event_type == event_type]

        # Filter by violation_id if provided
        if violation_id is not None:
            filtered = [
                e for e in filtered
                if e.payload.get("violation_ref") == violation_id
                or e.payload.get("violation_id") == violation_id
            ]

        # Convert to dict format expected by ScheduledReportDeduplicator
        return [
            {
                "event_id": e.event_id,
                "event_type": e.event_type,
                "trace_id": e.trace_id,
                "timestamp": e.timestamp,
                "payload": e.payload,
            }
            for e in filtered
        ]


__all__ = [
    "DeduplicationRecord",
    "ScheduledReportDeduplicator",
    "ImmutableEventLogDeduplicationAdapter",
    "compute_deduplication_key",
]
