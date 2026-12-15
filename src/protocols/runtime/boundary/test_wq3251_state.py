"""
Tests for WQ-UNI-3251: Execution boundary state model primitives.

Covers:
- ExecutionBoundaryState enum values and members
- SimulationMode enum values and members
- BoundaryResult construction, immutability, validation
- to_dict() serialization for all 7 states
- for_export() output
- Optional fields (reason, next_action) may be None
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

# Resolve repo root so runtime.* imports work
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.protocols.runtime.boundary.state import (
    BoundaryResult,
    ExecutionBoundaryState,
    SimulationMode,
)
from src.protocols.runtime.decision_artifact.trust_receipt import BoundaryState


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


ALL_STATES = [
    ExecutionBoundaryState.observe,
    ExecutionBoundaryState.hold,
    ExecutionBoundaryState.block,
    ExecutionBoundaryState.approve,
    ExecutionBoundaryState.escalate,
    ExecutionBoundaryState.override,
    ExecutionBoundaryState.deny,
]


# ---------------------------------------------------------------------------
# ExecutionBoundaryState enum tests
# ---------------------------------------------------------------------------

def test_all_seven_states_exist():
    assert len(ALL_STATES) == 7


def test_each_state_has_correct_value():
    assert ExecutionBoundaryState.observe.value == "observe"
    assert ExecutionBoundaryState.hold.value == "hold"
    assert ExecutionBoundaryState.block.value == "block"
    assert ExecutionBoundaryState.approve.value == "approve"
    assert ExecutionBoundaryState.escalate.value == "escalate"
    assert ExecutionBoundaryState.override.value == "override"
    assert ExecutionBoundaryState.deny.value == "deny"


def test_state_values_are_unique():
    values = [s.value for s in ExecutionBoundaryState]
    assert len(values) == len(set(values))


def test_state_values_match_trust_receipt_boundary_state():
    """Boundary primitives map cleanly to trust receipt boundary states."""
    assert {s.value for s in ExecutionBoundaryState} == {s.value for s in BoundaryState}


def test_state_is_str_enum():
    assert ExecutionBoundaryState.observe == "observe"
    assert ExecutionBoundaryState.deny == "deny"


# ---------------------------------------------------------------------------
# SimulationMode enum tests
# ---------------------------------------------------------------------------

def test_simulation_mode_values():
    assert SimulationMode.production.value == "production"
    assert SimulationMode.simulated.value == "simulated"
    assert SimulationMode.replay.value == "replay"


def test_simulation_mode_members():
    members = {m.value for m in SimulationMode}
    assert members == {"production", "simulated", "replay"}


# ---------------------------------------------------------------------------
# BoundaryResult construction tests
# ---------------------------------------------------------------------------

def test_boundary_result_full_fields():
    ts = _utc_now()
    result = BoundaryResult(
        state=ExecutionBoundaryState.block,
        reason_code="POLICY_VIOLATION",
        reason="Action exceeds authorized scope",
        next_action="escalate_to_human",
        source_rule_refs=("POL-001", "SCOPE-042"),
        decision_id="dec-abc-123",
        mode=SimulationMode.production,
        created_at=ts,
    )
    assert result.state == ExecutionBoundaryState.block
    assert result.reason_code == "POLICY_VIOLATION"
    assert result.reason == "Action exceeds authorized scope"
    assert result.next_action == "escalate_to_human"
    assert result.source_rule_refs == ("POL-001", "SCOPE-042")
    assert result.decision_id == "dec-abc-123"
    assert result.mode == SimulationMode.production
    assert result.created_at == ts


def test_boundary_result_optional_fields_none():
    ts = _utc_now()
    result = BoundaryResult(
        state=ExecutionBoundaryState.approve,
        reason_code="ALLOWED",
        reason=None,
        next_action=None,
        source_rule_refs=(),
        decision_id="dec-xyz",
        mode=SimulationMode.simulated,
        created_at=ts,
    )
    assert result.reason is None
    assert result.next_action is None
    assert result.source_rule_refs == ()


def test_boundary_result_is_frozen():
    ts = _utc_now()
    result = BoundaryResult(
        state=ExecutionBoundaryState.observe,
        reason_code="INFO",
        reason=None,
        next_action=None,
        source_rule_refs=(),
        decision_id="dec-frozen",
        mode=SimulationMode.production,
        created_at=ts,
    )
    with pytest.raises((AttributeError, TypeError)):
        result.state = ExecutionBoundaryState.deny  # type: ignore[misc]


def test_boundary_result_empty_reason_code_raises():
    ts = _utc_now()
    with pytest.raises(ValueError, match="reason_code must be non-empty"):
        BoundaryResult(
            state=ExecutionBoundaryState.block,
            reason_code="",
            reason=None,
            next_action=None,
            source_rule_refs=(),
            decision_id="dec-empty",
            mode=SimulationMode.production,
            created_at=ts,
        )


def test_boundary_result_empty_decision_id_raises():
    ts = _utc_now()
    with pytest.raises(ValueError, match="decision_id must be non-empty"):
        BoundaryResult(
            state=ExecutionBoundaryState.deny,
            reason_code="DENIED",
            reason=None,
            next_action=None,
            source_rule_refs=(),
            decision_id="",
            mode=SimulationMode.production,
            created_at=ts,
        )


# ---------------------------------------------------------------------------
# Serialization tests -- all 7 states
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("state", ALL_STATES, ids=[s.value for s in ALL_STATES])
def test_all_states_to_dict(state):
    ts = _utc_now()
    result = BoundaryResult(
        state=state,
        reason_code="TEST",
        reason="test reason",
        next_action="none",
        source_rule_refs=("RULE-001",),
        decision_id="dec-serial",
        mode=SimulationMode.production,
        created_at=ts,
    )
    d = result.to_dict()
    assert d["state"] == state.value
    assert d["reason_code"] == "TEST"
    assert d["reason"] == "test reason"
    assert d["next_action"] == "none"
    assert d["source_rule_refs"] == ["RULE-001"]
    assert d["decision_id"] == "dec-serial"
    assert d["mode"] == "production"
    assert isinstance(d["created_at"], str)


@pytest.mark.parametrize("state", ALL_STATES, ids=[s.value for s in ALL_STATES])
def test_all_states_for_export(state):
    ts = _utc_now()
    result = BoundaryResult(
        state=state,
        reason_code="EXPORT",
        reason="export test",
        next_action=None,
        source_rule_refs=(),
        decision_id="dec-export",
        mode=SimulationMode.simulated,
        created_at=ts,
    )
    e = result.for_export()
    assert e["state"] == state.value
    assert e["mode"] == "simulated"
    assert e["reason"] == "export test"
    assert e["next_action"] is None


# ---------------------------------------------------------------------------
# Simulation mode serialization tests
# ---------------------------------------------------------------------------

def test_simulated_mode_in_dict():
    ts = _utc_now()
    result = BoundaryResult(
        state=ExecutionBoundaryState.escalate,
        reason_code="ESC",
        reason="needs review",
        next_action="human_review",
        source_rule_refs=("OVR-001",),
        decision_id="dec-sim",
        mode=SimulationMode.simulated,
        created_at=ts,
    )
    d = result.to_dict()
    assert d["mode"] == "simulated"


def test_production_mode_in_dict():
    ts = _utc_now()
    result = BoundaryResult(
        state=ExecutionBoundaryState.approve,
        reason_code="OK",
        reason=None,
        next_action="proceed",
        source_rule_refs=(),
        decision_id="dec-prod",
        mode=SimulationMode.production,
        created_at=ts,
    )
    d = result.to_dict()
    assert d["mode"] == "production"


def test_replay_mode_in_dict():
    ts = _utc_now()
    result = BoundaryResult(
        state=ExecutionBoundaryState.hold,
        reason_code="HOLD",
        reason="awaiting input",
        next_action=None,
        source_rule_refs=(),
        decision_id="dec-replay",
        mode=SimulationMode.replay,
        created_at=ts,
    )
    d = result.to_dict()
    assert d["mode"] == "replay"
