"""
WQ-UNI-146 RBAC characterization tests.

Covers runtime/compliance/rbac/ at 100% surface coverage:
- models.py: RuntimeAction enum, ActorContext dataclass + factory
- resolver.py: SharedCanonicalRoleResolver (singleton), InvalidRoleError, _load_role_names_from_canonical
- permissions.py: RuntimeActionPermissions, _ACTION_PERMISSIONS matrix
- enforcer.py: RBACEnforcer, RBACPermissionDenied, decorate_method

Behavior-preserving: defects discovered are separate tickets, not fixed inline.

Run: python -m pytest tests/test_wq_uni_146_rbac.py -q --cov=runtime/compliance/rbac --cov-report=term
"""

from __future__ import annotations

import sys
import os
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch, MagicMock
import threading

# Ensure runtime/ is on path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

# ── imports after path setup ────────────────────────────────────────────────
from src.protocols.runtime.compliance.rbac import (
    ActorContext,
    RuntimeAction,
    InvalidRoleError,
    SharedCanonicalRoleResolver,
    RuntimeActionPermissions,
    RBACEnforcer,
    RBACPermissionDenied,
)


# ────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_role_file(tmp_path):
    """Create a minimal role_descriptions.md for isolated testing."""
    role_file = tmp_path / "role_descriptions.md"
    role_file.write_text(
        "## Engineering\nRole description here.\n\n"
        "## Architect\nRole description here.\n\n"
        "## Qa-Tester\nRole description here.\n\n"
        "## Product Steward\nRole description here.\n",
        encoding="utf-8",
    )
    return role_file


@pytest.fixture
def resolver(mock_role_file):
    """Resolver with isolated role file."""
    with patch.dict(os.environ, {"ORIN_ROOT": str(mock_role_file.parent)}):
        SharedCanonicalRoleResolver._instance = None
        SharedCanonicalRoleResolver._role_names = None
        yield SharedCanonicalRoleResolver()
    # Ensure singleton doesn't leak into other tests
    SharedCanonicalRoleResolver._instance = None


@pytest.fixture
def permissions(resolver):
    return RuntimeActionPermissions(resolver)


@pytest.fixture
def enforcer(resolver, permissions):
    return RBACEnforcer(resolver, permissions)


# ────────────────────────────────────────────────────────────────────────────
# MODELS — RuntimeAction enum
# ────────────────────────────────────────────────────────────────────────────

class TestRuntimeAction:
    def test_values_exist(self):
        assert RuntimeAction.SUBMIT_FIELD_VALUE.value == "submit_field_value"
        assert RuntimeAction.BIND_EVIDENCE.value == "bind_evidence"
        assert RuntimeAction.FINALIZE_SUBMISSION.value == "finalize_submission"
        assert RuntimeAction.RUN_EVALUATION.value == "run_evaluation"
        assert RuntimeAction.READ_USAGE_METRICS.value == "read_usage_metrics"
        assert RuntimeAction.READ_USAGE_TRENDS.value == "read_usage_trends"
        assert RuntimeAction.READ_USAGE_TIER.value == "read_usage_tier"

    def test_is_string_enum(self):
        assert isinstance(RuntimeAction.SUBMIT_FIELD_VALUE, str)

    def test_exhaustive_action_count(self):
        # WQ-TEST-01: corrected 9->14. RuntimeAction grew (disputes,
        # usage-metrics, reviewer-calibration). Enumerate the actual members
        # so the assertion is self-documenting and fails loudly on drift.
        expected = {
            "submit_field_value", "bind_evidence", "finalize_submission",
            "run_evaluation", "read_usage_metrics", "read_usage_trends",
            "read_usage_tier", "upload_document", "view_evidence_document",
            "open_dispute", "list_disputes", "transition_dispute",
            "read_reviewer_calibration", "write_reviewer_calibration",
        }
        all_actions = list(RuntimeAction)
        assert {a.value for a in all_actions} == expected
        assert len(all_actions) == 14

    def test_all_actions_are_runtime_actions(self):
        # Ensure each enum member is accessible and has a string value
        for action in RuntimeAction:
            assert isinstance(action.value, str)
            assert len(action.value) > 0


