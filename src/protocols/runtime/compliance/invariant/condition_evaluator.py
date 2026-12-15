"""
OBEXGATE Condition Evaluators — WQ-UNI-162.

Deterministic, typed evaluators for all 7 ConditionType values.

Each evaluator:
- Takes an UnblockingCondition and a ConditionContext.
- Returns a ConditionEvaluationResult (satisfied/unsatisfied with reason).
- Validates required parameters before querying — missing params raise
  ConditionEvaluationError.
- Is fail-closed: unexpected query exceptions return unsatisfied, never raised.
- Takes current_time from context.current_time when set (deterministic testing).

Governed artifact — do not modify without architectural review.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Shared types — defined here to avoid circular import with enforcement_gate
# ---------------------------------------------------------------------------

class ConditionType(str, Enum):
    """Types of unblocking conditions that can be evaluated."""
    ATTESTATION_EXISTS = "attestation_exists"
    ATTESTATION_NONEXPIRED = "attestation_nonexpired"
    CONTROL_STATE_VALID = "control_state_valid"
    ACTOR_ROLE_ASSIGNED = "actor_role_assigned"
    ACTION_REVERSED = "action_reversed"
    FRAMEWORK_REGISTERED = "framework_registered"
    ALGORITHM_COMPLIANT = "algorithm_compliant"
    ACTOR_ROLE_AUTHORIZED = "actor_role_authorized"  # WQ-UNI-192: governance plane authorization
    TRAINING_COMPLETED = "training_completed"  # WQ-UNI-151: training completion gating
    # --- WQ-UNI-1000: EU AI Act domain compliance conditions ---
    DATA_GOVERNANCE_COMPLIANT = "data_governance_compliant"      # GOV-R020
    TECHNICAL_DOC_COMPLIANT = "technical_doc_compliant"          # GOV-R021
    LOGGING_COMPLIANT = "logging_compliant"                      # GOV-R022
    TRANSPARENCY_COMPLIANT = "transparency_compliant"            # GOV-R023
    TECHNICAL_ROBUSTNESS_COMPLIANT = "technical_robustness_compliant"  # GOV-R024
    AI_LITERACY_COMPLIANT = "ai_literacy_compliant"              # GOV-R025


@dataclass(frozen=True)
class UnblockingCondition:
    """A typed, verifiable condition that must be satisfied to unblock execution."""
    condition_id: str
    condition_type: ConditionType
    parameters: dict  # keys/values defined per condition_type; dict[str, str]
    description: str  # derived from type+parameters, not free-authored

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class ConditionEvaluationError(ValueError):
    """Raised when required parameters are missing or malformed."""


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ConditionEvaluationResult:
    """Deterministic result of evaluating a single UnblockingCondition."""
    condition_id: str
    condition_type: ConditionType
    satisfied: bool
    reason: str           # always populated — never empty
    evaluated_at: str     # ISO8601
    temporal_context: str # ISO8601


# ---------------------------------------------------------------------------
# ConditionContext — injected runtime dependencies
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ConditionContext:
    """
    Caller-provided runtime dependencies for condition evaluation.

    All fields are Optional. When a dependency is None the evaluator for that
    condition type returns unsatisfied with a config reason rather than raising.
    current_time overrides wall-clock time for deterministic testing.

    trace_id, turn_number, and sequence are used for ImmutableEventLog tracing
    when event_log is configured.
    """
    attestation_store_path: Optional[str] = None
    control_registry: Any = None                 # ControlRegistry instance
    control_evaluator: Any = None                # ControlEvaluator instance
    actor_store: Any = None                      # provides get_user(actor_id) -> User
    event_log: Any = None                        # ImmutableEventLog instance
    framework_store: Any = None                  # RegulatoryFrameworkStore instance
    algorithm_registry: Any = None               # AlgorithmRegistry instance
    current_time: Optional[str] = None           # ISO8601 — if None, use datetime.now(utc)
    trace_id: Optional[str] = None               # causal trace ID for event log
    turn_number: Optional[int] = None            # turn number for event log
    sequence: Optional[int] = None               # sequence number for event log
    # WQ-UNI-247: region/jurisdiction binding for WQ-UNI-204 fail-closed
    # append_event boundary. These must be supplied by the caller at the
    # trace-binding layer; an absent value causes ImmutableEventLog to
    # reject the write per WQ-UNI-204. No empty-string default is used.
    region: Optional[str] = None
    jurisdiction: Optional[str] = None
    # WQ-UNI-288: topology context for Pillar 5 admission gate
    topology: Optional["ExecutionTopology"] = None  # resolved topology for this execution
    topology_resolved: bool = False                  # True if topology was successfully resolved
    # WQ-UNI-151: training engine for TRAINING_COMPLETED condition evaluation
    training_engine: Optional["SecurityTrainingEngine"] = None  # SecurityTrainingEngine instance
    # WQ-UNI-289: DeploymentContract for Pillar 5 admission gate
    # The active contract for this deployment — used to validate region permissions,
    # deployment_mode consistency, and cross-region data movement. Provided by the
    # dispatch layer at trace-binding time; None means no contract is active.
    deployment_contract: Optional["DeploymentContract"] = None
    # WQ-UNI-289: origin region of the data payload for this execution.
    # Used to detect cross-region data movement attempts. Populated from
    # EVF/PRISM source context; None means origin is unset/unknown.
    data_origin: Optional[str] = None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _now_iso(context: ConditionContext) -> str:
    """Return current time as ISO8601, using context.current_time when set."""
    if context.current_time is not None:
        return context.current_time
    return datetime.now(timezone.utc).isoformat()


def _parse_time(iso: str) -> datetime:
    """Parse an ISO8601 string to a timezone-aware datetime."""
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _require_params(params: dict, *keys: str, condition_id: str) -> None:
    """Raise ConditionEvaluationError if any required key is absent or blank."""
    missing = [k for k in keys if not params.get(k)]
    if missing:
        raise ConditionEvaluationError(
            f"Condition '{condition_id}': missing required parameter(s): {missing}"
        )


def _make_result(
    condition: UnblockingCondition,
    satisfied: bool,
    reason: str,
    temporal_context: str,
    evaluated_at: str,
) -> ConditionEvaluationResult:
    return ConditionEvaluationResult(
        condition_id=condition.condition_id,
        condition_type=condition.condition_type,
        satisfied=satisfied,
        reason=reason,
        evaluated_at=evaluated_at,
        temporal_context=temporal_context,
    )


# ---------------------------------------------------------------------------
# Per-type evaluators (private)
# ---------------------------------------------------------------------------

def _eval_attestation_exists(
    condition: UnblockingCondition,
    context: ConditionContext,
    now: str,
) -> ConditionEvaluationResult:
    params = condition.parameters
    _require_params(params, "control_id", "system_id", condition_id=condition.condition_id)
    control_id = params["control_id"]
    system_id = params["system_id"]

    if context.attestation_store_path is None:
        return _make_result(condition, False, "attestation store not configured", now, now)

    try:
        store_path = context.attestation_store_path
        # Primary path: canonical filename pattern
        candidate = os.path.join(store_path, f"attestation_{control_id}_{system_id}.json")
        found_data: Optional[dict] = None

        if os.path.isfile(candidate):
            with open(candidate, "r", encoding="utf-8") as fh:
                found_data = json.load(fh)
        else:
            # Fallback: scan directory for any attestation matching fields
            if os.path.isdir(store_path):
                for fname in os.listdir(store_path):
                    if not fname.endswith(".json"):
                        continue
                    fpath = os.path.join(store_path, fname)
                    try:
                        with open(fpath, "r", encoding="utf-8") as fh:
                            data = json.load(fh)
                        # Check for matching control_id and system_id in any field
                        if (
                            data.get("control_id") == control_id
                            and data.get("system_id") == system_id
                        ):
                            found_data = data
                            break
                    except (json.JSONDecodeError, OSError):
                        continue

        if found_data is None:
            return _make_result(
                condition, False,
                f"no attestation found for control_id='{control_id}' system_id='{system_id}'",
                now, now,
            )

        return _make_result(
            condition, True,
            f"attestation exists for control_id='{control_id}' system_id='{system_id}'",
            now, now,
        )

    except Exception as e:
        logger.warning("ATTESTATION_EXISTS evaluation failed: %s: %s", type(e).__name__, e)
        return _make_result(
            condition, False,
            f"evaluation failed: {type(e).__name__}: {e}",
            now, now,
        )


def _eval_attestation_nonexpired(
    condition: UnblockingCondition,
    context: ConditionContext,
    now: str,
) -> ConditionEvaluationResult:
    params = condition.parameters
    _require_params(params, "control_id", "system_id", condition_id=condition.condition_id)
    control_id = params["control_id"]
    system_id = params["system_id"]

    if context.attestation_store_path is None:
        return _make_result(condition, False, "attestation store not configured", now, now)

    try:
        store_path = context.attestation_store_path
        candidate = os.path.join(store_path, f"attestation_{control_id}_{system_id}.json")
        found_data: Optional[dict] = None

        if os.path.isfile(candidate):
            with open(candidate, "r", encoding="utf-8") as fh:
                found_data = json.load(fh)
        else:
            if os.path.isdir(store_path):
                for fname in os.listdir(store_path):
                    if not fname.endswith(".json"):
                        continue
                    fpath = os.path.join(store_path, fname)
                    try:
                        with open(fpath, "r", encoding="utf-8") as fh:
                            data = json.load(fh)
                        if (
                            data.get("control_id") == control_id
                            and data.get("system_id") == system_id
                        ):
                            found_data = data
                            break
                    except (json.JSONDecodeError, OSError):
                        continue

        if found_data is None:
            return _make_result(
                condition, False,
                f"no attestation found for control_id='{control_id}' system_id='{system_id}'",
                now, now,
            )

        window_end = found_data.get("window_end")
        if not window_end:
            return _make_result(
                condition, False,
                f"attestation for control_id='{control_id}' system_id='{system_id}' "
                "has no window_end field",
                now, now,
            )

        now_dt = _parse_time(now)
        window_end_dt = _parse_time(window_end)

        if window_end_dt > now_dt:
            return _make_result(
                condition, True,
                f"attestation for control_id='{control_id}' system_id='{system_id}' "
                f"is valid until {window_end}",
                now, now,
            )
        else:
            return _make_result(
                condition, False,
                f"attestation for control_id='{control_id}' system_id='{system_id}' "
                f"expired at {window_end}",
                now, now,
            )

    except Exception as e:
        logger.warning("ATTESTATION_NONEXPIRED evaluation failed: %s: %s", type(e).__name__, e)
        return _make_result(
            condition, False,
            f"evaluation failed: {type(e).__name__}: {e}",
            now, now,
        )


def _eval_control_state_valid(
    condition: UnblockingCondition,
    context: ConditionContext,
    now: str,
) -> ConditionEvaluationResult:
    params = condition.parameters
    _require_params(params, "control_id", "evaluation_context", condition_id=condition.condition_id)
    control_id = params["control_id"]
    evaluation_context_raw = params["evaluation_context"]

    if context.control_evaluator is None:
        return _make_result(condition, False, "control evaluator not configured", now, now)

    try:
        eval_ctx = json.loads(evaluation_context_raw)
        result = context.control_evaluator.evaluate(control_id, eval_ctx)

        if result.passed:
            return _make_result(
                condition, True,
                f"control '{control_id}' passed: {result.reason}",
                now, now,
            )
        else:
            return _make_result(
                condition, False,
                f"control '{control_id}' did not pass: {result.reason}",
                now, now,
            )

    except Exception as e:
        logger.warning("CONTROL_STATE_VALID evaluation failed: %s: %s", type(e).__name__, e)
        return _make_result(
            condition, False,
            f"evaluation failed: {type(e).__name__}: {e}",
            now, now,
        )


def _eval_actor_role_assigned(
    condition: UnblockingCondition,
    context: ConditionContext,
    now: str,
) -> ConditionEvaluationResult:
    params = condition.parameters
    _require_params(params, "actor_id", "required_role", condition_id=condition.condition_id)
    actor_id = params["actor_id"]
    required_role = params["required_role"]

    if context.actor_store is None:
        return _make_result(condition, False, "actor store not configured", now, now)

    try:
        user = context.actor_store.get_user(actor_id)

        if user is None:
            return _make_result(
                condition, False,
                f"actor '{actor_id}' not found",
                now, now,
            )

        assigned_roles = [r.value for r in user.roles]
        if required_role in assigned_roles:
            return _make_result(
                condition, True,
                f"actor '{actor_id}' has role '{required_role}'",
                now, now,
            )
        else:
            return _make_result(
                condition, False,
                f"actor '{actor_id}' does not have role '{required_role}'; "
                f"assigned roles: {assigned_roles}",
                now, now,
            )

    except Exception as e:
        logger.warning("ACTOR_ROLE_ASSIGNED evaluation failed: %s: %s", type(e).__name__, e)
        return _make_result(
            condition, False,
            f"evaluation failed: {type(e).__name__}: {e}",
            now, now,
        )


def _eval_action_reversed(
    condition: UnblockingCondition,
    context: ConditionContext,
    now: str,
) -> ConditionEvaluationResult:
    params = condition.parameters
    _require_params(params, "action_id", condition_id=condition.condition_id)
    action_id = params["action_id"]

    if context.event_log is None:
        return _make_result(condition, False, "event log not configured", now, now)

    try:
        # Query all events; look for event_type == "action_reversed" with action_id in payload
        events = context.event_log.get_events()
        for event in events:
            if event.event_type == "action_reversed" and event.payload.get("action_id") == action_id:
                return _make_result(
                    condition, True,
                    f"reversal event found for action_id='{action_id}'",
                    now, now,
                )

        # No reversal event type in registry — treat as unsatisfied (not error)
        return _make_result(
            condition, False,
            f"no reversal event found for action_id='{action_id}'",
            now, now,
        )

    except Exception as e:
        logger.warning("ACTION_REVERSED evaluation failed: %s: %s", type(e).__name__, e)
        return _make_result(
            condition, False,
            f"evaluation failed: {type(e).__name__}: {e}",
            now, now,
        )


def _eval_framework_registered(
    condition: UnblockingCondition,
    context: ConditionContext,
    now: str,
) -> ConditionEvaluationResult:
    params = condition.parameters
    _require_params(params, "framework_id", "system_id", condition_id=condition.condition_id)
    framework_id = params["framework_id"]

    if context.framework_store is None:
        return _make_result(condition, False, "framework store not configured", now, now)

    try:
        framework = context.framework_store.get_current(framework_id)

        if framework is None:
            return _make_result(
                condition, False,
                f"framework '{framework_id}' is not registered",
                now, now,
            )

        # Check expiry
        if framework.expires_at is not None:
            now_dt = _parse_time(now)
            expires_dt = _parse_time(framework.expires_at)
            if expires_dt <= now_dt:
                return _make_result(
                    condition, False,
                    f"framework '{framework_id}' is registered but expired at {framework.expires_at}",
                    now, now,
                )

        return _make_result(
            condition, True,
            f"framework '{framework_id}' is registered and not expired",
            now, now,
        )

    except Exception as e:
        logger.warning("FRAMEWORK_REGISTERED evaluation failed: %s: %s", type(e).__name__, e)
        return _make_result(
            condition, False,
            f"evaluation failed: {type(e).__name__}: {e}",
            now, now,
        )


def _eval_algorithm_compliant(
    condition: UnblockingCondition,
    context: ConditionContext,
    now: str,
) -> ConditionEvaluationResult:
    params = condition.parameters
    _require_params(params, "algorithm_id", condition_id=condition.condition_id)
    algorithm_id = params["algorithm_id"]

    if context.algorithm_registry is None:
        return _make_result(condition, False, "algorithm registry not configured", now, now)

    try:
        from src.protocols.runtime.secrets_management.crypto_timeline import AlgorithmPhase

        record = context.algorithm_registry.get(algorithm_id)

        if record is None:
            return _make_result(
                condition, False,
                f"algorithm '{algorithm_id}' is not registered in the algorithm registry",
                now, now,
            )

        now_dt = _parse_time(now)
        phase = record.phase_at(now_dt)

        if phase == AlgorithmPhase.ACTIVE:
            return _make_result(
                condition, True,
                f"algorithm '{algorithm_id}' is ACTIVE",
                now, now,
            )
        else:
            return _make_result(
                condition, False,
                f"algorithm '{algorithm_id}' is {phase.value} (not ACTIVE)",
                now, now,
            )

    except Exception as e:
        logger.warning("ALGORITHM_COMPLIANT evaluation failed: %s: %s", type(e).__name__, e)
        return _make_result(
            condition, False,
            f"evaluation failed: {type(e).__name__}: {e}",
            now, now,
        )


def _eval_training_completed(
    condition: UnblockingCondition,
    context: ConditionContext,
    now: str,
) -> ConditionEvaluationResult:
    """WQ-UNI-151: Evaluate whether personnel have completed required training."""
    params = condition.parameters
    _require_params(
        params, "personnel_id", "requirement_ids", condition_id=condition.condition_id
    )
    personnel_id = params["personnel_id"]
    requirement_ids_raw = params["requirement_ids"]
    allow_expired_str = params.get("allow_expired", "false")
    allow_expired = allow_expired_str.lower() == "true"

    if context.training_engine is None:
        return _make_result(
            condition, False,
            "training engine not configured",
            now, now,
        )

    try:
        requirement_ids = json.loads(requirement_ids_raw)
        if not isinstance(requirement_ids, list):
            raise ValueError(f"requirement_ids must be a list, got {type(requirement_ids).__name__}")
    except Exception as e:
        return _make_result(
            condition, False,
            f"invalid requirement_ids parameter: {type(e).__name__}: {e}",
            now, now,
        )

    try:
        from src.protocols.runtime.compliance.training_gating import TrainingGatingEngine
        engine = TrainingGatingEngine()
        result = engine.check_training_completion(
            personnel_id=personnel_id,
            requirement_ids=requirement_ids,
            training_engine=context.training_engine,
            allow_expired=allow_expired,
        )
        # WQ-UNI-151: indeterminate = training status cannot be determined
        # (engine unavailable / config absent). Caller must treat as BLOCKED_HARD.
        if result.indeterminate:
            return _make_result(
                condition,
                False,
                result.reason,
                now, now,
            )
        return _make_result(
            condition,
            result.satisfied,
            result.reason,
            now, now,
        )
    except Exception as e:
        logger.warning("TRAINING_COMPLETED evaluation failed: %s: %s", type(e).__name__, e)
        return _make_result(
            condition, False,
            f"evaluation failed: {type(e).__name__}: {e}",
            now, now,
        )


# ---------------------------------------------------------------------------
# Dispatch table
# ---------------------------------------------------------------------------

_EVALUATORS = {
    ConditionType.ATTESTATION_EXISTS: _eval_attestation_exists,
    ConditionType.ATTESTATION_NONEXPIRED: _eval_attestation_nonexpired,
    ConditionType.CONTROL_STATE_VALID: _eval_control_state_valid,
    ConditionType.ACTOR_ROLE_ASSIGNED: _eval_actor_role_assigned,
    ConditionType.ACTION_REVERSED: _eval_action_reversed,
    ConditionType.FRAMEWORK_REGISTERED: _eval_framework_registered,
    ConditionType.ALGORITHM_COMPLIANT: _eval_algorithm_compliant,
    ConditionType.TRAINING_COMPLETED: _eval_training_completed,
}


# ---------------------------------------------------------------------------
# ConditionEvaluator
# ---------------------------------------------------------------------------

class ConditionEvaluator:
    """
    Dispatches condition evaluation to the per-type evaluator.

    All dependencies are injected via ConditionContext.
    No module-level singletons.
    """

    def evaluate(
        self,
        condition: UnblockingCondition,
        context: ConditionContext,
    ) -> ConditionEvaluationResult:
        """
        Evaluate a single UnblockingCondition against the provided context.

        Parameters
        ----------
        condition:
            The UnblockingCondition to evaluate.
        context:
            Runtime dependencies injected by the caller.

        Returns
        -------
        ConditionEvaluationResult
            Frozen, deterministic result. Always has a non-empty reason.

        Raises
        ------
        ConditionEvaluationError
            If condition.condition_type is unknown, or required parameters
            are missing or malformed.
        """
        evaluator_fn = _EVALUATORS.get(condition.condition_type)
        if evaluator_fn is None:
            raise ConditionEvaluationError(
                f"Unknown ConditionType '{condition.condition_type}'; "
                f"no evaluator registered."
            )

        now = _now_iso(context)
        return evaluator_fn(condition, context, now)

    def evaluate_all(
        self,
        conditions: tuple,
        context: ConditionContext,
    ) -> tuple[ConditionEvaluationResult, ...]:
        """
        Evaluate multiple UnblockingConditions and return all results.

        Parameters
        ----------
        conditions:
            Tuple of UnblockingCondition to evaluate.
        context:
            Runtime dependencies injected by the caller.

        Returns
        -------
        tuple[ConditionEvaluationResult, ...]
            Tuple of results, one per condition, in the same order.
            Failed evaluations (unknown type, missing params) return
            unsatisfied results rather than raising.
        """
        results = []
        for idx, condition in enumerate(conditions):
            try:
                result = self.evaluate(condition, context)
                results.append(result)
            except ConditionEvaluationError as e:
                # Return unsatisfied rather than raising — allows partial evaluation
                now = _now_iso(context)
                results.append(_make_result(
                    condition,
                    False,
                    f"evaluation error: {e}",
                    now,
                    now,
                ))
            except Exception as e:
                # Catch any other unexpected and return unsatisfied
                now = _now_iso(context)
                results.append(_make_result(
                    condition,
                    False,
                    f"unexpected error: {type(e).__name__}: {e}",
                    now,
                    now,
                ))

            # Log condition evaluation to ImmutableEventLog if configured
            # Use idx + (context.sequence or 0) to give each condition a distinct sequence
            self._log_condition_evaluation(
                context,
                results[-1],
                condition,
                idx,
            )

        return tuple(results)

    def _log_condition_evaluation(
        self,
        context: ConditionContext,
        result: ConditionEvaluationResult,
        condition: UnblockingCondition,
        index: int,
    ) -> None:
        """Append a condition_evaluation event to the ImmutableEventLog if configured."""
        if context.event_log is None or context.trace_id is None:
            return
        try:
            seq = (context.sequence or 0) + index
            # WQ-UNI-247: pass region/jurisdiction sourced from the
            # ConditionContext trace binding through to append_event so
            # WQ-UNI-204's fail-closed boundary accepts the record.
            context.event_log.append_event(
                trace_id=context.trace_id,
                turn_number=context.turn_number if context.turn_number is not None else 0,
                sequence=seq,
                event_type="condition_evaluation",
                region=context.region or "",
                jurisdiction=context.jurisdiction or "",
                payload={
                    "condition_id": result.condition_id,
                    "condition_type": result.condition_type.value,
                    "parameters": condition.parameters,
                    "satisfied": result.satisfied,
                    "reason": result.reason,
                    "evaluated_at": result.evaluated_at,
                    "temporal_context": result.temporal_context,
                    "condition_description": condition.description,
                },
                ai_system_id="obexgate",
            )
        except Exception:
            # Non-blocking — logging failure must not break condition evaluation
            pass
