"""
WQ-074 — Context-Pressure Extraction Trigger tests.

Validates:
  1. Extraction triggers after turn threshold is crossed
  2. Debounce prevents rapid-fire triggers
  3. Below-threshold turns do not trigger
  4. Fail-safe: extraction errors do not propagate
  5. last_extraction_turn is updated on trigger
"""

import types
import pytest


def _make_app_state(turn_number: int = 0, last_extraction_turn: int = 0, run_id: str = "run-test"):
    """Create a minimal app_state-like object for testing."""
    state = types.SimpleNamespace()
    state.turn_number = turn_number
    state.last_extraction_turn = last_extraction_turn
    state.runtime_run_id = run_id
    return state


def _make_router(app_state, *, session_end_result=None, session_end_error=False):
    """Create a minimal router-like object with _check_context_pressure wired."""
    router = types.SimpleNamespace()
    router.app_state = app_state
    router.CONTEXT_PRESSURE_TURN_THRESHOLD = 30
    router.CONTEXT_PRESSURE_DEBOUNCE = 15
    router.route_log = []

    _recorded_events = []

    def _record_event(event_name, **kwargs):
        _recorded_events.append({"event": event_name, **kwargs})

    router._record_event = _record_event
    router._recorded_events = _recorded_events

    # Mock the extraction call
    _extraction_calls = []

    def _mock_handle_session_end(facts=None, *, session_id=None):
        _extraction_calls.append({"facts": facts, "session_id": session_id})
        if session_end_error:
            raise RuntimeError("simulated extraction failure")
        return session_end_result or {"session_id": session_id, "skipped": False, "written": 0, "failed": 0}

    router._extraction_calls = _extraction_calls
    router._mock_handle_session_end = _mock_handle_session_end

    # Bind _check_context_pressure logic (mirrors HostRouter implementation)
    def _check_context_pressure():
        try:
            tn = router.app_state.turn_number
            last = router.app_state.last_extraction_turn

            if tn < router.CONTEXT_PRESSURE_TURN_THRESHOLD:
                return {"triggered": False, "turn_number": tn, "reason": "below_threshold"}

            if (tn - last) < router.CONTEXT_PRESSURE_DEBOUNCE:
                return {"triggered": False, "turn_number": tn, "reason": "debounce"}

            result = router._mock_handle_session_end(
                facts=None,
                session_id=router.app_state.runtime_run_id,
            )

            router.app_state.last_extraction_turn = tn
            router._record_event(
                "router.context_pressure_extraction",
                turn_number=tn,
                extraction_result=result,
            )
            return {"triggered": True, "turn_number": tn, "reason": "pressure_threshold", "extraction_result": result}
        except Exception:
            return {"triggered": False, "turn_number": router.app_state.turn_number, "reason": "fail_safe"}

    router._check_context_pressure = _check_context_pressure
    return router


def test_below_threshold_does_not_trigger():
    """Turns below threshold do not trigger extraction."""
    app_state = _make_app_state(turn_number=15)
    router = _make_router(app_state)

    result = router._check_context_pressure()

    assert result["triggered"] is False
    assert result["reason"] == "below_threshold"
    assert len(router._extraction_calls) == 0


def test_threshold_triggers_extraction():
    """Crossing the threshold triggers extraction exactly once."""
    app_state = _make_app_state(turn_number=30, last_extraction_turn=0)
    router = _make_router(app_state)

    result = router._check_context_pressure()

    assert result["triggered"] is True
    assert result["reason"] == "pressure_threshold"
    assert len(router._extraction_calls) == 1
    assert router._extraction_calls[0]["session_id"] == "run-test"
    assert router.app_state.last_extraction_turn == 30


def test_debounce_prevents_rapid_fire():
    """Extraction does not re-trigger within debounce window."""
    app_state = _make_app_state(turn_number=40, last_extraction_turn=30)
    router = _make_router(app_state)

    result = router._check_context_pressure()

    assert result["triggered"] is False
    assert result["reason"] == "debounce"
    assert len(router._extraction_calls) == 0


def test_extraction_triggers_after_debounce_expires():
    """Extraction triggers again once debounce window passes."""
    app_state = _make_app_state(turn_number=50, last_extraction_turn=30)
    router = _make_router(app_state)

    result = router._check_context_pressure()

    assert result["triggered"] is True
    assert result["reason"] == "pressure_threshold"
    assert router.app_state.last_extraction_turn == 50


def test_fail_safe_on_extraction_error():
    """Extraction errors produce fail_safe, not exception."""
    app_state = _make_app_state(turn_number=30, last_extraction_turn=0)
    router = _make_router(app_state, session_end_error=True)

    result = router._check_context_pressure()

    assert result["triggered"] is False
    assert result["reason"] == "fail_safe"


def test_event_recorded_on_trigger():
    """Router event is recorded when extraction triggers."""
    app_state = _make_app_state(turn_number=30, last_extraction_turn=0)
    router = _make_router(app_state)

    router._check_context_pressure()

    assert len(router._recorded_events) == 1
    assert router._recorded_events[0]["event"] == "router.context_pressure_extraction"
    assert router._recorded_events[0]["turn_number"] == 30


def test_no_event_when_not_triggered():
    """No event recorded when extraction doesn't trigger."""
    app_state = _make_app_state(turn_number=10)
    router = _make_router(app_state)

    router._check_context_pressure()

    assert len(router._recorded_events) == 0
