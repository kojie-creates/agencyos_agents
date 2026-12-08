"""
WQ-067 — Admissibility Gate

Single authority gate for runtime action admissibility.
Non-overridable. Topologically isolated. Fail-closed.

Architecture defined in:
  WQ-065 — admissibility layer, topology, authority model
  WQ-066 — non-bypassable enforcement conditions

Two evaluation points:
  pre_routing     — evaluated once per route() call, before signal resolution
                    and command/conversation routing.
  commit_boundary — evaluated after signal resolution, before any
                    forward-affecting state mutation or _dispatch() call.

Command-level admissibility (Section 6A/6B of host_wrapper_spec.md):
  The non-realizable inadmissible state invariant (Section 6A) and the
  execution-boundary commitment predicate (Section 6B) provide command-specific
  admissibility enforcement. These live in HostRouter because they require
  access to CommandContext, registry methods, and schema state. This gate
  provides the routing-level and signal-level admissibility checks; the
  command-level predicate (_verify_commitment_predicate) provides the
  execution-boundary proof condition. Together they form defense-in-depth.

WQ-066 structural conditions enforced:
  (1) Gate monopoly: all _dispatch() paths pass through evaluate_commit_boundary()
  (2) Gate encompasses forward-affecting mutations: commit boundary evaluates
      before prior_signal, active_experiment, last_continuation_verdict mutate
  (3) Gate is self-contained: reads app_state fields; does not mutate them
  (4) Gate cannot be conditionalized: evaluate_pre_routing() and
      evaluate_commit_boundary() are called unconditionally on every turn
"""
from __future__ import annotations

import json
import urllib.request
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from ..router.app_state import AppState, AdmissibilityResult
    from ..signal.signal_engine import SignalContext


class AdmissibilityGate:
    """
    WQ-067 — Runtime admissibility gate.

    Single owner. Non-overridable. Topologically isolated from gated components.
    Fails closed on any evaluation exception.
    """

    def evaluate_pre_routing(self, app_state: "AppState") -> "AdmissibilityResult":
        """
        Pre-routing gate evaluation.

        Runs at the start of every route() call, before signal resolution
        and before command/conversation routing. Covers all turn classes.

        Inputs: app_state only (signal not yet resolved at this stage).

        Fails closed: any exception returns admissible=False.
        """
        from ..router.app_state import AdmissibilityResult
        try:
            # Condition: re-entrant route() call while command execution is active.
            # command_mode_active is set only during _route_command(). A re-entrant
            # call to route() while the lock is held is an authority violation —
            # the routing authority is already committed to an in-progress command.
            if app_state.command_mode_active:
                return AdmissibilityResult(
                    admissible=False,
                    reason="authority_violation — re-entrant route() call during active command execution",
                )

            return AdmissibilityResult(admissible=True, reason="pre_routing_pass")

        except Exception as exc:  # fail closed
            return AdmissibilityResult(
                admissible=False,
                reason=f"evaluation_failure: {exc}",
            )

    def evaluate_commit_boundary(
        self,
        *,
        turn_class: str,
        resolved_provider: str,
        app_state: "AppState",
        signal_ctx: Optional["SignalContext"] = None,
    ) -> "AdmissibilityResult":
        """
        Commit boundary gate evaluation.

        Runs after signal resolution and before any forward-affecting state
        mutation (prior_signal, active_experiment, last_continuation_verdict)
        or _dispatch() call. Covers all three _dispatch() call paths.

        Inputs:
            turn_class:        Mediated turn class for this turn.
            resolved_provider: Provider resolved for dispatch.
            app_state:         Current shared runtime context (read-only here).
            signal_ctx:        SignalContext from signal engine; None for turn
                               classes that do not run the signal pipeline
                               (command_followup, system_query).

        Fails closed: any exception returns admissible=False.
        """
        from ..router.app_state import AdmissibilityResult
        try:
            # Condition: pipeline bypass — signal pipeline applied but signal
            # is neither resolved nor in clarification state. This means the
            # pipeline produced an undefined response type without a dominant
            # signal and without requesting clarification — an inconsistent
            # state that indicates the pipeline did not complete correctly.
            if signal_ctx is not None and signal_ctx.pipeline_applied:
                if (
                    not signal_ctx.dominant_signal
                    and not signal_ctx.clarification_needed
                ):
                    return AdmissibilityResult(
                        admissible=False,
                        reason=(
                            "pipeline_bypass — signal pipeline applied but produced "
                            "no dominant signal and clarification_needed=False"
                        ),
                    )

            # WQ-232 — External challenge step
            challenger_verdict = self._call_challenger(proof=getattr(signal_ctx, 'proof', {}) if signal_ctx else {})
            if not challenger_verdict:
                return AdmissibilityResult(
                    admissible=False,
                    reason="external_challenge_failed_or_unreachable",
                )

            return AdmissibilityResult(admissible=True, reason="commit_boundary_pass")

        except Exception as exc:  # fail closed
            return AdmissibilityResult(
                admissible=False,
                reason=f"evaluation_failure: {exc}",
            )

    def _call_challenger(self, proof: dict) -> bool:
        """
        WQ-232 — POST proof to the external challenger service.

        Returns True if challenger returns verdict=PASS.
        Returns False (fail-closed) on FAIL, timeout, or any exception.
        Uses urllib.request (stdlib). Does not import from challenger/.
        """
        try:
            body = json.dumps(proof).encode()
            req = urllib.request.Request(
                "http://127.0.0.1:9090/challenge",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2) as resp:
                payload = json.loads(resp.read())
            return payload.get("verdict") == "PASS"
        except Exception:
            return False
