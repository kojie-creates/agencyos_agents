# WQ-UNI-3545
"""Tests for StalenessDetector — check, flag, clear, stale mappings."""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.regulatory_framework.ingestion import IngestionEngine
from src.protocols.runtime.compliance.regulatory_framework.mapping import MappingEngine
from src.protocols.runtime.compliance.regulatory_framework.schema import (
    Control,
    ControlCategory,
    ControlMapping,
    FrameworkDefinition,
    FrameworkVersion,
    MappingType,
    StalenessStatus,
)
from src.protocols.runtime.compliance.regulatory_framework.staleness import StalenessDetector


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mk_fw(framework_id: str = "EU_AI_ACT") -> FrameworkDefinition:
    return FrameworkDefinition(
        framework_id=framework_id,
        name=f"{framework_id} Name",
        jurisdiction="EU",
        authority="Test Authority",
        description="Test framework",
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
    )


def _mk_ctrl(
    control_id: str,
    framework_id: str,
    version_id: str,
) -> Control:
    return Control(
        control_id=control_id,
        framework_id=framework_id,
        version_id=version_id,
        control_ref=f"ref-{control_id}",
        title=f"title-{control_id}",
        description="desc",
        category=ControlCategory.OTHER,
    )


def _mk_ver(
    version_id: str, framework_id: str, *control_ids: str
) -> FrameworkVersion:
    return FrameworkVersion(
        version_id=version_id,
        framework_id=framework_id,
        version_label=f"v-{version_id}",
        published_date="2024-01-01T00:00:00Z",
        effective_date="2024-06-01T00:00:00Z",
        controls=tuple(
            _mk_ctrl(cid, framework_id, version_id) for cid in control_ids
        ),
        change_summary="initial",
        source_ref="https://example.com",
        is_latest=True,
        ingested_at="2024-01-01T00:00:00Z",
    )


def _mk_mapping(
    mapping_id: str,
    framework_id: str,
    version_id: str,
    control_id: str,
) -> ControlMapping:
    return ControlMapping(
        mapping_id=mapping_id,
        framework_id=framework_id,
        version_id=version_id,
        control_id=control_id,
        internal_rule_id=f"rule_{mapping_id}",
        mapping_type=MappingType.DIRECT,
        rationale="test",
        mapped_by="human:tester",
        staleness=StalenessStatus.CURRENT,
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
    )


# ---------------------------------------------------------------------------
# check_staleness tests
# ---------------------------------------------------------------------------


class TestCheckStaleness:
    def test_all_current_when_no_new_version(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "EU_AI_ACT"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))

        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        report = detector.check_staleness()
        assert report.stale_count == 0
        assert report.total_mappings == 1
        assert len(report.stale_mappings) == 0

    def test_stale_when_new_version_ingested(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "EU_AI_ACT"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))
        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        # Ingest v2 — mapping still at v1
        ingestion.ingest_version(_mk_ver("V2", fw_id, "C1", "C2"))

        report = detector.check_staleness()
        assert report.stale_count == 1
        assert report.total_mappings == 1
        assert len(report.stale_mappings) == 1
        assert report.stale_mappings[0].mapping_id == "M1"

    def test_check_staleness_scoped_to_framework(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        # FW_A: v2 is latest, mapping at v1 → stale
        ingestion.register_framework(_mk_fw("FW_A"))
        ingestion.ingest_version(_mk_ver("V1", "FW_A", "C1"))
        mapping.create_mapping(_mk_mapping("M1", "FW_A", "V1", "C1"))
        ingestion.ingest_version(_mk_ver("V2", "FW_A", "C1", "C2"))

        # FW_B: matching versions → no stale
        ingestion.register_framework(
            FrameworkDefinition(
                framework_id="FW_B",
                name="B",
                jurisdiction="US",
                authority="A",
                description="d",
                created_at="t",
                updated_at="t",
            )
        )
        ingestion.ingest_version(_mk_ver("VB1", "FW_B", "C3"))
        mapping.create_mapping(_mk_mapping("M2", "FW_B", "VB1", "C3"))

        # Scoped to FW_A: should only see the stale one
        report = detector.check_staleness(framework_id="FW_A")
        assert report.total_mappings == 1
        assert report.stale_count == 1

        # Scoped to FW_B: no stale
        report_b = detector.check_staleness(framework_id="FW_B")
        assert report_b.stale_count == 0

    def test_no_frameworks_produces_empty_report(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)
        report = detector.check_staleness()
        assert report.total_mappings == 0
        assert report.stale_count == 0

    def test_no_versions_produces_empty_report(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)
        ingestion.register_framework(_mk_fw("FW"))
        # No versions ingested
        report = detector.check_staleness()
        assert report.total_mappings == 0

    def test_explicitly_stale_mapping_detected(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))

        # Create a mapping that is already STALE (e.g., from prior check)
        stale_mapping = ControlMapping(
            mapping_id="M1",
            framework_id=fw_id,
            version_id="V1",
            control_id="C1",
            internal_rule_id="rule_x",
            mapping_type=MappingType.DIRECT,
            rationale="",
            mapped_by="cli",
            staleness=StalenessStatus.STALE,
            created_at="t",
            updated_at="t",
        )
        mapping.create_mapping(stale_mapping)

        report = detector.check_staleness()
        assert report.stale_count == 1

    def test_under_review_mapping_detected(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))

        ur_mapping = ControlMapping(
            mapping_id="M1",
            framework_id=fw_id,
            version_id="V1",
            control_id="C1",
            internal_rule_id="rule_x",
            mapping_type=MappingType.DIRECT,
            rationale="",
            mapped_by="cli",
            staleness=StalenessStatus.UNDER_REVIEW,
            created_at="t",
            updated_at="t",
        )
        mapping.create_mapping(ur_mapping)

        report = detector.check_staleness()
        assert report.under_review_count == 1

    def test_superseded_mapping_detected(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))

        superseded_mapping = ControlMapping(
            mapping_id="M1",
            framework_id=fw_id,
            version_id="V1",
            control_id="C1",
            internal_rule_id="rule_x",
            mapping_type=MappingType.DIRECT,
            rationale="",
            mapped_by="cli",
            staleness=StalenessStatus.SUPERSEDED,
            created_at="t",
            updated_at="t",
        )
        mapping.create_mapping(superseded_mapping)

        report = detector.check_staleness()
        assert report.superseded_count == 1


