"""
WQ-327 — Process Enforcement & Compliance Adherence Monitoring.

ComplianceMonitor — ingests ExecutionOutcomeRecords and detects compliance
violations against registered governance procedures. Emits ComplianceViolationEvents
and updates ComplianceScores.

Design constraints:
    - Constructor injection only. No module-level singletons.
    - outcome_store (from WQ-285) is injected at construction time.
    - compliance_store and score_store are owned by this module.
    - Does not modify governance rules.
    - Does not read from or write to context/governance/.

The monitor is passive — it must be periodically invoked (e.g. by the
governance feedback loop) to process new outcomes from the OutcomeStore.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from src.protocols.runtime.compliance.compliance_schema import (
    ComplianceLevel,
    ComplianceProcedure,
    ComplianceScore,
    ComplianceStore,
    ComplianceViolationEvent,
    ViolationKind,
)
from src.protocols.runtime.compliance.procedure_registry import ProcedureRegistry
from src.protocols.runtime.enforcement.outcome_store import OutcomeStore
from src.protocols.runtime.enforcement.verification_schema import ExecutionOutcomeRecord


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ComplianceMonitor:
    """
    Monitor for compliance with governance procedures.

    Ingest ExecutionOutcomeRecords from the OutcomeStore, detect procedure
    violations, emit ComplianceViolationEvents, and update ComplianceScores.

    Usage::

        registry = ProcedureRegistry()
        outcome_store = OutcomeStore()   # from WQ-285
        monitor = ComplianceMonitor(
            procedure_registry=registry,
            outcome_store=outcome_store,
        )

        # Periodically call ingest_all to process new outcomes
        monitor.ingest_all()
    """

    def __init__(
        self,
        procedure_registry: ProcedureRegistry,
        outcome_store: OutcomeStore,
        compliance_store: Optional[ComplianceStore] = None,
        notification_callback: Optional[
            Callable[[ComplianceViolationEvent], None]
        ] = None,
    ) -> None:
        self._registry = procedure_registry
        self._outcome_store = outcome_store
        self._compliance_store = compliance_store or ComplianceStore()
        self._notification_callback = notification_callback
        self._scores: Dict[str, ComplianceScore] = {}  # key = f"{org_id}:{procedure_id}"
        self._scores_lock = threading.Lock()

    def _score_key(self, org_id: str, procedure_id: str) -> str:
        return f"{org_id}:{procedure_id}"

    def _get_or_create_score(
        self, org_id: str, procedure_id: str, total_steps: int
    ) -> ComplianceScore:
        key = self._score_key(org_id, procedure_id)
        with self._scores_lock:
            if key not in self._scores:
                self._scores[key] = ComplianceScore(
                    org_id=org_id,
                    procedure_id=procedure_id,
                    total_steps=total_steps,
                    level=ComplianceLevel.FULL,
                    last_updated_at=_utc_now(),
                )
            return self._scores[key]

    def register_procedure(self, procedure: ComplianceProcedure) -> None:
        """Register a governance procedure with the monitor."""
        self._registry.register(procedure)
        # Pre-initialize score
        self._get_or_create_score(
            procedure.org_id, procedure.procedure_id, len(procedure.steps)
        )

    def record_execution(
        self,
        org_id: str,
        procedure_id: str,
        step_id: str,
        actor_id: str = "unknown",
    ) -> None:
        """
        Record a single step execution for the given procedure.

        This is the primary API for reactive compliance tracking — call this
        immediately after each governance action is executed.
        """
        try:
            self._registry.record_step_execution(
                org_id, procedure_id, step_id, actor_id
            )
        except Exception:
            # If the step is not registered, skip
            return

        # Update compliance score
        violations = self._registry.detect_violations(org_id, procedure_id)
        try:
            proc = self._registry.get(procedure_id)
            score = self._get_or_create_score(
                org_id, procedure_id, len(proc.steps)
            )
        except Exception:
            return

        if violations:
            # A step was executed but violations remain — record violation
            score.record_violation(ViolationKind.STEP_SKIPPED)
        else:
            score.record_completion()

    def ingest_all(self) -> List[ComplianceViolationEvent]:
        """
        Ingest all unprocessed ExecutionOutcomeRecords from the OutcomeStore.

        Returns a list of all ComplianceViolationEvents emitted during this run.

        Note: OutcomeStore tracks processed outcome_ids internally to avoid
        double-processing.
        """
        new_records = self._outcome_store.list_unprocessed()
        emitted: List[ComplianceViolationEvent] = []

        for record in new_records:
            try:
                events = self._process_record(record)
                emitted.extend(events)
            finally:
                self._outcome_store.mark_processed(record.outcome_id)

        return emitted

    def _process_record(
        self, record: ExecutionOutcomeRecord
    ) -> List[ComplianceViolationEvent]:
        """
        Process a single ExecutionOutcomeRecord.

        Attempts to match the record to a registered procedure. If the
        verification_status is 'mismatch', emits a compliance violation.
        """
        events: List[ComplianceViolationEvent] = []

        if record.verification_status.value != "mismatch":
            return events

        # Parse org_id and procedure_id from decision_id if possible.
        # decision_id format may vary; we attempt structured parsing.
        parts = record.decision_id.split("_")
        org_id = parts[0] if len(parts) > 0 else "unknown"
        procedure_id = record.decision_id

        # Check if this decision maps to a known procedure
        try:
            proc = self._registry.get(procedure_id)
        except Exception:
            # No matching procedure; emit a bypass event at procedure level
            event = self._emit_bypass_event(
                org_id=org_id,
                procedure_id=procedure_id,
                expected_action=record.expected_action,
                actual_outcome=record.actual_outcome,
            )
            if event:
                events.append(event)
            return events

        # Mismatch detected for a known procedure — detect which step is wrong
        violations = self._registry.detect_violations(org_id, procedure_id)
        if violations:
            violation_kind = ViolationKind.STEP_SKIPPED
        else:
            violation_kind = ViolationKind.PARTIAL_COMPLETION

        event = ComplianceViolationEvent(
            violation_id=str(uuid.uuid4()),
            org_id=org_id,
            procedure_id=procedure_id,
            violation_kind=violation_kind,
            detected_step_id="unknown",
            expected_step_id=violations[0] if violations else None,
            actor_id="unknown",
            reason=(
                f"Mismatch for decision '{record.decision_id}': "
                f"expected '{record.expected_action}', "
                f"got '{record.actual_outcome}'"
            ),
            emitted_at=_utc_now(),
            procedure_version=proc.version,
        )
        self._compliance_store.put(event)
        if self._notification_callback:
            self._notification_callback(event)
        events.append(event)

        # Update score
        score = self._get_or_create_score(org_id, procedure_id, len(proc.steps))
        score.record_violation(violation_kind)

        return events

    def _emit_bypass_event(
        self,
        org_id: str,
        procedure_id: str,
        expected_action: str,
        actual_outcome: str,
    ) -> Optional[ComplianceViolationEvent]:
        """Emit a PROCEDURE_BYPASSED event when no matching procedure is found."""
        event = ComplianceViolationEvent(
            violation_id=str(uuid.uuid4()),
            org_id=org_id,
            procedure_id=procedure_id,
            violation_kind=ViolationKind.PROCEDURE_BYPASSED,
            detected_step_id="none",
            expected_step_id=None,
            actor_id="unknown",
            reason=(
                f"Procedure '{procedure_id}' was not initiated or was bypassed. "
                f"Expected action '{expected_action}' but got '{actual_outcome}'."
            ),
            emitted_at=_utc_now(),
            procedure_version="unknown",
        )
        self._compliance_store.put(event)
        if self._notification_callback:
            self._notification_callback(event)

        # Update score
        key = self._score_key(org_id, procedure_id)
        with self._scores_lock:
            if key in self._scores:
                self._scores[key].record_violation(ViolationKind.PROCEDURE_BYPASSED)

        return event

    def get_violations(
        self, org_id: Optional[str] = None, procedure_id: Optional[str] = None
    ) -> List[ComplianceViolationEvent]:
        """Return violations, optionally filtered by org and/or procedure."""
        if org_id is None:
            return self._compliance_store.list_all()
        if procedure_id is None:
            return self._compliance_store.get_by_org(org_id)
        return self._compliance_store.get_by_procedure(org_id, procedure_id)

    def get_score(self, org_id: str, procedure_id: str) -> Optional[ComplianceScore]:
        """Return the current compliance score for the given org+procedure."""
        key = self._score_key(org_id, procedure_id)
        with self._scores_lock:
            return self._scores.get(key)

    def get_all_scores(self) -> List[ComplianceScore]:
        """Return all compliance scores."""
        with self._scores_lock:
            return list(self._scores.values())

    def get_bypassed_procedures(self) -> List[ComplianceViolationEvent]:
        """
        Return all procedure bypass events (P0 violations).

        These are the highest-priority compliance signals — a governance
        procedure was entirely bypassed.
        """
        return self._compliance_store.get_bypassed()