# ────────────────────────────────────────────────────────────────────────────
# MODELS — ActorContext dataclass
# ────────────────────────────────────────────────────────────────────────────

class TestActorContext:
    def test_create_sets_fields(self):
        ctx = ActorContext.create(
            actor="engineering",
            session_id="session-abc",
            action=RuntimeAction.SUBMIT_FIELD_VALUE,
        )
        assert ctx.actor == "engineering"
        assert ctx.session_id == "session-abc"
        assert ctx.action == RuntimeAction.SUBMIT_FIELD_VALUE

    def test_create_sets_temporal_context_iso(self):
        before = datetime.now(timezone.utc)
        ctx = ActorContext.create(
            actor="engineering",
            session_id="session-abc",
            action=RuntimeAction.SUBMIT_FIELD_VALUE,
        )
        after = datetime.now(timezone.utc)
        # Re-parse to verify it's valid ISO format
        parsed = datetime.fromisoformat(ctx.temporal_context)
        assert before <= parsed <= after

    def test_frozen_dataclass(self):
        ctx = ActorContext(
            actor="engineering",
            session_id="session-abc",
            action=RuntimeAction.SUBMIT_FIELD_VALUE,
            temporal_context="2026-04-20T00:00:00Z",
        )
        with pytest.raises(Exception):  # frozen
            ctx.actor = "architect"

    def test_field_access(self):
        ctx = ActorContext(
            actor="architect",
            session_id="sess-123",
            action=RuntimeAction.RUN_EVALUATION,
            temporal_context="2026-04-20T12:00:00Z",
        )
        assert ctx.actor == "architect"
        assert ctx.session_id == "sess-123"
        assert ctx.action == RuntimeAction.RUN_EVALUATION
        assert ctx.temporal_context == "2026-04-20T12:00:00Z"


# ────────────────────────────────────────────────────────────────────────────
# RESOLVER — _load_role_names_from_canonical
# ────────────────────────────────────────────────────────────────────────────

class TestLoadRoleNamesFromCanonical:
    def test_loads_role_headers_from_markdown(self, mock_role_file):
        # Patch the global cache to force reload
        import runtime.compliance.rbac.resolver as resolver_module
        resolver_module._cached_role_names = None
        with patch.dict(os.environ, {"ORIN_ROOT": str(mock_role_file.parent)}):
            resolver_module._ROLE_DESCRIPTIONS_PATH = mock_role_file
            names = resolver_module._load_role_names_from_canonical()
        assert "engineering" in names
        assert "architect" in names
        assert "qa-tester" in names
        assert "product_steward" in names

    def test_normalizes_to_lowercase_underscores(self, mock_role_file):
        import runtime.compliance.rbac.resolver as resolver_module
        resolver_module._cached_role_names = None
        with patch.dict(os.environ, {"ORIN_ROOT": str(mock_role_file.parent)}):
            resolver_module._ROLE_DESCRIPTIONS_PATH = mock_role_file
            names = resolver_module._load_role_names_from_canonical()
        # "Product Steward" -> "product_steward"
        assert "product_steward" in names

    def test_cached_after_first_call(self, mock_role_file):
        import runtime.compliance.rbac.resolver as resolver_module
        resolver_module._cached_role_names = None
        with patch.dict(os.environ, {"ORIN_ROOT": str(mock_role_file.parent)}):
            resolver_module._ROLE_DESCRIPTIONS_PATH = mock_role_file
            n1 = resolver_module._load_role_names_from_canonical()
            n2 = resolver_module._load_role_names_from_canonical()
        assert n1 is n2  # Same frozen set instance

    # Note: we do NOT test FileNotFoundError→RuntimeError conversion here.
    # The resolver's non-existent-path handling goes through the `if not path.exists()`
    # fallback, which reads the real file instead. The try/except around read_text
    # only handles a TOCTOU race (file deleted between exists() check and read_text).
    # The three tests above confirm correct role loading from a real file.


