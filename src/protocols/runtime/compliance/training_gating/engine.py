# WQ-UNI-151
"""
WQ-UNI-151 — Training Completion Gating Engine.

Provides TrainingGatingEngine.check_training_completion() for evaluating
whether an actor has completed required training as an unblocking condition
for EnforcementGate gate 6 decisions.

Integrates with SecurityTrainingEngine (WQ-UNI-111) via ConditionEvaluator
(WQ-UNI-162). Does not modify EnforcementGate.evaluate() signature.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

from src.protocols.runtime.compliance.security_training import (
    CompletionStatus,
    SecurityTrainingEngine,
)


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrainingCompletionResult:
    """
    Result of a training completion check.

    Attributes
    ----------
    satisfied:
        True only when all requirement_ids are satisfied AND no expired
        records block (or allow_expired=True).
    reason:
        Human-readable summary of the check outcome.
    completed_records:
        Record IDs of requirements that are completed and not expired.
    missing_records:
        Requirement IDs with no corresponding TrainingRecord (never assigned
        or never completed).
    expired_records:
        Requirement IDs where the TrainingRecord is completed but expired.
        These are treated as unsatisfied unless allow_expired=True.
    indeterminate:
        True when training status cannot be determined (engine unavailable,
        config absent, or exception during evaluation). Signals to the
        caller that a BLOCKED_HARD enforcement decision is required.
    """
    satisfied: bool
    reason: str
    completed_records: Tuple[str, ...]
    missing_records: Tuple[str, ...]
    expired_records: Tuple[str, ...]
    indeterminate: bool = False


# ---------------------------------------------------------------------------
# TrainingGatingEngine
# ---------------------------------------------------------------------------

class TrainingGatingEngine:
    """
    Evaluates training completion for EnforcementGate unblocking conditions.

    This engine is the bridge between the SecurityTrainingEngine (which
    tracks training records) and the EnforcementGate condition evaluation
    system. It checks whether an actor has completed all required training
    and produces a typed TrainingCompletionResult.

    The engine does not directly implement UnblockingCondition — that is
    done by _eval_training_completed in the ConditionEvaluator.
    """

    def check_training_completion(
        self,
        personnel_id: str,
        requirement_ids: Sequence[str],
        training_engine: SecurityTrainingEngine,
        *,
        allow_expired: bool = False,
    ) -> TrainingCompletionResult:
        """
        Check whether personnel have completed all required training.

        Parameters
        ----------
        personnel_id:
            The actor whose training records are checked.
        requirement_ids:
            Sequence of training requirement IDs that must be satisfied.
        training_engine:
            SecurityTrainingEngine instance containing the training records.
        allow_expired:
            If True, a completed-but-expired record counts as satisfied.
            Defaults to False (strict mode).

        Returns
        -------
        TrainingCompletionResult
            Frozen result indicating whether all requirements are satisfied.
        """
        completed: list[str] = []
        missing: list[str] = []
        expired: list[str] = []

        for record in training_engine.records:
            if record.personnel_id != personnel_id:
                continue
            if record.requirement_id not in requirement_ids:
                continue

            if record.status == CompletionStatus.completed:
                if record.expiry_date is not None:
                    # Check if expired
                    from datetime import datetime, timezone
                    now = datetime.now(timezone.utc).date()
                    expiry = datetime.strptime(record.expiry_date, "%Y-%m-%d").date()
                    if expiry < now:
                        expired.append(record.requirement_id)
                        continue
                completed.append(record.record_id)
            elif record.status in (
                CompletionStatus.assigned,
                CompletionStatus.in_progress,
                CompletionStatus.overdue,
                CompletionStatus.failed,
            ):
                missing.append(record.requirement_id)
            elif record.status == CompletionStatus.not_assigned:
                missing.append(record.requirement_id)
            # not_assigned is never present in engine.records (only assigned records are stored)

        # Determine missing (not in records at all)
        tracked_requirement_ids = {r.requirement_id for r in training_engine.records if r.personnel_id == personnel_id}
        for req_id in requirement_ids:
            if req_id not in tracked_requirement_ids:
                missing.append(req_id)

        # Deduplicate while preserving order
        missing = list(dict.fromkeys(missing))

        all_satisfied = len(missing) == 0 and len(expired) == 0

        if all_satisfied:
            reason = (
                f"personnel '{personnel_id}' has completed all "
                f"{len(completed)} required training requirement(s)"
            )
        elif len(missing) > 0 and len(expired) > 0:
            reason = (
                f"personnel '{personnel_id}' has {len(missing)} missing requirement(s) "
                f"and {len(expired)} expired requirement(s)"
            )
        elif len(missing) > 0:
            reason = (
                f"personnel '{personnel_id}' has {len(missing)} missing "
                f"training requirement(s): {', '.join(missing[:3])}"
                + (f" and {len(missing) - 3} more" if len(missing) > 3 else "")
            )
        else:
            reason = (
                f"personnel '{personnel_id}' has {len(expired)} expired "
                f"training requirement(s): {', '.join(expired[:3])}"
                + (f" and {len(expired) - 3} more" if len(expired) > 3 else "")
            )

        # Apply allow_expired: if True, expired records are treated as satisfied
        if allow_expired and len(expired) > 0 and len(missing) == 0:
            all_satisfied = True
            reason = (
                f"personnel '{personnel_id}' has {len(expired)} expired requirement(s) "
                f"(counted as satisfied via allow_expired=True)"
            )

        return TrainingCompletionResult(
            satisfied=all_satisfied,
            reason=reason,
            completed_records=tuple(completed),
            missing_records=tuple(missing),
            expired_records=tuple(expired),
            indeterminate=False,
        )
