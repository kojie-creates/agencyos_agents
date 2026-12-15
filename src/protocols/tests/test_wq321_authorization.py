"""
Tests for runtime/authorization module -- WQ-321.

Covers:
  - AuthorizationRole: all values present, string serialization
  - AuthorizationAction: all values present, string serialization
  - PermissionRule: frozen dataclass, construction
  - AuthorizationDecision: frozen dataclass, construction
  - AuthorizationError: construction, message formatting
  - ActionAuthorizer.authorize():
      - Allowed when matching rule found (single and multiple roles)
      - Denied when no rule matches (deny-by-default)
      - Denied when explicit deny rule matches and no allow rule
      - Allowed when both deny and allow rules match (explicit grant wins)
      - Empty roles -> denied with appropriate reason
      - Unknown action -> denied with appropriate reason
  - ActionAuthorizer.check():
      - Does not raise when allowed
      - Raises AuthorizationError when denied
  - AuthorizationLog.log():
      - Writes authorization_decision event to ImmutableEventLog
      - Payload contains all decision fields plus source
      - Returns event_id
  - Integration:
      - Authorization + SoD enforcement chain
      - Package-level imports
"""

import tempfile
from pathlib import Path

import pytest

from src.protocols.runtime.authorization import (
    ActionAuthorizer,
    AuthorizationAction,
    AuthorizationDecision,
    AuthorizationError,
    AuthorizationLog,
    AuthorizationRole,
    PermissionRule,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.sod.schema import SoDConstraint, SoDRole
from src.protocols.runtime.sod.enforcer import SoDEnforcer, SoDViolationError


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestAuthorizationRole:
    """Tests for AuthorizationRole enum."""

    def test_has_operational_roles(self):
        """AuthorizationRole includes USER, MANAGER, ADMIN."""
        assert AuthorizationRole.ADMIN.value == "admin"
        assert AuthorizationRole.USER.value == "user"
        assert AuthorizationRole.MANAGER.value == "manager"

    def test_is_string_enum(self):
        """AuthorizationRole values are strings."""
        assert isinstance(AuthorizationRole.MANAGER.value, str)



class TestAuthorizationAction:
    """Tests for AuthorizationAction enum."""

    def test_has_governance_actions(self):
        """AuthorizationAction includes all governance actions."""
        expected = [
            "submit_evf", "view_status", "access_prequal",
            "view_violations", "export_artifacts", "view_audit_log",
            "view_governance", "submit_override", "approve_override",
            "manage_orgs", "rotate_keys", "toggle_demo",
            "manage_users", "assign_roles",
        ]
        actual = [a.value for a in AuthorizationAction]
        for action in expected:
            assert action in actual, f"Missing action: {action}"

    def test_is_string_enum(self):
        """AuthorizationAction values are strings."""
        assert isinstance(AuthorizationAction.SUBMIT_EVF.value, str)


class TestPermissionRule:
    """Tests for PermissionRule frozen dataclass."""

    def test_construction(self):
        """PermissionRule can be constructed with role, action, allowed."""
        rule = PermissionRule(
            role=AuthorizationRole.ADMIN,
            action=AuthorizationAction.SUBMIT_EVF,
            allowed=True,
        )
        assert rule.role == AuthorizationRole.ADMIN
        assert rule.action == AuthorizationAction.SUBMIT_EVF
        assert rule.allowed is True

    def test_frozen(self):
        """PermissionRule is frozen and cannot be mutated."""
        rule = PermissionRule(
            role=AuthorizationRole.USER,
            action=AuthorizationAction.VIEW_GOVERNANCE,
            allowed=True,
        )
        with pytest.raises(AttributeError):
            rule.allowed = False


class TestAuthorizationDecision:
    """Tests for AuthorizationDecision frozen dataclass."""

    def test_construction(self):
        """AuthorizationDecision can be constructed."""
        decision = AuthorizationDecision(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            roles=(AuthorizationRole.MANAGER,),
            allowed=True,
            reason="Permitted via role: manager",
            timestamp="2026-04-13T12:00:00+00:00",
            matched_rules=(0,),
        )
        assert decision.actor_id == "user-001"
        assert decision.allowed is True

    def test_frozen(self):
        """AuthorizationDecision is frozen and cannot be mutated."""
        decision = AuthorizationDecision(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            roles=(AuthorizationRole.MANAGER,),
            allowed=False,
            reason="Denied",
            timestamp="2026-04-13T12:00:00+00:00",
            matched_rules=(),
        )
        with pytest.raises(AttributeError):
            decision.allowed = True


class TestAuthorizationError:
    """Tests for AuthorizationError exception."""

    def test_construction(self):
        """AuthorizationError carries the decision."""
        decision = AuthorizationDecision(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            roles=(AuthorizationRole.USER,),
            allowed=False,
            reason="No matching rule",
            timestamp="2026-04-13T12:00:00+00:00",
            matched_rules=(),
        )
        error = AuthorizationError(decision)
        assert error.decision is decision

    def test_message_contains_details(self):
        """AuthorizationError message includes actor, action, roles."""
        decision = AuthorizationDecision(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            roles=(AuthorizationRole.USER,),
            allowed=False,
            reason="No matching rule",
            timestamp="2026-04-13T12:00:00+00:00",
            matched_rules=(),
        )
        error = AuthorizationError(decision)
        msg = str(error)
        assert "user-001" in msg
        assert "submit_evf" in msg
        assert "user" in msg


# ---------------------------------------------------------------------------
# ActionAuthorizer tests
# ---------------------------------------------------------------------------


def _default_rules():
    """Build a sensible default permission rule set for testing."""
    return [
        # Admin can do everything
        PermissionRule(AuthorizationRole.ADMIN, action, True)
        for action in AuthorizationAction
    ] + [
        # Manager has oversight + submission access
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.SUBMIT_EVF, True),
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.VIEW_STATUS, True),
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.ACCESS_PREQUAL, True),
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.VIEW_VIOLATIONS, True),
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.EXPORT_ARTIFACTS, True),
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.VIEW_AUDIT_LOG, True),
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.VIEW_GOVERNANCE, True),
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.SUBMIT_OVERRIDE, True),
        PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.APPROVE_OVERRIDE, True),
        # User has read-only access
        PermissionRule(AuthorizationRole.USER, AuthorizationAction.VIEW_STATUS, True),
        PermissionRule(AuthorizationRole.USER, AuthorizationAction.VIEW_GOVERNANCE, True),
    ]


