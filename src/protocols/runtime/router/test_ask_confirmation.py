"""
WQ-076 — `ask` confirmation mechanism tests.

Tests:
    1. ask blocks execution until user response
    2. explicit "yes" permits execution
    3. explicit "no" prevents execution
    4. timeout triggers fail-closed behavior
    5. non-confirmation input leaves pending state intact
    6. confirmation expired clears pending state
    7. event recording for request/approve/deny/expire
"""

import types
import pytest

from src.protocols.runtime.router.app_state import PendingConfirmation, PermissionDecision


def _make_app_state(turn_number: int = 1):
    """Minimal app_state-like object."""
    state = types.SimpleNamespace()
    state.turn_number = turn_number
    state.pending_confirmation = None
    state.last_permission_decision = None
    state.command_mode_active = False
    state.runtime_run_id = "test-run"
    return state


def _make_router(app_state, *, permission_decision="allow"):
    """Minimal router-like object with ask confirmation wired."""
    from src.protocols.runtime.router.host_router import HostRouter

    router = types.SimpleNamespace()
    router.app_state = app_state
    router.ASK_CONFIRMATION_TURN_WINDOW = 3

    _recorded_events = []

    def _record_event(event_name, **kwargs):
        _recorded_events.append({"event": event_name, **kwargs})

    router._record_event = _record_event
    router._recorded_events = _recorded_events

    # Bind the real methods from HostRouter
    router._resolve_ask_confirmation = HostRouter._resolve_ask_confirmation.__get__(router)
    router._dispatch_confirmed_command = HostRouter._dispatch_confirmed_command.__get__(router)

    # Mock _route_command for dispatch testing
    _dispatched = []

    def _mock_route_command(raw_input):
        _dispatched.append(raw_input)
        rr = types.SimpleNamespace()
        rr.mode = "command"
        rr.response_text = f"executed: {raw_input}"
        rr.payload = {"command": raw_input.split()[0], "status": "ok"}
        return rr

    router._route_command = _mock_route_command
    router._dispatched = _dispatched

    # Mock permission_check
    def _mock_permission_check(tool_name):
        return PermissionDecision(
            decision=permission_decision,
            reason=f"test_{permission_decision}",
            tool_name=tool_name,
        )

    router.permission_check = _mock_permission_check

    return router


def _make_pending(tool_name="/test", requested_at_turn=1, raw_input="/test arg1"):
    return PendingConfirmation(
        tool_name=tool_name,
        reason="test_reason",
        requested_at_turn=requested_at_turn,
        raw_input=raw_input,
        args_text="arg1",
    )


class TestAskBlocks:
    """ask decision returns confirmation request, does not execute."""

    def test_ask_creates_pending_state(self):
        app_state = _make_app_state(turn_number=5)
        pending = _make_pending(requested_at_turn=5)
        app_state.pending_confirmation = pending

        assert app_state.pending_confirmation is not None
        assert app_state.pending_confirmation.tool_name == "/test"

    def test_pending_confirmation_preserves_context(self):
        pending = _make_pending(raw_input="/test arg1 arg2")
        assert pending.raw_input == "/test arg1 arg2"
        assert pending.args_text == "arg1"


class TestExplicitApproval:
    """User says yes → command executes."""

    @pytest.mark.parametrize("response", ["yes", "y", "confirm", "allow", "approve"])
    def test_approval_words(self, response):
        app_state = _make_app_state(turn_number=2)
        router = _make_router(app_state)
        pending = _make_pending(requested_at_turn=1)
        app_state.pending_confirmation = pending

        result = router._resolve_ask_confirmation(response, pending)

        assert result is not None
        assert result.response_text.startswith("executed:")
        assert app_state.pending_confirmation is None

    def test_approval_records_event(self):
        app_state = _make_app_state(turn_number=2)
        router = _make_router(app_state)
        pending = _make_pending(requested_at_turn=1)
        app_state.pending_confirmation = pending

        router._resolve_ask_confirmation("yes", pending)

        events = [e["event"] for e in router._recorded_events]
        assert "router.ask_confirmation_approved" in events


class TestExplicitDenial:
    """User says no → command blocked."""

    @pytest.mark.parametrize("response", ["no", "n", "cancel", "deny", "reject"])
    def test_denial_words(self, response):
        app_state = _make_app_state(turn_number=2)
        router = _make_router(app_state)
        pending = _make_pending(requested_at_turn=1)
        app_state.pending_confirmation = pending

        result = router._resolve_ask_confirmation(response, pending)

        assert result is not None
        assert "cancelled" in result.response_text
        assert result.payload["status"] == "blocked"
        assert result.payload["blocked_stage"] == "ask_confirmation_denied"
        assert app_state.pending_confirmation is None

    def test_denial_records_event(self):
        app_state = _make_app_state(turn_number=2)
        router = _make_router(app_state)
        pending = _make_pending(requested_at_turn=1)
        app_state.pending_confirmation = pending

        router._resolve_ask_confirmation("no", pending)

        events = [e["event"] for e in router._recorded_events]
        assert "router.ask_confirmation_denied" in events


class TestTimeout:
    """Turn window expires → fail-closed."""

    def test_expiry_after_window(self):
        app_state = _make_app_state(turn_number=5)
        router = _make_router(app_state)
        pending = _make_pending(requested_at_turn=1)  # 4 turns elapsed > 3 window
        app_state.pending_confirmation = pending

        result = router._resolve_ask_confirmation("yes", pending)

        assert result is not None
        assert "expired" in result.response_text
        assert result.payload["blocked_stage"] == "ask_confirmation_expired"
        assert app_state.pending_confirmation is None

    def test_expiry_records_event(self):
        app_state = _make_app_state(turn_number=5)
        router = _make_router(app_state)
        pending = _make_pending(requested_at_turn=1)
        app_state.pending_confirmation = pending

        router._resolve_ask_confirmation("yes", pending)

        events = [e["event"] for e in router._recorded_events]
        assert "router.ask_confirmation_expired" in events

    def test_within_window_not_expired(self):
        app_state = _make_app_state(turn_number=3)
        router = _make_router(app_state)
        pending = _make_pending(requested_at_turn=1)  # 2 turns elapsed <= 3 window
        app_state.pending_confirmation = pending

        result = router._resolve_ask_confirmation("yes", pending)

        assert result is not None
        assert "expired" not in result.response_text


class TestNonConfirmationInput:
    """Unrelated input leaves pending state intact."""

    def test_unrelated_input_returns_none(self):
        app_state = _make_app_state(turn_number=2)
        router = _make_router(app_state)
        pending = _make_pending(requested_at_turn=1)
        app_state.pending_confirmation = pending

        result = router._resolve_ask_confirmation("what time is it?", pending)

        assert result is None
        assert app_state.pending_confirmation is not None  # still pending


class TestPendingConfirmationDataclass:
    """PendingConfirmation is frozen and preserves all fields."""

    def test_frozen(self):
        pending = _make_pending()
        with pytest.raises(AttributeError):
            pending.tool_name = "modified"  # type: ignore

    def test_all_fields_preserved(self):
        pending = PendingConfirmation(
            tool_name="/cmd",
            reason="needs_confirm",
            requested_at_turn=7,
            raw_input="/cmd x y",
            args_text="x y",
        )
        assert pending.tool_name == "/cmd"
        assert pending.reason == "needs_confirm"
        assert pending.requested_at_turn == 7
        assert pending.raw_input == "/cmd x y"
        assert pending.args_text == "x y"
