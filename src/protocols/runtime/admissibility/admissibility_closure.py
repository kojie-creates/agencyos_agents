"""
WQ-070 — System-Wide Admissibility Closure Enforcement

Extends admissibility from a boundary condition (WQ-067/068/069) to a
system-wide invariant, ensuring inadmissible states cannot be introduced,
reconstructed, or exert influence anywhere in the system lifecycle.

Four enforced properties:
  (1) State transition safety     — forward-affecting mutations only in admissible context
  (2) Influence path neutralization — inadmissible turns zero cross-turn influence state
  (3) Temporal composition safety  — multi-step flows validated across transitions
  (4) Post-execution integrity     — dispatch tokens consumed, no stale state after dispatch

Relationship to host_wrapper_spec.md Section 6A:
  The non-realizable inadmissible state invariant (Section 6A) complements this
  guard. Section 6A prevents inadmissible command inputs from reaching any
  state-mutating code path by design (zero _record_event, zero _finalize_route_state).
  This guard provides runtime enforcement for the broader system lifecycle, including
  conversation routing, signal resolution, and multi-step flow composition. Together
  they ensure inadmissible influence is eliminated both structurally and defensively.

Architecture:
  Prerequisites: WQ-067 (gate), WQ-068 (choke point), WQ-069 (attestation)
  Defined in work_queue.md WQ-070.

Usage:
  from src.protocols.runtime.admissibility.admissibility_closure import AdmissibilityClosureGuard, ClosureViolation

  guard = AdmissibilityClosureGuard()

  # (1) Before forward-affecting state mutations:
  violation = guard.validate_state_transition(app_state, "prior_signal")
  if violation is None:
      app_state.prior_signal = signal_ctx.dominant_signal

  # (2) On any gate block, before returning:
  violations = guard.neutralize_influence_on_block(app_state, "admissibility_gate_pre_routing")

  # (3) At multi-step flow transition boundaries:
  violation = guard.validate_temporal_composition(app_state, "experiment_initiation")

  # (4) After _dispatch() returns:
  violations = guard.validate_post_execution(app_state)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..router.app_state import AppState


# ---------------------------------------------------------------------------
# Output type
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClosureViolation:
    """
    A detected admissibility closure violation.

    property:  Which of the four closure properties was violated.
               One of: "state_transition" | "influence_path" |
               "temporal_composition" | "post_execution"
    reason:    Human-readable description of the violation.
    zeroed:    True when the violating state field was zeroed (neutralized)
               by the guard. False when the violation was detected only.
    """

    property: str
    reason: str
    zeroed: bool = False


# ---------------------------------------------------------------------------
# Guard
# ---------------------------------------------------------------------------

class AdmissibilityClosureGuard:
    """
    WQ-070 — System-wide admissibility closure guard.

    Enforces admissibility as a system-wide invariant across the full lifecycle.
    Extends boundary enforcement (WQ-067/068/069) to state mutations, influence
    paths, multi-step composition, and post-execution state.

    All methods fail closed: any exception returns a ClosureViolation.
    """

    # ------------------------------------------------------------------
    # (1) State transition safety
    # ------------------------------------------------------------------

    def validate_state_transition(
        self,
        app_state: "AppState",
        mutation_field: str,
    ) -> "ClosureViolation | None":
        """
        Confirm that a forward-affecting state mutation is occurring in an
        admissibility-cleared context.

        Must be called before any forward-affecting state mutation. Returns
        None if the context is admissible and the mutation may proceed. Returns
        a ClosureViolation if the mutation would occur in an inadmissible context;
        in that case the caller must not apply the mutation.

        Forward-affecting state fields (per WQ-066 structural conditions):
          - prior_signal              (cross-turn persistence scoring)
          - active_experiment         (continuation validation driver)
          - last_continuation_verdict (command execution gate)

        These fields must only be mutated after commit boundary gate passes
        (last_admissibility_result.admissible = True).
        """
        try:
            last = app_state.last_admissibility_result
            if last is None:
                return ClosureViolation(
                    property="state_transition",
                    reason=(
                        f"mutation of '{mutation_field}' attempted before any "
                        "admissibility gate evaluation — unevaluated context is inadmissible"
                    ),
                    zeroed=False,
                )
            if not last.admissible:
                return ClosureViolation(
                    property="state_transition",
                    reason=(
                        f"mutation of '{mutation_field}' in inadmissible context — "
                        f"last_admissibility_result.admissible=False "
                        f"(gate reason: {last.reason})"
                    ),
                    zeroed=False,
                )
            return None
        except Exception as exc:  # fail closed
            return ClosureViolation(
                property="state_transition",
                reason=f"validation_failure: {exc}",
                zeroed=False,
            )

    # ------------------------------------------------------------------
    # (2) Influence path neutralization
    # ------------------------------------------------------------------

    def neutralize_influence_on_block(
        self,
        app_state: "AppState",
        block_reason: str,
    ) -> "list[ClosureViolation]":
        """
        Neutralize inadmissible influence whenever a gate blocks a turn.

        Called on every gate block path (pre-routing and all commit boundary
        blocks) before returning. Explicitly zeros stale dispatch clearance
        and attestation tokens if somehow present at block time — these
        represent influence state that must not propagate past a block.

        In normal flow, dispatch_cleared and pending_attestation are not set
        at block time (they are set only after gate passes). This method makes
        the invariant explicit and enforces it defensively: if stale tokens
        are found, they are zeroed and a violation is reported.

        Returns a list of ClosureViolation for any fields that required
        zeroing (violations with zeroed=True). Returns empty list on clean
        block (the expected case).
        """
        violations: list[ClosureViolation] = []
        try:
            # dispatch_cleared must not be True on a gate block.
            # A stale True value here would allow a bypass attempt on a
            # subsequent _dispatch() call made outside the gate-cleared path.
            if app_state.dispatch_cleared:
                app_state.dispatch_cleared = False
                violations.append(ClosureViolation(
                    property="influence_path",
                    reason=(
                        f"dispatch_cleared=True at gate block ({block_reason}) — "
                        "stale clearance token neutralized to prevent inadmissible dispatch"
                    ),
                    zeroed=True,
                ))

            # pending_attestation must not be non-None on a gate block.
            # A stale attestation here could be replayed to satisfy the
            # attestation check in _dispatch(), bypassing the gate failure.
            if app_state.pending_attestation is not None:
                app_state.pending_attestation = None
                violations.append(ClosureViolation(
                    property="influence_path",
                    reason=(
                        f"pending_attestation non-None at gate block ({block_reason}) — "
                        "stale attestation neutralized to prevent replay"
                    ),
                    zeroed=True,
                ))

        except Exception as exc:  # fail closed
            violations.append(ClosureViolation(
                property="influence_path",
                reason=f"neutralization_failure: {exc}",
                zeroed=False,
            ))
        return violations

    # ------------------------------------------------------------------
    # (3) Temporal composition safety
    # ------------------------------------------------------------------

    def validate_temporal_composition(
        self,
        app_state: "AppState",
        flow_step: str,
    ) -> "ClosureViolation | None":
        """
        Validate admissibility closure at a multi-step flow transition boundary.

        Enforces: sequences of individually admissible steps must not produce
        inadmissible outcomes. Multi-step flows (e.g. signal → experiment →
        continuation → command) must be admissibility-closed across transitions.

        Called at:
          - experiment_initiation: before recording a new experiment
          - continuation_checkpoint: before running continuation validation

        Key invariants at any composition boundary:
          - dispatch_cleared must be False: a stale clearance token at a
            transition boundary indicates an unconsumed execution token from
            a prior step — the composition is not closed.
          - pending_attestation must be None: a stale attestation at a
            transition boundary indicates an unconsumed commit proof from
            a prior step — the composition is not closed.

        Returns None if the composition is closed, ClosureViolation if not.
        """
        try:
            # Stale dispatch clearance at a composition boundary indicates
            # an incomplete prior dispatch path — the composition is not closed.
            if app_state.dispatch_cleared:
                return ClosureViolation(
                    property="temporal_composition",
                    reason=(
                        f"stale dispatch_cleared=True at flow boundary '{flow_step}' — "
                        "unconsumed dispatch clearance indicates incomplete prior dispatch path"
                    ),
                    zeroed=False,
                )

            # Stale pending attestation at a composition boundary indicates
            # an unconsumed commit proof from a prior step.
            if app_state.pending_attestation is not None:
                return ClosureViolation(
                    property="temporal_composition",
                    reason=(
                        f"stale pending_attestation at flow boundary '{flow_step}' — "
                        "unconsumed attestation indicates incomplete prior commit path"
                    ),
                    zeroed=False,
                )

            return None
        except Exception as exc:  # fail closed
            return ClosureViolation(
                property="temporal_composition",
                reason=f"validation_failure: {exc}",
                zeroed=False,
            )

    # ------------------------------------------------------------------
    # (4) Post-execution integrity
    # ------------------------------------------------------------------

    def validate_post_execution(
        self,
        app_state: "AppState",
    ) -> "list[ClosureViolation]":
        """
        Validate admissibility closure after _dispatch() returns.

        Post-execution invariants:
          - dispatch_cleared MUST be False: _dispatch() consumes the one-shot
            clearance token at its first valid execution step. A True value
            after dispatch means the consumption path was not reached — an
            inadmissible post-execution state.
          - pending_attestation MUST be None: _dispatch() consumes attestation
            on every code path (structural failure, attester mismatch, block
            reason, stale sequence, and normal pass all set it to None). A
            non-None value after dispatch indicates _dispatch() did not reach
            its attestation validation path.

        Both stale fields are zeroed when violations are found, preventing
        propagation to subsequent routing steps.

        Returns a list of ClosureViolation (zeroed=True for any fields
        neutralized). Returns empty list on clean post-execution state (the
        expected case).
        """
        violations: list[ClosureViolation] = []
        try:
            # _dispatch() always consumes dispatch_cleared (sets it to False)
            # on its normal execution path. If True here, consumption was bypassed.
            if app_state.dispatch_cleared:
                app_state.dispatch_cleared = False
                violations.append(ClosureViolation(
                    property="post_execution",
                    reason=(
                        "dispatch_cleared=True after _dispatch() returned — "
                        "clearance token not consumed; zeroed to prevent propagation"
                    ),
                    zeroed=True,
                ))

            # _dispatch() always sets pending_attestation to None on every
            # validation path (pass and all failure paths). Non-None here means
            # _dispatch() did not reach its attestation validation block.
            if app_state.pending_attestation is not None:
                app_state.pending_attestation = None
                violations.append(ClosureViolation(
                    property="post_execution",
                    reason=(
                        "pending_attestation non-None after _dispatch() returned — "
                        "attestation not consumed; zeroed to prevent propagation"
                    ),
                    zeroed=True,
                ))

        except Exception as exc:  # fail closed
            violations.append(ClosureViolation(
                property="post_execution",
                reason=f"validation_failure: {exc}",
                zeroed=False,
            ))
        return violations