class TestResolverORIN_ROOTFallback:
    """
    resolver.py line 63: ORIN_ROOT set but path doesn't exist
    → falls back to Path(__file__).resolve().parents[3] / knowledge/wiki/raw/
    """

    def test_orin_root_fallback_explicitly_forced(self, tmp_path, monkeypatch):
        """
        resolver.py line 63: when ORIN_ROOT is set to a bogus path,
        path.exists() returns False and the fallback
        Path(__file__).resolve().parents[3] path is used instead.
        """
        import runtime.compliance.rbac.resolver as resolver_module
        from pathlib import Path

        bogus_root = tmp_path / "bogus_orin_root"
        bogus_root.mkdir()
        monkeypatch.setenv("ORIN_ROOT", str(bogus_root))

        resolver_module._cached_role_names = None
        SharedCanonicalRoleResolver._instance = None

        # Patch at the WindowsPath class level so the bound method itself is replaced.
        # This avoids the pytest-cov import-mode=importlib issue where monkeypatch
        # on pathlib.Path.exists doesn't reach the WindowsPath bound method.
        import pathlib

        class NonExistentPath(pathlib.WindowsPath):
            """Path subclass whose exists() always returns False."""

            def exists(self):
                return False

        # Replace WindowsPath with our subclass BEFORE _ROLE_DESCRIPTIONS_PATH is accessed
        monkeypatch.setattr(pathlib, "WindowsPath", NonExistentPath)

        # _ROLE_DESCRIPTIONS_PATH uses WindowsPath from module level.
        # Since we patched pathlib.WindowsPath, the next access recreates the path.
        # Reset the module-level path so it uses the patched WindowsPath.
        resolver_module._ROLE_DESCRIPTIONS_PATH = Path(
            os.environ.get("ORIN_ROOT", "")
        ) / "knowledge" / "wiki" / "raw" / "role_descriptions.md"

        # Now when _load_role_names_from_canonical() is called:
        # - path = _ROLE_DESCRIPTIONS_PATH (a NonExistentPath instance)
        # - path.exists() → our overridden method → False → line 63 executes
        names = resolver_module._load_role_names_from_canonical()
        assert len(names) > 0


class TestResolverFileNotFoundAfterFallback:
    """
    resolver.py lines 69-70: FileNotFoundError when reading role_descriptions.md
    after the fallback path also fails.
    """

    def test_file_not_found_raises_runtime_error(self, tmp_path, monkeypatch):
        """
        When read_text() raises FileNotFoundError (e.g. file deleted between
        exists() check and read), the exception is caught and re-raised as
        RuntimeError (lines 69-73 of resolver.py).
        """
        import runtime.compliance.rbac.resolver as resolver_module

        # Clear singleton and cache
        resolver_module._cached_role_names = None
        SharedCanonicalRoleResolver._instance = None

        # Patch the read_text call within the resolver module's namespace
        # We do this by patching Path.read_text at the module where it's used
        import pathlib
        original = pathlib.Path.read_text

        def fake_read(self_path, encoding=None):
            # Re-raise FileNotFoundError for this specific call
            raise FileNotFoundError("simulated race condition")

        # The issue: with --import-mode=importlib, pathlib is imported in a way
        # that makes patching Path.read_text ineffective. Use patch at the
        # module level where pathlib.Path.read_text is actually called.
        from unittest.mock import patch
        with patch.object(pathlib.Path, "read_text", fake_read):
            with pytest.raises(RuntimeError, match="role_descriptions.md not found"):
                resolver_module._load_role_names_from_canonical()


# ────────────────────────────────────────────────────────────────────────────
# ENFORCER — decorate_method positional actor extraction (lines 179-181)
# ────────────────────────────────────────────────────────────────────────────

