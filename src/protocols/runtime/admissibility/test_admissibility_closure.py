"""
WQ-070 — AdmissibilityClosureGuard tests.

Validates all four closure enforcement properties:
  (1) State transition safety
  (2) Influence path neutralization
  (3) Temporal composition safety
  (4) Post-execution integrity
"""
from __future__ import annotations

import pytest

from .admissibility_closure import AdmissibilityClosureGuard, ClosureViolation
from ..router.app_state import AppState, AdmissibilityResult, AttestationPayload


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state() -> AppState:
    return AppState(runtime_run_id="test-wq070", _test_mode=True)


def _make_admissible_result() -> AdmissibilityResult:
    return AdmissibilityResult(admissible=True, reason="commit_boundary_pass")


def _make_inadmissible_result(reason: str = "authority_violation") -> AdmissibilityResult:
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
# (1) State transition safety
# ---------------------------------------------------------------------------

class TestValidateStateTransition:

    def test_admissible_context_permits_mutation(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_admissible_result()
        violation = guard.validate_state_transition(state, "prior_signal")
        assert violation is None

    def test_unevaluated_context_blocks_mutation(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        # last_admissibility_result is None — no gate has run
        assert state.last_admissibility_result is None
        violation = guard.validate_state_transition(state, "prior_signal")
        assert violation is not None
        assert violation.property == "state_transition"
        assert "prior_signal" in violation.reason
        assert "unevaluated" in violation.reason

    def test_inadmissible_context_blocks_mutation(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_inadmissible_result("authority_violation")
        violation = guard.validate_state_transition(state, "active_experiment")
        assert violation is not None
        assert violation.property == "state_transition"
        assert "active_experiment" in violation.reason
        assert "authority_violation" in violation.reason

    def test_violation_is_not_zeroed(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_inadmissible_result()
        violation = guard.validate_state_transition(state, "last_continuation_verdict")
        assert violation is not None
        assert violation.zeroed is False

    def test_admissible_context_all_three_fields(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.last_admissibility_result = _make_admissible_result()
        for field in ("prior_signal", "active_experiment", "last_continuation_verdict"):
            assert guard.validate_state_transition(state, field) is None


# ---------------------------------------------------------------------------
# (2) Influence path neutralization
# ---------------------------------------------------------------------------

class TestNeutralizeInfluenceOnBlock:

    def test_clean_block_returns_no_violations(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        # dispatch_cleared is False, pending_attestation is None — clean state
        violations = guard.neutralize_influence_on_block(state, "admissibility_gate_pre_routing")
        assert violations == []

    def test_stale_dispatch_cleared_is_zeroed(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True  # stale from unexpected code path
        violations = guard.neutralize_influence_on_block(state, "admissibility_gate_commit_boundary")
        assert len(violations) == 1
        assert violations[0].property == "influence_path"
        assert violations[0].zeroed is True
        assert "dispatch_cleared" in violations[0].reason
        # Confirm it was actually zeroed
        assert state.dispatch_cleared is False

    def test_stale_pending_attestation_is_zeroed(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.pending_attestation = _make_attestation()
        violations = guard.neutralize_influence_on_block(state, "admissibility_gate_commit_boundary")
        assert len(violations) == 1
        assert violations[0].property == "influence_path"
        assert violations[0].zeroed is True
        assert "pending_attestation" in violations[0].reason
        assert state.pending_attestation is None

    def test_both_stale_fields_zeroed(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        state.pending_attestation = _make_attestation()
        violations = guard.neutralize_influence_on_block(state, "block_reason")
        assert len(violations) == 2
        properties = [v.property for v in violations]
        assert all(p == "influence_path" for p in properties)
        assert all(v.zeroed for v in violations)
        assert state.dispatch_cleared is False
        assert state.pending_attestation is None


# ---------------------------------------------------------------------------
# (3) Temporal composition safety
# ---------------------------------------------------------------------------

class TestValidateTemporalComposition:

    def test_clean_state_passes_composition_check(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        # dispatch_cleared=False, pending_attestation=None — composition is closed
        violation = guard.validate_temporal_composition(state, "experiment_initiation")
        assert violation is None

    def test_stale_dispatch_cleared_fails_composition(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        violation = guard.validate_temporal_composition(state, "experiment_initiation")
        assert violation is not None
        assert violation.property == "temporal_composition"
        assert "dispatch_cleared" in violation.reason
        assert "experiment_initiation" in violation.reason

    def test_stale_pending_attestation_fails_composition(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.pending_attestation = _make_attestation()
        violation = guard.validate_temporal_composition(state, "continuation_checkpoint")
        assert violation is not None
        assert violation.property == "temporal_composition"
        assert "pending_attestation" in violation.reason
        assert "continuation_checkpoint" in violation.reason

    def test_composition_violation_is_not_zeroed(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        violation = guard.validate_temporal_composition(state, "any_step")
        assert violation is not None
        assert violation.zeroed is False


# ---------------------------------------------------------------------------
# (4) Post-execution integrity
# ---------------------------------------------------------------------------

class TestValidatePostExecution:

    def test_clean_post_execution_state_passes(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        # dispatch_cleared=False, pending_attestation=None — clean post-dispatch state
        violations = guard.validate_post_execution(state)
        assert violations == []

    def test_unconsumed_dispatch_cleared_zeroed(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True  # dispatch did not consume the token
        violations = guard.validate_post_execution(state)
        assert len(violations) == 1
        assert violations[0].property == "post_execution"
        assert violations[0].zeroed is True
        assert "dispatch_cleared" in violations[0].reason
        assert state.dispatch_cleared is False

    def test_unconsumed_attestation_zeroed(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.pending_attestation = _make_attestation()
        violations = guard.validate_post_execution(state)
        assert len(violations) == 1
        assert violations[0].property == "post_execution"
        assert violations[0].zeroed is True
        assert "pending_attestation" in violations[0].reason
        assert state.pending_attestation is None

    def test_both_unconsumed_fields_zeroed(self):
        guard = AdmissibilityClosureGuard()
        state = _make_state()
        state.dispatch_cleared = True
        state.pending_attestation = _make_attestation()
        violations = guard.validate_post_execution(state)
        assert len(violations) == 2
        assert all(v.property == "post_execution" for v in violations)
        assert all(v.zeroed for v in violations)
        assert state.dispatch_cleared is False
        assert state.pending_attestation is None


# ---------------------------------------------------------------------------
# Fail-closed: exception safety
# ---------------------------------------------------------------------------

class TestFailClosed:

    def test_validate_state_transition_fail_closed_on_exception(self):
        """Passing a non-AppState object triggers attribute error — guard must fail closed."""
        guard = AdmissibilityClosureGuard()

        class BadState:
            @property
            def last_admissibility_result(self):
                raise RuntimeError("simulated internal error")

        violation = guard.validate_state_transition(BadState(), "some_field")  # type: ignore
        assert violation is not None
        assert violation.property == "state_transition"
        assert "validation_failure" in violation.reason

    def test_validate_temporal_composition_fail_closed_on_exception(self):
        guard = AdmissibilityClosureGuard()

        class BadState:
            @property
            def dispatch_cleared(self):
                raise RuntimeError("simulated error")

        violation = guard.validate_temporal_composition(BadState(), "step")  # type: ignore
        assert violation is not None
        assert violation.property == "temporal_composition"
        assert "validation_failure" in violation.reason
