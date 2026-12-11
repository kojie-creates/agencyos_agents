# WQ-UNI-3545
"""Tests for schema.py — dataclass construction, immutability, to_dict() round-trip."""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.regulatory_framework.schema import (
    Control,
    ControlCategory,
    ControlMapping,
    FrameworkDefinition,
    FrameworkVersion,
    IngestionReport,
    MappingType,
    MappingVersion,
    StalenessReport,
    StalenessStatus,
    VersionDiff,
)


# ---------------------------------------------------------------------------
# Enum tests
# ---------------------------------------------------------------------------


class TestControlCategory:
    def test_all_values_present(self):
        assert len(ControlCategory) == 11
        assert ControlCategory.PROHIBITED_PRACTICE.value == "prohibited_practice"
        assert ControlCategory.RISK_MANAGEMENT.value == "risk_management"

    def test_from_string(self):
        assert ControlCategory("prohibited_practice") == ControlCategory.PROHIBITED_PRACTICE
        assert ControlCategory("other") == ControlCategory.OTHER

    def test_invalid_category_raises(self):
        with pytest.raises(ValueError):
            ControlCategory("nonexistent")


class TestMappingType:
    def test_all_values_present(self):
        assert len(MappingType) == 4
        assert MappingType.DIRECT.value == "direct"
        assert MappingType.NOT_MAPPED.value == "not_mapped"

    def test_from_string(self):
        assert MappingType("direct") == MappingType.DIRECT


class TestStalenessStatus:
    def test_all_values_present(self):
        assert len(StalenessStatus) == 4
        assert StalenessStatus.CURRENT.value == "current"
        assert StalenessStatus.SUPERSEDED.value == "superseded"


# ---------------------------------------------------------------------------
# FrameworkDefinition tests
# ---------------------------------------------------------------------------


