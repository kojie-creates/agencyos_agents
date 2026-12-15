"""
Replay schema — WQ-292.

Extends the CanonicalDecisionArtifact system with:
  - DeterminismMode enum (STRICT / BOUNDED)
  - ReplayParams: determinism_mode, model_id, execution_environment
  - ReplayResultRecord: stored result of a replay validation
  - ReplayVarianceExplanation: variance detail when in BOUNDED mode

Design constraints (per WQ-292 constraints):
  - Do not modify CanonicalDecisionArtifact (WQ-291 owns it)
  - Extension via composition, not inheritance mutation
  - Replay must not alter system state
  - No environment virtualization required
  - Must work with existing trace and rule system (WQ-262)
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Determinism mode
# ---------------------------------------------------------------------------


class DeterminismMode(str, enum.Enum):
    """
    WQ-292 — Reproducibility guarantee level for a decision artifact.

    STRICT:
        The decision is fully deterministic given the same inputs, rule versions,
        and execution environment. Replay MUST produce bit-for-bit identical
        outcome. Any variance is a failure.

    BOUNDED:
        The decision involves components (e.g., ML model outputs) that are not
        bit-for-bit reproducible across runs. Replay MUST still validate the
        decision logic path but variance is expected and MUST be explained via
        variance_explanation. The replay is considered successful if the
        decision logic is consistent and variance has a documented root cause.

    Notes:
        - determinism_mode is stored on ReplayParams, not on the artifact itself
          (artifact is WQ-291 immutable, owned solely by that work item).
        - model_id and execution_environment are provided by the caller of the
          replay endpoint to bound the replay environment.
        - variance_explanation is populated by the replay engine when
          determinism_mode is BOUNDED and outcome variance is detected.
    """

    STRICT = "STRICT"
    BOUNDED = "BOUNDED"


# ---------------------------------------------------------------------------
# Replay parameters
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReplayParams:
    """
    WQ-292 — Parameters for a decision replay request.

    Passed to the replay endpoint (POST /api/decision/:id/replay) as JSON body.

    Attributes:
        determinism_mode:   STRICT or BOUNDED. Determines how outcome variance
                            is evaluated. Default: STRICT.
        model_id:          Optional model identifier (e.g., "gpt-4o-2025-01-01")
                            used in the original decision. Stored in
                            execution_environment for BOUNDED mode alignment.
        execution_environment: Arbitrary key/value pairs describing the runtime
                            environment at replay time (host, python version,
                            model_id, etc.). Used to detect environmental
                            drift between original decision and replay.
        allow_stale_rules:  When True, permit replay even if the rule version
                            used in the original decision is no longer current
                            (rule version pinning is still enforced). When False
                            (default), replay fails if the rule version is
                            missing entirely. Default: False.
    """

    determinism_mode: DeterminismMode = DeterminismMode.STRICT
    model_id: Optional[str] = None
    execution_environment: dict[str, Any] = field(default_factory=dict)
    allow_stale_rules: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "determinism_mode": self.determinism_mode.value,
            "model_id": self.model_id,
            "execution_environment": dict(self.execution_environment),
            "allow_stale_rules": self.allow_stale_rules,
        }


# ---------------------------------------------------------------------------
# Variance explanation (WQ-292 task: variance_explanation)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReplayVarianceExplanation:
    """
    WQ-292 — Documents why a BOUNDED-mode replay produced variance.

    Produced when:
        - ReplayEngine returns is_consistent=False (WQ-262)
        - AND determinism_mode is BOUNDED
        - AND a plausible, documented root cause exists

    Attributes:
        root_cause:       Short label for the class of variance
                         (e.g., "model_output_nondeterministic", "env_clock_drift",
                         "rule_version_superseded", "input_state_mutated").
        explanation:     Human-readable description of the variance and why it
                         is acceptable in BOUNDED mode.
        affected_fields: List of field paths that differed between original
                         and replay (e.g., ["replayed_outcome", "rule_evaluation"]).
        severity:        "acceptable" or "anomaly". Acceptable means the
                         variance is documented and within BOUNDED tolerance.
                         Anomaly means the variance is unexplained or suggests
                         a system issue beyond expected nondeterminism.
    """

    root_cause: str
    explanation: str
    affected_fields: tuple[str, ...]
    severity: str  # "acceptable" | "anomaly"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "root_cause": self.root_cause,
            "explanation": self.explanation,
            "affected_fields": list(self.affected_fields),
            "severity": self.severity,
        }


# ---------------------------------------------------------------------------
# Replay result record (WQ-292 task: Store replay validation result)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReplayResultRecord:
    """
    WQ-292 — Stored result of a decision replay validation.

    Written to the ReplayResultStore on POST /api/decision/:id/replay.
    Read-only after writing. Never modifies the original artifact.

    Attributes:
        decision_id:        UUID4 string — matches the CanonicalDecisionArtifact
                            being replayed.
        replay_id:          UUID4 string — unique identifier for this replay run.
        performed_at:       ISO8601 UTC — when the replay was executed.
        original_decision:  Decision outcome string from the original artifact
                            (e.g., "pass", "block").
        replayed_decision:  Decision outcome string produced by re-evaluation.
        matched:            True when original and replayed decisions are identical
                            (STRICT mode) or within BOUNDED tolerance (BOUNDED mode
                            with acceptable variance).
        determinism_mode:   DeterminismMode used for this replay.
        variance_explanation: None when matched=True. Populated when
                            matched=False and determinism_mode is BOUNDED.
        rule_version_id:    The pinned rule version used for replay
                            (e.g., "GOV-R001:1.0.0").
        rule_version_available: True if the rule version was found in the store.
        trace_id:          The trace_id used for replay (resolved from artifact's
                            trace_hash context).
        trace_available:    True if trace records were found and used.
        replay_environment: Dict describing the replay execution environment
                            (from ReplayParams.execution_environment).
        error:              None when replay succeeded. Human-readable error
                            message when replay failed (e.g., dependency missing).
    """

    decision_id: str
    replay_id: str
    performed_at: str
    original_decision: str
    replayed_decision: str
    matched: bool
    determinism_mode: DeterminismMode
    variance_explanation: Optional[ReplayVarianceExplanation]
    rule_version_id: str
    rule_version_available: bool
    trace_id: Optional[str]
    trace_available: bool
    replay_environment: dict[str, Any]
    error: Optional[str]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict representation."""
        return {
            "decision_id": self.decision_id,
            "replay_id": self.replay_id,
            "performed_at": self.performed_at,
            "original_decision": self.original_decision,
            "replayed_decision": self.replayed_decision,
            "matched": self.matched,
            "determinism_mode": self.determinism_mode.value,
            "variance_explanation": (
                self.variance_explanation.to_dict()
                if self.variance_explanation is not None
                else None
            ),
            "rule_version_id": self.rule_version_id,
            "rule_version_available": self.rule_version_available,
            "trace_id": self.trace_id,
            "trace_available": self.trace_available,
            "replay_environment": dict(self.replay_environment),
            "error": self.error,
        }