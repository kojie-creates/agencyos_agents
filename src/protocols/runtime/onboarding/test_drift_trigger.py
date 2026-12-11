"""
Tests for WQ-UNI-149 — Drift Detection Trigger Integration.

Covers:
  - DriftTrigger dataclass is frozen (immutable)
  - Threshold registration and retrieval
  - Drift evaluation with Euclidean distance computation
  - Trigger generation when delta > threshold
  - No trigger when delta <= threshold
  - Trigger retrieval by system_id
  - ISO8601 UTC timestamp format
  - Thread safety of store operations
"""

from __future__ import annotations

import pytest
import threading
from datetime import datetime, timezone

from src.protocols.runtime.onboarding.drift_trigger import (
    DriftTrigger,
    DriftTriggerIntegration,
    DriftTriggerStore,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def store() -> DriftTriggerStore:
    """Return a fresh DriftTriggerStore."""
    return DriftTriggerStore()


@pytest.fixture
def integration(store: DriftTriggerStore) -> DriftTriggerIntegration:
    """Return a DriftTriggerIntegration with a fresh store."""
    return DriftTriggerIntegration(store=store)


# ---------------------------------------------------------------------------
# DriftTrigger dataclass
# ---------------------------------------------------------------------------

class TestDriftTriggerDataclass:

    def test_dataclass_is_frozen(self) -> None:
        """Verify DriftTrigger is immutable."""
        trigger = DriftTrigger(
            trigger_id="trigger-001",
            system_id="sys-001",
            drift_type="performance",
            delta=0.5,
            threshold=0.3,
            triggered_at="2026-04-14T10:00:00+00:00",
        )
        with pytest.raises(Exception):  # FrozenInstanceError
            trigger.delta = 0.6  # type: ignore[misc]

    def test_triggered_at_is_iso8601_utc(self) -> None:
        """Verify triggered_at timestamp is valid ISO8601 UTC."""
        trigger = DriftTrigger(
            trigger_id="trigger-001",
            system_id="sys-001",
            drift_type="performance",
            delta=0.5,
            threshold=0.3,
            triggered_at="2026-04-14T10:00:00+00:00",
        )
        # Should parse without error
        dt = datetime.fromisoformat(trigger.triggered_at)
        assert dt.tzinfo is not None


# ---------------------------------------------------------------------------
# Threshold registration
# ---------------------------------------------------------------------------

class TestThresholdRegistration:

    def test_register_threshold(self, integration: DriftTriggerIntegration) -> None:
        """Test registering a threshold for a drift type."""
        integration.register_threshold("performance", 0.5)
        thresholds = integration.get_registered_thresholds()
        assert thresholds["performance"] == 0.5

    def test_register_multiple_thresholds(self, integration: DriftTriggerIntegration) -> None:
        """Test registering multiple thresholds for different drift types."""
        integration.register_threshold("performance", 0.5)
        integration.register_threshold("accuracy", 0.3)
        integration.register_threshold("latency", 1.0)
        thresholds = integration.get_registered_thresholds()
        assert thresholds["performance"] == 0.5
        assert thresholds["accuracy"] == 0.3
        assert thresholds["latency"] == 1.0

    def test_overwrite_threshold(self, integration: DriftTriggerIntegration) -> None:
        """Test that registering a threshold overwrites existing value."""
        integration.register_threshold("performance", 0.5)
        integration.register_threshold("performance", 0.8)
        thresholds = integration.get_registered_thresholds()
        assert thresholds["performance"] == 0.8

    def test_threshold_value_is_float(self, integration: DriftTriggerIntegration) -> None:
        """Test that threshold values are stored as floats."""
        integration.register_threshold("performance", 5)  # int
        thresholds = integration.get_registered_thresholds()
        assert thresholds["performance"] == 5.0
        assert isinstance(thresholds["performance"], float)


# ---------------------------------------------------------------------------
# Delta computation (Euclidean distance)
# ---------------------------------------------------------------------------

class TestDeltaComputation:

    def test_euclidean_distance_single_key(self, integration: DriftTriggerIntegration) -> None:
        """Test Euclidean distance with single numeric key."""
        current = {"value": 10.0}
        baseline = {"value": 7.0}
        # delta = sqrt((10-7)^2) = 3.0
        delta = integration._compute_delta(current, baseline)
        assert delta == 3.0

    def test_euclidean_distance_multiple_keys(self, integration: DriftTriggerIntegration) -> None:
        """Test Euclidean distance with multiple numeric keys."""
        current = {"a": 3.0, "b": 4.0}
        baseline = {"a": 0.0, "b": 0.0}
        # delta = sqrt(3^2 + 4^2) = sqrt(25) = 5.0
        delta = integration._compute_delta(current, baseline)
        assert delta == 5.0

    def test_no_common_keys_returns_zero(self, integration: DriftTriggerIntegration) -> None:
        """Test that dicts with no common keys return 0.0 delta."""
        current = {"a": 1.0}
        baseline = {"b": 2.0}
        delta = integration._compute_delta(current, baseline)
        assert delta == 0.0

    def test_non_numeric_values_ignored(self, integration: DriftTriggerIntegration) -> None:
        """Test that non-numeric values are ignored in delta computation."""
        current = {"a": 3.0, "b": "text"}
        baseline = {"a": 0.0, "b": "other"}
        # Only "a" should be compared
        delta = integration._compute_delta(current, baseline)
        assert delta == 3.0

    def test_empty_dicts_return_zero(self, integration: DriftTriggerIntegration) -> None:
        """Test that empty dicts return 0.0 delta."""
        delta = integration._compute_delta({}, {})
        assert delta == 0.0

    def test_int_and_float_compared(self, integration: DriftTriggerIntegration) -> None:
        """Test that int and float values are compared correctly."""
        current = {"value": 10}  # int
        baseline = {"value": 7.0}  # float
        delta = integration._compute_delta(current, baseline)
        assert delta == 3.0


# ---------------------------------------------------------------------------
# Drift evaluation and trigger generation
# ---------------------------------------------------------------------------

class TestDriftEvaluation:

    def test_trigger_when_delta_exceeds_threshold(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test that trigger is generated when delta > threshold."""
        integration.register_threshold("state_drift", 0.5)
        current = {"value": 10.0}
        baseline = {"value": 9.0}
        # delta = 1.0 > 0.5 threshold

        trigger = integration.evaluate_drift("sys-001", current, baseline)

        assert trigger is not None
        assert trigger.system_id == "sys-001"
        assert trigger.drift_type == "state_drift"
        assert trigger.delta == 1.0
        assert trigger.threshold == 0.5
        assert trigger.trigger_id.startswith("drift-trigger-")

    def test_no_trigger_when_delta_below_threshold(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test that no trigger is generated when delta < threshold."""
        integration.register_threshold("state_drift", 2.0)
        current = {"value": 10.0}
        baseline = {"value": 9.0}
        # delta = 1.0 < 2.0 threshold

        trigger = integration.evaluate_drift("sys-001", current, baseline)

        assert trigger is None

    def test_no_trigger_when_delta_equals_threshold(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test that no trigger is generated when delta == threshold (strict inequality)."""
        integration.register_threshold("state_drift", 1.0)
        current = {"value": 10.0}
        baseline = {"value": 9.0}
        # delta = 1.0 == 1.0 threshold (not >)

        trigger = integration.evaluate_drift("sys-001", current, baseline)

        assert trigger is None

    def test_no_trigger_when_no_threshold_registered(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test that no trigger is generated when drift type has no threshold."""
        current = {"value": 100.0}
        baseline = {"value": 0.0}
        # No threshold registered for "state_drift"

        trigger = integration.evaluate_drift("sys-001", current, baseline)

        assert trigger is None

    def test_trigger_stored_in_store(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test that generated trigger is stored in the store."""
        integration.register_threshold("state_drift", 0.5)
        current = {"value": 10.0}
        baseline = {"value": 9.0}

        integration.evaluate_drift("sys-001", current, baseline)

        triggers = integration.get_all_triggers()
        assert len(triggers) == 1
        assert triggers[0].system_id == "sys-001"

    def test_multiple_evaluations_generate_multiple_triggers(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test that multiple drift evaluations generate multiple triggers."""
        integration.register_threshold("state_drift", 0.5)
        current1 = {"value": 10.0}
        baseline1 = {"value": 9.0}
        current2 = {"value": 20.0}
        baseline2 = {"value": 18.0}

        integration.evaluate_drift("sys-001", current1, baseline1)
        integration.evaluate_drift("sys-001", current2, baseline2)

        triggers = integration.get_all_triggers()
        assert len(triggers) == 2

    def test_trigger_id_is_unique(self, integration: DriftTriggerIntegration) -> None:
        """Test that each trigger has a unique ID."""
        integration.register_threshold("state_drift", 0.5)
        current = {"value": 10.0}
        baseline = {"value": 9.0}

        t1 = integration.evaluate_drift("sys-001", current, baseline)
        t2 = integration.evaluate_drift("sys-002", current, baseline)

        assert t1 is not None
        assert t2 is not None
        assert t1.trigger_id != t2.trigger_id


# ---------------------------------------------------------------------------
# Trigger retrieval by system_id
# ---------------------------------------------------------------------------

class TestTriggerRetrieval:

    def test_get_triggers_by_system_id(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test retrieving triggers for a specific system."""
        integration.register_threshold("state_drift", 0.5)

        # Generate triggers for two systems
        integration.evaluate_drift("sys-001", {"v": 10.0}, {"v": 9.0})
        integration.evaluate_drift("sys-002", {"v": 20.0}, {"v": 18.0})
        integration.evaluate_drift("sys-001", {"v": 15.0}, {"v": 14.0})

        triggers = integration.get_triggers("sys-001")
        assert len(triggers) == 2
        assert all(t.system_id == "sys-001" for t in triggers)

    def test_get_triggers_returns_empty_list_when_none(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test that get_triggers returns empty list for system with no triggers."""
        triggers = integration.get_triggers("sys-unknown")
        assert triggers == []

    def test_get_triggers_after_clear(
        self, integration: DriftTriggerIntegration
    ) -> None:
        """Test that get_triggers returns empty list after clear."""
        integration.register_threshold("state_drift", 0.5)
        integration.evaluate_drift("sys-001", {"v": 10.0}, {"v": 9.0})

        integration.clear_triggers()

        triggers = integration.get_triggers("sys-001")
        assert triggers == []


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------

class TestThreadSafety:

    def test_concurrent_threshold_registration(self) -> None:
        """Test thread-safe threshold registration."""
        integration = DriftTriggerIntegration()
        n = 50

        def register(i: int) -> None:
            integration.register_threshold(f"drift-{i}", float(i))

        threads = [threading.Thread(target=register, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        thresholds = integration.get_registered_thresholds()
        assert len(thresholds) == n

    def test_concurrent_drift_evaluation(self) -> None:
        """Test thread-safe drift evaluation."""
        integration = DriftTriggerIntegration()
        integration.register_threshold("state_drift", 0.5)
        n = 50

        def evaluate(i: int) -> None:
            integration.evaluate_drift(
                f"sys-{i}",
                {"v": float(i + 1)},
                {"v": float(i)},
            )

        threads = [threading.Thread(target=evaluate, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        triggers = integration.get_all_triggers()
        assert len(triggers) == n

    def test_concurrent_trigger_retrieval(self) -> None:
        """Test thread-safe trigger retrieval."""
        store = DriftTriggerStore()
        n = 50

        # Pre-populate triggers
        for i in range(n):
            trigger = DriftTrigger(
                trigger_id=f"trigger-{i}",
                system_id=f"sys-{i % 5}",  # 5 unique systems
                drift_type="state_drift",
                delta=1.0,
                threshold=0.5,
                triggered_at="2026-04-14T10:00:00+00:00",
            )
            store.add_trigger(trigger)

        results: list[list[DriftTrigger]] = []
        lock = threading.Lock()

        def retrieve(i: int) -> None:
            triggers = store.get_triggers_by_system(f"sys-{i}")
            with lock:
                results.append(triggers)

        threads = [threading.Thread(target=retrieve, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Each system should have 10 triggers (50 / 5 systems)
        for result in results:
            assert len(result) == 10


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestIntegration:

    def test_full_drift_detection_workflow(self) -> None:
        """Test complete drift detection workflow."""
        integration = DriftTriggerIntegration()

        # Register threshold for the default drift type
        integration.register_threshold("state_drift", 0.5)

        # Evaluate drift that exceeds threshold
        current = {"latency": 100.0, "throughput": 50.0}
        baseline = {"latency": 50.0, "throughput": 100.0}
        # delta = sqrt(50^2 + 50^2) = sqrt(5000) ≈ 70.71

        trigger = integration.evaluate_drift("ml-model-v1", current, baseline)

        assert trigger is not None
        assert trigger.system_id == "ml-model-v1"
        assert trigger.drift_type == "state_drift"
        assert trigger.delta > 70.0
        assert trigger.threshold == 0.5

        # Verify trigger is retrievable
        triggers = integration.get_triggers("ml-model-v1")
        assert len(triggers) == 1
        assert triggers[0].trigger_id == trigger.trigger_id
