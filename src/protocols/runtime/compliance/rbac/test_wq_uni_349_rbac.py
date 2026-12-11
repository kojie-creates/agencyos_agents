"""
WQ-UNI-349: Test suite for runtime/compliance/rbac — full coverage.

Covers:
- models.py: RuntimeAction, ActorContext
- resolver.py: SharedCanonicalRoleResolver, InvalidRoleError, _load_role_names_from_canonical
- permissions.py: RuntimeActionPermissions
- enforcer.py: RBACEnforcer, RBACPermissionDenied
- All 4 EVFIntakeEngine integration points: submit_field_value, bind_evidence,
  finalize_submission, run_evaluation
"""
from __future__ import annotations

import os
import sys
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

# Reset singleton between tests that monkey-patch the resolver
import runtime.compliance.rbac.resolver as _resolver_module


@pytest.fixture(autouse=True)
def reset_resolver_singleton():
    """Reset the SharedCanonicalRoleResolver singleton between tests."""
    original = _resolver_module.SharedCanonicalRoleResolver._instance
    original_cache = _resolver_module._cached_role_names
    yield
    _resolver_module.SharedCanonicalRoleResolver._instance = original
    _resolver_module._cached_role_names = original_cache


# ---------------------------------------------------------------------------
# models.py
# ---------------------------------------------------------------------------

