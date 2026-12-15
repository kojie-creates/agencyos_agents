"""
WQ-UNI-148 — Continuous State Monitoring Engine.

Implements a continuous state monitoring system for tracking system states,
evaluating conditions, and generating alerts based on severity levels.

Provides snapshot capture, condition evaluation, and alert retrieval with
thread-safe in-memory storage.

Admissibility rules enforced:
  1. All dataclasses frozen for immutability and determinism.
  2. All timestamps are ISO8601 UTC format.
  3. In-memory store matching hipaa_npp pattern (thread-safe).
  4. evaluate() checks state against registered conditions only.
  5. No inference — alerts generated strictly from registered conditions.
  6. All alerts carry detected_at ISO8601 UTC timestamp.
  7. Severity levels are explicit: normal, warning, critical.
  8. No downstream system may rely on unvalidated snapshots.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional


# ---------------------------------------------------------------------------
# Severity Levels
# ---------------------------------------------------------------------------

class StateSeverity(str, enum.Enum):
    """
    Enumeration of state severity levels for alert classification.

    Values:
        NORMAL:   System operating within expected parameters.
        WARNING:  System approaching threshold limits; attention advised.
        CRITICAL: System has exceeded thresholds; immediate action required.
    """
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"


# ---------------------------------------------------------------------------
# Core Data Types — all frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StateSnapshot:
    """
    Immutable snapshot of a system's state at a point in time.

    Fields:
        snapshot_id:  Unique identifier for this snapshot (uuid4).
        system_id:    Identifier of the system this snapshot represents.
        state:        Dictionary of state key-value pairs at capture time.
        captured_at:  ISO8601 UTC timestamp when the snapshot was captured.
    """
    snapshot_id: str
    system_id: str
    state: dict
    captured_at: str


@dataclass(frozen=True)
class StateAlert:
    """
    Immutable alert generated when a condition is triggered.

    Fields:
        alert_id:     Unique identifier for this alert (uuid4).
        system_id:    Identifier of the system that triggered the alert.
        condition:    Name/identifier of the condition that was triggered.
        severity:     StateSeverity level (normal, warning, critical).
        detected_at:  ISO8601 UTC timestamp when the alert was detected.
    """
    alert_id: str
    system_id: str
    condition: str
    severity: StateSeverity
    detected_at: str


@dataclass(frozen=True)
class RegisteredCondition:
    """
    A registered condition for state evaluation.

    Fields:
        condition_id: Unique identifier for this condition.
        name:         Human-readable name for the condition.
        evaluator:    Callable that takes (system_id, state) and returns
                      (triggered: bool, severity: StateSeverity).
    """
    condition_id: str
    name: str
    evaluator: Callable[[str, dict], tuple[bool, StateSeverity]]


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class StateMonitorStore:
    """
    In-memory, thread-safe store for StateSnapshot and StateAlert records.

    Supports write and lookup by system_id, snapshot_id, and alert_id.
    No persistence layer — in-memory only, matching the ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._snapshots: List[StateSnapshot] = []
        self._alerts: List[StateAlert] = []
        self._conditions: Dict[str, RegisteredCondition] = {}

    # ------------------------------------------------------------------
    # Snapshot write / read
    # ------------------------------------------------------------------

    def store_snapshot(self, snapshot: StateSnapshot) -> None:
        """Store a state snapshot."""
        with self._lock:
            self._snapshots.append(snapshot)

    def get_snapshots_by_system(
        self, system_id: str
    ) -> List[StateSnapshot]:
        """Return all snapshots for the given system."""
        with self._lock:
            return [s for s in self._snapshots if s.system_id == system_id]

    def get_snapshot(self, snapshot_id: str) -> Optional[StateSnapshot]:
        """Return a specific snapshot by ID."""
        with self._lock:
            for s in self._snapshots:
                if s.snapshot_id == snapshot_id:
                    return s
            return None

    def get_latest_snapshot(
        self, system_id: str
    ) -> Optional[StateSnapshot]:
        """Return the most recent snapshot for a system."""
        with self._lock:
            system_snapshots = [
                s for s in self._snapshots if s.system_id == system_id
            ]
            if not system_snapshots:
                return None
            # Sort by captured_at descending and return latest
            return max(system_snapshots, key=lambda s: s.captured_at)

    def list_all_snapshots(self) -> List[StateSnapshot]:
        """Return all snapshot records."""
        with self._lock:
            return list(self._snapshots)

    # ------------------------------------------------------------------
    # Alert write / read
    # ------------------------------------------------------------------

    def store_alert(self, alert: StateAlert) -> None:
        """Store an alert record."""
        with self._lock:
            self._alerts.append(alert)

    def get_alerts_by_system(
        self, system_id: str
    ) -> List[StateAlert]:
        """Return all alerts for the given system."""
        with self._lock:
            return [a for a in self._alerts if a.system_id == system_id]

    def get_alert(self, alert_id: str) -> Optional[StateAlert]:
        """Return a specific alert by ID."""
        with self._lock:
            for a in self._alerts:
                if a.alert_id == alert_id:
                    return a
            return None

    def get_alerts_by_severity(
        self, severity: StateSeverity
    ) -> List[StateAlert]:
        """Return all alerts with the given severity."""
        with self._lock:
            return [a for a in self._alerts if a.severity == severity]

    def list_all_alerts(self) -> List[StateAlert]:
        """Return all alert records."""
        with self._lock:
            return list(self._alerts)

    # ------------------------------------------------------------------
    # Condition registration
    # ------------------------------------------------------------------

    def register_condition(self, condition: RegisteredCondition) -> None:
        """Register a condition for evaluation."""
        with self._lock:
            self._conditions[condition.condition_id] = condition

    def get_condition(
        self, condition_id: str
    ) -> Optional[RegisteredCondition]:
        """Return a registered condition by ID."""
        with self._lock:
            return self._conditions.get(condition_id)

    def list_all_conditions(self) -> List[RegisteredCondition]:
        """Return all registered conditions."""
        with self._lock:
            return list(self._conditions.values())

    def unregister_condition(self, condition_id: str) -> None:
        """Remove a registered condition."""
        with self._lock:
            if condition_id in self._conditions:
                del self._conditions[condition_id]


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ContinuousStateMonitor:
    """
    Orchestrates continuous state monitoring for systems.

    Responsibilities:
      - capture(): Capture a state snapshot for a system.
      - register_condition(): Register a condition for evaluation.
      - evaluate(): Evaluate a snapshot against all registered conditions.
      - get_alerts(): Retrieve alerts for a system.

    All operations write to the provided StateMonitorStore.
    """

    def __init__(self, store: Optional[StateMonitorStore] = None) -> None:
        self._store = store or StateMonitorStore()

    def capture(
        self, system_id: str, state: dict
    ) -> StateSnapshot:
        """
        Capture a state snapshot for a system.

        Args:
            system_id: Identifier of the system to snapshot.
            state:     Dictionary of state key-value pairs.

        Returns:
            A StateSnapshot with ISO8601 UTC captured_at timestamp.
        """
        snapshot = StateSnapshot(
            snapshot_id=str(uuid.uuid4()),
            system_id=system_id,
            state=state if state is not None else {},
            captured_at=datetime.now(timezone.utc).isoformat(),
        )
        self._store.store_snapshot(snapshot)
        return snapshot

    def register_condition(
        self,
        condition_id: str,
        name: str,
        evaluator: Callable[[str, dict], tuple[bool, StateSeverity]],
    ) -> RegisteredCondition:
        """
        Register a condition for state evaluation.

        Args:
            condition_id: Unique identifier for this condition.
            name:         Human-readable name for the condition.
            evaluator:    Callable taking (system_id, state) and returning
                          (triggered: bool, severity: StateSeverity).

        Returns:
            The registered RegisteredCondition.
        """
        condition = RegisteredCondition(
            condition_id=condition_id,
            name=name,
            evaluator=evaluator,
        )
        self._store.register_condition(condition)
        return condition

    def evaluate(self, snapshot: StateSnapshot) -> List[StateAlert]:
        """
        Evaluate a snapshot against all registered conditions.

        Args:
            snapshot: The StateSnapshot to evaluate.

        Returns:
            List of StateAlert records for triggered conditions.
            Returns empty list if no conditions triggered or no conditions registered.
        """
        alerts: List[StateAlert] = []
        conditions = self._store.list_all_conditions()

        for condition in conditions:
            triggered, severity = condition.evaluator(
                snapshot.system_id, snapshot.state
            )
            if triggered:
                alert = StateAlert(
                    alert_id=str(uuid.uuid4()),
                    system_id=snapshot.system_id,
                    condition=condition.name,
                    severity=severity,
                    detected_at=datetime.now(timezone.utc).isoformat(),
                )
                self._store.store_alert(alert)
                alerts.append(alert)

        return alerts

    def get_alerts(self, system_id: str) -> List[StateAlert]:
        """
        Retrieve all alerts for a system.

        Args:
            system_id: Identifier of the system.

        Returns:
            List of StateAlert records for the system.
        """
        return self._store.get_alerts_by_system(system_id)

    def get_alerts_by_severity(
        self, system_id: str, severity: StateSeverity
    ) -> List[StateAlert]:
        """
        Retrieve alerts for a system filtered by severity.

        Args:
            system_id: Identifier of the system.
            severity:  The severity level to filter by.

        Returns:
            List of StateAlert records matching the system and severity.
        """
        all_alerts = self._store.get_alerts_by_system(system_id)
        return [a for a in all_alerts if a.severity == severity]

    def get_latest_snapshot(self, system_id: str) -> Optional[StateSnapshot]:
        """
        Get the most recent snapshot for a system.

        Args:
            system_id: Identifier of the system.

        Returns:
            The most recent StateSnapshot, or None if no snapshots exist.
        """
        return self._store.get_latest_snapshot(system_id)

    def get_snapshots(self, system_id: str) -> List[StateSnapshot]:
        """
        Get all snapshots for a system.

        Args:
            system_id: Identifier of the system.

        Returns:
            List of all StateSnapshot records for the system.
        """
        return self._store.get_snapshots_by_system(system_id)
