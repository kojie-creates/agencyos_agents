"""
WQ-UNI-149 — Drift Detection Trigger Integration.

Implements a drift detection trigger system that monitors system state changes
and generates triggers when drift exceeds configured thresholds.

Admissibility rules enforced:
  1. All dataclasses frozen for immutability and determinism.
  2. triggered_at is ISO8601 UTC timestamp.
  3. delta computed as Euclidean distance between current and baseline numeric values.
  4. Triggers only when delta > threshold (strict inequality).
  5. All outputs deterministic and reproducible under identical conditions.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Core types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DriftTrigger:
    """
    Immutable record of a drift detection trigger event.

    Fields:
        trigger_id:     Unique identifier for this trigger event.
        system_id:      Identifier of the system being monitored.
        drift_type:     Type/category of drift detected (e.g. "performance", "accuracy").
        delta:          Computed drift magnitude (Euclidean distance).
        threshold:      Configured threshold that was exceeded.
        triggered_at:   ISO8601 UTC timestamp when the trigger fired.
    """
    trigger_id: str
    system_id: str
    drift_type: str
    delta: float
    threshold: float
    triggered_at: str


# ---------------------------------------------------------------------------
# Threshold configuration
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ThresholdConfig:
    """
    Configuration for a drift threshold.

    Fields:
        drift_type: Type of drift this threshold applies to.
        threshold:  Numeric threshold value.
    """
    drift_type: str
    threshold: float


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class DriftTriggerStore:
    """
    In-memory, thread-safe store for DriftTrigger records.

    Supports write and lookup by system_id.
    No persistence layer — in-memory only.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._triggers: List[DriftTrigger] = []

    def add_trigger(self, trigger: DriftTrigger) -> None:
        """Store a trigger record."""
        with self._lock:
            self._triggers.append(trigger)

    def get_triggers_by_system(self, system_id: str) -> List[DriftTrigger]:
        """Return all trigger records for the given system_id."""
        with self._lock:
            return [t for t in self._triggers if t.system_id == system_id]

    def list_all_triggers(self) -> List[DriftTrigger]:
        """Return all trigger records."""
        with self._lock:
            return list(self._triggers)

    def clear(self) -> None:
        """Clear all stored triggers (for testing)."""
        with self._lock:
            self._triggers.clear()


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class DriftTriggerIntegration:
    """
    Orchestrates drift detection threshold registration, evaluation, and trigger
    generation for system state monitoring.

    Responsibilities:
      - register_threshold(): Register a threshold for a drift type.
      - evaluate_drift(): Compare current vs baseline state, generate trigger if exceeded.
      - get_triggers(): Retrieve all triggers for a system.

    All operations are thread-safe. The integration does not interpret the
    semantics of system state — it operates on dict values numerically.
    """

    def __init__(self, store: Optional[DriftTriggerStore] = None) -> None:
        self._store = store or DriftTriggerStore()
        self._thresholds: Dict[str, float] = {}
        self._threshold_lock = threading.Lock()
        self._trigger_counter = 0
        self._counter_lock = threading.Lock()

    def _generate_trigger_id(self) -> str:
        """Generate a unique trigger ID."""
        with self._counter_lock:
            self._trigger_counter += 1
            return f"drift-trigger-{self._trigger_counter:06d}"

    def register_threshold(self, drift_type: str, threshold: float) -> None:
        """
        Register a threshold for a specific drift type.

        Args:
            drift_type: Type/category of drift (e.g. "performance", "accuracy").
            threshold:  Numeric threshold value. Trigger fires when delta > threshold.

        Note:
            If a threshold already exists for this drift_type, it is overwritten.
        """
        with self._threshold_lock:
            self._thresholds[drift_type] = float(threshold)

    def _compute_delta(self, current: dict, baseline: dict) -> float:
        """
        Compute Euclidean distance between current and baseline numeric values.

        Only numeric values (int, float) in both dicts are compared.
        Non-numeric values and keys present in only one dict are ignored.

        Args:
            current:   Current system state dict.
            baseline:  Baseline system state dict.

        Returns:
            Euclidean distance (sqrt of sum of squared differences).
            Returns 0.0 if no common numeric keys exist.
        """
        squared_sum = 0.0
        has_numeric = False

        for key in current.keys() & baseline.keys():
            current_val = current[key]
            baseline_val = baseline[key]

            if isinstance(current_val, (int, float)) and isinstance(baseline_val, (int, float)):
                diff = float(current_val) - float(baseline_val)
                squared_sum += diff * diff
                has_numeric = True

        if not has_numeric:
            return 0.0

        return math.sqrt(squared_sum)

    def _determine_drift_type(self, current: dict, baseline: dict) -> str:
        """
        Determine the drift type based on state differences.

        Default implementation returns "state_drift" as a generic type.
        Subclasses may override to provide more specific classification.

        Args:
            current:   Current system state dict.
            baseline:  Baseline system state dict.

        Returns:
            String identifying the type of drift detected.
        """
        return "state_drift"

    def evaluate_drift(
        self,
        system_id: str,
        current: dict,
        baseline: dict,
    ) -> Optional[DriftTrigger]:
        """
        Evaluate drift between current and baseline system states.

        Computes the Euclidean distance between numeric values in current and
        baseline. If the delta exceeds the registered threshold for the detected
        drift type, a DriftTrigger is generated and stored.

        Args:
            system_id: Identifier of the system being monitored.
            current:   Current system state dict.
            baseline:  Baseline system state dict.

        Returns:
            DriftTrigger if delta > threshold for the drift type, None otherwise.
            Returns None if no threshold is registered for the drift type.
        """
        delta = self._compute_delta(current, baseline)
        drift_type = self._determine_drift_type(current, baseline)

        with self._threshold_lock:
            threshold = self._thresholds.get(drift_type)

        if threshold is None:
            return None

        if delta > threshold:
            trigger = DriftTrigger(
                trigger_id=self._generate_trigger_id(),
                system_id=system_id,
                drift_type=drift_type,
                delta=delta,
                threshold=threshold,
                triggered_at=datetime.now(timezone.utc).isoformat(),
            )
            self._store.add_trigger(trigger)
            return trigger

        return None

    def get_triggers(self, system_id: str) -> List[DriftTrigger]:
        """
        Retrieve all stored triggers for a given system.

        Args:
            system_id: Identifier of the system.

        Returns:
            List of DriftTrigger records for the system.
            Returns empty list if no triggers exist for the system.
        """
        return self._store.get_triggers_by_system(system_id)

    def get_all_triggers(self) -> List[DriftTrigger]:
        """
        Retrieve all stored triggers across all systems.

        Returns:
            List of all DriftTrigger records.
        """
        return self._store.list_all_triggers()

    def clear_triggers(self) -> None:
        """Clear all stored triggers (for testing)."""
        self._store.clear()

    def get_registered_thresholds(self) -> Dict[str, float]:
        """
        Return a copy of all registered thresholds.

        Returns:
            Dict mapping drift_type -> threshold value.
        """
        with self._threshold_lock:
            return dict(self._thresholds)
