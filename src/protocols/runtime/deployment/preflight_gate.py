"""
Pre-Flight Deployability Gate — WQ-UNI-032.

Classifies whether a system is DEPLOYABLE or NON_DEPLOYABLE based on a
CBOMOutput produced by WQ-UNI-001.

Design authority: Architect structural design recorded in Notion page
3424eebe-a4c1-8054-8f09-e26b331131f3.

Rules enforced at this gate:
  - Fail-closed: any missing, unverifiable, or inferred input field
    produces NON_DEPLOYABLE — never a silent skip.
  - Deterministic: identical CBOMOutput produces identical DeployabilityVerdict.
  - No side effects: gate does not mutate state, write logs, or call external
    systems.
  - Incentive inversion detected and unmitigated → NON_DEPLOYABLE.
  - NON_DEPLOYABLE verdict terminates the evaluation chain; callers must NOT
    invoke posture_engine.generate_posture_report() after receiving
    NON_DEPLOYABLE (see posture_engine.py line 16 for the documented
    caller responsibility).
  - No circular imports: this module imports only from the deployment package.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal


# ---------------------------------------------------------------------------
# CBOMOutput — stub interface for WQ-UNI-001.
#
# WQ-UNI-001 has not been delivered yet; this dataclass defines the minimum
# contract that the pre-flight gate consumes.  When WQ-UNI-001 lands, its
# output type must satisfy (or be adapted to) this interface.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CBOMOutput:
    """
    Minimum CBOM interface consumed by PreFlightGate.

    Fields:
        cbom_ref:                     Stable identifier for this CBOM instance.
                                      Must be a non-empty string.
        all_inputs_validated:         True when every input that contributed to
                                      this CBOM was explicitly validated.
                                      False means at least one input was
                                      inferred, assumed, or unverifiable.
        incentive_inversion_detected: True when an incentive inversion was
                                      found during CBOM evaluation.
        inversion_mitigated:          True when a detected inversion has been
                                      resolved by an acknowledged mitigation.
                                      Irrelevant (and ignored) when
                                      incentive_inversion_detected is False.
        deployment_context:           Sovereignty mode for this CBOM.
                                      One of: "indigenous_sovereign",
                                      "general_purpose", "mixed", or None
                                      (unclassified). EVF-8 evaluates this
                                      against infrastructure capabilities.
                                      WQ-UNI-483.
        topology_supports_sovereignty: True when the Pillar 5 topology
                                      registry confirms the infrastructure
                                      supports the declared sovereignty mode.
                                      Pre-resolved by caller before engine
                                      invocation; the classification engine
                                      is stateless and does not call the
                                      registry directly. WQ-UNI-483.
    """

    cbom_ref: str
    all_inputs_validated: bool
    incentive_inversion_detected: bool
    inversion_mitigated: bool
    deployment_context: str | None = None                            # WQ-UNI-483
    topology_supports_sovereignty: bool = False                      # WQ-UNI-483


# ---------------------------------------------------------------------------
# DeployabilityVerdict — gate output.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DeployabilityVerdict:
    """
    Frozen, deterministic deployability classification.

    Fields:
        verdict:             "DEPLOYABLE" or "NON_DEPLOYABLE".
        reason:              Machine-readable reason code string.
        blocking_conditions: Ordered list of conditions that caused
                             NON_DEPLOYABLE.  Empty list for DEPLOYABLE.
        evaluated_at:        ISO-8601 UTC timestamp of gate evaluation.
        temporal_context:    Human-readable description of the evaluation
                             window and any temporal constraints.
        cbom_ref:            Identifier of the CBOMOutput consumed.
    """

    verdict: Literal["DEPLOYABLE", "NON_DEPLOYABLE"]
    reason: str
    blocking_conditions: tuple[str, ...]
    evaluated_at: str
    temporal_context: str
    cbom_ref: str


# ---------------------------------------------------------------------------
# PreFlightGate
# ---------------------------------------------------------------------------

_TEMPORAL_CONTEXT = (
    "Evaluated at gate invocation time (UTC). "
    "Verdict is valid only for the CBOMOutput instance identified by cbom_ref. "
    "Re-evaluate when CBOM inputs change."
)


class PreFlightGate:
    """
    Stateless, deterministic pre-flight deployability gate.

    Usage::

        verdict = PreFlightGate.evaluate(cbom_output)
        if verdict.verdict != "DEPLOYABLE":
            raise RuntimeError("System is not deployable")
        posture_engine.generate_posture_report(...)
    """

    @staticmethod
    def evaluate(cbom_output: CBOMOutput | None) -> DeployabilityVerdict:
        """
        Classify deployability from a CBOMOutput.

        Evaluation is fail-closed and all-or-nothing:

        1. cbom_output is None                            → NON_DEPLOYABLE
        2. cbom_ref is empty/missing                      → NON_DEPLOYABLE
        3. not all_inputs_validated                       → NON_DEPLOYABLE
        4. incentive_inversion_detected and not mitigated → NON_DEPLOYABLE
        5. All checks pass                                → DEPLOYABLE

        Returns a frozen DeployabilityVerdict.  Callers must not proceed to
        downstream governance evaluation when verdict == "NON_DEPLOYABLE".
        """
        evaluated_at = datetime.now(tz=timezone.utc).isoformat()
        blocking: list[str] = []

        # --- Gate check 1: null input ---
        if cbom_output is None:
            return DeployabilityVerdict(
                verdict="NON_DEPLOYABLE",
                reason="cbom_output_missing",
                blocking_conditions=("cbom_output is None — no CBOM data to evaluate",),
                evaluated_at=evaluated_at,
                temporal_context=_TEMPORAL_CONTEXT,
                cbom_ref="",
            )

        # --- Gate check 2: empty cbom_ref ---
        if not cbom_output.cbom_ref or not cbom_output.cbom_ref.strip():
            blocking.append("cbom_ref is empty — CBOM instance cannot be identified")

        # --- Gate check 3: unvalidated inputs ---
        if not cbom_output.all_inputs_validated:
            blocking.append(
                "all_inputs_validated is False — at least one CBOM input was "
                "inferred, assumed, or unverifiable"
            )

        # --- Gate check 4: unmitigated incentive inversion ---
        if cbom_output.incentive_inversion_detected and not cbom_output.inversion_mitigated:
            blocking.append(
                "incentive_inversion_detected is True and inversion_mitigated is False — "
                "unmitigated incentive inversion present"
            )

        if blocking:
            return DeployabilityVerdict(
                verdict="NON_DEPLOYABLE",
                reason="blocking_conditions_present",
                blocking_conditions=tuple(blocking),
                evaluated_at=evaluated_at,
                temporal_context=_TEMPORAL_CONTEXT,
                cbom_ref=cbom_output.cbom_ref,
            )

        return DeployabilityVerdict(
            verdict="DEPLOYABLE",
            reason="all_conditions_satisfied",
            blocking_conditions=(),
            evaluated_at=evaluated_at,
            temporal_context=_TEMPORAL_CONTEXT,
            cbom_ref=cbom_output.cbom_ref,
        )