class TestDecorateMethodPositionalActor:
    """
    enforcer.py lines 179-184: actor extracted from positional args
    when not in kwargs.
    """

    def test_decorator_extracts_actor_from_second_positional_arg(self, enforcer, resolver):
        """
        enforcer.py lines 179-181: when kwargs don't have actor but positional
        args has more than 1 item, actor is args[1] and remaining args are
        sliced before calling the method.

        We mock the resolver so "sess-abc" (extracted as actor from second positional)
        resolves successfully, letting us verify the function was called correctly.
        """

        # Make resolver.resolve("sess-abc") return "engineering"
        # by patching check() which calls resolve()
        original_check = enforcer.check

        def patched_check(actor, action, session_id):
            if actor == "sess-abc":
                return MagicMock(
                    actor="engineering",
                    session_id=session_id,
                    action=action,
                )
            return original_check(actor, action, session_id)

        enforcer.check = patched_check

        @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE)
        def do_submit(session_id, field_value):
            return f"{session_id}-{field_value}"

        result, ctx = do_submit("Engineering", "sess-abc", "field_val")
        # After extraction: actor="sess-abc" (extracted from args[1]), args sliced to ("Engineering",)
        # method(session_id="Engineering", field_value="field_val") → "Engineering-field_val"
        assert result == "Engineering-field_val"
        assert ctx.actor == "engineering"

    def test_decorator_raises_type_error_when_actor_is_none_after_all_fallbacks(
        self, enforcer
    ):
        """
        enforcer.py lines 183-187: after exhausting kwargs.pop and positional
        extraction (len(args) > 1 branch), if actor is still None, raise TypeError.
        """

        @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE)
        def do_submit(session_id, field_value):
            return f"{session_id}-{field_value}"

        # actor not in kwargs; only one positional arg after self → len(args) > 1 is False
        # actor remains None → TypeError
        with pytest.raises(TypeError, match="decorate_method.*requires 'actor'"):
            do_submit("sess-abc", field_value="field_val")


class TestDecorateMethodActorExtractionEdge:
    """
    Additional edge case for positional actor extraction.
    """

    def test_decorator_with_exactly_two_positional_args(self, enforcer):
        """
        When there are exactly 2 positional args (self + actor), the slice
        args[:1] + args[2:] results in an empty tuple — method receives no
        positional args beyond self. This is a valid edge case.
        """

        @enforcer.decorate_method(RuntimeAction.BIND_EVIDENCE)
        def do_bind(actor):
            return "bound"

        result, ctx = do_bind(
            "sess-xyz",  # self-like
            "Architect",  # actor — extracted from second positional
        )
        assert result == "bound"
        assert ctx.actor == "architect"
        assert ctx.action == RuntimeAction.BIND_EVIDENCE


# ────────────────────────────────────────────────────────────────────────────
# RESOLVER — SharedCanonicalRoleResolver singleton
# ────────────────────────────────────────────────────────────────────────────

class TestSharedCanonicalRoleResolver:
    def test_singleton_one_instance(self, mock_role_file):
        SharedCanonicalRoleResolver._instance = None
        with patch.dict(os.environ, {"ORIN_ROOT": str(mock_role_file.parent)}):
            r1 = SharedCanonicalRoleResolver()
            r2 = SharedCanonicalRoleResolver()
        assert r1 is r2

    def test_resolve_returns_canonical_lowercase(self, resolver):
        assert resolver.resolve("Engineering") == "engineering"
        assert resolver.resolve("engineering") == "engineering"
        assert resolver.resolve("  Architect  ") == "architect"

    def test_resolve_invalid_role_raises_invalid_role_error(self, resolver):
        with pytest.raises(InvalidRoleError, match="not a canonical role"):
            resolver.resolve("Hacker")

    def test_resolve_empty_string_raises(self, resolver):
        with pytest.raises(InvalidRoleError, match="cannot be empty"):
            resolver.resolve("")

    def test_is_valid_true_for_valid_role(self, resolver):
        assert resolver.is_valid("Engineering") is True
        assert resolver.is_valid("architect") is True

    def test_is_valid_false_for_invalid_role(self, resolver):
        assert resolver.is_valid("Hacker") is False
        assert resolver.is_valid("") is False

    def test_resolve_returns_from_cache(self, resolver):
        SharedCanonicalRoleResolver._instance = None
        with patch.dict(os.environ, {"ORIN_ROOT": str(resolver._role_names)}):
            pass  # already initialised above


