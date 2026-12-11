"""WQ-ARCH-02 — Emit enforcement decision events from evaluate() to the EventBus.

Verifies (non-demo path, real evaluate()):
  REQ-ARCH02-002/003: a real evaluate() for EACH of the 5 EnforcementState values
    publishes exactly one "enforcement_decision" event carrying the real decision
    fields.
  REQ-ARCH02-004: when the registered publisher RAISES, evaluate() still returns the
    correct EnforcementDecision for every state (fire-and-forget / fail-soft).
  REQ-ARCH02-001: set_decision_event_publisher registers/clears the hook (default None
    = no publish, no error).

These drive the real gate decision tree (no mock of evaluate()); each state recipe
matches the production gate branches in enforcement_gate.py.
"""
from __future__ import annotations

import json
import os
import tempfile
import uuid

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.invariant import enforcement_gate as eg
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    UnblockingCondition,
    ConditionType,
    set_decision_event_publisher,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext


@pytest.fixture
def captured_events():
    """Register a capturing publisher; auto-clear after each test."""
    events: list[tuple[str, dict]] = []
    set_decision_event_publisher(lambda event, data: events.append((event, data)))
    try:
        yield events
    finally:
        set_decision_event_publisher(None)


@pytest.fixture
def raising_publisher():
    """Register a publisher that always raises; auto-clear after each test."""
    def _boom(event, data):
        raise RuntimeError("bus down")

    set_decision_event_publisher(_boom)
    try:
        yield
    finally:
        set_decision_event_publisher(None)


# --- State recipes (real gate branches) ------------------------------------

def _eval_blocked_hard(gate):
    return gate.evaluate(
        violation_id="viol-bh",
        control_id="UCL-001",  # T1 -> BLOCKED_HARD
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        active_exception=False,
    )


def _eval_blocked_with_path(gate):
    cond = UnblockingCondition(
        condition_id="c1",
        condition_type=ConditionType.ATTESTATION_EXISTS,
        parameters={"control_id": "UCL-015", "system_id": "sys"},
        description="attestation",
    )
    return gate.evaluate(
        violation_id="viol-bwp",
        control_id="UCL-015",  # T2, no satisfied conditions -> BLOCKED_WITH_PATH
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[cond],
        active_exception=False,
    )


def _eval_blocked_exception(gate):
    return gate.evaluate(
        violation_id="viol-be",
        control_id="UCL-015",
        resolution_type=ResolutionType.AUTHORITY,  # Gate 5 -> BLOCKED_EXCEPTION
        unblocking_conditions=[],
        active_exception=False,
    )


def _eval_exception_active(gate):
    return gate.evaluate(
        violation_id="viol-ea",
        control_id="UCL-015",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        active_exception=True,  # Gate 1 -> EXCEPTION_ACTIVE
    )


def _eval_allowed(gate):
    cond = UnblockingCondition(
        condition_id="c1",
        condition_type=ConditionType.ATTESTATION_EXISTS,
        parameters={"control_id": "UCL-015", "system_id": "sys"},
        description="attestation",
    )
    store = os.path.join(tempfile.gettempdir(), "wqarch02_" + uuid.uuid4().hex[:8])
    os.makedirs(store, exist_ok=True)
    path = os.path.join(store, "attestation_UCL-015_sys.json")
    with open(path, "w") as f:
        json.dump(
            {"control_id": "UCL-015", "system_id": "sys", "window_end": "2099-12-31T23:59:59Z"},
            f,
        )
    ctx = MagicMock(spec=ConditionContext)
    ctx.attestation_store_path = store
    ctx.current_time = "2026-04-15T00:00:00Z"
    ctx.trace_id = None
    try:
        return gate.evaluate(
            violation_id="viol-allow",
            control_id="UCL-015",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[cond],
            active_exception=False,
            condition_context=ctx,
        )
    finally:
        if os.path.exists(path):
            os.remove(path)
        if os.path.exists(store):
            os.rmdir(store)


