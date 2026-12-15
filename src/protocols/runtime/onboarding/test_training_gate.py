"""
Tests for WQ-UNI-151 — Training Completion Gating Engine.

Covers:
  - TrainingGateResult dataclass is frozen
  - TrainingCompletionGate.register_required_module() persists module
  - TrainingCompletionGate.evaluate() returns correct TrainingGateResult
  - Gate passes when all required modules completed
  - Gate fails when any required modules missing
  - Missing modules correctly detected and reported
  - Empty required list results in immediate pass
  - evaluated_at is ISO8601 UTC timestamp
  - list_required() returns all registered modules
  - Thread safety of module registry
"""

from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError

from src.protocols.runtime.onboarding.training_gate import (
    TrainingCompletionGate,
    TrainingGateResult,
    TrainingModuleRegistry,
)


# ---------------------------------------------------------------------------
# TrainingGateResult dataclass
# ---------------------------------------------------------------------------

class TestTrainingGateResult:

    def test_dataclass_is_frozen(self) -> None:
        """Verify TrainingGateResult is frozen (immutable)."""
        result = TrainingGateResult(
            user_id="user-001",
            gate_passed=True,
            completed_modules=["MOD-001"],
            missing_modules=[],
            evaluated_at="2026-04-14T12:00:00+00:00",
        )
        with pytest.raises(FrozenInstanceError):
            result.gate_passed = False

    def test_all_fields_present(self) -> None:
        """Verify all required fields are present."""
        result = TrainingGateResult(
            user_id="user-001",
            gate_passed=True,
            completed_modules=["MOD-001", "MOD-002"],
            missing_modules=["MOD-003"],
            evaluated_at="2026-04-14T12:00:00+00:00",
        )
        assert result.user_id == "user-001"
        assert result.gate_passed is True
        assert result.completed_modules == ["MOD-001", "MOD-002"]
        assert result.missing_modules == ["MOD-003"]
        assert result.evaluated_at == "2026-04-14T12:00:00+00:00"

    def test_gate_passed_false_when_missing_modules(self) -> None:
        """Verify gate_passed is False when missing_modules is non-empty."""
        result = TrainingGateResult(
            user_id="user-001",
            gate_passed=False,
            completed_modules=["MOD-001"],
            missing_modules=["MOD-002"],
            evaluated_at="2026-04-14T12:00:00+00:00",
        )
        assert result.gate_passed is False
        assert len(result.missing_modules) > 0

    def test_gate_passed_true_when_no_missing_modules(self) -> None:
        """Verify gate_passed is True when missing_modules is empty."""
        result = TrainingGateResult(
            user_id="user-001",
            gate_passed=True,
            completed_modules=["MOD-001", "MOD-002"],
            missing_modules=[],
            evaluated_at="2026-04-14T12:00:00+00:00",
        )
        assert result.gate_passed is True
        assert len(result.missing_modules) == 0


# ---------------------------------------------------------------------------
# TrainingModuleRegistry
# ---------------------------------------------------------------------------

class TestTrainingModuleRegistry:

    def test_register_adds_module(self) -> None:
        """Verify register() adds a module to the registry."""
        registry = TrainingModuleRegistry()
        registry.register("MOD-001")
        assert "MOD-001" in registry.list_all()

    def test_register_multiple_modules(self) -> None:
        """Verify multiple modules can be registered."""
        registry = TrainingModuleRegistry()
        registry.register("MOD-001")
        registry.register("MOD-002")
        registry.register("MOD-003")
        assert sorted(registry.list_all()) == ["MOD-001", "MOD-002", "MOD-003"]

    def test_register_duplicate_is_idempotent(self) -> None:
        """Verify registering same module twice doesn't duplicate."""
        registry = TrainingModuleRegistry()
        registry.register("MOD-001")
        registry.register("MOD-001")
        assert registry.list_all() == ["MOD-001"]

    def test_list_all_returns_sorted(self) -> None:
        """Verify list_all() returns modules in sorted order."""
        registry = TrainingModuleRegistry()
        registry.register("MOD-003")
        registry.register("MOD-001")
        registry.register("MOD-002")
        assert registry.list_all() == ["MOD-001", "MOD-002", "MOD-003"]

    def test_clear_removes_all_modules(self) -> None:
        """Verify clear() removes all registered modules."""
        registry = TrainingModuleRegistry()
        registry.register("MOD-001")
        registry.register("MOD-002")
        registry.clear()
        assert registry.list_all() == []

    def test_empty_registry_returns_empty_list(self) -> None:
        """Verify empty registry returns empty list."""
        registry = TrainingModuleRegistry()
        assert registry.list_all() == []


# ---------------------------------------------------------------------------
# TrainingCompletionGate.register_required_module
# ---------------------------------------------------------------------------

class TestTrainingCompletionGateRegisterModule:

    def test_register_single_module(self) -> None:
        """Verify register_required_module() adds a module."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")
        assert "MOD-001" in gate.list_required()

    def test_register_multiple_modules(self) -> None:
        """Verify multiple modules can be registered."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")
        gate.register_required_module("MOD-002")
        gate.register_required_module("MOD-003")
        assert sorted(gate.list_required()) == ["MOD-001", "MOD-002", "MOD-003"]


