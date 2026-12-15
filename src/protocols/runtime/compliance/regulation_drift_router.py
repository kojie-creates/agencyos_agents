"""
Regulation Drift Router — WQ-UNI-200.

Routes regulation amendment signals to re-evaluation tasks.

Coordinates with WQ-UNI-182 TemporalGovernanceRouter for invalidation scope
determination. Produces ReEvaluationTask records that define the scope of
re-evaluation when a source regulation is amended.

Key design decisions:
  - Re-evaluation always produces NEW decisions. Prior decisions are sealed
    and never rewritten. The audit trail is immutable per WQ-UNI-191.
  - REPEAL amendments seal in-scope decisions and prohibit re-evaluation
    under the repealed text.
  - RegulationDriftRouter does not hold enforcement state. It is a routing
    and coordination layer. Enforcement decisions are produced by EnforcementGate.
  - Integration with TemporalGovernanceRouter (WQ-UNI-183) is via duck-typed
    interface: RegulationDriftRouter calls invalidate_decisions() if present.

Re-evaluation scope rule summary:
  REPEAL         -> sealed_decision_ids = all in-scope; reevaluation_queue = ()
  MAJOR          -> sealed_decision_ids = decisions not under previous_version;
                    reevaluation_queue = decisions under previous_version
  MINOR          -> sealed_decision_ids = decisions outside applicability_scope;
                    reevaluation_queue = decisions intersecting applicability_scope
  CLARIFICATION  -> sealed_decision_ids = all in-scope; reevaluation_queue = ()
"""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from .regulation_version_binding import (
    RegulationVersionBinding,
    RegulationVersionBindingStore,
)
from .regulation_amendment import (
    AmendmentScope,
    RegulationAmendment,
    RegulationAmendmentStore,
)


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ReEvaluationScope:
    """
    The computed scope of re-evaluation triggered by a RegulationAmendment.

    The three sets (sealed, reevaluation_queue, scope_description) fully
    characterize what must happen to prior decisions when this amendment is processed.

    Parameters
    ----------
    amendment_id:
        The amendment that triggered this re-evaluation scope.
    framework_id:
        The regulatory framework.
    new_version:
        The new regulation version.
    sealed_decision_ids:
        DecisionIDs of decisions that are sealed at their original version.
        These decisions are immutable. They must never be rewritten.
        The tuple is empty when no decisions are sealed.
    reevaluation_queue:
        DecisionIDs of decisions that require re-evaluation under the new binding.
        These will receive new decisions under the new version.
        The tuple is empty when no re-evaluation is required.
    applicability_scope:
        Human-readable description of what changed (from amendment.applicability_scope).
        Used in audit trail entries.
    sealed_reason:
        Human-readable reason for sealing. Explains why sealed_decision_ids
        were not re-evaluated.
    """

    amendment_id: str
    framework_id: str
    new_version: str
    sealed_decision_ids: tuple[str, ...]
    reevaluation_queue: tuple[str, ...]
    applicability_scope: str
    sealed_reason: str


@dataclass(frozen=True)
class ReEvaluationTask:
    """
    A re-evaluation task produced when a RegulationAmendment is processed.

    Carries the task metadata plus the full scope of what must be re-evaluated.

    Parameters
    ----------
    task_id:
        Unique identifier for this re-evaluation task.
    amendment_id:
        The amendment that triggered this task.
    framework_id:
        Regulatory framework identifier.
    new_version:
        The new regulation version to re-evaluate against.
    scope:
        ReEvaluationScope defining sealed and queued decision IDs.
    created_at:
        ISO8601 datetime when this task was created.
    status:
        "pending"  — awaiting processing
        "in_progress" — re-evaluation is running
        "completed" — all queued decisions have new decisions issued
    """

    task_id: str
    amendment_id: str
    framework_id: str
    new_version: str
    scope: ReEvaluationScope
    created_at: str
    status: str = "pending"


# ---------------------------------------------------------------------------
# RegulationDriftRouter
# ---------------------------------------------------------------------------