# ---------------------------------------------------------------------------
# flag_mapping tests
# ---------------------------------------------------------------------------


class TestFlagMapping:
    def test_flag_current_to_stale(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))
        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        updated = detector.flag_mapping("M1", StalenessStatus.STALE)
        assert updated.staleness == StalenessStatus.STALE
        assert mapping.get_mapping("M1").staleness == StalenessStatus.STALE

    def test_flag_current_to_under_review(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))
        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        updated = detector.flag_mapping("M1", StalenessStatus.UNDER_REVIEW)
        assert updated.staleness == StalenessStatus.UNDER_REVIEW

    def test_flag_already_flagged_raises(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))
        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        detector.flag_mapping("M1", StalenessStatus.STALE)
        with pytest.raises(ValueError, match="already flagged"):
            detector.flag_mapping("M1", StalenessStatus.STALE)

    def test_flag_to_invalid_status_raises(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))
        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        with pytest.raises(ValueError, match="only accepts STALE or UNDER_REVIEW"):
            detector.flag_mapping("M1", StalenessStatus.CURRENT)

    def test_flag_missing_mapping_raises(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)
        with pytest.raises(KeyError, match="not found"):
            detector.flag_mapping("NONEXISTENT", StalenessStatus.STALE)


# ---------------------------------------------------------------------------
# clear_flag tests
# ---------------------------------------------------------------------------


class TestClearFlag:
    def test_clear_flag_resets_to_current(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))
        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        detector.flag_mapping("M1", StalenessStatus.STALE)
        cleared = detector.clear_flag("M1")
        assert cleared.staleness == StalenessStatus.CURRENT
        assert mapping.get_mapping("M1").staleness == StalenessStatus.CURRENT

    def test_clear_flag_on_already_current_is_idempotent(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))
        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        cleared = detector.clear_flag("M1")
        assert cleared.staleness == StalenessStatus.CURRENT


# ---------------------------------------------------------------------------
# get_stale_mappings tests
# ---------------------------------------------------------------------------


class TestGetStaleMappings:
    def test_returns_only_non_current(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1", "C2", "C3"))

        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))
        mapping.create_mapping(_mk_mapping("M2", fw_id, "V1", "C2"))
        mapping.create_mapping(_mk_mapping("M3", fw_id, "V1", "C3"))

        detector.flag_mapping("M1", StalenessStatus.STALE)
        detector.flag_mapping("M2", StalenessStatus.UNDER_REVIEW)

        stale = detector.get_stale_mappings()
        assert len(stale) == 2
        stale_ids = {m.mapping_id for m in stale}
        assert stale_ids == {"M1", "M2"}

    def test_scoped_to_framework(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        ingestion.register_framework(_mk_fw("FW_A"))
        ingestion.ingest_version(_mk_ver("V1", "FW_A", "C1"))
        mapping.create_mapping(_mk_mapping("M1", "FW_A", "V1", "C1"))

        ingestion.register_framework(
            FrameworkDefinition(
                framework_id="FW_B",
                name="B",
                jurisdiction="US",
                authority="A",
                description="d",
                created_at="t",
                updated_at="t",
            )
        )
        ingestion.ingest_version(_mk_ver("VB1", "FW_B", "C2"))
        mapping.create_mapping(_mk_mapping("M2", "FW_B", "VB1", "C2"))

        detector.flag_mapping("M1", StalenessStatus.STALE)
        detector.flag_mapping("M2", StalenessStatus.STALE)

        a_stale = detector.get_stale_mappings(framework_id="FW_A")
        assert len(a_stale) == 1
        assert a_stale[0].mapping_id == "M1"

    def test_all_current_returns_empty(self):
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        fw_id = "FW"
        ingestion.register_framework(_mk_fw(fw_id))
        ingestion.ingest_version(_mk_ver("V1", fw_id, "C1"))
        mapping.create_mapping(_mk_mapping("M1", fw_id, "V1", "C1"))

        assert detector.get_stale_mappings() == ()