# ---------------------------------------------------------------------------
# TrainingCompletionGate.evaluate
# ---------------------------------------------------------------------------

class TestTrainingCompletionGateEvaluate:

    def test_all_modules_completed_passes_gate(self) -> None:
        """Verify gate passes when all required modules are completed."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")
        gate.register_required_module("MOD-002")

        result = gate.evaluate("user-001", ["MOD-001", "MOD-002"])

        assert result.user_id == "user-001"
        assert result.gate_passed is True
        assert result.missing_modules == []

    def test_missing_modules_fails_gate(self) -> None:
        """Verify gate fails when any required modules are missing."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")
        gate.register_required_module("MOD-002")
        gate.register_required_module("MOD-003")

        result = gate.evaluate("user-001", ["MOD-001"])

        assert result.user_id == "user-001"
        assert result.gate_passed is False
        assert "MOD-002" in result.missing_modules
        assert "MOD-003" in result.missing_modules

    def test_no_modules_completed_fails_gate(self) -> None:
        """Verify gate fails when no required modules are completed."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")
        gate.register_required_module("MOD-002")

        result = gate.evaluate("user-001", [])

        assert result.gate_passed is False
        assert result.missing_modules == ["MOD-001", "MOD-002"]

    def test_empty_required_list_passes_gate(self) -> None:
        """Verify gate passes when no modules are required."""
        gate = TrainingCompletionGate()
        # No modules registered

        result = gate.evaluate("user-001", [])

        assert result.gate_passed is True
        assert result.missing_modules == []

    def test_extra_completed_modules_ignored(self) -> None:
        """Verify extra completed modules don't affect gate."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")

        result = gate.evaluate("user-001", ["MOD-001", "MOD-999"])

        assert result.gate_passed is True
        assert "MOD-001" in result.completed_modules
        assert "MOD-999" in result.completed_modules
        assert result.missing_modules == []

    def test_missing_modules_correctly_detected(self) -> None:
        """Verify missing modules are correctly identified."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")
        gate.register_required_module("MOD-002")
        gate.register_required_module("MOD-003")

        result = gate.evaluate("user-001", ["MOD-002"])

        assert result.missing_modules == ["MOD-001", "MOD-003"]

    def test_evaluated_at_is_iso8601_utc(self) -> None:
        """Verify evaluated_at timestamp is ISO8601 UTC format."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")

        result = gate.evaluate("user-001", ["MOD-001"])

        # ISO8601 format with timezone info
        assert "T" in result.evaluated_at
        assert "+" in result.evaluated_at or "Z" in result.evaluated_at

    def test_completed_modules_sorted_in_result(self) -> None:
        """Verify completed_modules is sorted in result."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")

        result = gate.evaluate("user-001", ["MOD-003", "MOD-001", "MOD-002"])

        assert result.completed_modules == ["MOD-001", "MOD-002", "MOD-003"]

    def test_user_id_preserved_in_result(self) -> None:
        """Verify user_id is preserved in result."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")

        result = gate.evaluate("user-123", ["MOD-001"])

        assert result.user_id == "user-123"


# ---------------------------------------------------------------------------
# TrainingCompletionGate.list_required
# ---------------------------------------------------------------------------

class TestTrainingCompletionGateListRequired:

    def test_list_required_returns_all_modules(self) -> None:
        """Verify list_required() returns all registered modules."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")
        gate.register_required_module("MOD-002")

        result = gate.list_required()

        assert sorted(result) == ["MOD-001", "MOD-002"]

    def test_list_required_returns_sorted(self) -> None:
        """Verify list_required() returns modules in sorted order."""
        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-003")
        gate.register_required_module("MOD-001")
        gate.register_required_module("MOD-002")

        result = gate.list_required()

        assert result == ["MOD-001", "MOD-002", "MOD-003"]

    def test_list_required_empty_when_no_modules(self) -> None:
        """Verify list_required() returns empty list when no modules."""
        gate = TrainingCompletionGate()
        assert gate.list_required() == []


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestTrainingCompletionGateThreadSafety:

    def test_concurrent_registration(self) -> None:
        """Verify concurrent module registration is thread-safe."""
        import threading

        gate = TrainingCompletionGate()
        n = 50

        def register(i: int) -> None:
            gate.register_required_module(f"MOD-{i:03d}")

        threads = [threading.Thread(target=register, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(gate.list_required()) == n

    def test_concurrent_evaluation(self) -> None:
        """Verify concurrent evaluation is thread-safe."""
        import threading

        gate = TrainingCompletionGate()
        gate.register_required_module("MOD-001")
        gate.register_required_module("MOD-002")

        results: list[TrainingGateResult] = []
        lock = threading.Lock()

        def evaluate(i: int) -> None:
            result = gate.evaluate(f"user-{i:03d}", ["MOD-001", "MOD-002"])
            with lock:
                results.append(result)

        threads = [threading.Thread(target=evaluate, args=(i,)) for i in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(results) == 50
        assert all(r.gate_passed for r in results)
