"""
WQ-UNI-002 — Unified Control Layer.

Tests for:
  - runtime.controls.schema    (ControlType, Control, ControlResult)
  - runtime.controls.registry  (ControlRegistry)
  - runtime.controls.evaluator (ControlEvaluator)
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.controls.schema import Control, ControlResult, ControlType
from src.protocols.runtime.controls.registry import (
    ControlNotFoundError,
    ControlRegistry,
    DuplicateControlError,
)
from src.protocols.runtime.controls.evaluator import ControlEvaluator


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_control(
    control_id: str = "ctrl-001",
    name: str = "Test Control",
    framework_refs: list[str] | None = None,
    control_type: ControlType = ControlType.PREVENTIVE,
) -> Control:
    return Control(
        control_id=control_id,
        name=name,
        framework_refs=framework_refs or ["SOC2-CC6.1"],
        control_type=control_type,
    )


@pytest.fixture()
def registry() -> ControlRegistry:
    return ControlRegistry()


@pytest.fixture()
def evaluator(registry: ControlRegistry) -> ControlEvaluator:
    return ControlEvaluator(registry)


# ---------------------------------------------------------------------------
# schema — ControlType
# ---------------------------------------------------------------------------

class TestControlType:
    def test_all_members_present(self) -> None:
        assert ControlType.PREVENTIVE.value == "preventive"
        assert ControlType.DETECTIVE.value == "detective"
        assert ControlType.CORRECTIVE.value == "corrective"
        assert ControlType.DIRECTIVE.value == "directive"

    def test_is_string_enum(self) -> None:
        assert isinstance(ControlType.PREVENTIVE, str)


# ---------------------------------------------------------------------------
# schema — Control (frozen dataclass)
# ---------------------------------------------------------------------------

class TestControl:
    def test_construction(self) -> None:
        c = _make_control()
        assert c.control_id == "ctrl-001"
        assert c.name == "Test Control"
        assert c.framework_refs == ["SOC2-CC6.1"]
        assert c.control_type is ControlType.PREVENTIVE

    def test_frozen(self) -> None:
        c = _make_control()
        with pytest.raises((AttributeError, TypeError)):
            c.name = "mutated"  # type: ignore[misc]

    def test_multiple_framework_refs(self) -> None:
        c = _make_control(framework_refs=["SOC2-CC6.1", "ISO27001-A.9"])
        assert len(c.framework_refs) == 2


# ---------------------------------------------------------------------------
# schema — ControlResult (frozen dataclass)
# ---------------------------------------------------------------------------

class TestControlResult:
    def test_construction_passed(self) -> None:
        r = ControlResult(control_id="ctrl-001", passed=True, reason="ok")
        assert r.control_id == "ctrl-001"
        assert r.passed is True
        assert r.reason == "ok"

    def test_construction_failed(self) -> None:
        r = ControlResult(control_id="ctrl-001", passed=False, reason="missing keys")
        assert r.passed is False

    def test_frozen(self) -> None:
        r = ControlResult(control_id="ctrl-001", passed=True, reason="ok")
        with pytest.raises((AttributeError, TypeError)):
            r.passed = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# registry — ControlRegistry
# ---------------------------------------------------------------------------

class TestControlRegistry:
    def test_register_and_get(self, registry: ControlRegistry) -> None:
        c = _make_control()
        registry.register(c)
        assert registry.get("ctrl-001") is c

    def test_get_not_found_raises(self, registry: ControlRegistry) -> None:
        with pytest.raises(ControlNotFoundError):
            registry.get("nonexistent")

    def test_duplicate_raises(self, registry: ControlRegistry) -> None:
        c = _make_control()
        registry.register(c)
        with pytest.raises(DuplicateControlError):
            registry.register(c)

    def test_duplicate_different_name_raises(self, registry: ControlRegistry) -> None:
        c1 = _make_control(control_id="ctrl-001", name="First")
        c2 = _make_control(control_id="ctrl-001", name="Second")
        registry.register(c1)
        with pytest.raises(DuplicateControlError):
            registry.register(c2)

    def test_list_by_framework_returns_matches(self, registry: ControlRegistry) -> None:
        c1 = _make_control("ctrl-001", framework_refs=["SOC2-CC6.1", "ISO27001-A.9"])
        c2 = _make_control("ctrl-002", framework_refs=["ISO27001-A.9"])
        c3 = _make_control("ctrl-003", framework_refs=["NIST-AC-1"])
        for c in (c1, c2, c3):
            registry.register(c)

        iso_controls = registry.list_by_framework("ISO27001-A.9")
        ids = {c.control_id for c in iso_controls}
        assert ids == {"ctrl-001", "ctrl-002"}

    def test_list_by_framework_no_matches(self, registry: ControlRegistry) -> None:
        registry.register(_make_control())
        assert registry.list_by_framework("UNKNOWN-FW") == []

    def test_list_by_framework_empty_registry(self, registry: ControlRegistry) -> None:
        assert registry.list_by_framework("SOC2-CC6.1") == []

    def test_multiple_controls_registered(self, registry: ControlRegistry) -> None:
        for i in range(5):
            registry.register(_make_control(f"ctrl-{i:03d}"))
        for i in range(5):
            assert registry.get(f"ctrl-{i:03d}").control_id == f"ctrl-{i:03d}"


# ---------------------------------------------------------------------------
# evaluator — ControlEvaluator
# ---------------------------------------------------------------------------

class TestControlEvaluator:
    # --- unknown control ---

    def test_unknown_control_fails(self, evaluator: ControlEvaluator) -> None:
        result = evaluator.evaluate("ctrl-unknown", {})
        assert result.passed is False
        assert "not registered" in result.reason

    # --- PREVENTIVE requires action + actor_id ---

    def test_preventive_pass(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-p", control_type=ControlType.PREVENTIVE))
        result = evaluator.evaluate("ctrl-p", {"action": "write", "actor_id": "u-1"})
        assert result.passed is True

    def test_preventive_missing_action(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-p", control_type=ControlType.PREVENTIVE))
        result = evaluator.evaluate("ctrl-p", {"actor_id": "u-1"})
        assert result.passed is False
        assert "action" in result.reason

    def test_preventive_missing_actor_id(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-p", control_type=ControlType.PREVENTIVE))
        result = evaluator.evaluate("ctrl-p", {"action": "write"})
        assert result.passed is False
        assert "actor_id" in result.reason

    def test_preventive_missing_both(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-p", control_type=ControlType.PREVENTIVE))
        result = evaluator.evaluate("ctrl-p", {})
        assert result.passed is False

    # --- DETECTIVE requires event + timestamp ---

    def test_detective_pass(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-d", control_type=ControlType.DETECTIVE))
        result = evaluator.evaluate(
            "ctrl-d", {"event": "login_failed", "timestamp": "2026-04-14T00:00:00Z"}
        )
        assert result.passed is True

    def test_detective_missing_event(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-d", control_type=ControlType.DETECTIVE))
        result = evaluator.evaluate("ctrl-d", {"timestamp": "2026-04-14T00:00:00Z"})
        assert result.passed is False

    def test_detective_missing_timestamp(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-d", control_type=ControlType.DETECTIVE))
        result = evaluator.evaluate("ctrl-d", {"event": "login_failed"})
        assert result.passed is False

    # --- CORRECTIVE requires violation_id + remediation ---

    def test_corrective_pass(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-c", control_type=ControlType.CORRECTIVE))
        result = evaluator.evaluate(
            "ctrl-c", {"violation_id": "v-001", "remediation": "revoke access"}
        )
        assert result.passed is True

    def test_corrective_missing_violation_id(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-c", control_type=ControlType.CORRECTIVE))
        result = evaluator.evaluate("ctrl-c", {"remediation": "revoke access"})
        assert result.passed is False

    def test_corrective_missing_remediation(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-c", control_type=ControlType.CORRECTIVE))
        result = evaluator.evaluate("ctrl-c", {"violation_id": "v-001"})
        assert result.passed is False

    # --- DIRECTIVE requires policy_id + actor_id ---

    def test_directive_pass(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-dr", control_type=ControlType.DIRECTIVE))
        result = evaluator.evaluate(
            "ctrl-dr", {"policy_id": "pol-001", "actor_id": "u-2"}
        )
        assert result.passed is True

    def test_directive_missing_policy_id(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-dr", control_type=ControlType.DIRECTIVE))
        result = evaluator.evaluate("ctrl-dr", {"actor_id": "u-2"})
        assert result.passed is False

    def test_directive_missing_actor_id(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-dr", control_type=ControlType.DIRECTIVE))
        result = evaluator.evaluate("ctrl-dr", {"policy_id": "pol-001"})
        assert result.passed is False

    # --- extra context keys are allowed ---

    def test_extra_context_keys_ignored(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-p", control_type=ControlType.PREVENTIVE))
        result = evaluator.evaluate(
            "ctrl-p",
            {"action": "read", "actor_id": "u-3", "extra_key": "value"},
        )
        assert result.passed is True

    # --- result fields ---

    def test_result_contains_control_id(
        self, registry: ControlRegistry, evaluator: ControlEvaluator
    ) -> None:
        registry.register(_make_control("ctrl-p", control_type=ControlType.PREVENTIVE))
        result = evaluator.evaluate("ctrl-p", {"action": "read", "actor_id": "u-1"})
        assert result.control_id == "ctrl-p"

    def test_failed_result_contains_control_id(
        self, evaluator: ControlEvaluator
    ) -> None:
        result = evaluator.evaluate("ctrl-missing", {})
        assert result.control_id == "ctrl-missing"
