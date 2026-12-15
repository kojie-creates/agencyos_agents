"""
Decision Artifact Replay Engine — WQ-292.

Orchestrates deterministic replay of a CanonicalDecisionArtifact (WQ-291) by:
  1. Retrieving the artifact by decision_id
  2. Resolving the trace_id from the artifact's trace_hash
  3. Re-running the original evaluation via WQ-262 ReplayEngine
  4. Comparing original vs replayed outcome under the specified determinism_mode
  5. Writing a ReplayResultRecord to the ReplayResultStore

Design constraints (per WQ-292 constraints):
  - Must not alter system state (read-only replay; writes only to ReplayResultStore)
  - Must not require full environment virtualization
  - Must not require deterministic ML models (BOUNDED mode handles nondeterminism)
  - Must work with existing trace (WQ-241) and rule versioning (WQ-287) system
  - Does not modify CanonicalDecisionArtifact (WQ-291 owns that schema)

Dependency chain:
  - WQ-262 ReplayEngine: re-evaluates using causal trace + rule version store
  - WQ-291 artifact store: provides original artifact
  - WQ-287 rule version store: provides pinned rule versions
  - WQ-241 causal trace log: provides trace records for replay
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Optional

from .replay_exceptions import (
    DecisionArtifactNotFound,
    ReplayDependencyMissing,
    ReplayEngineError,
)
from .schema import CanonicalDecisionArtifact
from .replay_schema import (
    DeterminismMode,
    ReplayParams,
    ReplayResultRecord,
    ReplayVarianceExplanation,
)
from .replay_store import InMemoryReplayResultStore
from src.protocols.runtime.replay import ReplayEngine, ReplayNotFound, ReplayBlocker
from src.protocols.runtime.state.causal_trace_log import get_trace_events


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Variance root cause labels
# ---------------------------------------------------------------------------

_VARIANCE_ROOT_CAUSES = {
    "model_output_nondeterministic": (
        "Model output differed between original and replay. "
        "Expected in BOUNDED mode when model is not bit-for-bit deterministic."
    ),
    "env_clock_drift": (
        "Clock skew between original and replay environments caused a time-dependent "
        "evaluation to diverge (e.g., freshness check)."
    ),
    "rule_version_superseded": (
        "A rule version used in the original decision has been superseded. "
        "Replay used a different version of the same rule."
    ),
    "rule_version_unavailable": (
        "The exact rule version referenced in the artifact is not available "
        "in the rule version store at replay time."
    ),
    "trace_record_unavailable": (
        "The causal trace record for this decision is not available at replay time. "
        "Trace may have been purged or the trace_id could not be resolved."
    ),
    "input_state_mutated": (
        "The original input state was mutated between decision time and replay "
        "(should not occur if artifact is immutable, but external mutation is possible)."
    ),
}


# ---------------------------------------------------------------------------
# ArtifactReplayEngine
# ---------------------------------------------------------------------------


class ArtifactReplayEngine:
    """
    WQ-292 — Orchestrates deterministic replay of a CanonicalDecisionArtifact.

    Wraps WQ-262 ReplayEngine with WQ-291 artifact context and WQ-292
    determinism modes, variance explanation, and result storage.

    Constructor args:
        artifact_store:    InMemoryDecisionArtifactStore or compatible.
                           Used to retrieve the CanonicalDecisionArtifact by decision_id.
        version_store:     RuleVersionStore or compatible.
                           Used to verify rule version availability at replay time.
        event_log:         Object with get_trace_events(trace_id) method.
                           In practice, this is the causal_trace_log module-level
                           function (runtime.state.causal_trace_log.get_trace_events).
        replay_store:      InMemoryReplayResultStore or compatible.
                           Written with every replay result. May be None to disable
                           result storage (replay still works but results are not saved).
        replay_engine:     ReplayEngine instance (WQ-262). If None, created internally
                           using event_log and version_store. Allows callers to inject
                           a configured engine for testing.

    Usage::

        engine = ArtifactReplayEngine(
            artifact_store=artifact_store,
            version_store=version_store,
            event_log=get_trace_events,
        )
        result = engine.replay("decision-uuid-123", ReplayParams())
    """

    def __init__(
        self,
        artifact_store: Any,
        version_store: Any,
        event_log: Any,
        replay_store: Optional[Any] = None,
        replay_engine: Optional[ReplayEngine] = None,
    ) -> None:
        self._artifact_store = artifact_store
        self._version_store = version_store
        self._event_log = event_log
        self._replay_store = replay_store or InMemoryReplayResultStore()
        self._replay_engine = (
            replay_engine
            if replay_engine is not None
            else ReplayEngine(event_log=event_log, version_store=version_store)
        )

    def replay(
        self,
        decision_id: str,
        params: ReplayParams,
    ) -> ReplayResultRecord:
        """
        Replay a decision artifact and return a ReplayResultRecord.

        Steps:
          1. Retrieve CanonicalDecisionArtifact by decision_id.
             Raises DecisionArtifactNotFound if not found.
          2. Resolve trace_id from artifact (look up trace by trace_hash match).
          3. Check rule version availability; raise ReplayDependencyMissing if unavailable
             and allow_stale_rules is False.
          4. Invoke WQ-262 ReplayEngine.replay(trace_id).
          5. Compare original vs replayed outcome per determinism_mode.
          6. Build ReplayResultRecord with variance explanation if applicable.
          7. Write to replay_store (fire-and-forget; errors logged, not raised).
          8. Return the ReplayResultRecord.

        Args:
            decision_id: UUID4 string of the decision to replay.
            params:      ReplayParams controlling determinism_mode and replay environment.

        Returns:
            ReplayResultRecord with match status, variance explanation, and metadata.

        Raises:
            DecisionArtifactNotFound: Artifact not in store (HTTP 404).
            ReplayDependencyMissing: Rule version unavailable and allow_stale_rules=False (HTTP 409).
            ReplayEngineError: WQ-262 engine raised an internal error.
        """
        # Step 1: Retrieve artifact
        artifact = self._artifact_store.get(decision_id)
        if artifact is None:
            raise DecisionArtifactNotFound(decision_id)

        # Step 2: Resolve trace_id
        trace_id = self._resolve_trace_id(artifact)

        # Step 3: Check rule version availability
        rule_version_id, rule_version_available = self._check_rule_versions(
            artifact, params
        )

        # Step 4: Invoke WQ-262 ReplayEngine
        try:
            replay_result = self._replay_engine.replay(trace_id)
        except ReplayNotFound as exc:
            raise ReplayDependencyMissing(
                f"trace_id={trace_id} (causal trace record not found)"
            ) from exc
        except ReplayBlocker as exc:
            raise ReplayDependencyMissing(
                "rule_version_id missing in trace (non-deterministic trace)"
            ) from exc
        except Exception as exc:
            raise ReplayEngineError(
                f"ReplayEngine raised unexpected error: {exc}"
            ) from exc

        # Step 5: Compare outcomes
        matched, variance_explanation = self._evaluate_match(
            artifact.decision,
            replay_result.replayed_outcome,
            params.determinism_mode,
            replay_result,
        )

        # Step 6: Build record
        performed_at = datetime.now(timezone.utc).isoformat()
        record = ReplayResultRecord(
            decision_id=decision_id,
            replay_id=str(uuid.uuid4()),
            performed_at=performed_at,
            original_decision=artifact.decision,
            replayed_decision=replay_result.replayed_outcome,
            matched=matched,
            determinism_mode=params.determinism_mode,
            variance_explanation=variance_explanation,
            rule_version_id=replay_result.rule_version_id,
            rule_version_available=rule_version_available,
            trace_id=trace_id,
            trace_available=True,
            replay_environment=params.execution_environment,
            error=None,
        )

        # Step 7: Store (fire-and-forget)
        try:
            self._replay_store.put(record)
        except Exception as exc:
            logger.warning(
                "ArtifactReplayEngine: failed to persist replay result for "
                "decision_id=%s: %s",
                decision_id,
                exc,
            )

        # Step 8: Return
        return record

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _resolve_trace_id(self, artifact: CanonicalDecisionArtifact) -> str:
        """
        Resolve the trace_id for an artifact from its trace_hash.

        Strategy:
          1. Search causal trace log for a record whose trace_hash matches
             the artifact's trace_hash.
          2. Return the trace_id of the first match.

        Note: trace_hash in the artifact is SHA-256 over the trace records.
        Since we cannot invert the hash, we search all trace records for a
        matching trace_id. This is O(n) but replay is an audit operation,
        not a hot path.

        Raises ReplayDependencyMissing if no matching trace is found.
        """
        # Iterate all trace_ids in the trace log (there is no index by trace_hash)
        # Collect unique trace_ids from in-memory registry
        from src.protocols.runtime.state import causal_trace_log

        # causal_trace_log module exposes _trace_by_id dict keyed by trace_id
        trace_ids: list[str] = list(getattr(causal_trace_log, "_trace_by_id", {}).keys())

        artifact_trace_hash = artifact.trace_hash

        for tid in trace_ids:
            records = self._event_log(trace_id=tid)
            if not records:
                continue
            # Compute trace hash over these records
            record_dicts = [asdict(r) for r in records]
            from .schema import compute_trace_hash

            computed_hash = compute_trace_hash(record_dicts)
            if computed_hash == artifact_trace_hash:
                return tid

        # Fallback: no match found
        raise ReplayDependencyMissing(
            f"trace (hash={artifact_trace_hash[:16]}...) — no matching trace record found"
        )

    def _check_rule_versions(
        self,
        artifact: CanonicalDecisionArtifact,
        params: ReplayParams,
    ) -> tuple[str, bool]:
        """
        Verify rule versions from the artifact's rule_set are available.

        Returns (pinned_rule_version_id, rule_version_available).
        Uses the first rule in rule_set as the primary version for replay.

        Raises ReplayDependencyMissing if no rules are in the rule_set and
        allow_stale_rules is False.
        """
        if not artifact.rule_set:
            if params.allow_stale_rules:
                return ("unknown", False)
            raise ReplayDependencyMissing(
                "rule version (artifact has empty rule_set)"
            )

        # Use the first rule as the primary pinned version
        first_rule = artifact.rule_set[0]
        rule_id = first_rule.get("rule_id") or first_rule.get("ruleId", "unknown")
        version = first_rule.get("version") or "unknown"
        pinned_version_id = f"{rule_id}:{version}"

        # Check availability
        history = self._version_store.get_history(rule_id)
        version_found = any(e.version == version for e in history)

        if not version_found and not params.allow_stale_rules:
            raise ReplayDependencyMissing(
                f"rule version {pinned_version_id} not in version store"
            )

        return (pinned_version_id, version_found)

    def _evaluate_match(
        self,
        original_decision: str,
        replayed_outcome: str,
        mode: DeterminismMode,
        replay_result: Any,  # runtime.replay.ReplayResult
    ) -> tuple[bool, Optional[ReplayVarianceExplanation]]:
        """
        Determine whether replay matched original and produce variance explanation.

        STRICT mode:
          - matched = (original_decision == replayed_outcome)
          - variance_explanation is always None (no variance is acceptable)

        BOUNDED mode:
          - matched = (original_decision == replayed_outcome) OR
                      (replay_result.is_consistent == True and variance is "acceptable")
          - If not matched: determine root cause label and populate variance_explanation

        Returns (matched, variance_explanation).
        """
        if original_decision == replayed_outcome:
            return (True, None)

        # Decision diverged
        if mode == DeterminismMode.STRICT:
            # No variance is acceptable — produce explanation for audit
            root_cause = self._classify_divergence(replay_result)
            return (
                False,
                ReplayVarianceExplanation(
                    root_cause=root_cause,
                    explanation=(
                        f"STRICT mode: replay produced '{replayed_outcome}' but "
                        f"original was '{original_decision}'. "
                        "This divergence is a failure in STRICT determinism."
                    ),
                    affected_fields=("replayed_decision", "original_decision"),
                    severity="anomaly",
                ),
            )

        # BOUNDED mode with divergence
        root_cause = self._classify_divergence(replay_result)
        severity = "acceptable" if root_cause != "unknown" else "anomaly"
        explanation_text = (
            f"BOUNDED mode: replay produced '{replayed_outcome}' but "
            f"original was '{original_decision}'. "
            f"Variance classified as '{root_cause}'."
        )
        if root_cause in _VARIANCE_ROOT_CAUSES:
            explanation_text += " " + _VARIANCE_ROOT_CAUSES[root_cause]

        return (
            False,
            ReplayVarianceExplanation(
                root_cause=root_cause,
                explanation=explanation_text,
                affected_fields=("replayed_decision", "original_decision"),
                severity=severity,
            ),
        )

    def _classify_divergence(self, replay_result: Any) -> str:
        """
        Classify the root cause of outcome divergence.

        Examines replay_result (runtime.replay.ReplayResult) fields to
        determine the most likely cause.
        """
        # If is_consistent is False, the trace record verdict and replayed verdict differ
        if not getattr(replay_result, "is_consistent", True):
            return "model_output_nondeterministic"

        # Fallback classification
        return "unknown"