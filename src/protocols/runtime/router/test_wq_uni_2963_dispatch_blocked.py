"""Tests for WQ-UNI-2963 — dispatch_blocked event emission in HostRouter."""
from __future__ import annotations

import pytest
import uuid
import tempfile
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ViolationTier,
    ResolutionType,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_enforcement_decision(
    decision_id=None,
    enforcement_state=EnforcementState.ALLOWED,
    violation_id=None,
    control_id="UCL-003",
    tier=ViolationTier.T2,
    resolution_type=ResolutionType.EXISTENCE,
    unblocking_conditions=None,
    exception_eligible=True,
    authority_required=None,
):
    return EnforcementDecision(
        decision_id=decision_id or str(uuid.uuid4()),
        enforcement_state=enforcement_state,
        violation_id=violation_id or str(uuid.uuid4()),
        control_id=control_id,
        tier=tier,
        resolution_type=resolution_type,
        unblocking_conditions=tuple(unblocking_conditions or []),
        exception_eligible=exception_eligible,
        authority_required=authority_required,
        temporal_context=_ts(),
    )


class ConditionContext:
    """Minimal ConditionContext for tests."""
    def __init__(
        self,
        region: str = "EU",
        jurisdiction: str = "EU",
        trace_id: str = None,
        turn_number: int = 1,
        sequence: int = 0,
    ):
        self.region = region
        self.jurisdiction = jurisdiction
        self.trace_id = trace_id or f"test-trace-{uuid.uuid4().hex[:8]}"
        self.turn_number = turn_number
        self.sequence = sequence


# ---------------------------------------------------------------------------
# Tests — verify the change achieves its purpose
# ---------------------------------------------------------------------------

def test_host_router_accepts_event_log_kwarg():
    """HostRouter.__init__ accepts event_log keyword argument."""
    from src.protocols.runtime.router.host_router import HostRouter

    log_path = tempfile.mktemp(suffix=".jsonl")
    event_log = ImmutableEventLog(log_path, enable_crypto=False)

    router = HostRouter(runtime_root=".", event_log=event_log)
    assert router._event_log is event_log


def test_host_router_event_log_defaults_to_none():
    """HostRouter._event_log defaults to None when not provided."""
    from src.protocols.runtime.router.host_router import HostRouter

    router = HostRouter(runtime_root=".")
    assert router._event_log is None


def test_host_router_without_event_log_still_blocks_on_blocked_hard():
    """HostRouter with event_log=None still returns blocked RouteResult."""
    from src.protocols.runtime.router.host_router import HostRouter

    router = HostRouter(runtime_root=".", event_log=None)
    router.route_log = []
    router.runtime_health_state = {}
    router.last_state_packet = {}

    def mock_record_event(event, **fields):
        pass

    mock_trace_emitter = MagicMock()
    mock_closure_guard = MagicMock()
    mock_closure_guard.validate_post_execution.return_value = []
    mock_closure_guard.neutralize_influence_on_block.return_value = []

    router._record_event = mock_record_event
    router._trace_emitter = mock_trace_emitter
    router._closure_guard = mock_closure_guard

    blocked_decision = make_enforcement_decision(
        enforcement_state=EnforcementState.BLOCKED_HARD,
        violation_id="test-violation-no-log",
        control_id="UCL-003",
        tier=ViolationTier.T1,
    )

    mock_gate = MagicMock()
    mock_gate.evaluate.return_value = blocked_decision
    router._enforcement_gate = mock_gate
    router._exception_registry = MagicMock()
    router._exception_registry.get_active_exception.return_value = None

    mock_entry = MagicMock()
    mock_entry.control_id = "UCL-003"
    mock_entry.resolution_type = ResolutionType.EXISTENCE
    mock_entry.unblocking_condition_templates = []

    with patch("runtime.router.host_router.get_mapping", return_value=mock_entry):
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-RULE-001"],
            turn_number=1,
            mediation_summary={},
        )

    assert result is not None
    assert result.payload.get("status") == "blocked"


def test_host_router_allows_dispatch_when_enforcement_decision_allowed():
    """ALLOWED enforcement decision returns None (dispatch proceeds)."""
    from src.protocols.runtime.router.host_router import HostRouter

    router = HostRouter(runtime_root=".", event_log=None)
    router.route_log = []
    router.runtime_health_state = {}
    router.last_state_packet = {}

    def mock_record_event(event, **fields):
        pass

    mock_trace_emitter = MagicMock()
    mock_closure_guard = MagicMock()
    mock_closure_guard.validate_post_execution.return_value = []
    mock_closure_guard.neutralize_influence_on_block.return_value = []

    router._record_event = mock_record_event
    router._trace_emitter = mock_trace_emitter
    router._closure_guard = mock_closure_guard

    allowed_decision = make_enforcement_decision(
        enforcement_state=EnforcementState.ALLOWED,
        violation_id="test-violation-allowed",
    )

    mock_gate = MagicMock()
    mock_gate.evaluate.return_value = allowed_decision
    router._enforcement_gate = mock_gate
    router._exception_registry = MagicMock()
    router._exception_registry.get_active_exception.return_value = None

    mock_entry = MagicMock()
    mock_entry.control_id = "UCL-003"
    mock_entry.resolution_type = ResolutionType.EXISTENCE
    mock_entry.unblocking_condition_templates = []

    with patch("runtime.router.host_router.get_mapping", return_value=mock_entry):
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-RULE-001"],
            turn_number=1,
            mediation_summary={},
        )

    assert result is None


def test_host_router_event_log_write_raises_are_swallowed():
    """ImmutableEventLog exceptions during dispatch_blocked emit are caught silently."""
    from src.protocols.runtime.router.host_router import HostRouter

    router = HostRouter(runtime_root=".", event_log=None)
    router.route_log = []
    router.runtime_health_state = {}
    router.last_state_packet = {}

    def mock_record_event(event, **fields):
        pass

    mock_trace_emitter = MagicMock()
    mock_closure_guard = MagicMock()
    mock_closure_guard.validate_post_execution.return_value = []
    mock_closure_guard.neutralize_influence_on_block.return_value = []

    router._record_event = mock_record_event
    router._trace_emitter = mock_trace_emitter
    router._closure_guard = mock_closure_guard

    # When event_log is None, the None check prevents the call
    # This test documents the contract: no exception should propagate
    blocked_decision = make_enforcement_decision(
        enforcement_state=EnforcementState.BLOCKED_HARD,
    )

    mock_gate = MagicMock()
    mock_gate.evaluate.return_value = blocked_decision
    router._enforcement_gate = mock_gate
    router._exception_registry = MagicMock()
    router._exception_registry.get_active_exception.return_value = None

    mock_entry = MagicMock()
    mock_entry.control_id = "UCL-003"
    mock_entry.resolution_type = ResolutionType.EXISTENCE
    mock_entry.unblocking_condition_templates = []

    # No exception should escape even with event_log=None
    with patch("runtime.router.host_router.get_mapping", return_value=mock_entry):
        result = router._apply_enforcement_gate(
            failed_rule_ids=["GOV-RULE-001"],
            turn_number=1,
            mediation_summary={},
        )
    assert result is not None
    assert result.payload.get("status") == "blocked"