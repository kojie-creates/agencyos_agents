"""
Tests for MOCK-BR-001 extensions to ControlEntry and ControlInventoryStore.

Validates:
  - New ControlEntry fields (framework_mappings, gap_score, excluded,
    exclusion_rationale) with defaults
  - to_dict / from_dict round-trip with new fields
  - effective_framework_mappings() fallback behaviour
  - generate_ai_cbom() output format and manual_overrides flagging
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.control_inventory import (
    ControlEntry,
    ControlInventoryStore,
    ControlStatus,
)


class TestControlEntryNewFields:
    """ControlEntry MOCK-BR-001 field behaviour."""

    def test_new_fields_default_to_none_or_false(self):
        """New fields have sensible defaults for backward compatibility."""
        entry = ControlEntry(
            control_id="CTRL-001",
            name="Access Control",
            framework_refs=["SOC2_TSC"],
            last_updated="2026-01-01T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
        )
        assert entry.framework_mappings == ()
        assert entry.gap_score is None
        assert entry.excluded is False
        assert entry.exclusion_rationale is None

    def test_new_fields_explicit_values(self):
        """New fields can be set explicitly."""
        entry = ControlEntry(
            control_id="CTRL-002",
            name="Encryption Policy",
            framework_refs=["SOC2_TSC", "HIPAA"],
            last_updated="2026-01-01T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
            framework_mappings=("SOC2_TSC", "HIPAA", "LGPD"),
            gap_score=0.3,
            excluded=True,
            exclusion_rationale="Out of scope for MVP",
        )
        assert entry.framework_mappings == ("SOC2_TSC", "HIPAA", "LGPD")
        assert entry.gap_score == 0.3
        assert entry.excluded is True
        assert entry.exclusion_rationale == "Out of scope for MVP"

    def test_to_dict_includes_new_fields(self):
        """to_dict() serialises new fields as JSON-safe types."""
        entry = ControlEntry(
            control_id="CTRL-003",
            name="Logging Policy",
            framework_refs=["SOC2_TSC"],
            last_updated="2026-01-01T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
            framework_mappings=("SOC2_TSC",),
            gap_score=0.0,
            excluded=False,
        )
        d = entry.to_dict()
        assert d["framework_mappings"] == ["SOC2_TSC"]
        assert d["gap_score"] == 0.0
        assert d["excluded"] is False
        assert d["exclusion_rationale"] is None

    def test_from_dict_backward_compatible(self):
        """from_dict() handles legacy data without new fields."""
        raw = {
            "control_id": "CTRL-004",
            "name": "Old Control",
            "framework_refs": ["HIPAA"],
            "last_updated": "2026-01-01T00:00:00Z",
            "version": "1.0.0",
            "status": "active",
        }
        entry = ControlEntry.from_dict(raw)
        assert entry.framework_mappings == ()
        assert entry.gap_score is None
        assert entry.excluded is False
        assert entry.exclusion_rationale is None

    def test_from_dict_with_new_fields(self):
        """from_dict() loads new fields when present."""
        raw = {
            "control_id": "CTRL-005",
            "name": "New Control",
            "framework_refs": ["SOC2_TSC"],
            "last_updated": "2026-01-01T00:00:00Z",
            "version": "1.0.0",
            "status": "active",
            "framework_mappings": ["SOC2_TSC", "LGPD"],
            "gap_score": 0.5,
            "excluded": True,
            "exclusion_rationale": "Deferred",
        }
        entry = ControlEntry.from_dict(raw)
        assert entry.framework_mappings == ("SOC2_TSC", "LGPD")
        assert entry.gap_score == 0.5
        assert entry.excluded is True
        assert entry.exclusion_rationale == "Deferred"

    def test_to_dict_round_trip(self):
        """to_dict() -> from_dict() preserves all fields."""
        original = ControlEntry(
            control_id="CTRL-006",
            name="Full Control",
            framework_refs=["SOC2_TSC", "HIPAA", "LGPD"],
            last_updated="2026-01-01T00:00:00Z",
            version="2.0.0",
            status=ControlStatus.needs_review,
            framework_mappings=("SOC2_TSC", "HIPAA"),
            gap_score=0.8,
            excluded=True,
            exclusion_rationale="Pending review",
        )
        restored = ControlEntry.from_dict(original.to_dict())
        assert restored == original

    def test_effective_framework_mappings_uses_explicit(self):
        """effective_framework_mappings() returns framework_mappings when set."""
        entry = ControlEntry(
            control_id="CTRL-007",
            name="Mapped Control",
            framework_refs=["SOC2_TSC"],
            last_updated="2026-01-01T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
            framework_mappings=("SOC2_TSC", "HIPAA", "LGPD"),
        )
        assert entry.effective_framework_mappings() == ["SOC2_TSC", "HIPAA", "LGPD"]

    def test_effective_framework_mappings_falls_back_to_refs(self):
        """effective_framework_mappings() falls back to framework_refs."""
        entry = ControlEntry(
            control_id="CTRL-008",
            name="Fallback Control",
            framework_refs=["SOC2_TSC", "HIPAA"],
            last_updated="2026-01-01T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
        )
        assert entry.effective_framework_mappings() == ["SOC2_TSC", "HIPAA"]

    def test_exclusion_rationale_required_when_excluded(self):
        """Excluded controls should have a rationale (policy, not enforcement)."""
        entry = ControlEntry(
            control_id="CTRL-009",
            name="Excluded Control",
            framework_refs=["LGPD"],
            last_updated="2026-01-01T00:00:00Z",
            version="1.0.0",
            status=ControlStatus.active,
            excluded=True,
            exclusion_rationale="Not applicable to EU deployment",
        )
        assert entry.excluded is True
        assert entry.exclusion_rationale is not None


class TestGenerateAICBOM:
    """ControlInventoryStore.generate_ai_cbom() behaviour."""

    @pytest.fixture
    def store(self, tmp_path: str) -> ControlInventoryStore:
        """A fresh store with sample controls."""
        p = tmp_path / "test_cbom.json"
        s = ControlInventoryStore(data_path=p)
        now = datetime.now(timezone.utc).isoformat()

        s.add_control(ControlEntry(
            control_id="CTRL-001",
            name="Access Control Policy",
            framework_refs=["SOC2_TSC", "HIPAA"],
            last_updated=now,
            version="1.0.0",
            status=ControlStatus.active,
            gap_score=0.0,
        ))
        s.add_control(ControlEntry(
            control_id="CTRL-002",
            name="Encryption Standard",
            framework_refs=["SOC2_TSC"],
            last_updated=now,
            version="1.0.0",
            status=ControlStatus.active,
            gap_score=0.2,
        ))
        s.add_control(ControlEntry(
            control_id="CTRL-003",
            name="Retention Policy",
            framework_refs=["HIPAA", "LGPD"],
            last_updated=now,
            version="1.0.0",
            status=ControlStatus.needs_review,
            excluded=True,
            exclusion_rationale="Awaiting legal review",
        ))
        return s

    def test_returns_list_of_dicts(self, store: ControlInventoryStore):
        """generate_ai_cbom() returns a list."""
        result = store.generate_ai_cbom()
        assert isinstance(result, list)
        assert len(result) == 3

    def test_entry_contains_required_fields(self, store: ControlInventoryStore):
        """Each CBOM entry has the required fields."""
        result = store.generate_ai_cbom()
        for entry in result:
            assert "control_id" in entry
            assert "name" in entry
            assert "framework_mappings" in entry
            assert "status" in entry
            assert "last_updated" in entry

    def test_gap_score_present(self, store: ControlInventoryStore):
        """gap_score is included in each entry."""
        result = store.generate_ai_cbom()
        scores = {e["control_id"]: e["gap_score"] for e in result}
        assert scores["CTRL-001"] == 0.0
        assert scores["CTRL-002"] == 0.2
        assert scores["CTRL-003"] is None

    def test_excluded_flag_and_rationale(self, store: ControlInventoryStore):
        """Excluded controls have excluded=True and rationale."""
        result = store.generate_ai_cbom()
        ctrl3 = next(e for e in result if e["control_id"] == "CTRL-003")
        assert ctrl3["excluded"] is True
        assert ctrl3.get("exclusion_rationale") == "Awaiting legal review"

    def test_manual_overrides_flagged(self, store: ControlInventoryStore):
        """Fields set manually are flagged in manual_overrides."""
        result = store.generate_ai_cbom()
        # CTRL-001 has gap_score=0.0 (manual)
        ctrl1 = next(e for e in result if e["control_id"] == "CTRL-001")
        assert "manual_overrides" in ctrl1
        assert "gap_score" in ctrl1["manual_overrides"]

        # CTRL-003 has excluded and exclusion_rationale (manual)
        ctrl3 = next(e for e in result if e["control_id"] == "CTRL-003")
        assert "manual_overrides" in ctrl3
        assert "excluded" in ctrl3["manual_overrides"]
        assert "exclusion_rationale" in ctrl3["manual_overrides"]

    def test_empty_store(self, tmp_path: str):
        """generate_ai_cbom() returns empty list for empty store."""
        p = tmp_path / "empty.json"
        s = ControlInventoryStore(data_path=p)
        assert s.generate_ai_cbom() == []

    def test_framework_mappings_in_output(self, store: ControlInventoryStore):
        """framework_mappings is correctly populated in output."""
        result = store.generate_ai_cbom()
        ctrl1 = next(e for e in result if e["control_id"] == "CTRL-001")
        assert "SOC2_TSC" in ctrl1["framework_mappings"]
        assert "HIPAA" in ctrl1["framework_mappings"]

    def test_no_manual_overrides_when_defaults(self, tmp_path: str):
        """Controls with no manual overrides have no manual_overrides key."""
        p = tmp_path / "defaults.json"
        s = ControlInventoryStore(data_path=p)
        now = datetime.now(timezone.utc).isoformat()
        s.add_control(ControlEntry(
            control_id="CTRL-100",
            name="Default Control",
            framework_refs=["SOC2_TSC"],
            last_updated=now,
            version="1.0.0",
            status=ControlStatus.active,
        ))
        result = s.generate_ai_cbom()
        assert len(result) == 1
        assert "manual_overrides" not in result[0]
