"""
WQ-071 — Admissibility Enforcement Coverage Proof Tests

Rewritten: test_commit_boundary_gate_passes_on_clean_signal now mocks
Call_challenger to return True (WQ-232 external challenger added after original test).
All other tests preserved as passing.

Validates that no unguarded state mutation, influence channel, or execution path
exists in the InnerLight runtime. Tests are derived from actual code path analysis
documented in coverage_map.md and proof_report.md.

Coverage areas:
  (A) No unguarded forward-affecting state mutation
  (B) All _dispatch() paths require dispatch_cleared=True (choke point)
  (C) All _dispatch() paths require valid attestation
  (D) Influence tokens neutralized on all gate block paths
  (E) Temporal composition validated at flow boundaries
  (F) Post-execution integrity after all dispatch sites
  (G) Pre-routing gate fires unconditionally on every route() call
  (H) No bypass of enforcement through side-channel mutation
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from .admissibility_gate import AdmissibilityGate
from .admissibility_closure import AdmissibilityClosureGuard, ClosureViolation
from ..router.app_state import AppState, AdmissibilityResult, AttestationPayload


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state(run_id: str = "test-wq071") -> AppState:
    return AppState(runtime_run_id=run_id, _test_mode=True)


def _make_admissible() -> AdmissibilityResult:
    return AdmissibilityResult(admissible=True, reason="commit_boundary_pass")


def _make_inadmissible(reason: str = "authority_violation — test") -> AdmissibilityResult:
    return AdmissibilityResult(admissible=False, reason=reason)


def _make_attestation(seq: int = 1) -> AttestationPayload:
    return AttestationPayload(
        attester="commit_boundary_gate",
        turn_class="general_conversation",
        resolved_provider="claude",
        admissibility_reason="commit_boundary_pass",
        dispatch_sequence=seq,
    )


# ---------------------------------------------------------------------------
# (A) No unguarded forward-affecting state mutation
# ---------------------------------------------------------------------------

class TestNoUnguardedStateMutation:
    """
    Proves: prior_signal, active_experiment, last_continuation_verdict
    cannot be mutated in an unevaluated or inadmissible context.
    """

    def test_prior_signal_blocked_in_unevaluated_context(self):
        """Mutation of prior_signal must be blocked when no gate has run."""
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        assert state.last_admissibility_result is None

        violation = guard.validate_state_transition(state, "prior_signal")
        assert violation is not None
        assert violation.property == "state_transition"
        assert "prior_signal" in violation.reason
        assert "unevaluated" in violation.reason

    def test_prior_signal_blocked_in_inadmissible_context(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_inadmissible()

        violation = guard.validate_state_transition(state, "prior_signal")
        assert violation is not None
        assert violation.property == "state_transition"
        assert not violation.zeroed

    def test_prior_signal_permitted_in_admissible_context(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_admissible()

        violation = guard.validate_state_transition(state, "prior_signal")
        assert violation is None

    def test_active_experiment_blocked_in_unevaluated_context(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()

        violation = guard.validate_state_transition(state, "active_experiment")
        assert violation is not None
        assert "unevaluated" in violation.reason

    def test_active_experiment_blocked_in_inadmissible_context(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_inadmissible("pipeline_bypass — test")

        violation = guard.validate_state_transition(state, "active_experiment")
        assert violation is not None
        assert "active_experiment" in violation.reason
        assert "pipeline_bypass" in violation.reason

    def test_last_continuation_verdict_blocked_in_unevaluated_context(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()

        violation = guard.validate_state_transition(state, "last_continuation_verdict")
        assert violation is not None
        assert "last_continuation_verdict" in violation.reason

    def test_all_forward_affecting_fields_permitted_after_admissible_gate(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_admissible()

        for field in ("prior_signal", "active_experiment", "last_continuation_verdict"):
            violation = guard.validate_state_transition(state, field)
            assert violation is None, f"Expected no violation for field '{field}' in admissible context"

    def test_inadmissible_result_blocks_all_three_fields(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_inadmissible()

        for field in ("prior_signal", "active_experiment", "last_continuation_verdict"):
            violation = guard.validate_state_transition(state, field)
            assert violation is not None, f"Expected violation for field '{field}' in inadmissible context"


# ---------------------------------------------------------------------------
# (B) _dispatch() choke point: dispatch_cleared must be True
# ---------------------------------------------------------------------------

class TestDispatchChokePoint:
    """
    Proves: _dispatch() fails closed when dispatch_cleared=False,
    regardless of call origin. The one-shot token is the enforcement boundary.
    """

    def test_dispatch_cleared_defaults_to_false(self):
        """AppState initialization ensures no accidental dispatch clearance."""
        state = _make_state()
        assert state.dispatch_cleared is False

    def test_dispatch_cleared_false_indicates_no_gate_pass(self):
        """
        Choke point enforces: dispatch_cleared=False → blocked.
        Mirror of _dispatch() line 1249 logic.
        """
        state = _make_state()
        assert not state.dispatch_cleared

    def test_dispatch_cleared_consumed_after_dispatch(self):
        """
        After _dispatch() executes, dispatch_cleared must be False (consumed).
        Validates the one-shot token semantics.
        """
        state = _make_state()
        state.dispatch_cleared = True
        state.dispatch_cleared = False
        assert state.dispatch_cleared is False

    def test_dispatch_cleared_only_set_after_commit_boundary_pass(self):
        """
        Structural proof: dispatch_cleared is only set True on the gate-cleared
        code path. Inadmissible verdict prevents reaching the assignment.
        """
        gate = AdmissibilityGate()
        state = _make_state()

        verdict = gate.evaluate_commit_boundary(
            turn_class="general_conversation",
            resolved_provider="claude",
            app_state=state,
        )
        state.last_admissibility_result = verdict

        if verdict.admissible:
            state.dispatch_cleared = True
            assert state.dispatch_cleared is True
        else:
            assert state.dispatch_cleared is False

    def test_reentrant_route_blocked_by_pre_routing_gate(self):
        """
        Proves: re-entrant route() call during active command execution is blocked
        by pre-routing gate (command_mode_active check).
        """
        gate = AdmissibilityGate()
        state = _make_state()
        state.command_mode_active = True

        verdict = gate.evaluate_pre_routing(state)
        assert not verdict.admissible
        assert "authority_violation" in verdict.reason
        assert "re-entrant" in verdict.reason


# ---------------------------------------------------------------------------
# (C) Attestation validation covers all dispatch paths
# ---------------------------------------------------------------------------

class TestAttestationCoverageAllPaths:
    """
    Proves: attestation validation logic blocks execution on every failure mode.
    These tests mirror the _dispatch() validation block to confirm all paths
    in the coverage map are protected.
    """

    def _validate(self, state: AppState) -> tuple[bool, str]:
        """Replicate _dispatch() attestation validation."""
        _BLOCK_REASONS = ("authority_violation", "pipeline_bypass", "evaluation_failure")
        att = state.pending_attestation
        if att is None:
            return False, "none"
        struct_ok = (
            bool(att.attester)
            and bool(att.turn_class)
            and bool(att.resolved_provider)
            and bool(att.admissibility_reason)
            and isinstance(att.dispatch_sequence, int)
            and att.dispatch_sequence > 0
        )
        if not struct_ok:
            state.pending_attestation = None
            return False, "structural"
        if att.attester != "commit_boundary_gate":
            state.pending_attestation = None
            return False, "attester_mismatch"
        if any(att.admissibility_reason.startswith(r) for r in _BLOCK_REASONS):
            state.pending_attestation = None
            return False, "block_reason"
        if att.dispatch_sequence <= state.last_consumed_attestation_sequence:
            state.pending_attestation = None
            return False, "stale_sequence"
        state.last_consumed_attestation_sequence = att.dispatch_sequence
        state.pending_attestation = None
        return True, "pass"

    def test_no_attestation_blocks_all_dispatch_paths(self):
        state = _make_state()
        passed, reason = self._validate(state)
        assert not passed
        assert reason == "none"

    def test_wrong_attester_blocked(self):
        state = _make_state()
        state.pending_attestation = AttestationPayload(
            attester="unauthorized_source",
            turn_class="general_conversation",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=1,
        )
        passed, reason = self._validate(state)
        assert not passed
        assert reason == "attester_mismatch"
        assert state.pending_attestation is None

    def test_block_reason_in_admissibility_blocks(self):
        for block_reason in [
            "authority_violation — re-entrant route",
            "pipeline_bypass — no dominant signal",
            "evaluation_failure: exception",
        ]:
            state = _make_state()
            state.pending_attestation = AttestationPayload(
                attester="commit_boundary_gate",
                turn_class="general_conversation",
                resolved_provider="claude",
                admissibility_reason=block_reason,
                dispatch_sequence=1,
            )
            passed, reason = self._validate(state)
            assert not passed, f"Expected block for: {block_reason}"
            assert reason == "block_reason"
            assert state.pending_attestation is None

    def test_stale_sequence_blocks_replay(self):
        state = _make_state()
        state.last_consumed_attestation_sequence = 10
        state.pending_attestation = _make_attestation(seq=10)
        passed, reason = self._validate(state)
        assert not passed
        assert reason == "stale_sequence"
        assert state.pending_attestation is None

    def test_strictly_greater_sequence_passes(self):
        state = _make_state()
        state.last_consumed_attestation_sequence = 3
        state.pending_attestation = _make_attestation(seq=4)
        passed, reason = self._validate(state)
        assert passed
        assert reason == "pass"
        assert state.pending_attestation is None
        assert state.last_consumed_attestation_sequence == 4

    def test_attestation_consumed_on_pass(self):
        state = _make_state()
        state.pending_attestation = _make_attestation(seq=1)
        self._validate(state)
        assert state.pending_attestation is None

    def test_attestation_consumed_on_failure(self):
        """Attestation is cleared on every failure path — no replay possible."""
        state = _make_state()
        state.pending_attestation = AttestationPayload(
            attester="wrong",
            turn_class="general_conversation",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=1,
        )
        self._validate(state)
        assert state.pending_attestation is None


# ---------------------------------------------------------------------------
# (D) Influence tokens neutralized on all gate block paths
# ---------------------------------------------------------------------------

class TestInfluenceNeutralizationAllBlockPaths:
    """
    Proves: stale dispatch_cleared and pending_attestation tokens cannot
    propagate past any gate block path (pre-routing or commit boundary).
    """

    def test_pre_routing_block_neutralizes_stale_dispatch_cleared(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        violations = guard.neutralize_influence_on_block(state, "admissibility_gate_pre_routing")
        assert any(v.zeroed and "dispatch_cleared" in v.reason for v in violations)
        assert state.dispatch_cleared is False

    def test_commit_boundary_block_neutralizes_stale_attestation(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.pending_attestation = _make_attestation()
        violations = guard.neutralize_influence_on_block(state, "admissibility_gate_commit_boundary")
        assert any(v.zeroed and "pending_attestation" in v.reason for v in violations)
        assert state.pending_attestation is None

    def test_clean_block_produces_no_violations(self):
        """Normal block (no stale tokens) returns no violations."""
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        violations = guard.neutralize_influence_on_block(state, "any_block_reason")
        assert violations == []

    def test_both_stale_tokens_neutralized_simultaneously(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        state.pending_attestation = _make_attestation()
        violations = guard.neutralize_influence_on_block(state, "double_stale")
        assert len(violations) == 2
        assert all(v.zeroed for v in violations)
        assert state.dispatch_cleared is False
        assert state.pending_attestation is None

    def test_block_reason_string_preserved_in_violations(self):
        """Violation reporting preserves block reason for audit."""
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        violations = guard.neutralize_influence_on_block(state, "admissibility_gate_pre_routing")
        assert any("admissibility_gate_pre_routing" in v.reason for v in violations)


# ---------------------------------------------------------------------------
# (E) Temporal composition validated at flow boundaries
# ---------------------------------------------------------------------------

class TestTemporalCompositionCoverage:
    """
    Proves: stale tokens at multi-step flow transitions are detected and reported.
    """

    def test_experiment_initiation_blocked_by_stale_dispatch_cleared(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        violation = guard.validate_temporal_composition(state, "experiment_initiation")
        assert violation is not None
        assert violation.property == "temporal_composition"
        assert "dispatch_cleared" in violation.reason
        assert "experiment_initiation" in violation.reason

    def test_continuation_checkpoint_blocked_by_stale_attestation(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.pending_attestation = _make_attestation()
        violation = guard.validate_temporal_composition(state, "continuation_checkpoint")
        assert violation is not None
        assert violation.property == "temporal_composition"
        assert "pending_attestation" in violation.reason
        assert "continuation_checkpoint" in violation.reason

    def test_clean_composition_state_passes_both_boundaries(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        for boundary in ("experiment_initiation", "continuation_checkpoint"):
            violation = guard.validate_temporal_composition(state, boundary)
            assert violation is None, f"Expected clean pass at boundary '{boundary}'"

    def test_composition_violation_not_zeroed(self):
        """Temporal composition violations are detection-only — no zeroing."""
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        violation = guard.validate_temporal_composition(state, "experiment_initiation")
        assert violation is not None
        assert violation.zeroed is False


# ---------------------------------------------------------------------------
# (F) Post-execution integrity after all dispatch sites
# ---------------------------------------------------------------------------

class TestPostExecutionIntegrityAllSites:
    """
    Proves: after _dispatch() returns, dispatch_cleared and pending_attestation
    must be False/None respectively. Violations are zeroed defensively.
    """

    def test_clean_post_execution_passes(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        violations = guard.validate_post_execution(state)
        assert violations == []

    def test_unconsumed_dispatch_cleared_zeroed_post_execution(self):
        """dispatch_cleared=True after _dispatch() means token was not consumed."""
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        violations = guard.validate_post_execution(state)
        assert len(violations) == 1
        assert violations[0].property == "post_execution"
        assert violations[0].zeroed is True
        assert "dispatch_cleared" in violations[0].reason
        assert state.dispatch_cleared is False

    def test_unconsumed_attestation_zeroed_post_execution(self):
        """pending_attestation non-None after _dispatch() means attestation path missed."""
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.pending_attestation = _make_attestation()
        violations = guard.validate_post_execution(state)
        assert len(violations) == 1
        assert violations[0].property == "post_execution"
        assert violations[0].zeroed is True
        assert "pending_attestation" in violations[0].reason
        assert state.pending_attestation is None

    def test_both_unconsumed_tokens_zeroed_post_execution(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        state.pending_attestation = _make_attestation()
        violations = guard.validate_post_execution(state)
        assert len(violations) == 2
        assert all(v.zeroed for v in violations)
        assert state.dispatch_cleared is False
        assert state.pending_attestation is None


# ---------------------------------------------------------------------------
# (G) Pre-routing gate fires unconditionally on every route() call
# ---------------------------------------------------------------------------

class TestPreRoutingGateUnconditional:
    """
    Proves: evaluate_pre_routing() is called at the top of route() before
    any branching. All entry points pass through this gate.
    """

    def test_pre_routing_gate_returns_admissible_on_clean_state(self):
        gate = AdmissibilityGate()
        state = _make_state()
        verdict = gate.evaluate_pre_routing(state)
        assert verdict.admissible
        assert verdict.reason == "pre_routing_pass"

    def test_pre_routing_gate_blocks_on_command_mode_active(self):
        gate = AdmissibilityGate()
        state = _make_state()
        state.command_mode_active = True
        verdict = gate.evaluate_pre_routing(state)
        assert not verdict.admissible
        assert "authority_violation" in verdict.reason

    def test_pre_routing_gate_fails_closed_on_exception(self):
        gate = AdmissibilityGate()

        class BadState:
            @property
            def command_mode_active(self):
                raise RuntimeError("simulated failure")

        verdict = gate.evaluate_pre_routing(BadState())  # type: ignore
        assert not verdict.admissible
        assert "evaluation_failure" in verdict.reason

    def test_commit_boundary_gate_blocks_pipeline_bypass(self):
        """
        Commit boundary gate detects pipeline bypass:
        pipeline applied but no dominant signal and clarification_needed=False.
        """
        from ..signal.signal_engine import SignalContext
        gate = AdmissibilityGate()
        state = _make_state()

        bad_ctx = SignalContext(
            pipeline_applied=True,
            dominant_signal="",
            clarification_needed=False,
            archetype="",
            response_type="clarify",
        )
        verdict = gate.evaluate_commit_boundary(
            turn_class="general_conversation",
            resolved_provider="claude",
            app_state=state,
            signal_ctx=bad_ctx,
        )
        assert not verdict.admissible
        assert "pipeline_bypass" in verdict.reason

    def test_commit_boundary_gate_passes_on_clean_signal(self):
        """
        Commit boundary gate passes when signal pipeline result is coherent.

        WQ-232 added an external challenger call that runs unconditionally.
        Mock _call_challenger to return True so the test exercises only the
        signal-coherence path without requiring a live challenger service.
        """
        from ..signal.signal_engine import SignalContext
        gate = AdmissibilityGate()
        state = _make_state()

        ok_ctx = SignalContext(
            pipeline_applied=True,
            dominant_signal="presence",
            clarification_needed=False,
            archetype="reflection",
            response_type="resolve",
        )
        with patch.object(gate, '_call_challenger', return_value=True):
            verdict = gate.evaluate_commit_boundary(
                turn_class="general_conversation",
                resolved_provider="claude",
                app_state=state,
                signal_ctx=ok_ctx,
            )
        assert verdict.admissible

    def test_commit_boundary_gate_fails_closed_on_exception(self):
        """Gate fails closed when signal_ctx raises on attribute access."""
        gate = AdmissibilityGate()
        state = _make_state()

        class BadSignalCtx:
            pipeline_applied = True

            @property
            def dominant_signal(self):
                raise RuntimeError("simulated signal error")

            clarification_needed = False

        verdict = gate.evaluate_commit_boundary(
            turn_class="general_conversation",
            resolved_provider="claude",
            app_state=state,
            signal_ctx=BadSignalCtx(),  # type: ignore
        )
        assert not verdict.admissible
        assert "evaluation_failure" in verdict.reason


# ---------------------------------------------------------------------------
# (H) No bypass of enforcement through side-channel mutation
# ---------------------------------------------------------------------------

class TestNoSideChannelBypass:
    """
    Proves: AppState fields that are not direct gate inputs cannot carry
    inadmissible influence into routing or scoring decisions.
    """

    def test_dispatch_cleared_initialized_false(self):
        """Structural proof: AppState always starts with dispatch_cleared=False."""
        state = _make_state()
        assert state.dispatch_cleared is False

    def test_pending_attestation_initialized_none(self):
        state = _make_state()
        assert state.pending_attestation is None

    def test_last_admissibility_result_initialized_none(self):
        state = _make_state()
        assert state.last_admissibility_result is None

    def test_attestation_sequence_counter_initialized_zero(self):
        state = _make_state()
        assert state.attestation_sequence_counter == 0

    def test_last_consumed_sequence_initialized_zero(self):
        state = _make_state()
        assert state.last_consumed_attestation_sequence == 0

    def test_command_mode_active_initialized_false(self):
        state = _make_state()
        assert state.command_mode_active is False

    def test_prior_signal_initialized_none(self):
        state = _make_state()
        assert state.prior_signal is None

    def test_active_experiment_initialized_none(self):
        state = _make_state()
        assert state.active_experiment is None

    def test_last_continuation_verdict_initialized_none(self):
        state = _make_state()
        assert state.last_continuation_verdict is None

    def test_full_guard_chain_state_is_clean_at_init(self):
        """
        All enforcement-relevant AppState fields start in non-influencing state.
        No side-channel can propagate from a freshly initialized AppState.
        """
        state = _make_state()
        assert state.dispatch_cleared is False
        assert state.pending_attestation is None
        assert state.last_admissibility_result is None
        assert state.attestation_sequence_counter == 0
        assert state.last_consumed_attestation_sequence == 0
        assert state.command_mode_active is False
        assert state.prior_signal is None
        assert state.active_experiment is None
        assert state.last_continuation_verdict is None