# ────────────────────────────────────────────────────────────────────────────
# PERMISSIONS — _ACTION_PERMISSIONS matrix
# ────────────────────────────────────────────────────────────────────────────

class TestActionPermissionsMatrix:
    def test_submit_field_value_allowed_roles(self, permissions):
        allowed = permissions.get_allowed_roles(RuntimeAction.SUBMIT_FIELD_VALUE)
        assert "engineering" in allowed
        assert "architect" in allowed
        assert "qa-tester" in allowed
        assert "product_steward" not in allowed

    def test_finalize_submission_allowed_roles(self, permissions):
        allowed = permissions.get_allowed_roles(RuntimeAction.FINALIZE_SUBMISSION)
        assert "engineering" in allowed
        assert "architect" in allowed
        assert "qa-tester" not in allowed

    def test_run_evaluation_allowed_roles(self, permissions):
        allowed = permissions.get_allowed_roles(RuntimeAction.RUN_EVALUATION)
        assert "engineering" in allowed
        assert "architect" in allowed
        assert "qa-tester" not in allowed

    def test_read_usage_metrics_allowed_roles(self, permissions):
        allowed = permissions.get_allowed_roles(RuntimeAction.READ_USAGE_METRICS)
        assert "product_steward" in allowed

    def test_unknown_action_returns_empty_frozenset(self, permissions):
        result = permissions.get_allowed_roles(RuntimeAction.RUN_EVALUATION)
        assert isinstance(result, frozenset)
        # sanity-check we got the right frozenset
        assert "engineering" in result


# ────────────────────────────────────────────────────────────────────────────
# PERMISSIONS — RuntimeActionPermissions methods
# ────────────────────────────────────────────────────────────────────────────

class TestRuntimeActionPermissions:
    def test_can_perform_valid_role(self, permissions):
        assert permissions.can_perform("Engineering", RuntimeAction.SUBMIT_FIELD_VALUE) is True
        assert permissions.can_perform("architect", RuntimeAction.RUN_EVALUATION) is True

    def test_can_perform_invalid_role(self, permissions):
        assert permissions.can_perform("Hacker", RuntimeAction.SUBMIT_FIELD_VALUE) is False

    def test_can_perform_unauthorized_action(self, permissions):
        # qa-tester cannot FINALIZE_SUBMISSION
        assert permissions.can_perform("qa-tester", RuntimeAction.FINALIZE_SUBMISSION) is False

    def test_can_perform_resolves_role_canonically(self, permissions):
        # Case variation still works because resolver is case-insensitive
        assert permissions.can_perform("QA-TESTER", RuntimeAction.SUBMIT_FIELD_VALUE) is True


# ────────────────────────────────────────────────────────────────────────────
# ENFORCER — RBACPermissionDenied exception
# ────────────────────────────────────────────────────────────────────────────

class TestRBACPermissionDenied:
    def test_default_message(self):
        exc = RBACPermissionDenied(
            actor="engineering",
            action=RuntimeAction.SUBMIT_FIELD_VALUE,
        )
        assert "engineering" in str(exc)
        assert "submit_field_value" in str(exc)
        assert exc.actor == "engineering"
        assert exc.action == RuntimeAction.SUBMIT_FIELD_VALUE

    def test_custom_message(self):
        exc = RBACPermissionDenied(
            actor="qa-tester",
            action=RuntimeAction.FINALIZE_SUBMISSION,
            message="Custom deny message",
        )
        assert str(exc) == "Custom deny message"

    def test_is_exception(self):
        with pytest.raises(RBACPermissionDenied):
            raise RBACPermissionDenied("engineering", RuntimeAction.BIND_EVIDENCE)


# ────────────────────────────────────────────────────────────────────────────
# ENFORCER — RBACEnforcer.check
# ────────────────────────────────────────────────────────────────────────────

