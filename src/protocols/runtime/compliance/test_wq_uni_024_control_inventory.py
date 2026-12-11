"""
Tests for Control Inventory Auto-Update — WQ-UNI-024.

Covers:
  - ControlEntry creation and serialisation round-trip
  - ControlInventoryStore CRUD (add_control, get_control, list_by_framework,
    mark_needs_review, list_all)
  - ControlNotFoundError is raised for unknown control_ids
  - ControlInventoryUpdater.on_framework_update (patch / minor / major /
    deprecated change types)
  - ControlInventoryUpdater.auto_update_inventory (update existing, create new,
    mixed batch, needs_review counting)
  - UpdateReport fields are correct
"""

# WQ-UNI-024

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.control_inventory import (
    ControlEntry,
    ControlInventoryStore,
    ControlInventoryUpdater,
    ControlNotFoundError,
    ControlStatus,
    UpdateReport,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

FIXED_TS = "2026-04-14T00:00:00+00:00"


def _entry(
    control_id: str = "CTRL-001",
    name: str = "Access Control",
    framework_refs: list[str] | None = None,
    version: str = "1.0.0",
    status: ControlStatus = ControlStatus.active,
) -> ControlEntry:
    return ControlEntry(
        control_id=control_id,
        name=name,
        framework_refs=framework_refs or ["FW-GDPR"],
        last_updated=FIXED_TS,
        version=version,
        status=status,
    )


@pytest.fixture()
def store(tmp_path):
    return ControlInventoryStore(data_path=tmp_path / "inventory.json")


@pytest.fixture()
def updater(store):
    return ControlInventoryUpdater(store=store)


# ---------------------------------------------------------------------------
# ControlEntry
# ---------------------------------------------------------------------------


class TestControlEntry:
    def test_frozen(self):
        entry = _entry()
        with pytest.raises((AttributeError, TypeError)):
            entry.name = "changed"  # type: ignore[misc]

    def test_round_trip(self):
        entry = _entry()
        restored = ControlEntry.from_dict(entry.to_dict())
        assert restored == entry

    def test_status_enum_preserved(self):
        entry = _entry(status=ControlStatus.needs_review)
        assert entry.to_dict()["status"] == "needs_review"
        restored = ControlEntry.from_dict(entry.to_dict())
        assert restored.status is ControlStatus.needs_review


# ---------------------------------------------------------------------------
# ControlInventoryStore
# ---------------------------------------------------------------------------


class TestControlInventoryStore:
    def test_add_and_get(self, store):
        entry = _entry()
        store.add_control(entry)
        fetched = store.get_control(entry.control_id)
        assert fetched == entry

    def test_get_missing_raises(self, store):
        with pytest.raises(ControlNotFoundError):
            store.get_control("CTRL-MISSING")

    def test_overwrite(self, store):
        entry = _entry(version="1.0.0")
        store.add_control(entry)
        updated = _entry(version="2.0.0")
        store.add_control(updated)
        assert store.get_control(entry.control_id).version == "2.0.0"

    def test_list_by_framework_returns_linked(self, store):
        store.add_control(_entry("CTRL-001", framework_refs=["FW-GDPR"]))
        store.add_control(_entry("CTRL-002", framework_refs=["FW-HIPAA"]))
        store.add_control(_entry("CTRL-003", framework_refs=["FW-GDPR", "FW-HIPAA"]))
        gdpr = store.list_by_framework("FW-GDPR")
        assert {e.control_id for e in gdpr} == {"CTRL-001", "CTRL-003"}

    def test_list_by_framework_empty(self, store):
        store.add_control(_entry())
        assert store.list_by_framework("FW-UNKNOWN") == []

    def test_list_by_framework_sorted(self, store):
        for cid in ["CTRL-003", "CTRL-001", "CTRL-002"]:
            store.add_control(_entry(cid, framework_refs=["FW-GDPR"]))
        ids = [e.control_id for e in store.list_by_framework("FW-GDPR")]
        assert ids == sorted(ids)

    def test_mark_needs_review(self, store):
        store.add_control(_entry())
        updated = store.mark_needs_review("CTRL-001")
        assert updated.status == ControlStatus.needs_review

    def test_mark_needs_review_missing_raises(self, store):
        with pytest.raises(ControlNotFoundError):
            store.mark_needs_review("CTRL-MISSING")

    def test_mark_needs_review_updates_timestamp(self, store):
        store.add_control(_entry())
        updated = store.mark_needs_review("CTRL-001")
        # timestamp should differ from the fixture's fixed value
        assert updated.last_updated != FIXED_TS

    def test_list_all_sorted(self, store):
        for cid in ["CTRL-C", "CTRL-A", "CTRL-B"]:
            store.add_control(_entry(cid))
        ids = [e.control_id for e in store.list_all()]
        assert ids == sorted(ids)

    def test_persistence(self, tmp_path):
        path = tmp_path / "inv.json"
        store1 = ControlInventoryStore(data_path=path)
        store1.add_control(_entry("CTRL-001"))
        store2 = ControlInventoryStore(data_path=path)
        assert store2.get_control("CTRL-001").name == "Access Control"


# ---------------------------------------------------------------------------
# ControlInventoryUpdater.on_framework_update
# ---------------------------------------------------------------------------


class TestOnFrameworkUpdate:
    def _populate(self, store):
        store.add_control(_entry("CTRL-001", framework_refs=["FW-A"]))
        store.add_control(_entry("CTRL-002", framework_refs=["FW-A"]))
        store.add_control(_entry("CTRL-003", framework_refs=["FW-B"]))

    def test_patch_returns_empty(self, store, updater):
        self._populate(store)
        flagged = updater.on_framework_update("FW-A", "patch")
        assert flagged == []

    def test_minor_flags_linked_controls(self, store, updater):
        self._populate(store)
        flagged = updater.on_framework_update("FW-A", "minor")
        assert set(flagged) == {"CTRL-001", "CTRL-002"}
        for cid in flagged:
            assert store.get_control(cid).status == ControlStatus.needs_review

    def test_major_flags_linked_controls(self, store, updater):
        self._populate(store)
        flagged = updater.on_framework_update("FW-A", "major")
        assert set(flagged) == {"CTRL-001", "CTRL-002"}

    def test_deprecated_flags_linked_controls(self, store, updater):
        self._populate(store)
        flagged = updater.on_framework_update("FW-A", "deprecated")
        assert set(flagged) == {"CTRL-001", "CTRL-002"}

    def test_unrelated_framework_returns_empty(self, store, updater):
        self._populate(store)
        flagged = updater.on_framework_update("FW-C", "major")
        assert flagged == []

    def test_deprecated_controls_not_flagged(self, store, updater):
        store.add_control(_entry("CTRL-001", framework_refs=["FW-A"],
                                 status=ControlStatus.deprecated))
        flagged = updater.on_framework_update("FW-A", "major")
        assert flagged == []


# ---------------------------------------------------------------------------
# ControlInventoryUpdater.auto_update_inventory
# ---------------------------------------------------------------------------


class TestAutoUpdateInventory:
    def test_create_new_control(self, store, updater):
        report = updater.auto_update_inventory(
            "FW-GDPR",
            {"CTRL-NEW": {"name": "New Control", "version": "1.0.0"}},
        )
        assert report.updated_count == 1
        entry = store.get_control("CTRL-NEW")
        assert entry.name == "New Control"
        assert entry.status == ControlStatus.active
        assert "FW-GDPR" in entry.framework_refs

    def test_update_existing_control(self, store, updater):
        store.add_control(_entry("CTRL-001", version="1.0.0"))
        report = updater.auto_update_inventory(
            "FW-GDPR",
            {"CTRL-001": {"version": "2.0.0"}},
        )
        assert report.updated_count == 1
        assert store.get_control("CTRL-001").version == "2.0.0"

    def test_update_log_contains_entries(self, store, updater):
        store.add_control(_entry("CTRL-001"))
        report = updater.auto_update_inventory(
            "FW-GDPR",
            {"CTRL-001": {"version": "2.0.0"}, "CTRL-NEW": {}},
        )
        assert len(report.update_log) == 2
        assert any("CTRL-001" in line for line in report.update_log)
        assert any("CTRL-NEW" in line for line in report.update_log)

    def test_needs_review_count(self, store, updater):
        store.add_control(_entry("CTRL-001"))
        report = updater.auto_update_inventory(
            "FW-GDPR",
            {
                "CTRL-001": {"status": "needs_review"},
                "CTRL-002": {"status": "active"},
            },
        )
        assert report.needs_review_count == 1

    def test_empty_batch_returns_zero_report(self, store, updater):
        report = updater.auto_update_inventory("FW-GDPR", {})
        assert isinstance(report, UpdateReport)
        assert report.updated_count == 0
        assert report.needs_review_count == 0
        assert report.update_log == []

    def test_new_control_defaults_framework_ref(self, store, updater):
        updater.auto_update_inventory("FW-ISO", {"CTRL-X": {}})
        entry = store.get_control("CTRL-X")
        assert "FW-ISO" in entry.framework_refs

    def test_update_report_is_frozen(self, store, updater):
        report = updater.auto_update_inventory("FW-GDPR", {})
        with pytest.raises((AttributeError, TypeError)):
            report.updated_count = 99  # type: ignore[misc]
