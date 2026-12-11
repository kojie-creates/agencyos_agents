"""
Tests for WQ-UNI-148 — Continuous State Monitoring Engine.

Covers:
  - Snapshot capture
  - Alert generation
  - Severity levels
  - Alert retrieval
  - Empty state handling
"""

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.onboarding.state_monitor import (
    ContinuousStateMonitor,
    RegisteredCondition,
    StateAlert,
    StateMonitorStore,
    StateSeverity,
    StateSnapshot,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def store() -> StateMonitorStore:
    """Create a fresh store for each test."""
    return StateMonitorStore()


@pytest.fixture
def monitor(store: StateMonitorStore) -> ContinuousStateMonitor:
    """Create a monitor with a fresh store."""
    return ContinuousStateMonitor(store)


@pytest.fixture
def sample_state() -> dict:
    """Sample state for testing."""
    return {
        "cpu_usage": 75.5,
        "memory_usage": 60.0,
        "disk_usage": 85.0,
        "active_connections": 150,
    }


# ---------------------------------------------------------------------------
# StateSeverity Tests
# ---------------------------------------------------------------------------

class TestStateSeverity:
    """Tests for StateSeverity enum."""

    def test_severity_values(self) -> None:
        """Test that severity enum has correct values."""
        assert StateSeverity.NORMAL.value == "normal"
        assert StateSeverity.WARNING.value == "warning"
        assert StateSeverity.CRITICAL.value == "critical"

    def test_severity_comparison(self) -> None:
        """Test severity value comparisons."""
        assert StateSeverity.NORMAL != StateSeverity.WARNING
        assert StateSeverity.WARNING != StateSeverity.CRITICAL
        assert StateSeverity.NORMAL != StateSeverity.CRITICAL

    def test_severity_string_membership(self) -> None:
        """Test that strings can be compared to severity values."""
        assert "normal" == StateSeverity.NORMAL.value
        assert "warning" == StateSeverity.WARNING.value
        assert "critical" == StateSeverity.CRITICAL.value


# ---------------------------------------------------------------------------
# StateSnapshot Tests
# ---------------------------------------------------------------------------

class TestStateSnapshot:
    """Tests for StateSnapshot dataclass."""

    def test_snapshot_creation(self, sample_state: dict) -> None:
        """Test basic snapshot creation."""
        snapshot = StateSnapshot(
            snapshot_id="test-snapshot-001",
            system_id="system-001",
            state=sample_state,
            captured_at="2026-04-14T10:00:00Z",
        )
        assert snapshot.snapshot_id == "test-snapshot-001"
        assert snapshot.system_id == "system-001"
        assert snapshot.state == sample_state
        assert snapshot.captured_at == "2026-04-14T10:00:00Z"

    def test_snapshot_frozen(self, sample_state: dict) -> None:
        """Test that snapshot is immutable (frozen)."""
        snapshot = StateSnapshot(
            snapshot_id="test-snapshot-001",
            system_id="system-001",
            state=sample_state,
            captured_at="2026-04-14T10:00:00Z",
        )
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            snapshot.snapshot_id = "modified-id"

    def test_snapshot_iso8601_timestamp(self, sample_state: dict) -> None:
        """Test that captured_at is valid ISO8601 UTC."""
        timestamp = datetime.now(timezone.utc).isoformat()
        snapshot = StateSnapshot(
            snapshot_id="test-snapshot-001",
            system_id="system-001",
            state=sample_state,
            captured_at=timestamp,
        )
        # Verify timestamp can be parsed
        parsed = datetime.fromisoformat(snapshot.captured_at)
        assert parsed.tzinfo is not None


# ---------------------------------------------------------------------------
# StateAlert Tests
# ---------------------------------------------------------------------------

class TestStateAlert:
    """Tests for StateAlert dataclass."""

    def test_alert_creation(self) -> None:
        """Test basic alert creation."""
        alert = StateAlert(
            alert_id="alert-001",
            system_id="system-001",
            condition="high_cpu_usage",
            severity=StateSeverity.WARNING,
            detected_at="2026-04-14T10:00:00Z",
        )
        assert alert.alert_id == "alert-001"
        assert alert.system_id == "system-001"
        assert alert.condition == "high_cpu_usage"
        assert alert.severity == StateSeverity.WARNING
        assert alert.detected_at == "2026-04-14T10:00:00Z"

    def test_alert_frozen(self) -> None:
        """Test that alert is immutable (frozen)."""
        alert = StateAlert(
            alert_id="alert-001",
            system_id="system-001",
            condition="high_cpu_usage",
            severity=StateSeverity.WARNING,
            detected_at="2026-04-14T10:00:00Z",
        )
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            alert.alert_id = "modified-id"

    def test_alert_severity_levels(self) -> None:
        """Test alerts with different severity levels."""
        normal_alert = StateAlert(
            alert_id="normal-001",
            system_id="system-001",
            condition="normal_condition",
            severity=StateSeverity.NORMAL,
            detected_at="2026-04-14T10:00:00Z",
        )
        warning_alert = StateAlert(
            alert_id="warning-001",
            system_id="system-001",
            condition="warning_condition",
            severity=StateSeverity.WARNING,
            detected_at="2026-04-14T10:00:00Z",
        )
        critical_alert = StateAlert(
            alert_id="critical-001",
            system_id="system-001",
            condition="critical_condition",
            severity=StateSeverity.CRITICAL,
            detected_at="2026-04-14T10:00:00Z",
        )
        assert normal_alert.severity == StateSeverity.NORMAL
        assert warning_alert.severity == StateSeverity.WARNING
        assert critical_alert.severity == StateSeverity.CRITICAL


# ---------------------------------------------------------------------------
# ContinuousStateMonitor Tests
# ---------------------------------------------------------------------------

class TestContinuousStateMonitor:
    """Tests for ContinuousStateMonitor class."""

    # ---------------------------
    # Snapshot Capture Tests
    # ---------------------------

    def test_capture_snapshot(self, monitor: ContinuousStateMonitor) -> None:
        """Test snapshot capture."""
        state = {"cpu": 50.0, "memory": 40.0}
        snapshot = monitor.capture("system-001", state)

        assert snapshot.system_id == "system-001"
        assert snapshot.state == state
        assert snapshot.snapshot_id is not None
        assert snapshot.captured_at is not None

    def test_capture_generates_uuid(self, monitor: ContinuousStateMonitor) -> None:
        """Test that capture generates unique UUIDs."""
        snapshot1 = monitor.capture("system-001", {"key": "value1"})
        snapshot2 = monitor.capture("system-001", {"key": "value2"})

        assert snapshot1.snapshot_id != snapshot2.snapshot_id

    def test_capture_iso8601_timestamp(self, monitor: ContinuousStateMonitor) -> None:
        """Test that capture uses ISO8601 UTC timestamps."""
        snapshot = monitor.capture("system-001", {"key": "value"})

        # Verify timestamp can be parsed as ISO8601
        parsed = datetime.fromisoformat(snapshot.captured_at)
        assert parsed.tzinfo is not None

    def test_capture_stores_snapshot(
        self, monitor: ContinuousStateMonitor
    ) -> None:
        """Test that captured snapshots are stored."""
        monitor.capture("system-001", {"key": "value1"})
        monitor.capture("system-001", {"key": "value2"})
        monitor.capture("system-002", {"key": "value3"})

        snapshots1 = monitor.get_snapshots("system-001")
        snapshots2 = monitor.get_snapshots("system-002")

        assert len(snapshots1) == 2
        assert len(snapshots2) == 1

    # ---------------------------
    # Empty State Handling Tests
    # ---------------------------

    def test_capture_empty_state(self, monitor: ContinuousStateMonitor) -> None:
        """Test capture with empty state dict."""
        snapshot = monitor.capture("system-001", {})
        assert snapshot.state == {}

    def test_capture_none_state(self, monitor: ContinuousStateMonitor) -> None:
        """Test capture with None state converts to empty dict."""
        snapshot = monitor.capture("system-001", None)
        assert snapshot.state == {}

    def test_get_alerts_no_alerts(self, monitor: ContinuousStateMonitor) -> None:
        """Test get_alerts returns empty list when no alerts exist."""
        alerts = monitor.get_alerts("system-001")
        assert alerts == []

    def test_get_alerts_unknown_system(
        self, monitor: ContinuousStateMonitor
    ) -> None:
        """Test get_alerts for unknown system returns empty list."""
        monitor.capture("system-001", {"key": "value"})
        alerts = monitor.get_alerts("unknown-system")
        assert alerts == []

    def test_evaluate_no_conditions(
        self, monitor: ContinuousStateMonitor, sample_state: dict
    ) -> None:
        """Test evaluate with no registered conditions returns empty list."""
        snapshot = monitor.capture("system-001", sample_state)
        alerts = monitor.evaluate(snapshot)
        assert alerts == []

    # ---------------------------
    # Condition Registration Tests
    # ---------------------------

    def test_register_condition(self, monitor: ContinuousStateMonitor) -> None:
        """Test condition registration."""
        def evaluator(system_id: str, state: dict) -> tuple[bool, StateSeverity]:
            return False, StateSeverity.NORMAL

        condition = monitor.register_condition(
            condition_id="high_cpu",
            name="High CPU Usage",
            evaluator=evaluator,
        )

        assert condition.condition_id == "high_cpu"
        assert condition.name == "High CPU Usage"
        assert condition.evaluator == evaluator

    def test_register_multiple_conditions(
        self, monitor: ContinuousStateMonitor
    ) -> None:
        """Test registering multiple conditions."""
        def eval1(system_id: str, state: dict) -> tuple[bool, StateSeverity]:
            return False, StateSeverity.NORMAL

        def eval2(system_id: str, state: dict) -> tuple[bool, StateSeverity]:
            return False, StateSeverity.NORMAL

        monitor.register_condition("cond1", "Condition 1", eval1)
        monitor.register_condition("cond2", "Condition 2", eval2)

        # Both conditions should be registered
        conditions = monitor._store.list_all_conditions()
        assert len(conditions) == 2

    # ---------------------------
    # Alert Generation Tests
    # ---------------------------

    def test_evaluate_triggers_alert(
        self, monitor: ContinuousStateMonitor, sample_state: dict
    ) -> None:
        """Test that evaluation triggers alerts when conditions match."""
        def high_cpu_eval(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            cpu = state.get("cpu_usage", 0)
            if cpu > 70:
                return True, StateSeverity.WARNING
            return False, StateSeverity.NORMAL

        monitor.register_condition("high_cpu", "High CPU Usage", high_cpu_eval)
        snapshot = monitor.capture("system-001", sample_state)

        alerts = monitor.evaluate(snapshot)

        assert len(alerts) == 1
        assert alerts[0].system_id == "system-001"
        assert alerts[0].condition == "High CPU Usage"
        assert alerts[0].severity == StateSeverity.WARNING

    def test_evaluate_multiple_conditions(
        self, monitor: ContinuousStateMonitor, sample_state: dict
    ) -> None:
        """Test evaluation with multiple triggering conditions."""
        def high_cpu_eval(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            cpu = state.get("cpu_usage", 0)
            if cpu > 70:
                return True, StateSeverity.WARNING
            return False, StateSeverity.NORMAL

        def high_disk_eval(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            disk = state.get("disk_usage", 0)
            if disk > 80:
                return True, StateSeverity.CRITICAL
            return False, StateSeverity.NORMAL

        monitor.register_condition("high_cpu", "High CPU Usage", high_cpu_eval)
        monitor.register_condition("high_disk", "High Disk Usage", high_disk_eval)
        snapshot = monitor.capture("system-001", sample_state)

        alerts = monitor.evaluate(snapshot)

        assert len(alerts) == 2
        severities = {a.severity for a in alerts}
        assert StateSeverity.WARNING in severities
        assert StateSeverity.CRITICAL in severities

    def test_evaluate_no_trigger(
        self, monitor: ContinuousStateMonitor
    ) -> None:
        """Test evaluation with non-triggering conditions."""
        def high_cpu_eval(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            cpu = state.get("cpu_usage", 0)
            if cpu > 90:  # Threshold not met
                return True, StateSeverity.CRITICAL
            return False, StateSeverity.NORMAL

        monitor.register_condition("high_cpu", "High CPU Usage", high_cpu_eval)
        snapshot = monitor.capture("system-001", {"cpu_usage": 50.0})

        alerts = monitor.evaluate(snapshot)

        assert alerts == []

    def test_evaluate_alert_stored(
        self, monitor: ContinuousStateMonitor, sample_state: dict
    ) -> None:
        """Test that generated alerts are stored."""
        def always_trigger(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            return True, StateSeverity.WARNING

        monitor.register_condition("always", "Always Trigger", always_trigger)
        snapshot = monitor.capture("system-001", sample_state)

        monitor.evaluate(snapshot)

        alerts = monitor.get_alerts("system-001")
        assert len(alerts) == 1

    def test_evaluate_iso8601_timestamp(
        self, monitor: ContinuousStateMonitor, sample_state: dict
    ) -> None:
        """Test that alerts have ISO8601 UTC timestamps."""
        def always_trigger(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            return True, StateSeverity.WARNING

        monitor.register_condition("always", "Always Trigger", always_trigger)
        snapshot = monitor.capture("system-001", sample_state)
        alerts = monitor.evaluate(snapshot)

        assert len(alerts) == 1
        parsed = datetime.fromisoformat(alerts[0].detected_at)
        assert parsed.tzinfo is not None

    # ---------------------------
    # Alert Retrieval Tests
    # ---------------------------

    def test_get_alerts_by_system(
        self, monitor: ContinuousStateMonitor
    ) -> None:
        """Test retrieving alerts filtered by system."""
        def always_trigger(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            return True, StateSeverity.WARNING

        monitor.register_condition("always", "Always Trigger", always_trigger)

        monitor.capture("system-001", {})
        monitor.evaluate(monitor.get_latest_snapshot("system-001"))

        monitor.capture("system-002", {})
        monitor.evaluate(monitor.get_latest_snapshot("system-002"))

        alerts1 = monitor.get_alerts("system-001")
        alerts2 = monitor.get_alerts("system-002")

        assert len(alerts1) == 1
        assert len(alerts2) == 1
        assert alerts1[0].system_id == "system-001"
        assert alerts2[0].system_id == "system-002"

    def test_get_alerts_by_severity(
        self, monitor: ContinuousStateMonitor
    ) -> None:
        """Test retrieving alerts filtered by severity."""
        def warning_trigger(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            return True, StateSeverity.WARNING

        def critical_trigger(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            return True, StateSeverity.CRITICAL

        monitor.register_condition("warning", "Warning", warning_trigger)
        monitor.register_condition("critical", "Critical", critical_trigger)

        snapshot = monitor.capture("system-001", {})
        monitor.evaluate(snapshot)

        warning_alerts = monitor.get_alerts_by_severity(
            "system-001", StateSeverity.WARNING
        )
        critical_alerts = monitor.get_alerts_by_severity(
            "system-001", StateSeverity.CRITICAL
        )

        assert len(warning_alerts) == 1
        assert len(critical_alerts) == 1
        assert warning_alerts[0].severity == StateSeverity.WARNING
        assert critical_alerts[0].severity == StateSeverity.CRITICAL

    # ---------------------------
    # Latest Snapshot Tests
    # ---------------------------

    def test_get_latest_snapshot(
        self, monitor: ContinuousStateMonitor
    ) -> None:
        """Test retrieving the latest snapshot for a system."""
        monitor.capture("system-001", {"version": 1})
        monitor.capture("system-001", {"version": 2})
        monitor.capture("system-001", {"version": 3})

        latest = monitor.get_latest_snapshot("system-001")

        assert latest is not None
        assert latest.state["version"] == 3

    def test_get_latest_snapshot_no_snapshots(
        self, monitor: ContinuousStateMonitor
    ) -> None:
        """Test get_latest_snapshot returns None when no snapshots exist."""
        latest = monitor.get_latest_snapshot("unknown-system")
        assert latest is None


# ---------------------------------------------------------------------------
# Integration Tests
# ---------------------------------------------------------------------------

class TestStateMonitorIntegration:
    """Integration tests for the state monitoring system."""

    def test_full_workflow(self) -> None:
        """Test complete monitoring workflow."""
        monitor = ContinuousStateMonitor()

        # Register conditions
        def high_cpu(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            cpu = state.get("cpu_usage", 0)
            if cpu > 80:
                return True, StateSeverity.CRITICAL
            elif cpu > 60:
                return True, StateSeverity.WARNING
            return False, StateSeverity.NORMAL

        def low_memory(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            mem = state.get("memory_available", 100)
            if mem < 10:
                return True, StateSeverity.CRITICAL
            elif mem < 20:
                return True, StateSeverity.WARNING
            return False, StateSeverity.NORMAL

        monitor.register_condition("high_cpu", "High CPU", high_cpu)
        monitor.register_condition("low_memory", "Low Memory", low_memory)

        # Capture and evaluate normal state
        normal_snapshot = monitor.capture("server-001", {
            "cpu_usage": 45,
            "memory_available": 50,
        })
        alerts = monitor.evaluate(normal_snapshot)
        assert len(alerts) == 0

        # Capture and evaluate warning state
        warning_snapshot = monitor.capture("server-001", {
            "cpu_usage": 70,
            "memory_available": 15,
        })
        alerts = monitor.evaluate(warning_snapshot)
        assert len(alerts) == 2
        assert all(a.severity == StateSeverity.WARNING for a in alerts)

        # Capture and evaluate critical state
        critical_snapshot = monitor.capture("server-001", {
            "cpu_usage": 95,
            "memory_available": 5,
        })
        alerts = monitor.evaluate(critical_snapshot)
        assert len(alerts) == 2
        assert all(a.severity == StateSeverity.CRITICAL for a in alerts)

        # Retrieve all alerts for the system
        all_alerts = monitor.get_alerts("server-001")
        assert len(all_alerts) == 4

    def test_multiple_systems_independent(self) -> None:
        """Test that multiple systems are tracked independently."""
        monitor = ContinuousStateMonitor()

        def always_trigger(
            system_id: str, state: dict
        ) -> tuple[bool, StateSeverity]:
            return True, StateSeverity.WARNING

        monitor.register_condition("always", "Always", always_trigger)

        # Create snapshots for multiple systems
        for i in range(3):
            snapshot = monitor.capture(f"system-{i:03d}", {"index": i})
            monitor.evaluate(snapshot)

        # Each system should have its own alert
        for i in range(3):
            alerts = monitor.get_alerts(f"system-{i:03d}")
            assert len(alerts) == 1
            assert alerts[0].system_id == f"system-{i:03d}"
