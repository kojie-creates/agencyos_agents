"""
WQ-391 — Outcome vs Impact Monitoring Layer.

HarmOutcomeMonitor — ingests HarmSignals, correlates them with governance
decisions tracked by OutcomeStore, and emits DiscrepancyRecords when a
compliant (or unverified) decision produced a harmful real-world outcome.

Design constraints:
    - Constructor injection only. No module-level singletons.
    - outcome_store (from WQ-285) is injected at construction time.
    - Does not modify OutcomeStore or any other existing module.
    - Tracks processed signal_ids internally to prevent double-flagging.
    - Thread-safe via threading.Lock.

A discrepancy is emitted when:
    1. A harm signal arrives for a known decision_id AND that decision has
       a VerificationStatus of 'confirmed' in OutcomeStore — meaning the
       governance rules were correctly applied yet harm still occurred.
    2. A harm signal arrives for a decision_id with no confirmed outcome
       in OutcomeStore — harm despite an unknown compliance state is also
       flagged (decision_was_compliant=False) as an ambiguous but notable
       signal that warrants investigation.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Callable, List, Optional

from src.protocols.runtime.enforcement.outcome_store import OutcomeStore
from src.protocols.runtime.enforcement.verification_schema import VerificationStatus

from .harm_signal_schema import DiscrepancyRecord, HarmSignal


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class HarmOutcomeMonitor:
    """
    Monitor for harmful real-world outcomes despite governance-compliant decisions.

    Ingests HarmSignals, checks OutcomeStore for whether the corresponding
    governance decision was compliant, and emits DiscrepancyRecords for any
    harm signals that point to a gap between compliance and real-world safety.

    Usage::

        outcome_store = OutcomeStore()   # from WQ-285
        monitor = HarmOutcomeMonitor(outcome_store=outcome_store)

        # When a downstream harm report arrives:
        signal = HarmSignal(
            signal_id=str(uuid.uuid4()),
            decision_id="gdec_1_1",
            harm_description="Patient denied access despite compliant denial",
            severity=HarmSeverity.high,
            detected_at=datetime.now(timezone.utc).isoformat(),
            source="safety-team",
        )
        discrepancy = monitor.ingest_harm_signal(signal)

        # Retrieve all flagged discrepancies:
        all_discrepancies = monitor.list_discrepancies()

    Constructor args:
        outcome_store:           OutcomeStore from WQ-285 (required).
        notification_callback:   Optional callable invoked with each
                                 DiscrepancyRecord at emit time.
    """

    def __init__(
        self,
        outcome_store: OutcomeStore,
        notification_callback: Optional[Callable[[DiscrepancyRecord], None]] = None,
    ) -> None:
        self._outcome_store = outcome_store
        self._notification_callback = notification_callback
        self._discrepancies: List[DiscrepancyRecord] = []
        self._processed_signal_ids: set[str] = set()
        self._lock = threading.Lock()

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def ingest_harm_signal(self, signal: HarmSignal) -> Optional[DiscrepancyRecord]:
        """
        Ingest a HarmSignal and emit a DiscrepancyRecord if warranted.

        A discrepancy is flagged when:
          - The harm signal has not been processed before (idempotent).
          - The decision referenced by signal.decision_id was confirmed
            compliant in OutcomeStore, OR no confirmed outcome exists at all
            (ambiguous harm state).

        Returns the emitted DiscrepancyRecord, or None if the signal was
        already processed (idempotent guard).

        Thread-safe.
        """
        with self._lock:
            if signal.signal_id in self._processed_signal_ids:
                return None
            self._processed_signal_ids.add(signal.signal_id)

        # Determine compliance state from OutcomeStore (outside lock for perf).
        decision_was_compliant = self._is_decision_compliant(signal.decision_id)

        record = DiscrepancyRecord(
            discrepancy_id=str(uuid.uuid4()),
            decision_id=signal.decision_id,
            decision_was_compliant=decision_was_compliant,
            harm_signal=signal,
            flagged_at=_utc_now(),
        )

        with self._lock:
            self._discrepancies.append(record)

        if self._notification_callback:
            self._notification_callback(record)

        return record

    def detect_discrepancies(self) -> List[DiscrepancyRecord]:
        """
        Return all currently recorded discrepancy records.

        Each record represents a harm signal that was correlated against the
        outcome store.  Records where decision_was_compliant=True are the
        primary governance gap signals (compliant decision, harmful outcome).

        Returns a fresh list on every call.  Thread-safe.
        """
        with self._lock:
            return list(self._discrepancies)

    def list_discrepancies(self) -> List[DiscrepancyRecord]:
        """
        Alias for detect_discrepancies().

        Provided for consistency with OutcomeStore.list_all() naming convention.
        Thread-safe.
        """
        return self.detect_discrepancies()

    def list_compliant_harm_discrepancies(self) -> List[DiscrepancyRecord]:
        """
        Return only discrepancies where the governance decision was confirmed
        compliant yet harm was still detected.

        These are the highest-severity governance gap signals — the system
        correctly followed the rules, but the rules were insufficient to
        prevent real-world harm.

        Returns a fresh list.  Thread-safe.
        """
        with self._lock:
            return [r for r in self._discrepancies if r.decision_was_compliant]

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _is_decision_compliant(self, decision_id: str) -> bool:
        """
        Check OutcomeStore for a confirmed outcome against this decision_id.

        Returns True if at least one ExecutionOutcomeRecord for decision_id
        has VerificationStatus.confirmed.  Returns False otherwise.
        """
        outcomes = self._outcome_store.get_by_decision(decision_id)
        return any(
            o.verification_status == VerificationStatus.confirmed
            for o in outcomes
        )
