"""
WQ-149 — AppState Boundary Regression Tests

Validates that the environment-based pytest boundary exemption has been
removed and replaced with a constructor-injected _test_mode flag.

Coverage:
  (A) No sys.modules/pytest reference in __setattr__
  (B) Non-test-mode AppState raises BoundaryViolationError from __main__-equivalent
  (C) _test_mode=True allows fixture mutation
  (D) Importing pytest after construction does not alter write authority
  (E) _test_mode=False inside test code still enforces BoundaryViolationError
  (F) _test_mode cannot be set after construction
  (G) _test_mode absent from repr and comparison
"""
from __future__ import annotations

import inspect
import pytest

from .app_state import AppState, BoundaryViolationError


# ---------------------------------------------------------------------------
# (A) Source-level: no sys.modules / pytest reference in __setattr__
# ---------------------------------------------------------------------------

class TestNoAmbientBypass:

    def test_setattr_source_contains_no_sys_modules_check(self):
        """__setattr__ must not reference sys.modules or pytest."""
        src = inspect.getsource(AppState.__setattr__)
        assert "sys.modules" not in src, (
            "__setattr__ must not reference sys.modules — ambient bypass removed by WQ-149"
        )
        assert '"pytest"' not in src, (
            "__setattr__ must not reference 'pytest' string — ambient bypass removed by WQ-149"
        )


# ---------------------------------------------------------------------------
# (B) Non-test-mode AppState raises BoundaryViolationError from unauthorized caller
# ---------------------------------------------------------------------------

class TestNonTestModeBoundary:

    def test_default_appstate_raises_on_unauthorized_mutation(self):
        """AppState() without _test_mode raises BoundaryViolationError from test module."""
        state = AppState(runtime_run_id="wq149-boundary-test", _test_mode=False)
        with pytest.raises(BoundaryViolationError):
            state.dispatch_cleared = True

    def test_default_appstate_raises_for_any_field(self):
        """BoundaryViolationError fires for any field, not just dispatch_cleared."""
        state = AppState(runtime_run_id="wq149-boundary-test", _test_mode=False)
        with pytest.raises(BoundaryViolationError):
            state.command_mode_active = True


# ---------------------------------------------------------------------------
# (C) _test_mode=True allows fixture mutation
# ---------------------------------------------------------------------------

class TestTestModeAllowsMutation:

    def test_test_mode_true_allows_dispatch_cleared(self):
        state = AppState(runtime_run_id="wq149-test-mode", _test_mode=True)
        state.dispatch_cleared = True
        assert state.dispatch_cleared is True

    def test_test_mode_true_allows_command_mode_active(self):
        state = AppState(runtime_run_id="wq149-test-mode", _test_mode=True)
        state.command_mode_active = True
        assert state.command_mode_active is True


# ---------------------------------------------------------------------------
# (D) Importing pytest after construction does not alter write authority
# ---------------------------------------------------------------------------

class TestPostConstructionPytestImport:

    def test_pytest_import_after_construction_does_not_bypass(self):
        """
        pytest is already imported in this test session.
        A non-test-mode AppState must still enforce boundary even though
        pytest is in sys.modules.
        """
        import sys
        assert "pytest" in sys.modules, "pytest must be importable in this session"

        state = AppState(runtime_run_id="wq149-post-import", _test_mode=False)
        with pytest.raises(BoundaryViolationError):
            state.dispatch_cleared = True


# ---------------------------------------------------------------------------
# (E) _test_mode=False inside test code still enforces boundary
# ---------------------------------------------------------------------------

class TestExplicitFalseEnforcesBoundary:

    def test_explicit_false_raises_even_in_test_file(self):
        """
        _test_mode=False explicitly set — boundary must hold regardless of
        the caller being a test module or pytest being active.
        """
        state = AppState(runtime_run_id="wq149-explicit-false", _test_mode=False)
        with pytest.raises(BoundaryViolationError):
            state.prior_signal = "test_signal"


# ---------------------------------------------------------------------------
# (F) _test_mode cannot be set after construction
# ---------------------------------------------------------------------------

class TestTestModeImmutable:

    def test_test_mode_cannot_be_toggled_after_init(self):
        """
        _test_mode must not be settable after __post_init__ completes.
        Attempting to set it must raise — either AttributeError (frozen)
        or BoundaryViolationError (unauthorized field).
        """
        state = AppState(runtime_run_id="wq149-immutable", _test_mode=False)
        with pytest.raises((AttributeError, BoundaryViolationError)):
            state._test_mode = True

    def test_test_mode_cannot_be_escalated_via_public_api(self):
        """
        Starting False and attempting to flip to True via public attribute
        assignment must raise. (object.__setattr__ is a language-level bypass
        that cannot be intercepted by any __setattr__ override in Python — the
        meaningful enforcement surface is the public API.)
        """
        state = AppState(runtime_run_id="wq149-immutable-flip", _test_mode=False)
        with pytest.raises((AttributeError, BoundaryViolationError)):
            state._test_mode = True
        # After failed flip, boundary still holds
        with pytest.raises(BoundaryViolationError):
            state.dispatch_cleared = True


# ---------------------------------------------------------------------------
# (G) _test_mode absent from repr and comparison
# ---------------------------------------------------------------------------

class TestTestModeNonObservable:

    def test_test_mode_absent_from_repr(self):
        state = AppState(runtime_run_id="wq149-repr", _test_mode=True)
        r = repr(state)
        assert "_test_mode" not in r, f"_test_mode must not appear in repr, got: {r}"

    def test_test_mode_does_not_affect_equality(self):
        """Two AppState instances differing only in _test_mode must compare equal."""
        a = AppState(runtime_run_id="wq149-eq", _test_mode=False)
        b = AppState(runtime_run_id="wq149-eq", _test_mode=True)
        assert a == b, "_test_mode must not participate in dataclass equality"