class TestFrameworkDefinition:
    def test_construction_and_fields(self):
        fw = FrameworkDefinition(
            framework_id="EU_AI_ACT",
            name="EU AI Act",
            jurisdiction="EU",
            authority="European Commission",
            description="Risk-based regulation of AI",
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        assert fw.framework_id == "EU_AI_ACT"
        assert fw.jurisdiction == "EU"

    def test_immutability(self):
        fw = FrameworkDefinition(
            framework_id="TEST",
            name="Test",
            jurisdiction="XX",
            authority="Test Authority",
            description="desc",
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        with pytest.raises(Exception):
            fw.name = "changed"  # type: ignore[misc]

    def test_to_dict(self):
        fw = FrameworkDefinition(
            framework_id="GDPR",
            name="GDPR",
            jurisdiction="EU",
            authority="European Commission",
            description="Data protection",
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        d = fw.to_dict()
        assert d["framework_id"] == "GDPR"
        assert d["jurisdiction"] == "EU"

    def test_to_dict_round_trip(self):
        fw = FrameworkDefinition(
            framework_id="NIST_AI_RMF",
            name="NIST AI RMF",
            jurisdiction="US",
            authority="NIST",
            description="AI risk management framework",
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        d = fw.to_dict()
        fw2 = FrameworkDefinition(**d)
        assert fw == fw2


# ---------------------------------------------------------------------------
# Control tests
# ---------------------------------------------------------------------------


class TestControl:
    def test_construction(self):
        ctrl = Control(
            control_id="EU_AI_ACT_v2024_Art5",
            framework_id="EU_AI_ACT",
            version_id="EU_AI_ACT_v2024",
            control_ref="Article 5",
            title="Prohibited AI Practices",
            description="Certain AI practices are prohibited",
            category=ControlCategory.PROHIBITED_PRACTICE,
        )
        assert ctrl.control_id == "EU_AI_ACT_v2024_Art5"
        assert ctrl.category == ControlCategory.PROHIBITED_PRACTICE

    def test_immutability(self):
        ctrl = Control(
            control_id="X",
            framework_id="F",
            version_id="V",
            control_ref="ref",
            title="title",
            description="desc",
            category=ControlCategory.OTHER,
        )
        with pytest.raises(Exception):
            ctrl.title = "new"  # type: ignore[misc]

    def test_to_dict(self):
        ctrl = Control(
            control_id="X",
            framework_id="F",
            version_id="V",
            control_ref="ref",
            title="title",
            description="desc",
            category=ControlCategory.OTHER,
        )
        d = ctrl.to_dict()
        assert d["control_id"] == "X"
        assert d["category"] == "other"

    def test_to_dict_round_trip(self):
        ctrl = Control(
            control_id="EU_AI_ACT_v2024_Art5",
            framework_id="EU_AI_ACT",
            version_id="EU_AI_ACT_v2024",
            control_ref="Article 5",
            title="Prohibited AI Practices",
            description="desc",
            category=ControlCategory.PROHIBITED_PRACTICE,
        )
        d = ctrl.to_dict()
        d["category"] = ControlCategory(d["category"])
        ctrl2 = Control(**d)
        assert ctrl == ctrl2


# ---------------------------------------------------------------------------
# FrameworkVersion tests
# ---------------------------------------------------------------------------


class TestFrameworkVersion:
    def _mk_ctrl(self, cid: str) -> Control:
        return Control(
            control_id=cid,
            framework_id="F",
            version_id="V",
            control_ref="ref",
            title="title",
            description="desc",
            category=ControlCategory.OTHER,
        )

    def test_construction(self):
        ctrl = self._mk_ctrl("C1")
        ver = FrameworkVersion(
            version_id="V1",
            framework_id="F",
            version_label="v1.0",
            published_date="2024-01-01T00:00:00Z",
            effective_date="2024-06-01T00:00:00Z",
            controls=(ctrl,),
            change_summary="Initial",
            source_ref="https://example.com",
            is_latest=True,
            ingested_at="2024-01-01T00:00:00Z",
        )
        assert ver.version_id == "V1"
        assert len(ver.controls) == 1
        assert ver.is_latest is True

    def test_immutability(self):
        ver = FrameworkVersion(
            version_id="V1",
            framework_id="F",
            version_label="v1",
            published_date="2024-01-01T00:00:00Z",
            effective_date="2024-01-01T00:00:00Z",
            controls=(),
            change_summary="",
            source_ref="",
            is_latest=True,
            ingested_at="2024-01-01T00:00:00Z",
        )
        with pytest.raises(Exception):
            ver.is_latest = False  # type: ignore[misc]

    def test_to_dict_includes_controls(self):
        ctrl = self._mk_ctrl("C1")
        ver = FrameworkVersion(
            version_id="V1",
            framework_id="F",
            version_label="v1",
            published_date="2024-01-01T00:00:00Z",
            effective_date="2024-01-01T00:00:00Z",
            controls=(ctrl,),
            change_summary="",
            source_ref="",
            is_latest=True,
            ingested_at="2024-01-01T00:00:00Z",
        )
        d = ver.to_dict()
        assert len(d["controls"]) == 1
        assert d["controls"][0]["control_id"] == "C1"


# ---------------------------------------------------------------------------
# ControlMapping tests
# ---------------------------------------------------------------------------


class TestControlMapping:
    def test_construction(self):
        m = ControlMapping(
            mapping_id="MAP_1",
            framework_id="F",
            version_id="V1",
            control_id="C1",
            internal_rule_id="rule_x",
            mapping_type=MappingType.DIRECT,
            rationale="Direct mapping",
            mapped_by="human:kojie",
            staleness=StalenessStatus.CURRENT,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        assert m.mapping_id == "MAP_1"
        assert m.mapping_type == MappingType.DIRECT

    def test_immutability(self):
        m = ControlMapping(
            mapping_id="MAP_1",
            framework_id="F",
            version_id="V1",
            control_id="C1",
            internal_rule_id="rule_x",
            mapping_type=MappingType.DIRECT,
            rationale="",
            mapped_by="cli",
            staleness=StalenessStatus.CURRENT,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        with pytest.raises(Exception):
            m.rationale = "new"  # type: ignore[misc]

    def test_to_dict(self):
        m = ControlMapping(
            mapping_id="MAP_1",
            framework_id="F",
            version_id="V1",
            control_id="C1",
            internal_rule_id="rule_x",
            mapping_type=MappingType.REFERENCE,
            rationale="ref",
            mapped_by="cli",
            staleness=StalenessStatus.CURRENT,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        d = m.to_dict()
        assert d["mapping_type"] == "reference"
        assert d["staleness"] == "current"


# ---------------------------------------------------------------------------
# MappingVersion tests
# ---------------------------------------------------------------------------


class TestMappingVersion:
    def test_construction(self):
        mv = MappingVersion(
            mapping_version_id="MV_1",
            mapping_id="MAP_1",
            version_number=1,
            change_description="initial",
            previous_snapshot={"mapping_id": "MAP_1"},
            changed_by="human:kojie",
            changed_at="2024-01-01T00:00:00Z",
        )
        assert mv.version_number == 1
        assert mv.previous_snapshot["mapping_id"] == "MAP_1"

    def test_immutability(self):
        mv = MappingVersion(
            mapping_version_id="MV_1",
            mapping_id="MAP_1",
            version_number=1,
            change_description="",
            previous_snapshot={},
            changed_by="cli",
            changed_at="2024-01-01T00:00:00Z",
        )
        with pytest.raises(Exception):
            mv.version_number = 2  # type: ignore[misc]

    def test_to_dict(self):
        mv = MappingVersion(
            mapping_version_id="MV_1",
            mapping_id="MAP_1",
            version_number=3,
            change_description="updated",
            previous_snapshot={"key": "value"},
            changed_by="cli",
            changed_at="2024-01-01T00:00:00Z",
        )
        d = mv.to_dict()
        assert d["version_number"] == 3
        assert d["previous_snapshot"] == {"key": "value"}


# ---------------------------------------------------------------------------
# StalenessReport tests
# ---------------------------------------------------------------------------


class TestStalenessReport:
    def test_construction(self):
        sr = StalenessReport(
            report_id="R1",
            generated_at="2024-01-01T00:00:00Z",
            framework_id=None,
            total_mappings=10,
            stale_count=2,
            under_review_count=1,
            superseded_count=0,
            stale_mappings=(),
        )
        assert sr.total_mappings == 10
        assert sr.stale_count == 2

    def test_to_dict_with_mappings(self):
        m = ControlMapping(
            mapping_id="MAP_1",
            framework_id="F",
            version_id="V1",
            control_id="C1",
            internal_rule_id="rule_x",
            mapping_type=MappingType.DIRECT,
            rationale="",
            mapped_by="cli",
            staleness=StalenessStatus.STALE,
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
        )
        sr = StalenessReport(
            report_id="R1",
            generated_at="2024-01-01T00:00:00Z",
            framework_id="F",
            total_mappings=1,
            stale_count=1,
            under_review_count=0,
            superseded_count=0,
            stale_mappings=(m,),
        )
        d = sr.to_dict()
        assert len(d["stale_mappings"]) == 1
        assert d["stale_mappings"][0]["staleness"] == "stale"


# ---------------------------------------------------------------------------
# VersionDiff tests
# ---------------------------------------------------------------------------


class TestVersionDiff:
    def _mk_ctrl(self, cid: str) -> Control:
        return Control(
            control_id=cid,
            framework_id="F",
            version_id="V",
            control_ref="ref",
            title="title",
            description="desc",
            category=ControlCategory.OTHER,
        )

    def test_construction(self):
        c1 = self._mk_ctrl("C1")
        vd = VersionDiff(
            framework_id="F",
            version_id_a="V1",
            version_id_b="V2",
            controls_added=(c1,),
            controls_removed=(),
            controls_modified=(),
            summary="1 control added",
        )
        assert len(vd.controls_added) == 1
        assert vd.summary == "1 control added"

    def test_to_dict(self):
        c1 = self._mk_ctrl("C1")
        vd = VersionDiff(
            framework_id="F",
            version_id_a="V1",
            version_id_b="V2",
            controls_added=(c1,),
            controls_removed=(),
            controls_modified=(),
            summary="added 1",
        )
        d = vd.to_dict()
        assert len(d["controls_added"]) == 1
        assert d["version_id_a"] == "V1"


# ---------------------------------------------------------------------------
# IngestionReport tests
# ---------------------------------------------------------------------------


class TestIngestionReport:
    def test_construction_without_diff(self):
        r = IngestionReport(
            report_id="R1",
            generated_at="2024-01-01T00:00:00Z",
            framework_id="F",
            version_id="V1",
            controls_ingested=5,
            is_new_framework=True,
            is_new_version=False,
            prior_version_id=None,
            diff_from_prior=None,
        )
        assert r.is_new_framework is True
        assert r.diff_from_prior is None

    def test_to_dict_none_diff(self):
        r = IngestionReport(
            report_id="R1",
            generated_at="2024-01-01T00:00:00Z",
            framework_id="F",
            version_id="V1",
            controls_ingested=5,
            is_new_framework=True,
            is_new_version=False,
            prior_version_id=None,
            diff_from_prior=None,
        )
        d = r.to_dict()
        assert d["diff_from_prior"] is None

    def test_to_dict_with_diff(self):
        c = Control(
            control_id="C1",
            framework_id="F",
            version_id="V1",
            control_ref="ref",
            title="title",
            description="desc",
            category=ControlCategory.OTHER,
        )
        vd = VersionDiff(
            framework_id="F",
            version_id_a="V0",
            version_id_b="V1",
            controls_added=(c,),
            controls_removed=(),
            controls_modified=(),
            summary="added",
        )
        r = IngestionReport(
            report_id="R1",
            generated_at="2024-01-01T00:00:00Z",
            framework_id="F",
            version_id="V1",
            controls_ingested=1,
            is_new_framework=False,
            is_new_version=True,
            prior_version_id="V0",
            diff_from_prior=vd,
        )
        d = r.to_dict()
        assert d["diff_from_prior"] is not None
        assert d["diff_from_prior"]["summary"] == "added"
