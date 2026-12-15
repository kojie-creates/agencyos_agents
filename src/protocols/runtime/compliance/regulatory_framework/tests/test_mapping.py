# WQ-UNI-3545
"""Tests for MappingEngine — create, update, history, bump, filtering."""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.regulatory_framework.mapping import MappingEngine
from src.protocols.runtime.compliance.regulatory_framework.schema import (
    ControlMapping,
    MappingType,
    StalenessStatus,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mk_mapping(
    mapping_id: str = "MAP_1",
    framework_id: str = "FW",
    version_id: str = "V1",
    control_id: str = "C1",
    internal_rule_id: str = "rule_x",
    *,
    mapping_type: MappingType = MappingType.DIRECT,
    staleness: StalenessStatus = StalenessStatus.CURRENT,
    rationale: str = "test",
) -> ControlMapping:
    return ControlMapping(
        mapping_id=mapping_id,
        framework_id=framework_id,
        version_id=version_id,
        control_id=control_id,
        internal_rule_id=internal_rule_id,
        mapping_type=mapping_type,
        rationale=rationale,
        mapped_by="human:kojie",
        staleness=staleness,
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
    )


# ---------------------------------------------------------------------------
# Create and Get tests
# ---------------------------------------------------------------------------


class TestCreateMapping:
    def test_create_and_get(self):
        engine = MappingEngine()
        m = _mk_mapping()
        result = engine.create_mapping(m)
        assert result == m
        assert engine.get_mapping("MAP_1") == m

    def test_duplicate_mapping_id_raises(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("MAP_1"))
        with pytest.raises(ValueError, match="already exists"):
            engine.create_mapping(_mk_mapping("MAP_1"))

    def test_get_missing_raises(self):
        engine = MappingEngine()
        with pytest.raises(KeyError, match="not found"):
            engine.get_mapping("NONEXISTENT")


# ---------------------------------------------------------------------------
# Query tests
# ---------------------------------------------------------------------------


class TestQueryMappings:
    def test_get_mappings_for_framework_all_versions(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", version_id="V1"))
        engine.create_mapping(_mk_mapping("M2", version_id="V2"))
        results = engine.get_mappings_for_framework("FW")
        assert len(results) == 2

    def test_get_mappings_for_framework_scoped_to_version(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", version_id="V1"))
        engine.create_mapping(_mk_mapping("M2", version_id="V2"))
        results = engine.get_mappings_for_framework("FW", version_id="V1")
        assert len(results) == 1
        assert results[0].mapping_id == "M1"

    def test_get_mappings_for_framework_empty(self):
        engine = MappingEngine()
        assert engine.get_mappings_for_framework("NONEXISTENT") == ()

    def test_get_mappings_for_rule(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", internal_rule_id="rule_a"))
        engine.create_mapping(_mk_mapping("M2", internal_rule_id="rule_b"))
        engine.create_mapping(_mk_mapping("M3", internal_rule_id="rule_a"))
        results = engine.get_mappings_for_rule("rule_a")
        assert len(results) == 2

    def test_get_mappings_for_rule_empty(self):
        engine = MappingEngine()
        assert engine.get_mappings_for_rule("nonexistent") == ()

    def test_list_mappings_filtered_staleness(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", staleness=StalenessStatus.CURRENT))
        engine.create_mapping(_mk_mapping("M2", staleness=StalenessStatus.STALE))
        results = engine.list_mappings(staleness=StalenessStatus.STALE)
        assert len(results) == 1
        assert results[0].mapping_id == "M2"

    def test_list_mappings_filtered_type(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", mapping_type=MappingType.DIRECT))
        engine.create_mapping(_mk_mapping("M2", mapping_type=MappingType.PARTIAL))
        results = engine.list_mappings(mapping_type=MappingType.PARTIAL)
        assert len(results) == 1
        assert results[0].mapping_id == "M2"

    def test_list_mappings_all(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1"))
        engine.create_mapping(_mk_mapping("M2"))
        assert len(engine.list_mappings()) == 2

    def test_list_mappings_empty(self):
        engine = MappingEngine()
        assert engine.list_mappings() == ()


# ---------------------------------------------------------------------------
# Update tests
# ---------------------------------------------------------------------------


class TestUpdateMapping:
    def test_update_internal_rule_id(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", internal_rule_id="old_rule"))
        updated = engine.update_mapping(
            "M1", new_internal_rule_id="new_rule", changed_by="tester"
        )
        assert updated.internal_rule_id == "new_rule"
        # Other fields unchanged
        assert updated.mapping_type == MappingType.DIRECT
        assert updated.rationale == "test"

    def test_update_mapping_type(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1"))
        updated = engine.update_mapping(
            "M1", new_mapping_type=MappingType.PARTIAL, changed_by="tester"
        )
        assert updated.mapping_type == MappingType.PARTIAL

    def test_update_rationale(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", rationale="old"))
        updated = engine.update_mapping(
            "M1", new_rationale="new rationale", changed_by="tester"
        )
        assert updated.rationale == "new rationale"

    def test_update_creates_history(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1"))
        engine.update_mapping(
            "M1", new_internal_rule_id="r2", changed_by="tester"
        )
        history = engine.get_mapping_history("M1")
        assert len(history) == 1
        assert history[0].version_number == 1
        assert history[0].changed_by == "tester"
        assert "rule_x" in history[0].change_description
        # previous_snapshot contains the old mapping
        snap = history[0].previous_snapshot
        assert snap["internal_rule_id"] == "rule_x"

    def test_update_multiple_times_grows_history(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1"))
        engine.update_mapping(
            "M1", new_internal_rule_id="r2", changed_by="t1"
        )
        engine.update_mapping(
            "M1", new_internal_rule_id="r3", changed_by="t2"
        )
        engine.update_mapping(
            "M1", new_mapping_type=MappingType.REFERENCE, changed_by="t3"
        )
        history = engine.get_mapping_history("M1")
        assert len(history) == 3
        assert history[0].version_number == 1
        assert history[1].version_number == 2
        assert history[2].version_number == 3
        # Each snapshots the prior state
        assert history[0].previous_snapshot["internal_rule_id"] == "rule_x"
        assert history[1].previous_snapshot["internal_rule_id"] == "r2"
        assert history[2].previous_snapshot["internal_rule_id"] == "r3"

    def test_update_no_changes(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1"))
        updated = engine.update_mapping("M1", changed_by="tester")
        # No field changes — mapping returned as-is with updated_at changed
        assert updated.internal_rule_id == "rule_x"
        history = engine.get_mapping_history("M1")
        assert len(history) == 1
        assert history[0].change_description == "no changes"

    def test_update_missing_raises(self):
        engine = MappingEngine()
        with pytest.raises(KeyError, match="not found"):
            engine.update_mapping("NONEXISTENT", changed_by="tester")

    def test_get_mapping_history_empty_for_new_mapping(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1"))
        assert engine.get_mapping_history("M1") == ()

    def test_get_mapping_history_missing(self):
        engine = MappingEngine()
        assert engine.get_mapping_history("NONEXISTENT") == ()


# ---------------------------------------------------------------------------
# Bump version tests
# ---------------------------------------------------------------------------


class TestBumpMapping:
    def test_bump_to_new_version(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", version_id="V1"))
        updated = engine.bump_mapping_to_latest_version("M1", "V2")
        assert updated.version_id == "V2"
        assert updated.staleness == StalenessStatus.CURRENT
        # History created
        history = engine.get_mapping_history("M1")
        assert len(history) == 1
        assert "V1" in history[0].change_description
        assert "V2" in history[0].change_description

    def test_bump_to_same_version_is_noop(self):
        engine = MappingEngine()
        engine.create_mapping(_mk_mapping("M1", version_id="V1"))
        updated = engine.bump_mapping_to_latest_version("M1", "V1")
        assert updated.version_id == "V1"
        assert engine.get_mapping_history("M1") == ()

    def test_bump_missing_raises(self):
        engine = MappingEngine()
        with pytest.raises(KeyError, match="not found"):
            engine.bump_mapping_to_latest_version("NONEXISTENT", "V2")
