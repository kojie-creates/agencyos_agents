"""
WQ-285 — Post-Execution Enforcement Verification Layer.

VerificationCollector — captures downstream confirmation signals, resolves
decision_id to trace_id/turn_number via ImmutableEventLog, determines
verification_status, writes execution_outcome event to the event log
(fire-and-forget), stores the record, and optionally fires a state_snapshot
event for enrichment.

Hard constraints (must not be violated by Engineering):
  1. verification_status must always be set; never left None.
  2. Audit log writes are fire-and-forget — exceptions caught and swallowed;
     must not block enforcement.
  3. Do not implement a polling loop or attempt to control external systems.
  4. Caller is responsible for signal ingestion; this module only processes
     signals passed to verify().
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from .outcome_store import OutcomeStore
from .verification_schema import ExecutionOutcomeRecord, VerificationStatus


class VerificationCollector:
    """
    Processes downstream confirmation signals for governance decisions.

    Constructor args:
        event_log:       An instance of
                         ``runtime.state.immutable_event_log.ImmutableEventLog``.
                         Used to:
                         (a) resolve decision_id -> trace_id/turn_number by
                             querying governance_decision events;
                         (b) append the execution_outcome event;
                         (c) append the state_snapshot event.
                         Must not be None.
        outcome_store:   An instance of ``OutcomeStore``.
                         Used to persist ExecutionOutcomeRecord instances.
                         Must not be None.
        snapshot_capturer: Optional.  When provided, must expose
                         ``capture(kind, decision_id, extra_metadata)`` returning
                         a ``SystemStateSnapshot``.  When provided, a
                         state_snapshot event is emitted after the execution_outcome
                         event.  When None, no state_snapshot event is emitted.

    Usage::

        collector = VerificationCollector(
            event_log=event_log,
            outcome_store=OutcomeStore(),
            snapshot_capturer=None,  # or a SnapshotCapturer instance
        )
        record = collector.verify(
            decision_id="gdec_1_1",
            expected_action="allow",
            confirmation_signal="allowed",
        )
    """

    def __init__(
        self,
        event_log: Any,
        outcome_store: OutcomeStore,
        snapshot_capturer: Optional[Any] = None,
    ) -> None:
        self._event_log = event_log
        self._outcome_store = outcome_store
        self._snapshot_capturer = snapshot_capturer

    # -----------------------------------------------------------------------
    # decision_id resolution
    # -----------------------------------------------------------------------

    def _resolve_trace_id(self, decision_id: str) -> tuple[str, int] | tuple[None, None]:
        """
        Query the event log for a governance_decision event matching decision_id
        and return its (trace_id, turn_number).

        Returns (None, None) when no matching event is found.
        This is a read-only query — no events are written.
        """
        events = self._event_log.get_events()
        for event in events:
            if event.event_type == "governance_decision":
                payload = event.payload
                if payload.get("decision_id") == decision_id:
                    return payload.get("trace_id"), payload.get("turn_number")
        return None, None

    # -----------------------------------------------------------------------
    # Status resolution
    # -----------------------------------------------------------------------

    def _resolve_status(
        self,
        expected_action: str,
        confirmation_signal: str | None,
    ) -> VerificationStatus:
        """
        Resolve the verification status given the expected governance action
        and the actual confirmation signal received from downstream.

        Rules:
          - confirmation_signal is None or empty string  ->  unknown
          - confirmation_signal equals expected_action   ->  confirmed
          - confirmation_signal differs                   ->  mismatch

        Hard constraint: verification_status is never None.
        """
        if confirmation_signal is None or confirmation_signal == "":
            return VerificationStatus.unknown

        if confirmation_signal == expected_action:
            return VerificationStatus.confirmed

        return VerificationStatus.mismatch

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def verify(
        self,
        decision_id: str,
        expected_action: str,
        confirmation_signal: str | None,
        source: str = "",
    ) -> ExecutionOutcomeRecord:
        """
        Process a downstream confirmation signal and produce an ExecutionOutcomeRecord.

        Steps:
          1. Resolve verification_status from expected_action and confirmation_signal.
          2. Generate outcome_id (UUID4) and received_at timestamp.
          3. Persist ExecutionOutcomeRecord to OutcomeStore.
          4. Resolve decision_id -> (trace_id, turn_number) via event log query.
          5. Emit execution_outcome event to ImmutableEventLog (fire-and-forget).
          6. If snapshot_capturer is wired, emit state_snapshot event (fire-and-forget).

        Args:
            decision_id:         Governance decision identifier
                                 (e.g. "gdec_1_1").
            expected_action:     The governance action that was decided
                                 (e.g. "allow", "deny", "rollback").
            confirmation_signal: Actual outcome reported by downstream system.
                                 May be None or empty string (treated as unknown).
            source:              Identifier of the downstream source of the signal.
                                 Empty string when status is unknown.

        Returns:
            The created ExecutionOutcomeRecord.
        """
        # Step 1 — resolve status
        status = self._resolve_status(expected_action, confirmation_signal)

        # Step 2 — generate record fields
        outcome_id = str(uuid.uuid4())
        received_at = datetime.now(timezone.utc).isoformat()
        actual_outcome = confirmation_signal if confirmation_signal is not None else ""

        record = ExecutionOutcomeRecord(
            outcome_id=outcome_id,
            decision_id=decision_id,
            expected_action=expected_action,
            actual_outcome=actual_outcome,
            verification_status=status,
            received_at=received_at,
            source=source,
        )

        # Step 3 — persist to store
        self._outcome_store.put(record)

        # Step 4 — resolve trace_id / turn_number
        trace_id, turn_number = self._resolve_trace_id(decision_id)
        if trace_id is None:
            trace_id = "pending"
            turn_number = 0

        # Step 5 — emit execution_outcome event (fire-and-forget)
        try:
            self._event_log.append_event(
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=0,
                event_type="execution_outcome",
                payload={
                    "outcome_id": outcome_id,
                    "decision_id": decision_id,
                    "expected_action": expected_action,
                    "actual_outcome": actual_outcome,
                    "verification_status": status.value,
                    "received_at": received_at,
                    "source": source,
                },
                ai_system_id="obexgate",
            )
        except Exception:
            pass

        # Step 6 — emit state_snapshot for enrichment (fire-and-forget)
        if self._snapshot_capturer is not None:
            try:
                self._snapshot_capturer.capture(
                    kind="verification",
                    decision_id=decision_id,
                    extra_metadata={
                        "outcome_id": outcome_id,
                        "verification_status": status.value,
                        "source": source,
                    },
                )
            except Exception:
                pass

        return record