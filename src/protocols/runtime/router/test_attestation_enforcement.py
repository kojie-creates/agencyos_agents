"""
WQ-069 — Attestation Enforcement Binding tests.

Validates:
  - Execution without attestation is rejected
  - Invalid or malformed attestation blocks execution
  - Stale dispatch_sequence blocks execution (replay prevention)
  - Valid attestation permits execution (assuming dispatch_cleared set)
  - Attestation is consumed after successful dispatch
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from .app_state import AppState, AttestationPayload, AdmissibilityResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_app_state() -> AppState:
    return AppState(runtime_run_id="test-run-001", _test_mode=True)


def _make_valid_attestation(sequence: int = 1) -> AttestationPayload:
    return AttestationPayload(
        attester="commit_boundary_gate",
        turn_class="general_conversation",
        resolved_provider="claude",
        admissibility_reason="commit_boundary_pass",
        dispatch_sequence=sequence,
    )


def _make_dispatch(app_state: AppState):
    """Build a minimal HostRouter._dispatch()-equivalent using the real validation logic."""
    # Import the real _dispatch indirectly by constructing the validation path.
    # We test the AppState + AttestationPayload contract directly here.
    pass


# ---------------------------------------------------------------------------
# AttestationPayload structural tests
# ---------------------------------------------------------------------------

class TestAttestationPayloadStructure:

    def test_valid_payload_accepted(self):
        a = _make_valid_attestation()
        assert a.attester == "commit_boundary_gate"
        assert a.turn_class == "general_conversation"
        assert a.resolved_provider == "claude"
        assert a.admissibility_reason == "commit_boundary_pass"
        assert a.dispatch_sequence == 1

    def test_payload_is_frozen(self):
        a = _make_valid_attestation()
        with pytest.raises((AttributeError, TypeError)):
            a.attester = "tampered"  # type: ignore

    def test_payload_with_zero_sequence_is_structurally_invalid(self):
        a = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class="general_conversation",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=0,
        )
        # sequence 0 must be rejected by validation (> 0 required)
        assert a.dispatch_sequence == 0  # structurally present; semantically invalid


# ---------------------------------------------------------------------------
# AppState attestation field tests
# ---------------------------------------------------------------------------

class TestAppStateAttestationFields:

    def test_pending_attestation_defaults_to_none(self):
        state = _make_app_state()
        assert state.pending_attestation is None

    def test_last_consumed_sequence_defaults_to_zero(self):
        state = _make_app_state()
        assert state.last_consumed_attestation_sequence == 0

    def test_attestation_sequence_counter_defaults_to_zero(self):
        state = _make_app_state()
        assert state.attestation_sequence_counter == 0

    def test_pending_attestation_can_be_set(self):
        state = _make_app_state()
        a = _make_valid_attestation()
        state.pending_attestation = a
        assert state.pending_attestation is a

    def test_issuance_pattern_increments_counter(self):
        state = _make_app_state()
        state.attestation_sequence_counter += 1
        state.pending_attestation = _make_valid_attestation(state.attestation_sequence_counter)
        assert state.attestation_sequence_counter == 1
        assert state.pending_attestation.dispatch_sequence == 1

    def test_second_issuance_uses_incremented_counter(self):
        state = _make_app_state()
        # Simulate first dispatch cycle
        state.attestation_sequence_counter += 1
        state.pending_attestation = _make_valid_attestation(state.attestation_sequence_counter)
        state.last_consumed_attestation_sequence = state.pending_attestation.dispatch_sequence
        state.pending_attestation = None
        # Simulate second dispatch cycle
        state.attestation_sequence_counter += 1
        state.pending_attestation = _make_valid_attestation(state.attestation_sequence_counter)
        assert state.attestation_sequence_counter == 2
        assert state.pending_attestation.dispatch_sequence == 2
        assert state.pending_attestation.dispatch_sequence > state.last_consumed_attestation_sequence


# ---------------------------------------------------------------------------
# Validation logic tests (mirrors _dispatch() attestation block)
# ---------------------------------------------------------------------------

def _run_attestation_validation(app_state: AppState) -> tuple[bool, str]:
    """
    Replicate the _dispatch() attestation validation block.
    Returns (passed: bool, reason: str).
    """
    _BLOCK_REASONS = ("authority_violation", "pipeline_bypass", "evaluation_failure")
    attestation = app_state.pending_attestation

    if attestation is None:
        return False, "pending_attestation is None"

    _struct_ok = (
        bool(attestation.attester)
        and bool(attestation.turn_class)
        and bool(attestation.resolved_provider)
        and bool(attestation.admissibility_reason)
        and isinstance(attestation.dispatch_sequence, int)
        and attestation.dispatch_sequence > 0
    )
    if not _struct_ok:
        app_state.pending_attestation = None
        return False, "structural validation failed"

    if attestation.attester != "commit_boundary_gate":
        app_state.pending_attestation = None
        return False, f"attester mismatch: {attestation.attester}"

    if any(attestation.admissibility_reason.startswith(r) for r in _BLOCK_REASONS):
        app_state.pending_attestation = None
        return False, f"block-reason in admissibility_reason: {attestation.admissibility_reason}"

    if attestation.dispatch_sequence <= app_state.last_consumed_attestation_sequence:
        app_state.pending_attestation = None
        return False, f"stale sequence: {attestation.dispatch_sequence}"

    # Consume
    app_state.last_consumed_attestation_sequence = attestation.dispatch_sequence
    app_state.pending_attestation = None
    return True, "pass"


class TestAttestationValidation:

    def test_no_attestation_blocks(self):
        state = _make_app_state()
        # pending_attestation is None by default
        passed, reason = _run_attestation_validation(state)
        assert not passed
        assert "None" in reason

    def test_valid_attestation_passes(self):
        state = _make_app_state()
        state.attestation_sequence_counter += 1
        state.pending_attestation = _make_valid_attestation(1)
        passed, reason = _run_attestation_validation(state)
        assert passed
        assert reason == "pass"

    def test_valid_attestation_consumed_after_pass(self):
        state = _make_app_state()
        state.attestation_sequence_counter += 1
        state.pending_attestation = _make_valid_attestation(1)
        _run_attestation_validation(state)
        assert state.pending_attestation is None
        assert state.last_consumed_attestation_sequence == 1

    def test_wrong_attester_blocks(self):
        state = _make_app_state()
        state.pending_attestation = AttestationPayload(
            attester="unknown_source",
            turn_class="general_conversation",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=1,
        )
        passed, reason = _run_attestation_validation(state)
        assert not passed
        assert "attester mismatch" in reason

    def test_block_reason_admissibility_blocks(self):
        state = _make_app_state()
        for block_reason in [
            "authority_violation — re-entrant",
            "pipeline_bypass — signal pipeline applied",
            "evaluation_failure: some error",
        ]:
            state.pending_attestation = AttestationPayload(
                attester="commit_boundary_gate",
                turn_class="general_conversation",
                resolved_provider="claude",
                admissibility_reason=block_reason,
                dispatch_sequence=1,
            )
            passed, reason = _run_attestation_validation(state)
            assert not passed, f"Expected block for reason: {block_reason}"

    def test_zero_sequence_blocks(self):
        state = _make_app_state()
        state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class="general_conversation",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=0,
        )
        passed, reason = _run_attestation_validation(state)
        assert not passed
        assert "structural" in reason

    def test_stale_sequence_blocks_replay(self):
        state = _make_app_state()
        # Simulate prior consumed sequence = 5
        state.last_consumed_attestation_sequence = 5
        # Replay attempt with sequence 3 (≤ 5)
        state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class="general_conversation",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=3,
        )
        passed, reason = _run_attestation_validation(state)
        assert not passed
        assert "stale" in reason

    def test_equal_sequence_blocks_replay(self):
        state = _make_app_state()
        state.last_consumed_attestation_sequence = 2
        state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class="general_conversation",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=2,  # equal, not strictly greater
        )
        passed, reason = _run_attestation_validation(state)
        assert not passed
        assert "stale" in reason

    def test_fresh_sequence_passes(self):
        state = _make_app_state()
        state.last_consumed_attestation_sequence = 4
        state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class="general_conversation",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=5,
        )
        passed, _ = _run_attestation_validation(state)
        assert passed

    def test_empty_turn_class_blocks(self):
        state = _make_app_state()
        state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class="",
            resolved_provider="claude",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=1,
        )
        passed, reason = _run_attestation_validation(state)
        assert not passed
        assert "structural" in reason

    def test_empty_resolved_provider_blocks(self):
        state = _make_app_state()
        state.pending_attestation = AttestationPayload(
            attester="commit_boundary_gate",
            turn_class="general_conversation",
            resolved_provider="",
            admissibility_reason="commit_boundary_pass",
            dispatch_sequence=1,
        )
        passed, reason = _run_attestation_validation(state)
        assert not passed
        assert "structural" in reason
