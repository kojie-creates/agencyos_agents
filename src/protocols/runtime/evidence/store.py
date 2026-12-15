"""
NormalizedEvent store — WQ-266.

Responsibilities:
- Persist NormalizedEvent records to runtime_state/evidence_store.jsonl
- Attach linked_evidence to the ImmutableEventLog when correlation_id resolves
- Standalone storage when correlation_id is absent or unresolved
- Idempotency: detect and reject duplicate event IDs (WQ-330)

Non-destructive: attachment only supplements existing traces, never modifies them.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Optional

_log = logging.getLogger(__name__)

_DEFAULT_STORE_PATH = (
    Path(__file__).resolve().parents[2]
    / "runtime_state"
    / "evidence_store.jsonl"
)

_lock = threading.Lock()

# WQ-330: thread-safe set of processed event IDs for replay protection.
_processed_event_ids: set[str] = set()
_processed_lock = threading.Lock()


class NormalizedEventStore:
    """
    Append-only store for NormalizedEvent records.

    Constructor-injected dependencies:
      - event_log: ImmutableEventLog — used for linked_evidence attachment
      - causal_trace_resolver: callable(trace_id: str) -> list — resolves trace_ids
      - store_path: Path — JSONL file for standalone evidence records
    """

    def __init__(
        self,
        event_log: Any,
        causal_trace_resolver: Any,
        store_path: Path | None = None,
        certifier: Optional[Any] = None,
    ) -> None:
        self._event_log = event_log
        self._causal_trace_resolver = causal_trace_resolver
        self._store_path: Path = store_path or _DEFAULT_STORE_PATH
        self._certifier = certifier  # EvidenceCertifier | None — WQ-274

    def save(self, event: "NormalizedEvent") -> bool:  # noqa: F821
        """
        Persist event and attach linked_evidence if correlation_id resolves.

        WQ-330: registers event_id in the replay-protection set so that
        subsequent calls with the same event_id are detected as duplicates.

        Returns:
            True  — correlation_id resolved to an existing trace (linked)
            False — standalone storage (no trace found or no correlation_id)
        """
        # WQ-330: register immediately so replay within the same process is caught.
        with _processed_lock:
            _processed_event_ids.add(event.event_id)

        trace_attached = False

        if event.correlation_id:
            trace_attached = self._try_attach(event)

        if not trace_attached:
            self._store_standalone(event)

        return trace_attached

    # ------------------------------------------------------------------
    # WQ-330 — Replay protection
    # ------------------------------------------------------------------

    def is_duplicate(self, event_id: str) -> bool:
        """
        Return True if an event with the given event_id has already been processed.

        Thread-safe. Checks both the in-process set and the durable JSONL store
        so that duplicates are caught regardless of how the event was ingested
        (same process or a restarted process that re-loaded the store).
        """
        # Fast path: in-process set
        with _processed_lock:
            if event_id in _processed_event_ids:
                return True

        # Slow path: check durable store (covers restart scenarios)
        with _lock:
            if not self._store_path.exists():
                return False
            with open(self._store_path, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        if json.loads(line).get("event_id") == event_id:
                            return True
                    except json.JSONDecodeError:
                        continue
        return False

    def get_by_id(self, event_id: str) -> Optional["NormalizedEvent"]:  # noqa: F821
        """
        Return the stored NormalizedEvent with the given event_id, or None.

        Thread-safe.
        """
        with _lock:
            if not self._store_path.exists():
                return None
            from src.protocols.runtime.evidence.schema import NormalizedEvent

            with open(self._store_path, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        if data.get("event_id") == event_id:
                            return NormalizedEvent(**data)
                    except (json.JSONDecodeError, TypeError):
                        continue
        return None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _try_attach(self, event: "NormalizedEvent") -> bool:  # noqa: F821
        """
        Attempt to attach the event as linked_evidence to an existing trace.

        Returns True if the trace was found and the attachment was written.
        """
        try:
            trace_events = self._causal_trace_resolver(event.correlation_id)
        except Exception:
            _log.exception(
                "NormalizedEventStore: resolver raised for correlation_id=%s",
                event.correlation_id,
            )
            return False

        if not trace_events:
            return False

        try:
            self._event_log.append_event(
                trace_id=event.correlation_id,
                turn_number=0,
                sequence=0,
                event_type="linked_evidence",
                payload=event.to_dict(),
                ai_system_id="obexgate",
            )
        except Exception:
            _log.exception(
                "NormalizedEventStore: failed to write linked_evidence for event_id=%s",
                event.event_id,
            )
            # Even if attachment write fails, we resolved the trace.
            # Still return True so that trace_attached reflects resolution,
            # but also persist standalone so the record is not lost.
            self._store_standalone(event)

        return True

    def _store_standalone(self, event: "NormalizedEvent") -> None:  # noqa: F821
        """Append the event record to the standalone JSONL store."""
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            with _lock:
                with open(self._store_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(event.to_dict()) + "\n")
        except Exception:
            _log.exception(
                "NormalizedEventStore: failed to write standalone evidence for event_id=%s",
                event.event_id,
            )
            return

        # WQ-274: certify after durable write (fire-and-forget — never raises).
        if self._certifier is not None:
            self._certifier.certify(event.to_dict(), event.event_id)

    # ------------------------------------------------------------------
    # Read-only queries (WQ-301 auditor access)
    # ------------------------------------------------------------------

    def list_all(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        event_type: Optional[str] = None,
        limit: int = 0,
        offset: int = 0,
    ) -> list["NormalizedEvent"]:  # noqa: F821
        """
        Return all stored events, optionally filtered by time window and type.

        Args:
            start_date: ISO8601 UTC inclusive lower bound on received_at.
            end_date:   ISO8601 UTC inclusive upper bound on received_at.
            event_type: Exact-match filter on event_type field.
            limit:      Max results (0 = unlimited).
            offset:     Skip first N records after filtering.

        Returns:
            List of NormalizedEvent in insertion order, possibly empty.
        """
        events = self._get_all_events()
        filtered = []
        for ev in events:
            if start_date is not None and ev.received_at < start_date:
                continue
            if end_date is not None and ev.received_at > end_date:
                continue
            if event_type is not None and ev.event_type != event_type:
                continue
            filtered.append(ev)

        if offset:
            filtered = filtered[offset:]
        if limit > 0:
            filtered = filtered[:limit]
        return filtered

    def _get_all_events(self) -> list["NormalizedEvent"]:  # noqa: F821
        """
        Reconstruct in-memory list by scanning the JSONL file.

        Reads the entire file on every call — suitable for small to medium
        workloads.  Engineering may substitute a persistent indexed backend
        without changing the interface.
        """
        from src.protocols.runtime.evidence.schema import NormalizedEvent

        if not self._store_path.exists():
            return []
        records: list[NormalizedEvent] = []
        with open(self._store_path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    records.append(NormalizedEvent(**data))
                except (json.JSONDecodeError, TypeError):
                    continue
        return records