class TestActionAuthorizer:
    """Tests for ActionAuthorizer."""

    def test_allowed_single_role(self):
        """Action permitted when a single matching allow rule is found."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            actor_roles=[AuthorizationRole.MANAGER],
        )
        assert decision.allowed is True
        assert decision.actor_id == "user-001"
        assert decision.action == AuthorizationAction.SUBMIT_EVF
        assert AuthorizationRole.MANAGER in decision.roles
        assert len(decision.matched_rules) > 0

    def test_allowed_multiple_roles(self):
        """Action permitted when any of the actor's roles grants permission."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.VIEW_GOVERNANCE,
            actor_roles=[AuthorizationRole.MANAGER, AuthorizationRole.USER],
        )
        assert decision.allowed is True

    def test_allowed_admin_can_do_everything(self):
        """Admin role grants permission for all actions."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        for action in AuthorizationAction:
            decision = authorizer.authorize(
                actor_id="admin-user",
                action=action,
                actor_roles=[AuthorizationRole.ADMIN],
            )
            assert decision.allowed is True, f"Admin should be allowed to {action.value}"

    def test_denied_no_matching_rule(self):
        """Action denied when no rule matches the actor's roles for this action."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            actor_roles=[AuthorizationRole.USER],
        )
        assert decision.allowed is False
        assert "denied" in decision.reason.lower() or "No permission rule" in decision.reason

    def test_denied_explicit_deny_rule(self):
        """Action denied when an explicit deny rule matches and no allow rule matches."""
        rules = [
            PermissionRule(AuthorizationRole.USER, AuthorizationAction.SUBMIT_EVF, False),
            PermissionRule(AuthorizationRole.USER, AuthorizationAction.VIEW_GOVERNANCE, True),
        ]
        authorizer = ActionAuthorizer(rules=rules)
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            actor_roles=[AuthorizationRole.USER],
        )
        assert decision.allowed is False
        assert "explicitly denied" in decision.reason

    def test_allow_overrides_deny(self):
        """Explicit grant wins over explicit deny (any allow rule grants permission)."""
        rules = [
            PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.SUBMIT_EVF, False),
            PermissionRule(AuthorizationRole.ADMIN, AuthorizationAction.SUBMIT_EVF, True),
        ]
        authorizer = ActionAuthorizer(rules=rules)
        # Actor with both roles: deny for MANAGER but allow for ADMIN -> allowed
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            actor_roles=[AuthorizationRole.MANAGER, AuthorizationRole.ADMIN],
        )
        assert decision.allowed is True
        assert len(decision.matched_rules) == 1  # only the ADMIN allow rule index

    def test_denied_empty_roles(self):
        """Action denied when actor has no roles."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            actor_roles=[],
        )
        assert decision.allowed is False
        assert "No roles" in decision.reason or "denied by default" in decision.reason

    def test_denied_no_rules_at_all(self):
        """Action denied when authorizer has no rules (deny-all)."""
        authorizer = ActionAuthorizer(rules=[])
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.VIEW_GOVERNANCE,
            actor_roles=[AuthorizationRole.ADMIN],
        )
        assert decision.allowed is False
        assert "No permission rule" in decision.reason

    def test_decision_has_timestamp(self):
        """AuthorizationDecision always includes a timestamp."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.VIEW_GOVERNANCE,
            actor_roles=[AuthorizationRole.USER],
        )
        assert decision.timestamp is not None
        assert len(decision.timestamp) > 0

    def test_decision_has_roles_tuple(self):
        """AuthorizationDecision includes all actor roles."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        roles = [AuthorizationRole.USER, AuthorizationRole.MANAGER]
        decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.VIEW_GOVERNANCE,
            actor_roles=roles,
        )
        assert set(decision.roles) == set(roles)


class TestActionAuthorizerCheck:
    """Tests for ActionAuthorizer.check() convenience method."""

    def test_check_allowed_does_not_raise(self):
        """check() does not raise when action is permitted."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        # Should not raise
        authorizer.check(
            actor_id="user-001",
            action=AuthorizationAction.VIEW_GOVERNANCE,
            actor_roles=[AuthorizationRole.USER],
        )

    def test_check_denied_raises_authorization_error(self):
        """check() raises AuthorizationError when action is denied."""
        authorizer = ActionAuthorizer(rules=_default_rules())
        with pytest.raises(AuthorizationError) as exc_info:
            authorizer.check(
                actor_id="user-001",
                action=AuthorizationAction.SUBMIT_EVF,
                actor_roles=[AuthorizationRole.USER],
            )
        assert exc_info.value.decision.allowed is False
        assert exc_info.value.decision.actor_id == "user-001"


