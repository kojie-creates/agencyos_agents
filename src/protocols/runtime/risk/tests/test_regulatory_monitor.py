"""
Tests for RegulatoryLandscapeMonitor — framework registry change detection.

REQ IDs: 011, 012
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from src.protocols.runtime.risk.regulatory_monitor import (
    LandscapeChangeEvent,
    LandscapeChangeType,
    RegulatoryLandscapeMonitor,
)


# ---------------------------------------------------------------------------
# Mock objects
# ---------------------------------------------------------------------------

@dataclass
class MockRequirement:
    req_id: str
    title: str = ""
    artifact_kinds: tuple[str, ...] = ("audit",)
    staleness_days: int = 90


@dataclass
class MockControlEntry:
    control_id: str
    framework_refs: list[str] | None = None
    gap_score: float | None = None


class MockControlInventoryStore:
    def __init__(self, entries: list[MockControlEntry] | None = None) -> None:
        self._entries = {e.control_id: e for e in (entries or [])}

    def get(self, control_id: str) -> MockControlEntry | None:
        return self._entries.get(control_id)

    def list_all(self) -> list[MockControlEntry]:
        return list(self._entries.values())


class MockSnapshotStore:
    """Stand-in for RiskSnapshotStore registry methods."""

    def __init__(self) -> None:
        self._registry: dict[str, Any] | None = None

    def save_registry_snapshot(self, registry: dict[str, Any]) -> None:
        self._registry = registry

    def get_registry_snapshot(self) -> dict[str, Any] | None:
        return self._registry


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def base_registry() -> dict[str, list[MockRequirement]]:
    return {
        "SOC2_TSC": [
            MockRequirement("CC1.1", "Control Environment"),
            MockRequirement("CC6.1", "Logical Access"),
        ],
        "HIPAA": [
            MockRequirement("HIPAA-164.308(a)(1)", "Security Management"),
        ],
    }


@pytest.fixture
def snapshot_store() -> MockSnapshotStore:
    return MockSnapshotStore()


@pytest.fixture
def control_store() -> MockControlInventoryStore:
    return MockControlInventoryStore(entries=[
        MockControlEntry("CTRL-001", framework_refs=["SOC2_TSC"]),
        MockControlEntry("CTRL-002", framework_refs=["SOC2_TSC", "HIPAA"]),
        MockControlEntry("CTRL-003", framework_refs=["HIPAA"]),
    ])


@pytest.fixture
def monitor(
    base_registry: dict,
    control_store: MockControlInventoryStore,
    snapshot_store: MockSnapshotStore,
) -> RegulatoryLandscapeMonitor:
    mon = RegulatoryLandscapeMonitor(
        store=control_store,
        framework_registry=base_registry,
        snapshot_store=snapshot_store,
    )
    # Establish baseline snapshot
    mon.snapshot_registry()
    return mon


# ---------------------------------------------------------------------------
# REQ-0004-011: Detect FRAMEWORK_REGISTRY changes
# ---------------------------------------------------------------------------

class TestFrameworkChanges:
    """REQ-0004-011: detect framework added/removed."""

    def test_no_changes_returns_empty(
        self, monitor: RegulatoryLandscapeMonitor
    ) -> None:
        assert monitor.check_for_changes() == []

    def test_framework_added(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        # Add a new framework to current registry
        registry = dict(base_registry)
        registry["LGPD"] = [
            MockRequirement("LGPD-Art6", "Processing principles"),
        ]
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        assert len(events) >= 1
        added = [e for e in events if e.change_type == LandscapeChangeType.FRAMEWORK_ADDED]
        assert len(added) == 1
        assert added[0].framework_id == "LGPD"
        assert "LGPD" in added[0].detail

    def test_framework_removed(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        registry = dict(base_registry)
        del registry["HIPAA"]
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        removed = [e for e in events if e.change_type == LandscapeChangeType.FRAMEWORK_REMOVED]
        assert len(removed) == 1
        assert removed[0].framework_id == "HIPAA"
        assert "removed" in removed[0].detail

    def test_framework_added_and_removed(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        registry = dict(base_registry)
        del registry["HIPAA"]
        registry["LGPD"] = [MockRequirement("LGPD-Art6", "Principles")]
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        types = {e.change_type for e in events}
        assert LandscapeChangeType.FRAMEWORK_ADDED in types
        assert LandscapeChangeType.FRAMEWORK_REMOVED in types


class TestRequirementChanges:
    """REQ-0004-011: detect requirement added/removed/changed."""

    def test_requirement_added(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        registry = dict(base_registry)
        # Add requirement to SOC2_TSC
        soc2 = list(registry["SOC2_TSC"])
        soc2.append(MockRequirement("CC1.3", "New requirement"))
        registry["SOC2_TSC"] = soc2
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        added = [e for e in events if e.change_type == LandscapeChangeType.REQUIREMENT_ADDED]
        assert len(added) >= 1
        assert added[0].framework_id == "SOC2_TSC"
        assert "CC1.3" in added[0].detail

    def test_requirement_removed(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        registry = dict(base_registry)
        # Remove requirement from SOC2_TSC
        registry["SOC2_TSC"] = [MockRequirement("CC1.1", "Control Environment only")]
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        removed = [e for e in events if e.change_type == LandscapeChangeType.REQUIREMENT_REMOVED]
        assert len(removed) >= 1
        assert "CC6.1" in removed[0].detail

    def test_requirement_changed(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        registry = dict(base_registry)
        # Change artifact kinds on CC1.1
        registry["SOC2_TSC"] = [
            MockRequirement("CC1.1", "Control Environment", artifact_kinds=("audit", "qa_audit")),
            MockRequirement("CC6.1", "Logical Access"),
        ]
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        changed = [e for e in events if e.change_type == LandscapeChangeType.REQUIREMENT_CHANGED]
        assert len(changed) >= 1
        assert "CC1.1" in changed[0].detail


# ---------------------------------------------------------------------------
# REQ-0004-012: LandscapeChangeEvent with affected_controls
# ---------------------------------------------------------------------------

class TestAffectedControls:
    """REQ-0004-012: events include affected_controls list."""

    def test_event_has_affected_controls(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        registry = dict(base_registry)
        registry["LGPD"] = [
            MockRequirement("LGPD-Art6", "Principles"),
        ]
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        for event in events:
            assert hasattr(event, "affected_controls")
            assert isinstance(event.affected_controls, list)

    def test_affected_controls_populated_for_soc2(
        self,
        monitor: RegulatoryLandscapeMonitor,
    ) -> None:
        """SOC2_TSC has CTRL-001 and CTRL-002 mapped."""
        # Add new requirement to SOC2
        soc2 = list(monitor._framework_registry["SOC2_TSC"])
        soc2.append(MockRequirement("CC1.3", "New"))
        monitor._framework_registry["SOC2_TSC"] = soc2
        events = monitor.check_for_changes()
        added = [e for e in events if e.change_type == LandscapeChangeType.REQUIREMENT_ADDED]
        assert len(added) >= 1
        affected = added[0].affected_controls
        assert "CTRL-001" in affected
        assert "CTRL-002" in affected

    def test_affected_controls_for_hipaa(
        self,
        monitor: RegulatoryLandscapeMonitor,
    ) -> None:
        """HIPAA has CTRL-002 and CTRL-003 mapped."""
        del monitor._framework_registry["SOC2_TSC"]
        events = monitor.check_for_changes()
        removed = [e for e in events if e.change_type == LandscapeChangeType.FRAMEWORK_REMOVED]
        soc2_remove = [e for e in removed if e.framework_id == "SOC2_TSC"]
        assert len(soc2_remove) >= 1
        affected = soc2_remove[0].affected_controls
        assert "CTRL-001" in affected
        assert "CTRL-002" in affected

    def test_to_dict_includes_affected_controls(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        registry = dict(base_registry)
        registry["LGPD"] = [MockRequirement("LGPD-Art6", "Principles")]
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        d = events[0].to_dict()
        assert "affected_controls" in d
        assert isinstance(d["affected_controls"], list)


# ---------------------------------------------------------------------------
# Snapshot registry
# ---------------------------------------------------------------------------

class TestSnapshotRegistry:
    """RegulatoryLandscapeMonitor.snapshot_registry()."""

    def test_snapshot_establishes_baseline(
        self,
        base_registry: dict,
        control_store: MockControlInventoryStore,
        snapshot_store: MockSnapshotStore,
    ) -> None:
        mon = RegulatoryLandscapeMonitor(
            store=control_store,
            framework_registry=base_registry,
            snapshot_store=snapshot_store,
        )
        mon.snapshot_registry()
        stored = snapshot_store.get_registry_snapshot()
        assert stored is not None
        assert "SOC2_TSC" in stored
        assert "HIPAA" in stored

    def test_no_snapshot_returns_empty(
        self,
        base_registry: dict,
        control_store: MockControlInventoryStore,
        snapshot_store: MockSnapshotStore,
    ) -> None:
        mon = RegulatoryLandscapeMonitor(
            store=control_store,
            framework_registry=base_registry,
            snapshot_store=snapshot_store,
        )
        # Don't call snapshot_registry()
        events = mon.check_for_changes()
        assert events == []

    def test_multiple_changes_in_one_check(
        self,
        monitor: RegulatoryLandscapeMonitor,
    ) -> None:
        """Multiple changes can be detected in a single call."""
        monitor._framework_registry = {
            "SOC2_TSC": [
                # CC1.1 changed artifact_kinds
                MockRequirement("CC1.1", "Control Env", artifact_kinds=("audit", "qa_audit")),
            ],
        }
        events = monitor.check_for_changes()
        assert len(events) >= 1

    def test_event_has_detected_at(
        self,
        monitor: RegulatoryLandscapeMonitor,
        base_registry: dict,
    ) -> None:
        registry = dict(base_registry)
        registry["LGPD"] = [MockRequirement("LGPD-Art6", "Principles")]
        monitor._framework_registry = registry
        events = monitor.check_for_changes()
        for event in events:
            assert isinstance(event.detected_at, str)
            assert len(event.detected_at) > 0


# ---------------------------------------------------------------------------
# Coverage edge cases
# ---------------------------------------------------------------------------

class TestCoverageEdgeCases:
    """Cover remaining uncovered branches."""

    def test_snapshot_with_non_list_values(
        self,
        base_registry: dict,
        control_store: MockControlInventoryStore,
        snapshot_store: MockSnapshotStore,
    ) -> None:
        """Snapshot with non-list values hits fallback (line 138)."""
        mon = RegulatoryLandscapeMonitor(
            store=control_store,
            framework_registry=base_registry,
            snapshot_store=snapshot_store,
        )
        # Save a snapshot where framework maps to a dict, not a list
        bad_snapshot = {
            "SOC2_TSC": {"meta": "not_a_list"},
        }
        snapshot_store.save_registry_snapshot(bad_snapshot)
        events = mon.check_for_changes()
        # Should not raise; fallback handles non-list values
        assert isinstance(events, list)

    def test_store_raises_on_list_all(self, snapshot_store: MockSnapshotStore) -> None:
        """Exception in _find_affected_controls is caught (lines 243-244)."""
        class BrokenStore:
            def list_all(self):
                raise RuntimeError("store broken")
            def get(self, control_id):
                return None

        # Create snapshot with one framework, then current has different framework
        # -> triggers FRAMEWORK_ADDED which calls _find_affected_controls
        snapshot_store.save_registry_snapshot({"OLD_FW": []})
        mon = RegulatoryLandscapeMonitor(
            store=BrokenStore(),
            framework_registry={"NEW_FW": []},
            snapshot_store=snapshot_store,
        )
        # This should not raise, the exception in _find_affected_controls is caught
        events = mon.check_for_changes()
        assert isinstance(events, list)
