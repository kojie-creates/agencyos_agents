"""
WQ-327 — Process Enforcement & Compliance Adherence Monitoring.

ProcedureRegistry — stores governance procedures and tracks observed execution
sequences against them. Used by ComplianceMonitor to detect skipped steps
and out-of-order execution.

Constructor injection only. No module-level singletons.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.protocols.runtime.compliance.compliance_schema import (
    ComplianceProcedure,
    ProcedureStep,
)


class ProcedureNotFoundError(Exception):
    """Raised when a procedure_id is not found in the registry."""
    pass


class DuplicateProcedureError(Exception):
    """Raised when registering a procedure_id that already exists."""
    pass


class ProcedureRegistry:
    """
    Registry of governance procedures and their observed execution state.

    Provides:
      - register(procedure): add a new procedure (idempotent if version matches)
      - get(procedure_id): retrieve a procedure by id
      - list_procedures(org_id): list all procedures for an org
      - record_step_execution(org_id, procedure_id, step_id, actor_id):
            record that a step was executed
      - get_observed_sequence(org_id, procedure_id):
            return the ordered list of step_ids actually executed
      - detect_violations(org_id, procedure_id):
            return a list of step_ids that were skipped or out-of-order

    Thread-safe. All timestamps are UTC ISO 8601.
    """

    def __init__(self) -> None:
        self._procedures: Dict[str, ComplianceProcedure] = {}
        self._observed: Dict[
            str, Dict[str, List[str]]
        ] = {}  # org_id -> procedure_id -> [executed step_ids in order]
        self._lock = threading.Lock()

    def register(self, procedure: ComplianceProcedure) -> None:
        """
        Register a governance procedure.

        Raises DuplicateProcedureError if the procedure_id already exists
        with a different version. Idempotent if the same version is registered.
        """
        existing = self._procedures.get(procedure.procedure_id)
        if existing is not None and existing.version != procedure.version:
            raise DuplicateProcedureError(
                f"Procedure '{procedure.procedure_id}' already registered "
                f"with version '{existing.version}', cannot re-register with "
                f"version '{procedure.version}'."
            )
        with self._lock:
            self._procedures[procedure.procedure_id] = procedure
            if procedure.org_id not in self._observed:
                self._observed[procedure.org_id] = {}
            if procedure.procedure_id not in self._observed[procedure.org_id]:
                self._observed[procedure.org_id][procedure.procedure_id] = []

    def get(self, procedure_id: str) -> ComplianceProcedure:
        """Return the procedure with the given id, or raise ProcedureNotFoundError."""
        with self._lock:
            proc = self._procedures.get(procedure_id)
        if proc is None:
            raise ProcedureNotFoundError(
                f"No procedure registered with id '{procedure_id}'."
            )
        return proc

    def list_procedures(self, org_id: str) -> List[ComplianceProcedure]:
        """Return all procedures registered for the given org_id."""
        with self._lock:
            return [
                p for p in self._procedures.values()
                if p.org_id == org_id
            ]

    def record_step_execution(
        self,
        org_id: str,
        procedure_id: str,
        step_id: str,
        actor_id: str,
    ) -> None:
        """
        Record that step_id was executed for the given procedure by actor_id.

        The step is appended to the observed sequence. The caller is responsible
        for determining whether the step is valid for this procedure (use
        detect_violations after recording).
        """
        with self._lock:
            if org_id not in self._observed:
                self._observed[org_id] = {}
            if procedure_id not in self._observed[org_id]:
                self._observed[org_id][procedure_id] = []
            if step_id not in self._observed[org_id][procedure_id]:
                self._observed[org_id][procedure_id].append(step_id)

    def get_observed_sequence(
        self, org_id: str, procedure_id: str
    ) -> List[str]:
        """Return the ordered list of step_ids observed for this org+procedure."""
        with self._lock:
            return list(self._observed.get(org_id, {}).get(procedure_id, []))

    def detect_violations(
        self, org_id: str, procedure_id: str
    ) -> List[str]:
        """
        Detect which required steps were skipped or executed out of order.

        Returns a list of step_ids that are missing or out-of-order relative
        to the registered procedure. An empty list means no violations detected.

        Violation detection rules:
          - If the procedure was never initiated (no observed steps), all steps
            are considered skipped.
          - If steps are missing from the expected sequence, each missing
            step_id is returned.
          - If the observed sequence contains steps not in the procedure, those
            are ignored (not considered violations).
        """
        with self._lock:
            proc = self._procedures.get(procedure_id)
            if proc is None:
                return []
            observed = list(
                self._observed.get(org_id, {}).get(procedure_id, [])
            )

        if not observed:
            # Procedure never initiated — all steps are skipped
            return proc.step_ids()

        expected = proc.step_ids()
        violations: List[str] = []

        # Check for skipped steps (in expected but not in observed, before
        # the first observed step)
        first_observed_idx = (
            expected.index(observed[0]) if observed[0] in expected else 0
        )
        for step_id in expected[:first_observed_idx]:
            if step_id not in observed:
                violations.append(step_id)

        # Check that observed sequence preserves order.
        # Map observed -> expected position.
        expected_pos = {sid: i for i, sid in enumerate(expected)}
        last_pos = -1
        for observed_sid in observed:
            if observed_sid not in expected_pos:
                continue
            pos = expected_pos[observed_sid]
            if pos < last_pos:
                # Out-of-order: this step was executed after a step that
                # appears later in the procedure. Only flag the current step
                # (the one that came too late), not the step it should have
                # followed — that is already caught as a gap violation.
                if observed_sid not in violations:
                    violations.append(observed_sid)
            last_pos = max(last_pos, pos)

        # Check for gaps (observed but with missing prerequisites)
        for i, observed_sid in enumerate(observed):
            if observed_sid not in expected_pos:
                continue
            pos = expected_pos[observed_sid]
            # All steps before this one should have been observed
            for j in range(pos):
                if expected[j] not in observed:
                    if expected[j] not in violations:
                        violations.append(expected[j])

        return violations