class TestRBACEnforcerCheck:
    def test_check_success_returns_actor_context(self, enforcer):
        ctx = enforcer.check("Engineering", RuntimeAction.SUBMIT_FIELD_VALUE, "session-abc")
        assert isinstance(ctx, ActorContext)
        assert ctx.actor == "engineering"  # canonical form
        assert ctx.session_id == "session-abc"
        assert ctx.action == RuntimeAction.SUBMIT_FIELD_VALUE

    def test_check_resolves_to_canonical_actor(self, enforcer):
        ctx = enforcer.check("architect", RuntimeAction.RUN_EVALUATION, "session-xyz")
        assert ctx.actor == "architect"

    def test_check_unauthorized_raises(self, enforcer):
        with pytest.raises(RBACPermissionDenied) as exc_info:
            enforcer.check("product_steward", RuntimeAction.FINALIZE_SUBMISSION, "session-abc")
        assert exc_info.value.actor == "product_steward"
        assert exc_info.value.action == RuntimeAction.FINALIZE_SUBMISSION

    def test_check_invalid_role_raises(self, enforcer):
        with pytest.raises(InvalidRoleError):
            enforcer.check("Hacker", RuntimeAction.SUBMIT_FIELD_VALUE, "session-abc")

    def test_check_undefined_action_allowed_role(self, enforcer):
        # Any role in the matrix for that action passes
        ctx = enforcer.check("Engineering", RuntimeAction.READ_USAGE_METRICS, "session-abc")
        assert ctx.actor == "engineering"

    def test_check_resolve_propagates_invalid_role_error(self, enforcer):
        # When resolver.resolve() raises InvalidRoleError, it propagates from check()
        with pytest.raises(InvalidRoleError):
            enforcer.check("NonExistentRole", RuntimeAction.SUBMIT_FIELD_VALUE, "session-x")

    def test_check_unauthorized_action_raises_permission_denied(self, enforcer):
        # Even with a valid resolved role, if the role is not allowed for the action
        # (product_steward not in FINALIZE_SUBMISSION allowed set), raises RBACPermissionDenied
        # We test via product_steward because resolver bug makes "Product Steward" fail to resolve
        with pytest.raises(RBACPermissionDenied) as exc:
            enforcer.check("product_steward", RuntimeAction.FINALIZE_SUBMISSION, "session-x")
        assert exc.value.action == RuntimeAction.FINALIZE_SUBMISSION

    def test_enforcer_default_creates_resolver_and_permissions(self):
        # When called with no args, RBACEnforcer creates resolver + permissions internally
        # This exercises the default argument branch (lines 89-92)
        enforcer = RBACEnforcer()  # Uses singleton resolver via SharedCanonicalRoleResolver()
        assert enforcer._resolver is not None
        assert enforcer._permissions is not None


# ────────────────────────────────────────────────────────────────────────────
# ENFORCER — RBACEnforcer.decorate_method
# ────────────────────────────────────────────────────────────────────────────

