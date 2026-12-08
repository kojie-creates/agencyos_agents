"""
WQ-UNI-3363 — Counterfactual Decision Replay Harness.

Extends the existing decision replay infrastructure to support counterfactual
scenarios: what would the outcome be if evidence, consent, authority, risk,
or mode were different?

Builds on:
  - ArtifactReplayEngine (runtime/decision_artifact/replay_engine.py)
  - ReplayResultRecord (runtime/decision_artifact/replay_schema.py)
  - CanonicalDecisionArtifact (runtime/decision_artifact/schema.py)

Design:
  - Counterfactual mutations are declared as deltas against original inputs.
  - The harness replays the decision as if the mutated inputs were original.
  - Results are compared to the original outcome.
  - No system state is altered — read-only replay.
  - Preserves original evidence snapshot for audit comparison.

Mutation dimensions:
  - evidence:       Change evidence origin, completeness, or provenance.
  - consent:        Change consent scope or freshness.
  - authority:      Change authority basis or scope.
  - risk:           Change risk classification or assessment.
  - mode:           Change observe/warn/gate mode.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Mutation dimensions
# ---------------------------------------------------------------------------

class MutationDimension(str, Enum):
    """Dimension of a counterfactual mutation."""
    EVIDENCE = "evidence"
    CONSENT = "consent"
    AUTHORITY = "authority"
    RISK = "risk"
    MODE = "mode"


# ---------------------------------------------------------------------------
# Counterfactual Mutation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CounterfactualMutation:
    """A single mutation to apply during counterfactual replay.

    Fields:
      dimension: MutationDimension value.
      field:     Specific field or property to mutate.
      old_value: Original value (for documentation).
      new_value: Replacement value for replay.
      label:     Human-readable label for this mutation.
    """
    dimension: str
    field: str
    old_value: Any = None
    new_value: Any = None
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "field": self.field,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "label": self.label,
        }


# ---------------------------------------------------------------------------
# Counterfactual Scenario
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CounterfactualScenario:
    """A full counterfactual scenario with one or more mutations.

    Fields:
      scenario_id:    Unique identifier.
      decision_id:    Original decision being replayed.
      label:          Human-readable label (e.g., "What if evidence was unknown?").
      mutations:      List of mutations to apply.
      description:    Free-text description of the scenario.
      created_at:     ISO8601 UTC timestamp.
    """
    scenario_id: str
    decision_id: str
    label: str
    mutations: tuple[CounterfactualMutation, ...] = ()
    description: str = ""
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "decision_id": self.decision_id,
            "label": self.label,
            "mutations": [m.to_dict() for m in self.mutations],
            "description": self.description,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Counterfactual Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CounterfactualResult:
    """Result of a counterfactual replay.

    Fields:
      result_id:            Unique identifier.
      scenario_id:          Links to CounterfactualScenario.
      decision_id:          Original decision replayed.
      original_outcome:     Outcome of the original decision.
      counterfactual_outcome: Outcome under counterfactual conditions.
      outcome_changed:      True if original != counterfactual outcome.
      determinism_mode:     Determinism mode used ("STRICT" or "BOUNDED").
      variance_detected:    True if replay produced variance (BOUNDED mode).
      performed_at:         ISO8601 UTC timestamp.
      error:                Error message if replay failed, None otherwise.
    """
    result_id: str
    scenario_id: str
    decision_id: str
    original_outcome: str
    counterfactual_outcome: str
    outcome_changed: bool
    determinism_mode: str = "STRICT"
    variance_detected: bool = False
    performed_at: str = ""
    error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "result_id": self.result_id,
            "scenario_id": self.scenario_id,
            "decision_id": self.decision_id,
            "original_outcome": self.original_outcome,
            "counterfactual_outcome": self.counterfactual_outcome,
            "outcome_changed": self.outcome_changed,
            "determinism_mode": self.determinism_mode,
            "variance_detected": self.variance_detected,
            "performed_at": self.performed_at,
            "error": self.error,
        }


# ---------------------------------------------------------------------------
# Presets — common counterfactual scenarios
# ---------------------------------------------------------------------------

def evidence_unknown_scenario(decision_id: str) -> CounterfactualScenario:
    """What if evidence origin was unknown?"""
    return CounterfactualScenario(
        scenario_id=uuid.uuid4().hex,
        decision_id=decision_id,
        label="Evidence origin degraded to unknown",
        mutations=(
            CounterfactualMutation(
                dimension=MutationDimension.EVIDENCE.value,
                field="evidence_origin",
                new_value="unknown",
                label="Set evidence_origin to unknown",
            ),
        ),
        description="Tests whether the decision outcome changes when "
                    "evidence origin is degraded to unknown.",
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def evidence_disputed_scenario(decision_id: str) -> CounterfactualScenario:
    """What if evidence origin was disputed?"""
    return CounterfactualScenario(
        scenario_id=uuid.uuid4().hex,
        decision_id=decision_id,
        label="Evidence origin degraded to disputed",
        mutations=(
            CounterfactualMutation(
                dimension=MutationDimension.EVIDENCE.value,
                field="evidence_origin",
                new_value="disputed",
                label="Set evidence_origin to disputed",
            ),
        ),
        description="Tests whether the decision outcome changes when "
                    "evidence origin is degraded to disputed.",
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def authority_removed_scenario(decision_id: str) -> CounterfactualScenario:
    """What if the approving authority was unavailable?"""
    return CounterfactualScenario(
        scenario_id=uuid.uuid4().hex,
        decision_id=decision_id,
        label="Approving authority removed",
        mutations=(
            CounterfactualMutation(
                dimension=MutationDimension.AUTHORITY.value,
                field="authority_basis",
                new_value=None,
                label="Set authority_basis to None",
            ),
        ),
        description="Tests whether the decision outcome changes when "
                    "the approving authority is unavailable.",
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def risk_upgraded_scenario(decision_id: str) -> CounterfactualScenario:
    """What if risk classification was upgraded to high_risk?"""
    return CounterfactualScenario(
        scenario_id=uuid.uuid4().hex,
        decision_id=decision_id,
        label="Risk upgraded to high_risk",
        mutations=(
            CounterfactualMutation(
                dimension=MutationDimension.RISK.value,
                field="classification",
                new_value="high_risk",
                label="Set classification to high_risk",
            ),
        ),
        description="Tests whether the decision outcome changes when "
                    "risk classification is upgraded to high_risk.",
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def consent_withdrawn_scenario(decision_id: str) -> CounterfactualScenario:
    """What if consent was withdrawn?"""
    return CounterfactualScenario(
        scenario_id=uuid.uuid4().hex,
        decision_id=decision_id,
        label="Consent withdrawn",
        mutations=(
            CounterfactualMutation(
                dimension=MutationDimension.CONSENT.value,
                field="consent_status",
                new_value="withdrawn",
                label="Set consent_status to withdrawn",
            ),
        ),
        description="Tests whether the decision outcome changes when "
                    "consent is withdrawn.",
        created_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Counterfactual Replay Harness
# ---------------------------------------------------------------------------

class CounterfactualReplayHarness:
    """Runs counterfactual replay scenarios against decision artifacts.

    This harness does NOT re-execute the full ArtifactReplayEngine.
    Instead, it provides the scenario structure, mutation application,
    and outcome comparison. The actual replay is delegated to the
    caller, who uses ArtifactReplayEngine or a similar mechanism.

    Design rationale:
      - Counterfactual replay requires mutated inputs that the replay
        engine cannot produce internally.
      - The harness handles scenario management, result tracking, and
        comparison.
      - Delegates actual re-evaluation to the caller, who can inject
        mutated parameters into the appropriate replay mechanism.

    Usage::

        harness = CounterfactualReplayHarness()
        scenario = evidence_unknown_scenario("dec-001")

        # Caller applies mutations to their replay mechanism
        # and reports the result back:
        result = harness.record_result(
            scenario_id=scenario.scenario_id,
            decision_id="dec-001",
            original_outcome="block",
            counterfactual_outcome="allow",
            determinism_mode="STRICT",
        )

        # Compare original vs counterfactual
        print(result.outcome_changed)  # True
    """

    def __init__(self) -> None:
        self._scenarios: dict[str, CounterfactualScenario] = {}
        self._results: dict[str, CounterfactualResult] = {}

    # ------------------------------------------------------------------ #
    # Scenario management
    # ------------------------------------------------------------------ #

    def register_scenario(self, scenario: CounterfactualScenario) -> None:
        """Register a counterfactual scenario for tracking."""
        self._scenarios[scenario.scenario_id] = scenario

    def get_scenario(self, scenario_id: str) -> Optional[CounterfactualScenario]:
        """Get a registered scenario by ID."""
        return self._scenarios.get(scenario_id)

    def get_scenarios_for_decision(self, decision_id: str) -> list[CounterfactualScenario]:
        """Get all scenarios for a decision."""
        return [
            s for s in self._scenarios.values()
            if s.decision_id == decision_id
        ]

    # ------------------------------------------------------------------ #
    # Result recording
    # ------------------------------------------------------------------ #

    def record_result(
        self,
        scenario_id: str,
        decision_id: str,
        original_outcome: str,
        counterfactual_outcome: str,
        determinism_mode: str = "STRICT",
        variance_detected: bool = False,
        error: Optional[str] = None,
        *,
        now_fn=None,
    ) -> CounterfactualResult:
        """Record the result of a counterfactual replay.

        Parameters:
            scenario_id:           ID of the CounterfactualScenario.
            decision_id:           Original decision ID.
            original_outcome:      Outcome of original decision.
            counterfactual_outcome: Outcome under counterfactual conditions.
            determinism_mode:      "STRICT" or "BOUNDED".
            variance_detected:     True if replay had BOUNDED-mode variance.
            error:                 Error message if replay failed.
            now_fn:                Optional time source.

        Returns:
            Frozen CounterfactualResult.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))

        outcome_changed = (
            original_outcome != counterfactual_outcome
            if error is None
            else False
        )

        result = CounterfactualResult(
            result_id=uuid.uuid4().hex,
            scenario_id=scenario_id,
            decision_id=decision_id,
            original_outcome=original_outcome,
            counterfactual_outcome=counterfactual_outcome,
            outcome_changed=outcome_changed,
            determinism_mode=determinism_mode,
            variance_detected=variance_detected,
            performed_at=_now().isoformat(),
            error=error,
        )

        self._results[result.result_id] = result
        return result

    # ------------------------------------------------------------------ #
    # Query
    # ------------------------------------------------------------------ #

    def get_result(self, result_id: str) -> Optional[CounterfactualResult]:
        """Get a counterfactual result by ID."""
        return self._results.get(result_id)

    def get_results_for_decision(self, decision_id: str) -> list[CounterfactualResult]:
        """Get all counterfactual results for a decision."""
        return [
            r for r in self._results.values()
            if r.decision_id == decision_id
        ]

    def get_results_for_scenario(self, scenario_id: str) -> list[CounterfactualResult]:
        """Get all results for a scenario."""
        return [
            r for r in self._results.values()
            if r.scenario_id == scenario_id
        ]

    def list_all_scenarios(self) -> list[CounterfactualScenario]:
        """Return all registered scenarios."""
        return list(self._scenarios.values())

    def list_all_results(self) -> list[CounterfactualResult]:
        """Return all recorded results."""
        return list(self._results.values())