_RECIPES = {
    EnforcementState.BLOCKED_HARD: _eval_blocked_hard,
    EnforcementState.BLOCKED_WITH_PATH: _eval_blocked_with_path,
    EnforcementState.BLOCKED_EXCEPTION: _eval_blocked_exception,
    EnforcementState.EXCEPTION_ACTIVE: _eval_exception_active,
    EnforcementState.ALLOWED: _eval_allowed,
}


# --- Tests -----------------------------------------------------------------

@pytest.mark.parametrize("expected_state", list(_RECIPES.keys()), ids=lambda s: s.value)
def test_each_state_publishes_one_decision_event(expected_state, captured_events):
    """REQ-ARCH02-002/003: every state publishes exactly one decision event."""
    gate = EnforcementGate()
    decision = _RECIPES[expected_state](gate)

    assert decision.enforcement_state == expected_state

    assert len(captured_events) == 1, f"expected 1 event for {expected_state}, got {len(captured_events)}"
    name, data = captured_events[0]
    assert name == "enforcement_decision"
    assert data["enforcement_state"] == expected_state.value
    assert data["decision_id"] == decision.decision_id
    assert data["violation_id"] == decision.violation_id
    assert data["control_id"] == decision.control_id
    assert data["tier"] == decision.tier.value
    assert data["resolution_type"] == decision.resolution_type.value
    assert data["exception_eligible"] == decision.exception_eligible
    assert data["authority_required"] == decision.authority_required
    assert data["temporal_context"] == decision.temporal_context


def test_all_five_states_covered_by_recipes():
    """Guard: the recipe map covers every EnforcementState value."""
    assert set(_RECIPES.keys()) == set(EnforcementState)


@pytest.mark.parametrize("expected_state", list(_RECIPES.keys()), ids=lambda s: s.value)
def test_publish_failure_is_fail_soft(expected_state, raising_publisher):
    """REQ-ARCH02-004: a raising publisher must NOT break enforcement for any state."""
    gate = EnforcementGate()
    decision = _RECIPES[expected_state](gate)  # must not raise
    assert decision.enforcement_state == expected_state


def test_no_publisher_registered_is_noop():
    """REQ-ARCH02-001: with publisher cleared (None), evaluate() runs with no publish."""
    set_decision_event_publisher(None)
    gate = EnforcementGate()
    decision = _eval_blocked_hard(gate)
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert eg._decision_event_publisher is None


def test_set_and_clear_publisher_round_trip():
    """REQ-ARCH02-001: register then clear the hook."""
    sentinel = lambda event, data: None
    set_decision_event_publisher(sentinel)
    assert eg._decision_event_publisher is sentinel
    set_decision_event_publisher(None)
    assert eg._decision_event_publisher is None


def test_shadow_mode_decision_also_publishes(captured_events):
    """REQ-ARCH02-003: the shadow-mode return path also publishes (line covered)."""
    from src.protocols.runtime.compliance.invariant.shadow_control_registry import (
        EnforcementMode,
        get_shadow_registry,
    )

    registry = get_shadow_registry()
    registry.set_mode("UCL-001", EnforcementMode.SHADOW, transitioned_by="test")
    # reset the gate module's cached registry so it sees our shadow entry
    eg._shadow_registry = registry
    try:
        gate = EnforcementGate()
        decision = gate.evaluate(
            violation_id="viol-shadow",
            control_id="UCL-001",
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
            active_exception=False,
        )
        assert getattr(decision, "_shadow_mode", False) is True
        assert len(captured_events) == 1
        name, data = captured_events[0]
        assert name == "enforcement_decision"
        assert data["decision_id"] == decision.decision_id
    finally:
        registry.set_mode("UCL-001", EnforcementMode.ENFORCED, transitioned_by="test")
        eg._shadow_registry = None
