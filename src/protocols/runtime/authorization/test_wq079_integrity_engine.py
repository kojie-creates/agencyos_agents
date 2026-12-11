"""
Tests for AuthorizationIntegrityEngine -- WQ-UNI-079.

Validates:
  SC-1: All actions require explicit authorization
  SC-2: No unauthorized execution paths exist
  SC-3: Authorization logic fully auditable

Success criteria from ticket:
  - All actions require explicit authorization
  - No unauthorized execution paths exist
  - Authorization logic fully auditable
"""

from __future__ import annotations

from typing import Collection
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.authorization.authorizer import ActionAuthorizer
from src.protocols.runtime.authorization.integrity_engine import AuthorizationIntegrityEngine
from src.protocols.runtime.authorization.schema import (
    AuthorizationAction,
    AuthorizationDecision,
    AuthorizationError,
    AuthorizationRole,
    PermissionRule,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

ALLOW_RULE = PermissionRule(
    role=AuthorizationRole.ADMIN,
    action=AuthorizationAction.ASSIGN_ROLES,
    allowed=True,
)

DENY_RULE = PermissionRule(
    role=AuthorizationRole.USER,
    action=AuthorizationAction.ASSIGN_ROLES,
    allowed=False,
)


def _make_engine(
    rules: list[PermissionRule],
    auth_log=None,
    trace_id: str = "trace-test",
    turn_number: int = 0,
) -> AuthorizationIntegrityEngine:
    authorizer = ActionAuthorizer(rules=rules)
    return AuthorizationIntegrityEngine(
        authorizer=authorizer,
        auth_log=auth_log,
        trace_id=trace_id,
        turn_number=turn_number,
        region="test-region",
        jurisdiction="test",
    )


# ---------------------------------------------------------------------------
# SC-1: All actions require explicit authorization
# ---------------------------------------------------------------------------

class TestExplicitAuthorizationRequired:
    """SC-1: No action proceeds without an explicit allow rule."""

    def test_empty_rule_set_denies_all_actions(self):
        """Deny-by-default: no rules = no access."""
        engine = _make_engine([])
        with pytest.raises(AuthorizationError) as exc_info:
            engine.enforce_action(
                actor_id="user-001",
                action=AuthorizationAction.ASSIGN_ROLES,
                actor_roles=[AuthorizationRole.ADMIN],
            )
        assert not exc_info.value.decision.allowed

    def test_allow_rule_permits_matching_actor(self):
        """Explicit allow rule grants access to the matching role."""
        engine = _make_engine([ALLOW_RULE])
        decision = engine.enforce_action(
            actor_id="user-001",
            action=AuthorizationAction.ASSIGN_ROLES,
            actor_roles=[AuthorizationRole.ADMIN],
        )
        assert decision.allowed is True
        assert decision.actor_id == "user-001"

    def test_wrong_role_is_denied(self):
        """Actor with wrong role is denied even if allow rule exists for another role."""
        engine = _make_engine([ALLOW_RULE])
        with pytest.raises(AuthorizationError):
            engine.enforce_action(
                actor_id="user-002",
                action=AuthorizationAction.ASSIGN_ROLES,
                actor_roles=[AuthorizationRole.USER],
            )

    def test_no_roles_assigned_is_denied(self):
        """Actor with no roles is always denied."""
        engine = _make_engine([ALLOW_RULE])
        with pytest.raises(AuthorizationError):
            engine.enforce_action(
                actor_id="user-003",
                action=AuthorizationAction.ASSIGN_ROLES,
                actor_roles=[],
            )

    def test_different_action_is_denied(self):
        """Allow rule for EDIT_POLICY does not permit CREATE_RULE."""
        engine = _make_engine([ALLOW_RULE])
        with pytest.raises(AuthorizationError):
            engine.enforce_action(
                actor_id="user-001",
                action=AuthorizationAction.MANAGE_USERS,
                actor_roles=[AuthorizationRole.ADMIN],
            )


# ---------------------------------------------------------------------------
# SC-2: No unauthorized execution paths exist
# ---------------------------------------------------------------------------

class TestNoUnauthorizedExecutionPaths:
    """SC-2: fn is never called when authorization is denied."""

    def test_fn_not_called_when_denied(self):
        """Callable is not invoked on authorization failure."""
        engine = _make_engine([])  # empty rules = deny all
        fn = MagicMock(return_value="should_not_execute")

        with pytest.raises(AuthorizationError):
            engine.enforce(
                "user-001",
                AuthorizationAction.ASSIGN_ROLES,
                [AuthorizationRole.ADMIN],
                fn,
            )

        fn.assert_not_called()

    def test_fn_called_when_authorized(self):
        """Callable is invoked on authorization success."""
        engine = _make_engine([ALLOW_RULE])
        fn = MagicMock(return_value="executed")

        result = engine.enforce(
            "user-001",
            AuthorizationAction.ASSIGN_ROLES,
            [AuthorizationRole.ADMIN],
            fn,
            "arg1",
            kwarg="kwarg_val",
        )

        fn.assert_called_once_with("arg1", kwarg="kwarg_val")
        assert result == "executed"

    def test_fn_return_value_propagated(self):
        """Return value of fn is passed through correctly."""
        engine = _make_engine([ALLOW_RULE])
        result = engine.enforce(
            "user-001",
            AuthorizationAction.ASSIGN_ROLES,
            [AuthorizationRole.ADMIN],
            lambda: 42,
        )
        assert result == 42

    def test_authorization_checked_per_call(self):
        """Authorization is re-evaluated on each enforce() call (continuous validation)."""
        # Start with an allow rule, then create a deny-all engine to simulate
        # a rule set change. Each engine represents a "point in time" evaluation.
        allow_engine = _make_engine([ALLOW_RULE])
        deny_engine = _make_engine([])

        fn = MagicMock(return_value="ok")

        # First engine allows:
        allow_engine.enforce(
            "user-001",
            AuthorizationAction.ASSIGN_ROLES,
            [AuthorizationRole.ADMIN],
            fn,
        )
        fn.assert_called_once()

        fn.reset_mock()

        # Second engine denies (rule set changed):
        with pytest.raises(AuthorizationError):
            deny_engine.enforce(
                "user-001",
                AuthorizationAction.ASSIGN_ROLES,
                [AuthorizationRole.ADMIN],
                fn,
            )
        fn.assert_not_called()

    def test_explicit_deny_rule_blocks_fn(self):
        """Explicit deny rule prevents fn execution even if actor has that role."""
        engine = _make_engine([DENY_RULE])
        fn = MagicMock()

        with pytest.raises(AuthorizationError):
            engine.enforce(
                "viewer-001",
                AuthorizationAction.ASSIGN_ROLES,
                [AuthorizationRole.USER],
                fn,
            )
        fn.assert_not_called()


# ---------------------------------------------------------------------------
# SC-3: Authorization logic fully auditable
# ---------------------------------------------------------------------------

class TestAuditability:
    """SC-3: All authorization decisions are logged immutably."""

    def _make_mock_log(self):
        return MagicMock()

    def test_allow_decision_is_logged(self):
        """Allowed decisions are logged via AuthorizationLog."""
        mock_log = self._make_mock_log()
        engine = _make_engine([ALLOW_RULE], auth_log=mock_log, trace_id="trace-1")

        engine.enforce_action(
            actor_id="user-001",
            action=AuthorizationAction.ASSIGN_ROLES,
            actor_roles=[AuthorizationRole.ADMIN],
        )

        mock_log.log.assert_called_once()
        log_call = mock_log.log.call_args
        assert log_call.kwargs["decision"].allowed is True
        assert log_call.kwargs["trace_id"] == "trace-1"

    def test_deny_decision_is_logged_before_error_raised(self):
        """Denied decisions are logged even when AuthorizationError is raised."""
        mock_log = self._make_mock_log()
        engine = _make_engine([], auth_log=mock_log, trace_id="trace-2")

        with pytest.raises(AuthorizationError):
            engine.enforce_action(
                actor_id="user-001",
                action=AuthorizationAction.ASSIGN_ROLES,
                actor_roles=[AuthorizationRole.ADMIN],
            )

        mock_log.log.assert_called_once()
        log_call = mock_log.log.call_args
        assert log_call.kwargs["decision"].allowed is False
        assert log_call.kwargs["trace_id"] == "trace-2"

    def test_fn_enforcement_deny_is_logged_before_fn_call(self):
        """When enforce() denies, the denial is logged and fn is not called."""
        mock_log = self._make_mock_log()
        engine = _make_engine([], auth_log=mock_log)
        fn = MagicMock()

        with pytest.raises(AuthorizationError):
            engine.enforce(
                "user-001",
                AuthorizationAction.ASSIGN_ROLES,
                [AuthorizationRole.ADMIN],
                fn,
            )

        mock_log.log.assert_called_once()
        fn.assert_not_called()

    def test_sequence_increments_per_decision(self):
        """Sequence counter increments across decisions for ordering guarantees."""
        mock_log = self._make_mock_log()
        engine = _make_engine([ALLOW_RULE], auth_log=mock_log)

        engine.enforce_action(
            actor_id="user-001",
            action=AuthorizationAction.ASSIGN_ROLES,
            actor_roles=[AuthorizationRole.ADMIN],
        )
        engine.enforce_action(
            actor_id="user-001",
            action=AuthorizationAction.ASSIGN_ROLES,
            actor_roles=[AuthorizationRole.ADMIN],
        )

        calls = mock_log.log.call_args_list
        assert len(calls) == 2
        seq_0 = calls[0].kwargs["sequence"]
        seq_1 = calls[1].kwargs["sequence"]
        assert seq_1 > seq_0

    def test_turn_number_passed_to_log(self):
        """turn_number from constructor is forwarded to each log entry."""
        mock_log = self._make_mock_log()
        engine = _make_engine([ALLOW_RULE], auth_log=mock_log, turn_number=7)

        engine.enforce_action(
            actor_id="user-001",
            action=AuthorizationAction.ASSIGN_ROLES,
            actor_roles=[AuthorizationRole.ADMIN],
        )

        log_call = mock_log.log.call_args
        assert log_call.kwargs["turn_number"] == 7

    def test_authorize_only_logs_without_raising(self):
        """authorize_only() logs deny decisions without raising."""
        mock_log = self._make_mock_log()
        engine = _make_engine([], auth_log=mock_log)

        decision = engine.authorize_only(
            actor_id="user-001",
            action=AuthorizationAction.ASSIGN_ROLES,
            actor_roles=[AuthorizationRole.ADMIN],
        )

        assert decision.allowed is False
        mock_log.log.assert_called_once()

    def test_no_log_when_auth_log_is_none(self):
        """When auth_log=None, engine operates without logging (test mode)."""
        engine = _make_engine([ALLOW_RULE], auth_log=None)
        # Should not raise even though there's no log
        decision = engine.enforce_action(
            actor_id="user-001",
            action=AuthorizationAction.ASSIGN_ROLES,
            actor_roles=[AuthorizationRole.ADMIN],
        )
        assert decision.allowed is True


# ---------------------------------------------------------------------------
# Admissibility criteria cross-checks
# ---------------------------------------------------------------------------

class TestAdmissibilityCriteria:
    """
    AC-1: Outputs strictly derived from validated inputs.
    AC-2: Outputs deterministic and reproducible.
    AC-3: No implicit execution paths.
    AC-4: Unauthorized actions result in failure state.
    AC-5: Schema compliance enforced.
    """

    def test_decision_fields_fully_populated(self):
        """AC-1/AC-5: All AuthorizationDecision fields are populated."""
        engine = _make_engine([ALLOW_RULE])
        decision = engine.enforce_action(
            actor_id="user-001",
            action=AuthorizationAction.ASSIGN_ROLES,
            actor_roles=[AuthorizationRole.ADMIN],
        )
        assert decision.actor_id == "user-001"
        assert decision.action == AuthorizationAction.ASSIGN_ROLES
        assert len(decision.roles) > 0
        assert decision.allowed is True
        assert decision.reason
        assert decision.timestamp
        assert isinstance(decision.matched_rules, tuple)

    def test_identical_inputs_produce_identical_decisions(self):
        """AC-2: Deterministic — same inputs produce equivalent decisions."""
        engine = _make_engine([ALLOW_RULE], auth_log=None)
        d1 = engine.authorize_only(
            "user-001", AuthorizationAction.ASSIGN_ROLES, [AuthorizationRole.ADMIN]
        )
        d2 = engine.authorize_only(
            "user-001", AuthorizationAction.ASSIGN_ROLES, [AuthorizationRole.ADMIN]
        )
        assert d1.allowed == d2.allowed
        assert d1.actor_id == d2.actor_id
        assert d1.action == d2.action
        assert d1.roles == d2.roles

    def test_unauthorized_action_produces_failure_state(self):
        """AC-4: Unauthorized action results in AuthorizationError (failure state)."""
        engine = _make_engine([])  # deny all
        with pytest.raises(AuthorizationError) as exc_info:
            engine.enforce_action(
                actor_id="attacker",
                action=AuthorizationAction.ASSIGN_ROLES,
                actor_roles=[AuthorizationRole.USER],
            )
        error = exc_info.value
        assert isinstance(error.decision, AuthorizationDecision)
        assert error.decision.allowed is False

    def test_no_downstream_dependency_on_unauthorized_execution(self):
        """AC-8/SC-2: fn return value is never available after denied enforce()."""
        engine = _make_engine([])
        captured = []

        def fn():
            captured.append("executed")
            return "result"

        with pytest.raises(AuthorizationError):
            engine.enforce(
                "user-001",
                AuthorizationAction.APPROVE_OVERRIDE,
                [AuthorizationRole.USER],
                fn,
            )

        assert captured == [], "fn must not have executed"