# ---------------------------------------------------------------------------
# AuthorizationLog tests
# ---------------------------------------------------------------------------


class TestAuthorizationLog:
    """Tests for AuthorizationLog."""

    def _make_log(self, tmp_path):
        """Create a fresh ImmutableEventLog for testing."""
        log_path = tmp_path / "auth_test_log.jsonl"
        return ImmutableEventLog(str(log_path))

    def test_log_writes_event(self, tmp_path):
        """AuthorizationLog writes an authorization_decision event."""
        event_log = self._make_log(tmp_path)
        auth_log = AuthorizationLog(event_log=event_log)

        decision = AuthorizationDecision(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            roles=(AuthorizationRole.MANAGER,),
            allowed=True,
            reason="Permitted via role: manager",
            timestamp="2026-04-13T12:00:00+00:00",
            matched_rules=(0,),
        )
        event_id = auth_log.log(
            decision=decision,
            trace_id="trace_001",
            turn_number=1,
            sequence=0,
            region="test-region",
            jurisdiction="test",
        )
        assert event_id is not None
        assert len(event_id) > 0

    def test_log_payload_contains_all_fields(self, tmp_path):
        """AuthorizationLog payload includes all decision fields plus source."""
        event_log = self._make_log(tmp_path)
        auth_log = AuthorizationLog(event_log=event_log)

        decision = AuthorizationDecision(
            actor_id="user-002",
            action=AuthorizationAction.APPROVE_OVERRIDE,
            roles=(AuthorizationRole.ADMIN,),
            allowed=False,
            reason="Explicitly denied",
            timestamp="2026-04-13T12:00:00+00:00",
            matched_rules=(1, 3),
        )
        event_id = auth_log.log(
            decision=decision,
            trace_id="trace_002",
            turn_number=2,
            sequence=1,
            region="test-region",
            jurisdiction="test",
        )

        # Read back the event and verify payload
        events = event_log.get_events(trace_id="trace_002")
        assert len(events) == 1
        event = events[0]
        assert event.event_type == "authorization_decision"
        assert event.payload["actor_id"] == "user-002"
        assert event.payload["action"] == "approve_override"
        assert event.payload["roles"] == ["admin"]
        assert event.payload["allowed"] is False
        assert event.payload["reason"] == "Explicitly denied"
        assert event.payload["source"] == "runtime.authorization"
        assert event.payload["matched_rules"] == [1, 3]

    def test_log_returns_event_id(self, tmp_path):
        """AuthorizationLog.log() returns the event_id from ImmutableEventLog."""
        event_log = self._make_log(tmp_path)
        auth_log = AuthorizationLog(event_log=event_log)

        decision = AuthorizationDecision(
            actor_id="user-003",
            action=AuthorizationAction.VIEW_GOVERNANCE,
            roles=(AuthorizationRole.USER,),
            allowed=True,
            reason="User can view governance",
            timestamp="2026-04-13T12:00:00+00:00",
            matched_rules=(0,),
        )
        event_id = auth_log.log(
            decision=decision,
            trace_id="trace_003",
            turn_number=1,
            sequence=0,
            region="test-region",
            jurisdiction="test",
        )
        # Verify the event_id is a valid UUID string
        assert event_id is not None
        assert len(event_id) == 36  # UUID format


