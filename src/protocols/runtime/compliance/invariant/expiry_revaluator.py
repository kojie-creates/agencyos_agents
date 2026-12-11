"""
OBEXGATE Expiry Re-evaluation Loop — WQ-UNI-165
================================================
Governed artifact — do not modify without architectural review.

Implements the temporal enforcement loop for expired exceptions:
  - ExpiryRevaluator scans expired AttestationRecords, re-evaluates their
    unblocking conditions via ConditionEvaluator, and records outcomes.
  - RevaluationRecord is a frozen, append-only outcome record.
  - Resolved violations → ExceptionRegistry.record_resolution() + ratchet reset
  - Unresolved violations → ExceptionRegistry.record_expired_unresolved() + ratchet advance

Design constraints:
  - No circular imports: ExpiryRevaluator is never imported by ExceptionRegistry.
    The revaluator is injected at call sites as an optional parameter.
  - Condition lookup uses violation_control_map by control_id (Approach 1 per spec).
  - Re-evaluation is idempotent: same expired exception re-evaluated twice yields
    consistent outcome.
  - Thread-safe: uses ExceptionRegistry public API only — no direct _lock access.
"""

from __future__ import annotations

import os
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionContext,
    ConditionEvaluationResult,
    ConditionEvaluator,
)
from src.protocols.runtime.compliance.invariant.exception_registry import (
    AttestationRecord,
    ExceptionEscalationState,
    ExceptionRegistry,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    ConditionType,
    UnblockingCondition,
)
from src.protocols.runtime.compliance.invariant.violation_control_map import (
    VIOLATION_CONTROL_MAP,
    ViolationControlEntry,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# RevaluationRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RevaluationRecord:
    """
    Frozen, append-only outcome record for a single expired exception re-evaluation.

    Fields
    ------
    revaluation_id:
        CSPRNG-generated unique identifier for this re-evaluation event.
    exception_id:
        The expired AttestationRecord this re-evaluation covers.
    violation_id:
        Violation identifier from the original AttestationRecord.
    control_id:
        UCL control identifier from the original AttestationRecord.
    conditions_evaluated:
        Ordered tuple of ConditionEvaluationResult produced by the evaluators.
        Empty when no condition templates are defined for the control_id.
    all_conditions_satisfied:
        True iff every condition in conditions_evaluated is satisfied AND at
        least one condition was evaluated. False when conditions_evaluated is empty.
    outcome:
        "resolved" if all_conditions_satisfied is True, else "unresolved".
    escalation_state_after:
        The escalation state for (control_id, violation_id) immediately after
        this re-evaluation's side-effects were applied.
    revaluated_at:
        ISO8601 timestamp of when this re-evaluation was recorded.
    temporal_context:
        ISO8601 snapshot of wall-clock time at record creation.
    """
    revaluation_id: str
    exception_id: str
    violation_id: str
    control_id: str
    conditions_evaluated: tuple  # tuple[ConditionEvaluationResult, ...]
    all_conditions_satisfied: bool
    outcome: str                 # "resolved" | "unresolved"
    escalation_state_after: ExceptionEscalationState
    revaluated_at: str           # ISO8601
    temporal_context: str        # ISO8601


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _parse_time(iso: str) -> datetime:
    """Parse an ISO8601 string to a timezone-aware datetime."""
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _is_expired(record: AttestationRecord, current_time: str) -> bool:
    """Return True if the AttestationRecord's expires_at is in the past."""
    try:
        expires_dt = _parse_time(record.expires_at)
        current_dt = _parse_time(current_time)
        return expires_dt <= current_dt
    except (ValueError, TypeError):
        # Malformed timestamps are treated as expired (fail-closed)
        return True


def _lookup_condition_templates(control_id: str) -> tuple:
    """
    Return unblocking condition templates for a given control_id by scanning
    VIOLATION_CONTROL_MAP.

    Returns an empty tuple if no entry defines templates for this control_id.
    Multiple map entries may share a control_id — all matching templates are
    returned, deduplicated by (condition_type, parameter_template).
    """
    seen: set = set()
    templates = []
    for entry in VIOLATION_CONTROL_MAP.values():
        if entry.control_id != control_id:
            continue
        for tmpl in entry.unblocking_condition_templates:
            key = (tmpl.condition_type, repr(sorted(tmpl.parameter_template.items())))
            if key not in seen:
                seen.add(key)
                templates.append(tmpl)
    return tuple(templates)


def _resolve_template_params(
    parameter_template: dict,
    record: AttestationRecord,
) -> dict:
    """
    Substitute {{placeholder}} values in a parameter_template using data from
    the AttestationRecord.

    Supported substitutions:
      {{control_id}}    → record.control_id
      {{violation_id}}  → record.violation_id
      {{system_id}}     → record.justification_fields.get("system_id", "")
      {{actor_id}}      → record.justification_fields.get("actor_id", "")
      {{required_role}} → record.justification_fields.get("required_role", "")
      {{algorithm_id}}  → record.justification_fields.get("algorithm_id", "")

    Unrecognized placeholders are left as-is.
    """
    substitutions = {
        "{{control_id}}": record.control_id,
        "{{violation_id}}": record.violation_id,
        "{{system_id}}": record.justification_fields.get("system_id", ""),
        "{{actor_id}}": record.justification_fields.get("actor_id", ""),
        "{{required_role}}": record.justification_fields.get("required_role", ""),
        "{{algorithm_id}}": record.justification_fields.get("algorithm_id", ""),
    }
    resolved = {}
    for key, value in parameter_template.items():
        for placeholder, replacement in substitutions.items():
            if isinstance(value, str):
                value = value.replace(placeholder, replacement)
        resolved[key] = value
    return resolved


# ---------------------------------------------------------------------------
# ExpiryRevaluator
# ---------------------------------------------------------------------------

class ExpiryRevaluator:
    """
    Scans expired AttestationRecords in the ExceptionRegistry, re-evaluates
    their unblocking conditions, and records outcomes.

    Thread-safety: uses ExceptionRegistry public API only — does not access
    internal state directly. RevaluationRecords are stored internally in this
    class and are protected by a threading.Lock.

    Idempotency: re-evaluating the same exception_id twice produces a new
    RevaluationRecord each time but applies the same side-effects (resolution
    or escalation counter increment). Callers should check stored records to
    avoid redundant re-evaluations.
    """

    def __init__(
        self,
        exception_registry: ExceptionRegistry,
        condition_evaluator: ConditionEvaluator,
        condition_context: ConditionContext,
    ) -> None:
        self._registry = exception_registry
        self._evaluator = condition_evaluator
        self._context = condition_context
        # Internal log of all RevaluationRecords produced this session
        self._records: list[RevaluationRecord] = []
        import threading
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def revaluate_expired(
        self,
        current_time: str,
    ) -> tuple:
        """
        Scan all stored exceptions. For each expired one not yet revaluated
        in this session:
          1. Look up unblocking condition templates by control_id.
          2. Run ConditionEvaluator.evaluate() for each condition.
          3. If all satisfied → call ExceptionRegistry.record_resolution().
          4. If any unsatisfied → call ExceptionRegistry.record_expired_unresolved().
          5. Store and return a RevaluationRecord.

        Parameters
        ----------
        current_time:
            ISO8601 timestamp — caller-provided for determinism.

        Returns
        -------
        tuple[RevaluationRecord, ...]
            All RevaluationRecords produced by this call (one per newly-expired
            exception found that was not already revaluated).
        """
        all_records = self._registry.get_all_records()
        already_revaluated = self._get_revaluated_exception_ids()

        produced: list[RevaluationRecord] = []
        for record in all_records:
            if record.exception_id in already_revaluated:
                continue
            if not _is_expired(record, current_time):
                continue
            rv = self._revaluate(record, current_time)
            produced.append(rv)

        return tuple(produced)

    def revaluate_single(
        self,
        exception_id: str,
        current_time: str,
    ) -> RevaluationRecord:
        """
        Re-evaluate a specific exception by ID.

        Parameters
        ----------
        exception_id:
            The AttestationRecord.exception_id to re-evaluate.
        current_time:
            ISO8601 timestamp — caller-provided for determinism.

        Returns
        -------
        RevaluationRecord
            The outcome record for this re-evaluation.

        Raises
        ------
        KeyError
            If no AttestationRecord with the given exception_id is found.
        """
        all_records = self._registry.get_all_records()
        target: Optional[AttestationRecord] = None
        for record in all_records:
            if record.exception_id == exception_id:
                target = record
                break

        if target is None:
            raise KeyError(
                f"No AttestationRecord found with exception_id='{exception_id}'."
            )

        return self._revaluate(target, current_time)

    def get_all_revaluation_records(self) -> tuple:
        """Return all RevaluationRecords stored in this session."""
        with self._lock:
            return tuple(self._records)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_revaluated_exception_ids(self) -> set:
        """Return the set of exception_ids already revaluated in this session."""
        with self._lock:
            return {r.exception_id for r in self._records}

    def _revaluate(
        self,
        record: AttestationRecord,
        current_time: str,
    ) -> RevaluationRecord:
        """
        Core re-evaluation logic for a single AttestationRecord.

        1. Look up condition templates by control_id.
        2. Run each condition through ConditionEvaluator.
        3. Determine outcome.
        4. Apply side effects to registry.
        5. Construct, store, and return RevaluationRecord.
        """
        temporal_context = datetime.now(tz=timezone.utc).isoformat()
        revaluation_id = os.urandom(16).hex()

        # Step 1: look up condition templates
        templates = _lookup_condition_templates(record.control_id)

        # Step 2: build UnblockingConditions and evaluate
        results: list[ConditionEvaluationResult] = []
        if templates:
            for i, tmpl in enumerate(templates):
                params = _resolve_template_params(tmpl.parameter_template, record)
                condition = UnblockingCondition(
                    condition_id=f"{record.exception_id}:cond:{i}",
                    condition_type=tmpl.condition_type,
                    parameters=params,
                    description=tmpl.description_template,
                )
                # Build a context that carries the caller-provided current_time
                eval_context = ConditionContext(
                    attestation_store_path=self._context.attestation_store_path,
                    control_registry=self._context.control_registry,
                    control_evaluator=self._context.control_evaluator,
                    actor_store=self._context.actor_store,
                    event_log=self._context.event_log,
                    framework_store=self._context.framework_store,
                    algorithm_registry=self._context.algorithm_registry,
                    current_time=current_time,
                )
                try:
                    result = self._evaluator.evaluate(condition, eval_context)
                    results.append(result)
                except Exception as exc:
                    logger.warning(
                        "ExpiryRevaluator: condition evaluation raised for "
                        "exception_id=%s condition_id=%s: %s: %s",
                        record.exception_id,
                        condition.condition_id,
                        type(exc).__name__,
                        exc,
                    )
                    # Fail-closed: treat as unsatisfied
                    from src.protocols.runtime.compliance.invariant.condition_evaluator import (
                        ConditionEvaluationResult as CER,
                    )
                    results.append(CER(
                        condition_id=condition.condition_id,
                        condition_type=condition.condition_type,
                        satisfied=False,
                        reason=f"evaluation raised {type(exc).__name__}: {exc}",
                        evaluated_at=current_time,
                        temporal_context=temporal_context,
                    ))

        # Step 3: determine outcome
        # No templates → always unresolved (per spec: do not treat as resolved)
        all_satisfied = bool(results) and all(r.satisfied for r in results)
        outcome = "resolved" if all_satisfied else "unresolved"

        # Step 4: apply side effects
        if all_satisfied:
            self._registry.record_resolution(record.violation_id)
        else:
            self._registry.record_expired_unresolved(
                violation_id=record.violation_id,
                control_id=record.control_id,
            )

        # Step 5: read back escalation state after side effects
        escalation_state = self._registry.get_escalation_state(
            control_id=record.control_id,
            violation_id=record.violation_id,
        )

        rv = RevaluationRecord(
            revaluation_id=revaluation_id,
            exception_id=record.exception_id,
            violation_id=record.violation_id,
            control_id=record.control_id,
            conditions_evaluated=tuple(results),
            all_conditions_satisfied=all_satisfied,
            outcome=outcome,
            escalation_state_after=escalation_state,
            revaluated_at=current_time,
            temporal_context=temporal_context,
        )

        with self._lock:
            self._records.append(rv)

        logger.info(
            "ExpiryRevaluator: exception_id=%s violation_id=%s outcome=%s "
            "escalation_state_after=%s",
            record.exception_id,
            record.violation_id,
            outcome,
            escalation_state.value,
        )

        return rv