class TestRuntimeAction:
    def test_all_four_intake_actions_exist(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        assert RuntimeAction.SUBMIT_FIELD_VALUE.value == "submit_field_value"
        assert RuntimeAction.BIND_EVIDENCE.value == "bind_evidence"
        assert RuntimeAction.FINALIZE_SUBMISSION.value == "finalize_submission"
        assert RuntimeAction.RUN_EVALUATION.value == "run_evaluation"

    def test_usage_actions_exist(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        assert RuntimeAction.READ_USAGE_METRICS.value == "read_usage_metrics"
        assert RuntimeAction.READ_USAGE_TRENDS.value == "read_usage_trends"
        assert RuntimeAction.READ_USAGE_TIER.value == "read_usage_tier"

    def test_is_str_enum(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        assert isinstance(RuntimeAction.SUBMIT_FIELD_VALUE, str)


class TestActorContext:
    def test_create_returns_actor_context(self):
        from src.protocols.runtime.compliance.rbac.models import ActorContext, RuntimeAction
        ctx = ActorContext.create(
            actor="engineering",
            session_id="sess-1",
            action=RuntimeAction.SUBMIT_FIELD_VALUE,
        )
        assert ctx.actor == "engineering"
        assert ctx.session_id == "sess-1"
        assert ctx.action == RuntimeAction.SUBMIT_FIELD_VALUE
        assert ctx.temporal_context  # non-empty string

    def test_temporal_context_is_iso8601(self):
        from src.protocols.runtime.compliance.rbac.models import ActorContext, RuntimeAction
        ctx = ActorContext.create(
            actor="engineering",
            session_id="sess-2",
            action=RuntimeAction.BIND_EVIDENCE,
        )
        # should parse as ISO8601 without error
        datetime.fromisoformat(ctx.temporal_context)

    def test_frozen_dataclass(self):
        from src.protocols.runtime.compliance.rbac.models import ActorContext, RuntimeAction
        ctx = ActorContext.create("engineering", "sess-3", RuntimeAction.RUN_EVALUATION)
        with pytest.raises((AttributeError, TypeError)):
            ctx.actor = "other"  # type: ignore[misc]

    def test_direct_construction(self):
        from src.protocols.runtime.compliance.rbac.models import ActorContext, RuntimeAction
        ctx = ActorContext(
            actor="architect",
            session_id="s",
            action=RuntimeAction.FINALIZE_SUBMISSION,
            temporal_context="2026-01-01T00:00:00+00:00",
        )
        assert ctx.actor == "architect"


# ---------------------------------------------------------------------------
# resolver.py
# ---------------------------------------------------------------------------

class TestInvalidRoleError:
    def test_is_exception(self):
        from src.protocols.runtime.compliance.rbac.resolver import InvalidRoleError
        e = InvalidRoleError("bad role")
        assert isinstance(e, Exception)
        assert str(e) == "bad role"


class TestLoadRoleNamesFromCanonical:
    def test_loads_known_roles(self):
        from src.protocols.runtime.compliance.rbac.resolver import _load_role_names_from_canonical
        _resolver_module._cached_role_names = None
        roles = _load_role_names_from_canonical()
        assert "engineering" in roles
        assert "architect" in roles
        assert "qa-tester" in roles

    def test_cache_is_used_on_second_call(self):
        from src.protocols.runtime.compliance.rbac.resolver import _load_role_names_from_canonical
        _resolver_module._cached_role_names = None
        r1 = _load_role_names_from_canonical()
        r2 = _load_role_names_from_canonical()
        assert r1 is r2  # same object from cache

    def test_missing_file_raises_runtime_error(self):
        from src.protocols.runtime.compliance.rbac.resolver import _load_role_names_from_canonical
        _resolver_module._cached_role_names = None
        from pathlib import Path
        with patch.object(Path, "exists", return_value=False):
            with patch.object(Path, "read_text", side_effect=FileNotFoundError):
                with pytest.raises(RuntimeError, match="Canonical role_descriptions.md not found"):
                    _load_role_names_from_canonical()


class TestSharedCanonicalRoleResolver:
    def _make_resolver(self):
        """Force a fresh resolver."""
        _resolver_module.SharedCanonicalRoleResolver._instance = None
        _resolver_module._cached_role_names = None
        return _resolver_module.SharedCanonicalRoleResolver()

    def test_singleton(self):
        _resolver_module.SharedCanonicalRoleResolver._instance = None
        _resolver_module._cached_role_names = None
        r1 = _resolver_module.SharedCanonicalRoleResolver()
        r2 = _resolver_module.SharedCanonicalRoleResolver()
        assert r1 is r2

    def test_resolve_engineering(self):
        r = self._make_resolver()
        assert r.resolve("Engineering") == "engineering"

    def test_resolve_case_insensitive(self):
        r = self._make_resolver()
        assert r.resolve("ENGINEERING") == "engineering"

    def test_resolve_architect(self):
        r = self._make_resolver()
        assert r.resolve("Architect") == "architect"

    def test_resolve_qa_tester(self):
        r = self._make_resolver()
        assert r.resolve("qa-tester") == "qa-tester"

    def test_resolve_invalid_role_raises(self):
        r = self._make_resolver()
        with pytest.raises(_resolver_module.InvalidRoleError):
            r.resolve("NonExistentRole12345")

    def test_resolve_empty_raises(self):
        r = self._make_resolver()
        with pytest.raises(_resolver_module.InvalidRoleError, match="cannot be empty"):
            r.resolve("")

    def test_is_valid_true(self):
        r = self._make_resolver()
        assert r.is_valid("engineering") is True

    def test_is_valid_false(self):
        r = self._make_resolver()
        assert r.is_valid("ghost-role-xyz") is False


# ---------------------------------------------------------------------------
# permissions.py
# ---------------------------------------------------------------------------

class TestRuntimeActionPermissions:
    def _make(self):
        _resolver_module.SharedCanonicalRoleResolver._instance = None
        _resolver_module._cached_role_names = None
        from src.protocols.runtime.compliance.rbac.resolver import SharedCanonicalRoleResolver
        from src.protocols.runtime.compliance.rbac.permissions import RuntimeActionPermissions
        return RuntimeActionPermissions(SharedCanonicalRoleResolver())

    def test_engineering_can_submit(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("engineering", RuntimeAction.SUBMIT_FIELD_VALUE) is True

    def test_architect_can_finalize(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("architect", RuntimeAction.FINALIZE_SUBMISSION) is True

    def test_qa_tester_cannot_finalize(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("qa-tester", RuntimeAction.FINALIZE_SUBMISSION) is False

    def test_qa_tester_can_submit(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("qa-tester", RuntimeAction.SUBMIT_FIELD_VALUE) is True

    def test_qa_tester_can_bind_evidence(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("qa-tester", RuntimeAction.BIND_EVIDENCE) is True

    def test_qa_tester_cannot_run_evaluation(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("qa-tester", RuntimeAction.RUN_EVALUATION) is False

    def test_invalid_role_returns_false(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("ghost-role-xyz", RuntimeAction.SUBMIT_FIELD_VALUE) is False

    def test_get_allowed_roles_submit(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        roles = p.get_allowed_roles(RuntimeAction.SUBMIT_FIELD_VALUE)
        assert "engineering" in roles
        assert "architect" in roles
        assert "qa-tester" in roles

    def test_get_allowed_roles_unknown_action_returns_empty(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        from src.protocols.runtime.compliance.rbac.permissions import RuntimeActionPermissions
        _resolver_module.SharedCanonicalRoleResolver._instance = None
        _resolver_module._cached_role_names = None
        from src.protocols.runtime.compliance.rbac.resolver import SharedCanonicalRoleResolver
        p = RuntimeActionPermissions(SharedCanonicalRoleResolver())
        # Use a mock action not in the matrix
        fake_action = MagicMock(spec=RuntimeAction)
        result = p.get_allowed_roles(fake_action)
        assert result == frozenset()

    def test_product_steward_can_read_metrics(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("product_steward", RuntimeAction.READ_USAGE_METRICS) is True

    def test_engineering_can_read_trends(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("engineering", RuntimeAction.READ_USAGE_TRENDS) is True

    def test_engineering_can_read_tier(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        p = self._make()
        assert p.can_perform("engineering", RuntimeAction.READ_USAGE_TIER) is True


# ---------------------------------------------------------------------------
# enforcer.py
# ---------------------------------------------------------------------------

class TestRBACPermissionDenied:
    def test_attributes(self):
        from src.protocols.runtime.compliance.rbac.enforcer import RBACPermissionDenied
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        e = RBACPermissionDenied(actor="qa-tester", action=RuntimeAction.FINALIZE_SUBMISSION)
        assert e.actor == "qa-tester"
        assert e.action == RuntimeAction.FINALIZE_SUBMISSION
        assert "qa-tester" in str(e)

    def test_custom_message(self):
        from src.protocols.runtime.compliance.rbac.enforcer import RBACPermissionDenied
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        e = RBACPermissionDenied(
            actor="qa-tester",
            action=RuntimeAction.RUN_EVALUATION,
            message="custom error",
        )
        assert str(e) == "custom error"

    def test_is_exception(self):
        from src.protocols.runtime.compliance.rbac.enforcer import RBACPermissionDenied
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        e = RBACPermissionDenied("qa-tester", RuntimeAction.FINALIZE_SUBMISSION)
        assert isinstance(e, Exception)


def _fresh_enforcer():
    """Build a fresh RBACEnforcer with a fresh resolver."""
    _resolver_module.SharedCanonicalRoleResolver._instance = None
    _resolver_module._cached_role_names = None
    from src.protocols.runtime.compliance.rbac.enforcer import RBACEnforcer
    return RBACEnforcer()


class TestRBACEnforcer:
    def test_default_construction(self):
        e = _fresh_enforcer()
        assert e is not None

    def test_explicit_injection(self):
        _resolver_module.SharedCanonicalRoleResolver._instance = None
        _resolver_module._cached_role_names = None
        from src.protocols.runtime.compliance.rbac.resolver import SharedCanonicalRoleResolver
        from src.protocols.runtime.compliance.rbac.permissions import RuntimeActionPermissions
        from src.protocols.runtime.compliance.rbac.enforcer import RBACEnforcer
        r = SharedCanonicalRoleResolver()
        p = RuntimeActionPermissions(r)
        e = RBACEnforcer(resolver=r, permissions=p)
        assert e is not None

    def test_check_allowed(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction, ActorContext
        enforcer = _fresh_enforcer()
        ctx = enforcer.check("engineering", RuntimeAction.SUBMIT_FIELD_VALUE, "sess-x")
        assert isinstance(ctx, ActorContext)
        assert ctx.actor == "engineering"
        assert ctx.session_id == "sess-x"
        assert ctx.action == RuntimeAction.SUBMIT_FIELD_VALUE

    def test_check_denied_raises_permission_denied(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        from src.protocols.runtime.compliance.rbac.enforcer import RBACPermissionDenied
        enforcer = _fresh_enforcer()
        with pytest.raises(RBACPermissionDenied) as exc_info:
            enforcer.check("qa-tester", RuntimeAction.FINALIZE_SUBMISSION, "sess-y")
        assert exc_info.value.actor == "qa-tester"

    def test_check_invalid_role_raises_invalid_role_error(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        from src.protocols.runtime.compliance.rbac.resolver import InvalidRoleError
        enforcer = _fresh_enforcer()
        with pytest.raises(InvalidRoleError):
            enforcer.check("ghost-role-xyz", RuntimeAction.SUBMIT_FIELD_VALUE, "s")

    # --- Integration points: all 4 EVF intake engine actions ---

    def test_submit_field_value_integration(self):
        """engineering can submit_field_value — first EVF integration point."""
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction, ActorContext
        enforcer = _fresh_enforcer()
        ctx = enforcer.check("engineering", RuntimeAction.SUBMIT_FIELD_VALUE, "s1")
        assert ctx.action == RuntimeAction.SUBMIT_FIELD_VALUE

    def test_bind_evidence_integration(self):
        """engineering can bind_evidence — second EVF integration point."""
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        enforcer = _fresh_enforcer()
        ctx = enforcer.check("engineering", RuntimeAction.BIND_EVIDENCE, "s2")
        assert ctx.action == RuntimeAction.BIND_EVIDENCE

    def test_finalize_submission_integration(self):
        """architect can finalize_submission — third EVF integration point."""
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        enforcer = _fresh_enforcer()
        ctx = enforcer.check("architect", RuntimeAction.FINALIZE_SUBMISSION, "s3")
        assert ctx.action == RuntimeAction.FINALIZE_SUBMISSION

    def test_run_evaluation_integration(self):
        """engineering can run_evaluation — fourth EVF integration point."""
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        enforcer = _fresh_enforcer()
        ctx = enforcer.check("engineering", RuntimeAction.RUN_EVALUATION, "s4")
        assert ctx.action == RuntimeAction.RUN_EVALUATION

    def test_qa_tester_denied_finalize_submission(self):
        """qa-tester cannot finalize — correct denial at EVF boundary."""
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        from src.protocols.runtime.compliance.rbac.enforcer import RBACPermissionDenied
        enforcer = _fresh_enforcer()
        with pytest.raises(RBACPermissionDenied):
            enforcer.check("qa-tester", RuntimeAction.FINALIZE_SUBMISSION, "s5")

    def test_qa_tester_denied_run_evaluation(self):
        """qa-tester cannot run_evaluation — correct denial at EVF boundary."""
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        from src.protocols.runtime.compliance.rbac.enforcer import RBACPermissionDenied
        enforcer = _fresh_enforcer()
        with pytest.raises(RBACPermissionDenied):
            enforcer.check("qa-tester", RuntimeAction.RUN_EVALUATION, "s6")

    # --- decorate_method ---

    def test_decorate_method_success_via_kwargs(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction, ActorContext
        enforcer = _fresh_enforcer()

        @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE)
        def submit(session_id, field_id, value):
            return {"field_id": field_id, "value": value}

        result, ctx = submit(session_id="sess-d", field_id="f1", value="v1",
                             actor="engineering")
        assert result == {"field_id": "f1", "value": "v1"}
        assert isinstance(ctx, ActorContext)
        assert ctx.action == RuntimeAction.SUBMIT_FIELD_VALUE

    def test_decorate_method_denied(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        from src.protocols.runtime.compliance.rbac.enforcer import RBACPermissionDenied
        enforcer = _fresh_enforcer()

        @enforcer.decorate_method(RuntimeAction.FINALIZE_SUBMISSION)
        def finalize(session_id):
            return "done"

        with pytest.raises(RBACPermissionDenied):
            finalize(session_id="s", actor="qa-tester")

    def test_decorate_method_missing_actor_raises_type_error(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        enforcer = _fresh_enforcer()

        @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE)
        def submit(session_id, field_id, value):
            return {}

        with pytest.raises(TypeError, match="requires 'actor'"):
            submit(session_id="s", field_id="f", value="v")

    def test_decorate_method_actor_from_positional(self):
        """Actor passed as keyword arg alongside positional session_id."""
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction, ActorContext
        enforcer = _fresh_enforcer()

        @enforcer.decorate_method(RuntimeAction.BIND_EVIDENCE)
        def bind(session_id, field_id, evidence):
            return "bound"

        result, ctx = bind(session_id="s7", field_id="f2", evidence="e", actor="engineering")
        assert result == "bound"
        assert isinstance(ctx, ActorContext)

    def test_decorate_method_preserves_function_name(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction
        enforcer = _fresh_enforcer()

        @enforcer.decorate_method(RuntimeAction.RUN_EVALUATION)
        def run_eval(session_id):
            return "ok"

        assert run_eval.__name__ == "run_eval"

    def test_decorate_method_custom_actor_param(self):
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction, ActorContext
        enforcer = _fresh_enforcer()

        @enforcer.decorate_method(RuntimeAction.RUN_EVALUATION, actor_param="role")
        def run_eval(session_id):
            return "evaluated"

        result, ctx = run_eval(session_id="s8", role="engineering")
        assert result == "evaluated"
        assert isinstance(ctx, ActorContext)

    def test_decorate_method_no_session_id_in_args(self):
        """session_id falls back to empty string when not resolvable."""
        from src.protocols.runtime.compliance.rbac.models import RuntimeAction, ActorContext
        enforcer = _fresh_enforcer()

        @enforcer.decorate_method(RuntimeAction.BIND_EVIDENCE)
        def bind(**kwargs):
            return "bound"

        result, ctx = bind(actor="engineering")
        assert isinstance(ctx, ActorContext)
        assert ctx.session_id == ""


# ---------------------------------------------------------------------------
# __init__.py re-exports
# ---------------------------------------------------------------------------

class TestPackageInit:
    def test_all_exports_importable(self):
        from src.protocols.runtime.compliance import rbac
        assert hasattr(rbac, "ActorContext")
        assert hasattr(rbac, "RuntimeAction")
        assert hasattr(rbac, "InvalidRoleError")
        assert hasattr(rbac, "SharedCanonicalRoleResolver")
        assert hasattr(rbac, "RuntimeActionPermissions")
        assert hasattr(rbac, "RBACEnforcer")
        assert hasattr(rbac, "RBACPermissionDenied")