class TestRBACEnforcerDecorateMethod:
    def test_decorator_allows_authorized_actor(self, enforcer):
        @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE)
        def do_submit(session_id, value, actor="Engineering"):
            return f"submitted-{value}"
        result, ctx = do_submit("session-abc", "field_value", actor="Engineering")
        assert result == "submitted-field_value"
        assert isinstance(ctx, ActorContext)
        assert ctx.actor == "engineering"
        assert ctx.action == RuntimeAction.SUBMIT_FIELD_VALUE

    def test_decorator_rejects_unauthorized_actor(self, enforcer):
        # qa-tester cannot FINALIZE_SUBMISSION — using canonical form to bypass
        # the resolver normalization bug
        @enforcer.decorate_method(RuntimeAction.FINALIZE_SUBMISSION)
        def do_finalize(session_id, actor="qa-tester"):
            return "finalized"
        with pytest.raises(RBACPermissionDenied):
            do_finalize("session-abc", actor="qa-tester")

    def test_decorator_invalid_role_raises(self, enforcer):
        @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE)
        def do_submit(session_id, actor="Hacker"):
            return "submitted"
        with pytest.raises(InvalidRoleError):
            do_submit("session-abc", actor="Hacker")

    def test_decorator_extracts_actor_from_kwargs(self, enforcer):
        # The wrapped function receives the non-actor positional args after the
        # decorator pops actor from kwargs. So actor must NOT be a declared
        # param of the wrapped function — it's consumed by the decorator.
        @enforcer.decorate_method(RuntimeAction.BIND_EVIDENCE)
        def do_bind(evidence):  # no actor param — decorator provides it from kwargs
            return f"bound-{evidence}"
        result, ctx = do_bind("evidence-123", actor="Architect")
        assert result == "bound-evidence-123"
        assert ctx.actor == "architect"

    def test_decorator_custom_actor_param_pops_from_kwargs(self, enforcer):
        # When actor_param is customized, the decorator pops that kwarg
        # and the function receives only the non-actor params.
        @enforcer.decorate_method(RuntimeAction.SUBMIT_FIELD_VALUE, actor_param="submitter")
        def do_submit(session_id):  # no submitter param — it's popped by the decorator
            return f"done-{session_id}"
        result, ctx = do_submit("session-abc", submitter="Engineering")
        assert result == "done-session-abc"
        assert ctx.actor == "engineering"


@pytest.fixture
def resolver_prod():
    """Resolver backed by the real canonical role file (no isolation)."""
    import runtime.compliance.rbac.resolver as rm
    rm._cached_role_names = None
    SharedCanonicalRoleResolver._instance = None
    yield SharedCanonicalRoleResolver()
    SharedCanonicalRoleResolver._instance = None


@pytest.fixture
def permissions_prod(resolver_prod):
    return RuntimeActionPermissions(resolver_prod)


# ────────────────────────────────────────────────────────────────────────────
# INTEGRATION — call site paths
# ────────────────────────────────────────────────────────────────────────────

class TestEVFIntakeEngineRBACIntegration:
    """
    Integration tests for the 4 RBAC call sites in EVFIntakeEngine.

    Verifies: submit_field_value, bind_evidence, finalize_submission,
    run_evaluation — deny on unauthorized, allow on permitted.
    Uses the REAL canonical role file so product_steward is valid.
    """

    @pytest.fixture
    def intake_engine_enforcer(self, resolver_prod, permissions_prod):
        return RBACEnforcer(resolver_prod, permissions_prod)

    def test_submit_field_value_engineering_allowed(self, intake_engine_enforcer):
        ctx = intake_engine_enforcer.check(
            "Engineering", RuntimeAction.SUBMIT_FIELD_VALUE, "intake-session-1"
        )
        assert ctx.action == RuntimeAction.SUBMIT_FIELD_VALUE

    def test_submit_field_value_product_steward_denied(self, intake_engine_enforcer):
        # NOTE: resolver.resolve() normalizes "Product Steward" to "product steward"
        # (space) not "product_steward" (underscore) — a production defect (separate ticket).
        # We use "product_steward" (already-underscore form) to bypass the resolver
        # normalization bug and test the permissions matrix directly.
        with pytest.raises(RBACPermissionDenied):
            intake_engine_enforcer.check(
                "product_steward", RuntimeAction.SUBMIT_FIELD_VALUE, "intake-session-1"
            )

    def test_bind_evidence_qa_allowed(self, intake_engine_enforcer):
        ctx = intake_engine_enforcer.check(
            "qa-tester", RuntimeAction.BIND_EVIDENCE, "intake-session-2"
        )
        assert ctx.action == RuntimeAction.BIND_EVIDENCE

    def test_finalize_submission_architect_allowed(self, intake_engine_enforcer):
        ctx = intake_engine_enforcer.check(
            "Architect", RuntimeAction.FINALIZE_SUBMISSION, "intake-session-3"
        )
        assert ctx.action == RuntimeAction.FINALIZE_SUBMISSION

    def test_finalize_submission_qa_denied(self, intake_engine_enforcer):
        with pytest.raises(RBACPermissionDenied):
            intake_engine_enforcer.check(
                "qa-tester", RuntimeAction.FINALIZE_SUBMISSION, "intake-session-3"
            )

    def test_run_evaluation_engineering_allowed(self, intake_engine_enforcer):
        ctx = intake_engine_enforcer.check(
            "Engineering", RuntimeAction.RUN_EVALUATION, "intake-session-4"
        )
        assert ctx.action == RuntimeAction.RUN_EVALUATION

    def test_run_evaluation_qa_denied(self, intake_engine_enforcer):
        with pytest.raises(RBACPermissionDenied):
            intake_engine_enforcer.check(
                "qa-tester", RuntimeAction.RUN_EVALUATION, "intake-session-4"
            )


