"""
WQ-UNI-151 — Training Completion Gating Engine.

Implements a training completion gate for onboarding workflows.
Provides module registration, completion evaluation, and gate pass/fail
determination based on required training module completion.

Admissibility rules enforced:
  1. All dataclasses frozen for immutability and determinism.
  2. All timestamps are ISO8601 UTC.
  3. gate_passed = True if and only if all required modules are completed.
  4. In-memory module registry — no persistence layer.
  5. Evaluation is deterministic and reproducible under identical inputs.

Integration:
  - Used by onboarding workflow to gate progression based on training completion.
  - Completed modules are provided by external training systems.
  - Required modules are registered by compliance/admin configuration.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Set


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrainingGateResult:
    """
    Immutable result of a training gate evaluation.

    Fields:
        user_id:           Opaque user identifier.
        gate_passed:       True if all required modules completed; False otherwise.
        completed_modules: List of module IDs the user has completed.
        missing_modules:   List of required module IDs the user has not completed.
        evaluated_at:      ISO8601 UTC timestamp of the evaluation.
    """
    user_id: str
    gate_passed: bool
    completed_modules: List[str]
    missing_modules: List[str]
    evaluated_at: str


# ---------------------------------------------------------------------------
# In-memory registry — thread-safe
# ---------------------------------------------------------------------------

class TrainingModuleRegistry:
    """
    Thread-safe in-memory registry of required training modules.

    Supports registration and lookup of required module IDs.
    No persistence layer — in-memory only.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._modules: Set[str] = set()

    def register(self, module_id: str) -> None:
        """Register a required training module."""
        with self._lock:
            self._modules.add(module_id)

    def list_all(self) -> List[str]:
        """Return all registered module IDs as a sorted list."""
        with self._lock:
            return sorted(self._modules)

    def clear(self) -> None:
        """Clear all registered modules. For testing only."""
        with self._lock:
            self._modules.clear()


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class TrainingCompletionGate:
    """
    Orchestrates training completion gate evaluation.

    Responsibilities:
      - register_required_module(): Register a required training module.
      - evaluate(): Evaluate a user's training completion status.
      - list_required(): Return list of all required modules.

    All operations are thread-safe. The gate passes if and only if
    the user has completed all required modules.
    """

    def __init__(self) -> None:
        self._registry = TrainingModuleRegistry()

    def register_required_module(self, module_id: str) -> None:
        """
        Register a required training module.

        Args:
            module_id: Unique identifier for the training module.
        """
        self._registry.register(module_id)

    def evaluate(self, user_id: str, completed: List[str]) -> TrainingGateResult:
        """
        Evaluate a user's training completion status against required modules.

        Args:
            user_id:   Opaque user identifier.
            completed: List of module IDs the user has completed.

        Returns:
            TrainingGateResult with gate_passed=True if all required modules
            are completed; False otherwise. Missing modules are listed.
        """
        required = self._registry.list_all()
        completed_set: Set[str] = set(completed)

        missing: List[str] = []
        for module_id in required:
            if module_id not in completed_set:
                missing.append(module_id)

        # Sort for determinism
        missing.sort()
        completed_sorted = sorted(completed)

        gate_passed = len(missing) == 0
        evaluated_at = datetime.now(timezone.utc).isoformat()

        return TrainingGateResult(
            user_id=user_id,
            gate_passed=gate_passed,
            completed_modules=completed_sorted,
            missing_modules=missing,
            evaluated_at=evaluated_at,
        )

    def list_required(self) -> List[str]:
        """
        Return list of all required module IDs.

        Returns:
            Sorted list of registered required module IDs.
        """
        return self._registry.list_all()