# ---------------------------------------------------------------------------
# Integration tests: Authorization + SoD enforcement chain
# ---------------------------------------------------------------------------


class TestAuthorizationSoDIntegration:
    """Tests for the Authorization -> SoD enforcement chain."""

    def test_authorization_passes_sod_fails(self):
        """
        An actor with permission can still be blocked by SoD constraints.

        Example: MANAGER can submit_evf and approve_override (authorization passes),
        but SoD prevents them from also approving overrides (conflict).
        """
        # Setup authorization
        auth_rules = [
            PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.SUBMIT_EVF, True),
            PermissionRule(AuthorizationRole.MANAGER, AuthorizationAction.APPROVE_OVERRIDE, True),
        ]
        authorizer = ActionAuthorizer(rules=auth_rules)

        # Setup SoD constraint: manager cannot approve overrides
        sod_constraints = [
            SoDConstraint(action="approve_override", prohibited_if_role=SoDRole.MANAGER),
        ]
        sod_enforcer = SoDEnforcer(constraints=sod_constraints)

        # Actor is a MANAGER trying to SUBMIT_EVF -- should pass both
        auth_decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            actor_roles=[AuthorizationRole.MANAGER],
        )
        assert auth_decision.allowed is True

        # SoD check for submit_evf -- no conflict
        sod_result = sod_enforcer.check(
            actor_id="user-001",
            action="submit_evf",
            actor_roles=[SoDRole.MANAGER],
        )
        assert sod_result is None  # No SoD violation

        # Actor is a MANAGER trying to APPROVE_OVERRIDE -- authorization passes
        auth_decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.APPROVE_OVERRIDE,
            actor_roles=[AuthorizationRole.MANAGER],
        )
        assert auth_decision.allowed is True

        # But SoD blocks it
        with pytest.raises(SoDViolationError):
            sod_enforcer.check(
                actor_id="user-001",
                action="approve_override",
                actor_roles=[SoDRole.MANAGER],
            )

    def test_authorization_denies_before_sod(self):
        """
        If authorization denies, SoD check is never reached.

        A USER trying to SUBMIT_EVF: authorization denies, SoD is irrelevant.
        """
        auth_rules = [
            PermissionRule(AuthorizationRole.USER, AuthorizationAction.VIEW_GOVERNANCE, True),
        ]
        authorizer = ActionAuthorizer(rules=auth_rules)

        # Viewer trying to create rule: denied by authorization
        auth_decision = authorizer.authorize(
            actor_id="user-001",
            action=AuthorizationAction.SUBMIT_EVF,
            actor_roles=[AuthorizationRole.USER],
        )
        assert auth_decision.allowed is False

        # Authorization denied -- SoD check would not even be reached in a real flow
        # (demonstrated by the fact that we only proceed to SoD if authorized)

    def test_full_chain_allowed(self):
        """
        Actor with proper roles and no SoD conflict: both checks pass.
        """
        auth_rules = [
            PermissionRule(AuthorizationRole.ADMIN, AuthorizationAction.APPROVE_OVERRIDE, True),
        ]
        authorizer = ActionAuthorizer(rules=auth_rules)

        sod_constraints = [
            SoDConstraint(action="approve_override", prohibited_if_role=SoDRole.MANAGER),
        ]
        sod_enforcer = SoDEnforcer(constraints=sod_constraints)

        # ADMIN (not MANAGER) can approve overrides
        auth_decision = authorizer.authorize(
            actor_id="user-002",
            action=AuthorizationAction.APPROVE_OVERRIDE,
            actor_roles=[AuthorizationRole.ADMIN],
        )
        assert auth_decision.allowed is True

        sod_result = sod_enforcer.check(
            actor_id="user-002",
            action="approve_override",
            actor_roles=[SoDRole.ADMIN],
        )
        assert sod_result is None  # No SoD violation