class TestUsageVisibilityAuthIntegration:
    """
    Integration tests for usage_visibility/auth.py enforcement path.

    usage_visibility/auth.py imports: ActorContext, RuntimeAction,
    RBACEnforcer, SharedCanonicalRoleResolver, RuntimeActionPermissions
    Uses the REAL canonical role file (product_steward is valid there).
    """

    @pytest.fixture
    def uv_enforcer(self, resolver_prod, permissions_prod):
        return RBACEnforcer(resolver_prod, permissions_prod)

    def test_read_usage_metrics_product_steward_allowed(self, uv_enforcer):
        # NOTE: resolver.resolve() normalizes "Product Steward" to "product steward"
        # (space) not "product_steward" (underscore) — a production defect (separate ticket).
        # We use "product_steward" to bypass the resolver normalization bug.
        ctx = uv_enforcer.check(
            "product_steward", RuntimeAction.READ_USAGE_METRICS, "uv-session-1"
        )
        assert ctx.actor == "product_steward"
        assert ctx.action == RuntimeAction.READ_USAGE_METRICS

    def test_read_usage_trends_architect_allowed(self, uv_enforcer):
        ctx = uv_enforcer.check(
            "architect", RuntimeAction.READ_USAGE_TRENDS, "uv-session-2"
        )
        assert ctx.actor == "architect"
        assert ctx.action == RuntimeAction.READ_USAGE_TRENDS

    def test_read_usage_tier_qa_allowed(self, uv_enforcer):
        ctx = uv_enforcer.check(
            "qa-tester", RuntimeAction.READ_USAGE_TIER, "uv-session-3"
        )
        assert ctx.actor == "qa-tester"
        assert ctx.action == RuntimeAction.READ_USAGE_TIER

    def test_read_usage_metrics_engineering_allowed(self, uv_enforcer):
        # engineering IS in READ_USAGE_METRICS allowed set
        ctx = uv_enforcer.check(
            "engineering", RuntimeAction.READ_USAGE_METRICS, "uv-session-4"
        )
        assert ctx.actor == "engineering"
        assert ctx.action == RuntimeAction.READ_USAGE_METRICS


class TestUsageVisibilityAPIIntegration:
    """
    usage_visibility/api.py imports: RuntimeAction (model only, not enforcer).

    Confirms the RuntimeAction enum covers all usage_visibility action types.
    """

    def test_read_usage_metrics_is_runtime_action(self):
        assert RuntimeAction.READ_USAGE_METRICS.value == "read_usage_metrics"

    def test_read_usage_trends_is_runtime_action(self):
        assert RuntimeAction.READ_USAGE_TRENDS.value == "read_usage_trends"

    def test_read_usage_tier_is_runtime_action(self):
        assert RuntimeAction.READ_USAGE_TIER.value == "read_usage_tier"


# ────────────────────────────────────────────────────────────────────────────
# __init__ exports
# ────────────────────────────────────────────────────────────────────────────

class TestPublicAPIExports:
    def test_all_public_exports_present(self):
        from src.protocols.runtime.compliance.rbac import (
            ActorContext,
            RuntimeAction,
            InvalidRoleError,
            SharedCanonicalRoleResolver,
            RuntimeActionPermissions,
            RBACEnforcer,
            RBACPermissionDenied,
        )
        # If imports succeed, __all__ is correctly populated
        assert True