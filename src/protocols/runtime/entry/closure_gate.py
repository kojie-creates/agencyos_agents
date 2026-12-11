#!/usr/bin/env python3
"""
Evidence-gated closure evaluation for InnerLight.

Determines whether a work item may be closed based on system-validated evidence.
Does NOT write status values, modify work_queue.md, or mutate any runtime state.
Produces a ClosureVerdict that callers (Product Steward, Runtime Truth Keeper) use
when evaluating closure claims.

Authority:
  General path  — context/governance/queue_rules.md Section 3:
                  "Status transitions must reflect actual completion, not claimed completion."
  Section 8 path — context/governance/validation_layer_rules.md Section 8:
                  Evidence-gated closure for cross-environment runtime comparison items.
                  Activates only when is_cross_env_comparison=True is passed by the caller.

Usage:
  from src.protocols.runtime.entry.verification_result_consumer import VerificationResultConsumer
  from src.protocols.runtime.entry.closure_gate import ClosureGate

  consumer = VerificationResultConsumer(STATE_ROOT)
  result = consumer.get_post_turn(turn_id)

  gate = ClosureGate()
  verdict = gate.evaluate(result)
  if verdict.eligible:
      # evidence supports closure
  else:
      print(verdict.gap)

Section 8 path (cross-environment comparison items only):
  verdict = gate.evaluate(result, is_cross_env_comparison=True)
"""

from __future__ import annotations

from dataclasses import dataclass

from .verification_result_consumer import HookResult


# ---------------------------------------------------------------------------
# Output type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClosureVerdict:
    """
    Result of closure gate evaluation.

    eligible:  True when system-validated evidence supports closure.
    basis:     Which authority rule permitted or blocked closure.
    gap:       None when eligible; describes the unmet condition when not eligible.
    turn_id:   The turn_id of the evidence evaluated, or "" if no result was provided.
    """

    eligible: bool
    basis: str
    gap: str | None
    turn_id: str = ""


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------


class ClosureGate:
    """
    Evaluates whether a work item may be closed.

    General path (default):
      Governed by queue_rules.md Section 3.
      Requires: hook result present, verifier called, verdict.ok = True.

    Section 8 path (cross-environment comparison items):
      Governed by validation_layer_rules.md Section 8.
      Requires: all general requirements PLUS paired_evidence_present = True in the
      hook record. Section 8.6 limits this path to items that compare runtime
      output, behavior, or state across two or more hosts, environments, or builds.
      Activate by passing is_cross_env_comparison=True.
    """

    def evaluate(
        self,
        result: HookResult | None,
        *,
        is_cross_env_comparison: bool = False,
    ) -> ClosureVerdict:
        """
        Evaluate closure eligibility for a work item.

        result: HookResult from VerificationResultConsumer, or None if unavailable.
        is_cross_env_comparison: pass True for items governed by Section 8.
        """
        # --- Gate 1: evidence must exist ---
        if result is None:
            return ClosureVerdict(
                eligible=False,
                basis="queue_rules.md Section 3",
                gap="no_hook_result_found — system-validated evidence is required for closure",
                turn_id="",
            )

        # --- Gate 2: verifier must have been called ---
        if not result.verifier_called:
            return ClosureVerdict(
                eligible=False,
                basis="queue_rules.md Section 3",
                gap=(
                    "verifier_not_called — turn was a conversation (no command contract); "
                    "closure requires a command turn with verifier evidence"
                ),
                turn_id=result.turn_id,
            )

        # --- Gate 3: verifier verdict must be ok ---
        if not result.ok:
            verdict_status = result.verdict.status if result.verdict else "unknown"
            verdict_reason = result.verdict.reason if result.verdict else "unknown"
            return ClosureVerdict(
                eligible=False,
                basis="queue_rules.md Section 3",
                gap=(
                    f"verifier_verdict_not_ok — "
                    f"status={verdict_status}, reason={verdict_reason}"
                ),
                turn_id=result.turn_id,
            )

        # --- Gate 4 (Section 8 path only): paired evidence required ---
        if is_cross_env_comparison:
            # Section 8.1: raw paired outputs from both environments must be
            # captured and referenced. Hook records carry paired_evidence_present
            # when the dispatcher has been extended to record cross-env evidence.
            # If the field is absent, the Section 8 requirement is unmet.
            #
            # Note: hook_dispatcher.py does not yet write paired_evidence_present.
            # Until it does, Section 8 items cannot reach closure through this gate.
            # This gap is intentional and documented — it surfaces the unmet
            # Section 8 requirement explicitly rather than allowing silent bypass.
            has_paired_evidence = result.verdict is not None and bool(
                result.verdict.checks.get("paired_evidence_present", False)
            )
            if not has_paired_evidence:
                return ClosureVerdict(
                    eligible=False,
                    basis="validation_layer_rules.md Section 8.1",
                    gap=(
                        "section_8_paired_evidence_missing — "
                        "cross-environment comparison item requires raw paired outputs "
                        "from both environments captured in the same session; "
                        "hook record does not carry paired_evidence_present=true"
                    ),
                    turn_id=result.turn_id,
                )

            return ClosureVerdict(
                eligible=True,
                basis="validation_layer_rules.md Section 8 + queue_rules.md Section 3",
                gap=None,
                turn_id=result.turn_id,
            )

        # --- General path: all gates passed ---
        return ClosureVerdict(
            eligible=True,
            basis="queue_rules.md Section 3",
            gap=None,
            turn_id=result.turn_id,
        )