# ---------------------------------------------------------------------------
# Package import tests
# ---------------------------------------------------------------------------


class TestPackageImports:
    """Tests that all public exports are accessible from the package."""

    def test_import_authorization_role(self):
        from src.protocols.runtime.authorization import AuthorizationRole
        assert AuthorizationRole.ADMIN.value == "admin"

    def test_import_authorization_action(self):
        from src.protocols.runtime.authorization import AuthorizationAction
        assert AuthorizationAction.SUBMIT_EVF.value == "submit_evf"

    def test_import_permission_rule(self):
        from src.protocols.runtime.authorization import PermissionRule
        rule = PermissionRule(
            role=AuthorizationRole.ADMIN,
            action=AuthorizationAction.ASSIGN_ROLES,
            allowed=True,
        )
        assert rule.allowed is True

    def test_import_authorization_decision(self):
        from src.protocols.runtime.authorization import AuthorizationDecision
        d = AuthorizationDecision(
            actor_id="test",
            action=AuthorizationAction.VIEW_GOVERNANCE,
            roles=(),
            allowed=False,
            reason="test",
            timestamp="2026-04-13T00:00:00+00:00",
            matched_rules=(),
        )
        assert d.actor_id == "test"

    def test_import_authorization_error(self):
        from src.protocols.runtime.authorization import AuthorizationError
        d = AuthorizationDecision(
            actor_id="test",
            action=AuthorizationAction.VIEW_GOVERNANCE,
            roles=(),
            allowed=False,
            reason="test",
            timestamp="2026-04-13T00:00:00+00:00",
            matched_rules=(),
        )
        err = AuthorizationError(d)
        assert err.decision is d

    def test_import_action_authorizer(self):
        from src.protocols.runtime.authorization import ActionAuthorizer
        auth = ActionAuthorizer(rules=[])
        assert auth is not None

    def test_import_authorization_log(self):
        from src.protocols.runtime.authorization import AuthorizationLog
        assert AuthorizationLog.EVENT_TYPE == "authorization_decision"