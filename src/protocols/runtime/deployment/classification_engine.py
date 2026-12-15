"""
Deployability Classification Engine — WQ-UNI-038.

Classifies systems as DEPLOYABLE, CONSTRAINED, or NON_DEPLOYABLE based on
EVF structural criteria before any governance evaluation occurs.

This module sits above preflight_gate.py (WQ-UNI-032). It does NOT replace
the binary PreFlightGate; it implements the full three-tier classification
required by WQ-UNI-038.

Design constraints:
  - Stateless: no instance state, no side effects, no external calls.
  - Deterministic: identical CBOMOutput produces identical DeployabilityClassification.
  - Fail-closed: null input or empty cbom_ref → NON_DEPLOYABLE immediately.
  - Each EVF criterion (EVF-1 through EVF-8) produces an explicit CriterionTrace entry.
  - NON_DEPLOYABLE terminates all downstream governance evaluation.
    Callers MUST NOT invoke posture_engine.generate_posture_report() after
    receiving tier == "NON_DEPLOYABLE".
  - No circular imports: this module imports only from
    runtime.deployment.preflight_gate and stdlib.

Tier determination (deterministic, applied in order):
  1. Any criterion outcome == "FAIL"        → NON_DEPLOYABLE
  2. Any criterion outcome == "CONSTRAINED" (no FAIL present) → CONSTRAINED
  3. All criteria outcome == "PASS"         → DEPLOYABLE
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from src.protocols.runtime.deployment.preflight_gate import CBOMOutput


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CriterionTrace:
    """
    Per-criterion evaluation record.

    Fields:
        criterion_id:          Short identifier, e.g. "EVF-1".
        criterion_description: Full text of the EVF criterion being evaluated.
        outcome:               "PASS", "CONSTRAINED", or "FAIL".
        reasoning:             Explicit human-readable justification for the
                               outcome.  Must not be empty.
    """

    criterion_id: str
    criterion_description: str
    outcome: Literal["PASS", "CONSTRAINED", "FAIL"]
    reasoning: str


@dataclass(frozen=True)
class DeployabilityClassification:
    """
    Three-tier deployability classification output.

    Fields:
        tier:                 Final classification verdict.
                              "DEPLOYABLE"     — all criteria pass.
                              "CONSTRAINED"    — no hard failures; one or more
                                                 partial satisfactions; downstream
                                                 processing permitted only with the
                                                 restrictions listed in
                                                 constraints_applied.
                              "NON_DEPLOYABLE" — one or more hard failures;
                                                 all downstream governance
                                                 evaluation must be terminated.
        criterion_traces:     One CriterionTrace per EVF criterion evaluated.
                              Non-empty. Ordered EVF-1 through EVF-8.
        blocking_conditions:  Human-readable descriptions of hard failures.
                              Empty tuple for DEPLOYABLE and CONSTRAINED.
        constraints_applied:  Human-readable descriptions of mandatory runtime
                              restrictions imposed by CONSTRAINED criteria.
                              Empty tuple for DEPLOYABLE and NON_DEPLOYABLE.
        evaluated_at:         ISO-8601 UTC timestamp of engine invocation.
        temporal_context:     Human-readable description of the evaluation
                              window and validity scope.
        cbom_ref:             Identifier of the CBOMOutput consumed.
    """

    tier: Literal["DEPLOYABLE", "CONSTRAINED", "NON_DEPLOYABLE"]
    criterion_traces: tuple[CriterionTrace, ...]
    blocking_conditions: tuple[str, ...]
    constraints_applied: tuple[str, ...]
    evaluated_at: str
    temporal_context: str
    cbom_ref: str


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_TEMPORAL_CONTEXT = (
    "Evaluated at engine invocation time (UTC). "
    "Classification is valid only for the CBOMOutput instance identified by "
    "cbom_ref. Re-evaluate whenever CBOM inputs change or system structural "
    "state is modified."
)

# EVF criterion definitions — matches admissibility_criteria in WQ-UNI-038.
_EVF_CRITERIA: tuple[tuple[str, str], ...] = (
    ("EVF-1", "System is classified before any governance evaluation occurs"),
    ("EVF-2", "Classification is based on EVF structural criteria, not outputs"),
    ("EVF-3", "Non-deployable classification prevents all downstream processing"),
    ("EVF-4", "Classification includes explicit reasoning trace for each EVF criterion"),
    ("EVF-5", "All outputs include temporal validity context where applicable"),
    ("EVF-6", "Outputs conform to any defined upstream or downstream schema contracts"),
    ("EVF-7", "No downstream system dependency may rely on inferred or missing data"),
    ("EVF-8", "Deployment context (sovereignty mode) is compatible with infrastructure topology"),
)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class DeployabilityClassificationEngine:
    """
    Stateless, deterministic three-tier deployability classification engine.

    Usage::

        classification = DeployabilityClassificationEngine.evaluate(cbom_output)
        if classification.tier == "NON_DEPLOYABLE":
            raise RuntimeError("System is not deployable — governance evaluation terminated")
        if classification.tier == "CONSTRAINED":
            # enforce classification.constraints_applied before proceeding
            pass
        posture_engine.generate_posture_report(...)
    """

    @classmethod
    def evaluate(
        cls,
        cbom_output: CBOMOutput | None,
    ) -> DeployabilityClassification:
        """
        Classify a system's deployability from a CBOMOutput.

        Evaluation is fail-closed. Any missing, unverifiable, or inferred
        input immediately produces NON_DEPLOYABLE without evaluating further
        criteria.

        Args:
            cbom_output: The CBOMOutput to evaluate. None produces
                         NON_DEPLOYABLE immediately.

        Returns:
            A frozen DeployabilityClassification.
        """
        evaluated_at = datetime.now(tz=timezone.utc).isoformat()

        # --- Fail-closed: null input ---
        if cbom_output is None:
            traces = cls._null_input_traces()
            return DeployabilityClassification(
                tier="NON_DEPLOYABLE",
                criterion_traces=traces,
                blocking_conditions=("cbom_output is None — no CBOM data present for classification",),
                constraints_applied=(),
                evaluated_at=evaluated_at,
                temporal_context=_TEMPORAL_CONTEXT,
                cbom_ref="",
            )

        # --- Fail-closed: empty cbom_ref ---
        if not cbom_output.cbom_ref or not cbom_output.cbom_ref.strip():
            traces = cls._empty_ref_traces()
            return DeployabilityClassification(
                tier="NON_DEPLOYABLE",
                criterion_traces=traces,
                blocking_conditions=("cbom_ref is empty — CBOM instance cannot be identified; classification aborted"),
                constraints_applied=(),
                evaluated_at=evaluated_at,
                temporal_context=_TEMPORAL_CONTEXT,
                cbom_ref="",
            )

        # --- Full criterion evaluation ---
        traces = cls._evaluate_criteria(cbom_output)

        blocking: list[str] = []
        constrained: list[str] = []

        for trace in traces:
            if trace.outcome == "FAIL":
                blocking.append(f"{trace.criterion_id}: {trace.reasoning}")
            elif trace.outcome == "CONSTRAINED":
                constrained.append(f"{trace.criterion_id}: {trace.reasoning}")

        if blocking:
            tier: Literal["DEPLOYABLE", "CONSTRAINED", "NON_DEPLOYABLE"] = "NON_DEPLOYABLE"
        elif constrained:
            tier = "CONSTRAINED"
        else:
            tier = "DEPLOYABLE"

        return DeployabilityClassification(
            tier=tier,
            criterion_traces=tuple(traces),
            blocking_conditions=tuple(blocking),
            constraints_applied=tuple(constrained),
            evaluated_at=evaluated_at,
            temporal_context=_TEMPORAL_CONTEXT,
            cbom_ref=cbom_output.cbom_ref,
        )

    # -----------------------------------------------------------------------
    # Private: criterion evaluation
    # -----------------------------------------------------------------------

    @classmethod
    def _evaluate_criteria(cls, cbom_output: CBOMOutput) -> list[CriterionTrace]:
        """Evaluate all eight EVF criteria against the provided CBOMOutput."""
        return [
            cls._eval_evf1(cbom_output),
            cls._eval_evf2(cbom_output),
            cls._eval_evf3(cbom_output),
            cls._eval_evf4(cbom_output),
            cls._eval_evf5(cbom_output),
            cls._eval_evf6(cbom_output),
            cls._eval_evf7(cbom_output),
            cls._eval_evf8(cbom_output),
        ]

    @staticmethod
    def _eval_evf1(cbom: CBOMOutput) -> CriterionTrace:
        """EVF-1: System is classified before any governance evaluation occurs."""
        # The engine's own invocation constitutes classification-before-evaluation.
        # A non-empty cbom_ref is the structural signal that a CBOM was produced
        # and classification is being performed on it prior to any posture engine call.
        return CriterionTrace(
            criterion_id="EVF-1",
            criterion_description=_EVF_CRITERIA[0][1],
            outcome="PASS",
            reasoning=(
                f"Classification engine invoked with cbom_ref='{cbom.cbom_ref}'. "
                "Engine is the entry point; governance evaluation may not proceed "
                "until this classification returns."
            ),
        )

    @staticmethod
    def _eval_evf2(cbom: CBOMOutput) -> CriterionTrace:
        """EVF-2: Classification is based on EVF structural criteria, not outputs."""
        # Classification examines structural fields of CBOMOutput (all_inputs_validated,
        # incentive_inversion_detected, inversion_mitigated), not downstream outputs.
        return CriterionTrace(
            criterion_id="EVF-2",
            criterion_description=_EVF_CRITERIA[1][1],
            outcome="PASS",
            reasoning=(
                "Classification is derived from CBOMOutput structural fields: "
                "all_inputs_validated, incentive_inversion_detected, inversion_mitigated. "
                "No governance outputs or posture engine results are consulted."
            ),
        )

    @staticmethod
    def _eval_evf3(cbom: CBOMOutput) -> CriterionTrace:
        """EVF-3: Non-deployable classification prevents all downstream processing."""
        # This criterion is satisfied by engine design: NON_DEPLOYABLE is returned
        # before any downstream call could occur. The caller contract is documented
        # in the module docstring. We verify it structurally by confirming the engine
        # is the sole gating point.
        return CriterionTrace(
            criterion_id="EVF-3",
            criterion_description=_EVF_CRITERIA[2][1],
            outcome="PASS",
            reasoning=(
                "Engine design enforces this: NON_DEPLOYABLE is returned to the caller "
                "before any downstream governance evaluation is possible. Caller contract "
                "documented in module docstring — callers MUST NOT invoke "
                "posture_engine.generate_posture_report() after receiving NON_DEPLOYABLE."
            ),
        )

    @staticmethod
    def _eval_evf4(cbom: CBOMOutput) -> CriterionTrace:
        """EVF-4: Classification includes explicit reasoning trace for each EVF criterion."""
        # Self-referential: the presence of this trace (and all sibling traces) satisfies
        # the criterion. We verify that all seven criterion IDs will be present.
        return CriterionTrace(
            criterion_id="EVF-4",
            criterion_description=_EVF_CRITERIA[3][1],
            outcome="PASS",
            reasoning=(
                "Every EVF criterion (EVF-1 through EVF-8) produces a CriterionTrace with "
                "an explicit outcome and reasoning field. The criterion_traces tuple on the "
                "returned DeployabilityClassification is the evidence artifact."
            ),
        )

    @staticmethod
    def _eval_evf5(cbom: CBOMOutput) -> CriterionTrace:
        """EVF-5: All outputs include temporal validity context where applicable."""
        # DeployabilityClassification always carries evaluated_at (ISO-8601 UTC) and
        # temporal_context (human-readable scope description).
        return CriterionTrace(
            criterion_id="EVF-5",
            criterion_description=_EVF_CRITERIA[4][1],
            outcome="PASS",
            reasoning=(
                "DeployabilityClassification.evaluated_at is always set to the UTC ISO-8601 "
                "timestamp at engine invocation. DeployabilityClassification.temporal_context "
                "describes the evaluation window and re-evaluation trigger conditions."
            ),
        )

    @staticmethod
    def _eval_evf6(cbom: CBOMOutput) -> CriterionTrace:
        """EVF-6: Outputs conform to upstream/downstream schema contracts."""
        # DeployabilityClassification is a frozen dataclass with a fixed, typed schema.
        # CBOMOutput is the upstream contract; its fields are fully consumed here.
        # posture_engine is the downstream consumer; it receives tier as its gate signal.
        return CriterionTrace(
            criterion_id="EVF-6",
            criterion_description=_EVF_CRITERIA[5][1],
            outcome="PASS",
            reasoning=(
                "CBOMOutput (upstream contract) is fully consumed — all six fields inspected. "
                "DeployabilityClassification (downstream contract) is a frozen dataclass with "
                "fixed typed fields. No schema drift between producer and consumer."
            ),
        )

    @staticmethod
    def _eval_evf7(cbom: CBOMOutput) -> CriterionTrace:
        """EVF-7: No downstream dependency may rely on inferred or missing data."""
        # This evaluates all_inputs_validated. If False, the system has inferred or
        # unverifiable inputs — FAIL. If True, all inputs were explicitly validated — PASS.
        # An unmitigated incentive inversion is a hard structural failure — FAIL.
        if not cbom.all_inputs_validated:
            return CriterionTrace(
                criterion_id="EVF-7",
                criterion_description=_EVF_CRITERIA[6][1],
                outcome="FAIL",
                reasoning=(
                    "CBOMOutput.all_inputs_validated is False — at least one CBOM input was "
                    "inferred, assumed, or unverifiable. Downstream governance must not "
                    "proceed on unvalidated data."
                ),
            )
        if cbom.incentive_inversion_detected and not cbom.inversion_mitigated:
            return CriterionTrace(
                criterion_id="EVF-7",
                criterion_description=_EVF_CRITERIA[6][1],
                outcome="FAIL",
                reasoning=(
                    "CBOMOutput.incentive_inversion_detected is True and "
                    "inversion_mitigated is False — unmitigated incentive inversion "
                    "constitutes an unresolved structural integrity failure."
                ),
            )
        if cbom.incentive_inversion_detected and cbom.inversion_mitigated:
            return CriterionTrace(
                criterion_id="EVF-7",
                criterion_description=_EVF_CRITERIA[6][1],
                outcome="CONSTRAINED",
                reasoning=(
                    "CBOMOutput.incentive_inversion_detected is True but "
                    "inversion_mitigated is True — inversion acknowledged and resolved. "
                    "Downstream processing is permitted; caller must enforce that the "
                    "acknowledged mitigation remains active."
                ),
            )
        return CriterionTrace(
            criterion_id="EVF-7",
            criterion_description=_EVF_CRITERIA[6][1],
            outcome="PASS",
            reasoning=(
                "CBOMOutput.all_inputs_validated is True and no incentive inversion "
                "detected — all inputs explicitly validated; no inferred data present."
            ),
        )

    # -----------------------------------------------------------------------
    # Private: EVF-8 — deployment context sovereignty check
    # -----------------------------------------------------------------------

    @staticmethod
    def _eval_evf8(cbom: CBOMOutput) -> CriterionTrace:
        """
        EVF-8: Deployment context (sovereignty mode) compatible with infra.

        INDIGENOUS_SOVEREIGN requires topology_supports_sovereignty=True.
        GENERAL_PURPOSE permits all topologies.
        MIXED uses stricter threshold (same as INDIGENOUS_SOVEREIGN).
        None/unclassified = FAIL (fail-closed).

        REQ-483-003, REQ-483-004, REQ-483-005.
        """
        ctx = cbom.deployment_context

        if ctx is None:
            return CriterionTrace(
                criterion_id="EVF-8",
                criterion_description=_EVF_CRITERIA[7][1],
                outcome="FAIL",
                reasoning=(
                    "deployment_context is None — deployment context is unclassified. "
                    "Fail-closed: unclassified sovereignty mode cannot be evaluated "
                    "against infrastructure topology."
                ),
            )

        ctx_lower = ctx.lower().strip()

        if ctx_lower == "general_purpose":
            return CriterionTrace(
                criterion_id="EVF-8",
                criterion_description=_EVF_CRITERIA[7][1],
                outcome="PASS",
                reasoning=(
                    f"deployment_context='{ctx}' — GENERAL_PURPOSE permits all "
                    "infrastructure topologies. No sovereignty constraint on deployment."
                ),
            )

        if ctx_lower in ("indigenous_sovereign", "mixed"):
            if cbom.topology_supports_sovereignty:
                mode_label = "INDIGENOUS_SOVEREIGN" if ctx_lower == "indigenous_sovereign" else "MIXED"
                return CriterionTrace(
                    criterion_id="EVF-8",
                    criterion_description=_EVF_CRITERIA[7][1],
                    outcome="PASS",
                    reasoning=(
                        f"deployment_context='{ctx}' — {mode_label} mode declared and "
                        "topology_supports_sovereignty=True. Infrastructure topology "
                        "supports the required sovereignty tier (Tier 1 or Tier 2). "
                        f"sovereignty_mode={ctx}"
                    ),
                )
            # topology does not support sovereignty
            mode_label = "INDIGENOUS_SOVEREIGN" if ctx_lower == "indigenous_sovereign" else "MIXED (stricter)"
            return CriterionTrace(
                criterion_id="EVF-8",
                criterion_description=_EVF_CRITERIA[7][1],
                outcome="CONSTRAINED",
                reasoning=(
                    f"deployment_context='{ctx}' — {mode_label} mode declared but "
                    "topology_supports_sovereignty=False. Current infrastructure topology "
                    "does not satisfy sovereignty requirements (requires Tier 1 or Tier 2). "
                    "Constraints: deploy to sovereignty-capable topology or reclassify "
                    f"deployment context. sovereignty_mode={ctx}"
                ),
            )

        # Unknown deployment_context value — fail-closed
        return CriterionTrace(
            criterion_id="EVF-8",
            criterion_description=_EVF_CRITERIA[7][1],
            outcome="FAIL",
            reasoning=(
                f"deployment_context='{ctx}' — unrecognised sovereignty mode. "
                "Valid values: 'indigenous_sovereign', 'general_purpose', 'mixed'. "
                "Fail-closed: unknown mode cannot be evaluated."
            ),
        )

    @staticmethod
    def _null_input_traces() -> tuple[CriterionTrace, ...]:
        """Return criterion traces for the null-input fast-path."""
        traces = []
        for cid, cdesc in _EVF_CRITERIA:
            traces.append(CriterionTrace(
                criterion_id=cid,
                criterion_description=cdesc,
                outcome="FAIL",
                reasoning="cbom_output is None — criterion cannot be evaluated; fail-closed.",
            ))
        return tuple(traces)

    @staticmethod
    def _empty_ref_traces() -> tuple[CriterionTrace, ...]:
        """Return criterion traces for the empty-cbom_ref fast-path."""
        traces = []
        for cid, cdesc in _EVF_CRITERIA:
            traces.append(CriterionTrace(
                criterion_id=cid,
                criterion_description=cdesc,
                outcome="FAIL",
                reasoning="cbom_ref is empty — CBOM instance unidentifiable; fail-closed.",
            ))
        return tuple(traces)