class RegulationDriftRouter:
    """
    Routes regulation amendment signals to re-evaluation.

    This is the central coordinator for the external-regulation drift contract.
    It receives RegulationAmendment events and produces ReEvaluationTask records
    that downstream systems (enforcement gate, audit writer) use to scope
    re-evaluation and seal prior decisions.

    Integration with WQ-UNI-182 TemporalGovernanceRouter:
      When re-evaluation is required, this router calls:
        temporal_router.invalidate_decisions(decision_ids)
      If the temporal_router is not yet implemented (WQ-UNI-183 not complete),
      calls are no-ops and tasks are returned with pending status.

    Parameters
    ----------
    binding_store:
        RegulationVersionBindingStore for looking up current bindings.
    amendment_store:
        RegulationAmendmentStore for amendment persistence and lookup.
    temporal_router:
        Optional duck-typed WQ-UNI-182 TemporalGovernanceRouter.
        If None, invalidation calls are no-ops (WQ-UNI-183 not yet complete).
    get_dependent_decisions:
        Optional callable: (framework_id, version, applicability_scope)
        -> tuple[str, ...] of decision IDs dependent on that version.
        If None, assumes no dependent decisions exist (empty queue).
    """

    def __init__(
        self,
        binding_store: RegulationVersionBindingStore,
        amendment_store: RegulationAmendmentStore,
        temporal_router: Optional[object] = None,
        get_dependent_decisions: Optional[
            Callable[[str, str, str], tuple[str, ...]]
        ] = None,
    ) -> None:
        self._binding_store = binding_store
        self._amendment_store = amendment_store
        self._temporal_router = temporal_router
        self._get_dependent_decisions = get_dependent_decisions
        self._pending_tasks: dict[str, dict[str, Any]] = {}

    def on_amendment_detected(
        self, amendment: RegulationAmendment
    ) -> ReEvaluationTask:
        """
        Process a newly detected RegulationAmendment.

        This is the primary entry point for amendment routing.
        Computes the re-evaluation scope and creates a ReEvaluationTask.

        For CLARIFICATION scope: task is returned with empty queues —
        no decisions are sealed or re-evaluated, but an audit entry is written.

        Args:
            amendment: The RegulationAmendment to process.

        Returns:
            ReEvaluationTask with the computed scope.

        Raises:
            ValueError: If amendment.reevaluation_required is False and
                the amendment is REPEAL (repeal must have reevaluation_required=False
                but this is a logic error if reached).
        """
        scope = self.determine_reevaluation_scope(amendment)

        task = ReEvaluationTask(
            task_id=str(uuid.uuid4()),
            amendment_id=amendment.amendment_id,
            framework_id=amendment.framework_id,
            new_version=amendment.new_version,
            scope=scope,
            created_at=datetime.now(timezone.utc).isoformat(),
            status="pending",
        )

        # Persist task
        self._pending_tasks[task.task_id] = asdict(task)

        # Route invalidation to TemporalGovernanceRouter (WQ-UNI-182) if available
        self._route_invalidation(scope, amendment)

        return task

    def determine_reevaluation_scope(
        self, amendment: RegulationAmendment
    ) -> ReEvaluationScope:
        """
        Determine which decisions require re-evaluation and which are sealed.

        Scope rules:
          REPEAL:
            All in-scope decisions → SEALED (prohibited from re-evaluation under
            repealed text). reevaluation_queue = ().
          MAJOR:
            Decisions under previous_version → REQUIRES_REEVALUATION
            Decisions under any other version → SEALED
          MINOR:
            Decisions intersecting applicability_scope → REQUIRES_REEVALUATION
            All others → SEALED
          CLARIFICATION:
            All in-scope decisions → SEALED. No re-evaluation. Audit note only.

        Args:
            amendment: The amendment to compute scope for.

        Returns:
            ReEvaluationScope with disjoint sealed_decision_ids and
            reevaluation_queue sets.
        """
        dependent = self._get_dependent_decisions
        if dependent is None:
            # No dependency tracker — all queues empty
            all_decision_ids: tuple[str, ...] = ()
        else:
            # all_decision_ids = all decisions for this framework (no version/scope filter)
            # This is the full universe of potentially affected decisions.
            all_decision_ids = dependent(
                amendment.framework_id,
                "",           # no version filter — get all decisions for framework
                "",           # no scope filter — get all decisions for framework
            )

        scope_description = amendment.applicability_scope or "framework-wide"

        if amendment.change_scope == AmendmentScope.REPEAL:
            # REPEAL: seal everything; re-evaluation is prohibited
            return ReEvaluationScope(
                amendment_id=amendment.amendment_id,
                framework_id=amendment.framework_id,
                new_version=amendment.new_version,
                sealed_decision_ids=all_decision_ids,
                reevaluation_queue=(),
                applicability_scope=scope_description,
                sealed_reason=(
                    f"REPEAL: provisions removed by amendment {amendment.amendment_id}. "
                    f"Decisions under version {amendment.previous_version} are sealed "
                    "and may not be re-evaluated under the repealed text."
                ),
            )

        if amendment.change_scope == AmendmentScope.CLARIFICATION:
            # CLARIFICATION: seal everything; no re-evaluation
            return ReEvaluationScope(
                amendment_id=amendment.amendment_id,
                framework_id=amendment.framework_id,
                new_version=amendment.new_version,
                sealed_decision_ids=all_decision_ids,
                reevaluation_queue=(),
                applicability_scope=scope_description,
                sealed_reason=(
                    f"CLARIFICATION: amendment {amendment.amendment_id} does not "
                    "alter compliance requirements. All prior decisions remain valid."
                ),
            )

        if amendment.change_scope == AmendmentScope.MAJOR:
            # MAJOR: re-evaluate decisions under the previous version
            prev_version = amendment.previous_version
            if dependent is None:
                prev_decisions: tuple[str, ...] = ()
                other_decisions: tuple[str, ...] = ()
            else:
                # Get all decisions dependent on this framework and previous version
                prev_decisions = dependent(
                    amendment.framework_id, prev_version or "", ""
                )
                # Decisions under other versions are sealed
                other_decisions = tuple(
                    did for did in all_decision_ids if did not in prev_decisions
                )

            return ReEvaluationScope(
                amendment_id=amendment.amendment_id,
                framework_id=amendment.framework_id,
                new_version=amendment.new_version,
                sealed_decision_ids=other_decisions,
                reevaluation_queue=prev_decisions,
                applicability_scope=scope_description,
                sealed_reason=(
                    f"MAJOR amendment from {prev_version} to {amendment.new_version}. "
                    f"Decisions decided under version(s) other than {prev_version} "
                    "remain sealed at their original binding."
                ),
            )

        if amendment.change_scope == AmendmentScope.MINOR:
            # MINOR: re-evaluate only decisions intersecting applicability_scope
            applicability = amendment.applicability_scope
            if dependent is None or not applicability:
                targeted_decisions: tuple[str, ...] = ()
                other_decisions = all_decision_ids
            else:
                targeted_decisions = dependent(
                    amendment.framework_id, "", applicability
                )
                other_decisions = tuple(
                    did for did in all_decision_ids if did not in targeted_decisions
                )

            return ReEvaluationScope(
                amendment_id=amendment.amendment_id,
                framework_id=amendment.framework_id,
                new_version=amendment.new_version,
                sealed_decision_ids=other_decisions,
                reevaluation_queue=targeted_decisions,
                applicability_scope=scope_description,
                sealed_reason=(
                    f"MINOR amendment affecting: {scope_description}. "
                    "Only decisions intersecting the changed provisions require re-evaluation."
                ),
            )

        # Should not reach here — all AmendmentScope values handled above
        raise ValueError(f"Unhandled AmendmentScope: {amendment.change_scope}")

    def get_pending_reevaluations(
        self,
    ) -> list[ReEvaluationTask]:
        """
        Return all pending re-evaluation tasks, sorted oldest first.

        Returns:
            List of ReEvaluationTask with status="pending" or "in_progress".
        """
        tasks = [
            ReEvaluationTask(
                task_id=tid,
                amendment_id=v["amendment_id"],
                framework_id=v["framework_id"],
                new_version=v["new_version"],
                scope=ReEvaluationScope(**v["scope"]),
                created_at=v["created_at"],
                status=v.get("status", "pending"),
            )
            for tid, v in self._pending_tasks.items()
            if v.get("status") in ("pending", "in_progress")
        ]
        tasks.sort(key=lambda t: t.created_at)
        return tasks

    def mark_task_in_progress(self, task_id: str) -> None:
        """Mark a task as in_progress."""
        if task_id in self._pending_tasks:
            self._pending_tasks[task_id]["status"] = "in_progress"

    def mark_task_completed(self, task_id: str) -> None:
        """Mark a task as completed."""
        if task_id in self._pending_tasks:
            self._pending_tasks[task_id]["status"] = "completed"

    # ------------------------------------------------------------------
    # WQ-UNI-182 integration (duck-typed)
    # ------------------------------------------------------------------

    def _route_invalidation(
        self,
        scope: ReEvaluationScope,
        amendment: RegulationAmendment,
    ) -> None:
        """
        Route invalidation signals to TemporalGovernanceRouter (WQ-UNI-182).

        This method is a no-op if _temporal_router is None (WQ-UNI-183 not yet
        implemented). When WQ-UNI-183 is complete, the TemporalGovernanceRouter
        will be injected here and this method will call:
          temporal_router.invalidate_decisions(scope.reevaluation_queue)

        Args:
            scope: The computed re-evaluation scope.
            amendment: The triggering amendment (for logging purposes).
        """
        if self._temporal_router is None:
            return

        # Duck-typed call to WQ-UNI-182 TemporalGovernanceRouter
        # Attribute check avoids AttributeError if method is missing
        invalidate_fn = getattr(self._temporal_router, "invalidate_decisions", None)
        if invalidate_fn is not None:
            invalidate_fn(scope.reevaluation_queue, amendment_id=amendment.amendment_id)
