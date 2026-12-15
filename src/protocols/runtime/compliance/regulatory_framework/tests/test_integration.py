# WQ-UNI-3545
"""End-to-end integration tests across IngestionEngine, MappingEngine, StalenessDetector."""

from __future__ import annotations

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
    *,
    category: ControlCategory = ControlCategory.OTHER,
) -> Control:
    return Control(
        control_id=control_id,
        framework_id=framework_id,
        version_id=version_id,
        control_ref=f"ref-{control_id}",
        title=f"title-{control_id}",
        description="desc",
        category=category,
    )


def _mk_ver(
    version_id: str,
    framework_id: str,
    *control_ids: str,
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
    internal_rule_id: str = "",
) -> ControlMapping:
    return ControlMapping(
        mapping_id=mapping_id,
        framework_id=framework_id,
        version_id=version_id,
        control_id=control_id,
        internal_rule_id=internal_rule_id or f"rule_{mapping_id}",
        mapping_type=MappingType.DIRECT,
        rationale="test",
        mapped_by="human:tester",
        staleness=StalenessStatus.CURRENT,
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
    )


# ---------------------------------------------------------------------------
# Full pipeline tests
# ---------------------------------------------------------------------------


class TestFullPipeline:
    def test_register_ingest_map_check_staleness(self):
        """Full pipeline: register framework → ingest v1 → map controls
        → ingest v2 → detect staleness → update mapping → clear flag
        → verify audit trail."""
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        # 1. Register framework
        fw = _mk_fw("NIST_AI_RMF")
        ingestion.register_framework(fw)

        # 2. Ingest v1 with 2 controls
        ctrl_a = _mk_ctrl("NIST_AI_RMF_v1_CTRL_A", "NIST_AI_RMF", "NIST_v1")
        ctrl_b = _mk_ctrl("NIST_AI_RMF_v1_CTRL_B", "NIST_AI_RMF", "NIST_v1")
        v1 = FrameworkVersion(
            version_id="NIST_v1",
            framework_id="NIST_AI_RMF",
            version_label="NIST AI RMF v1.0",
            published_date="2023-01-26T00:00:00Z",
            effective_date="2023-01-26T00:00:00Z",
            controls=(ctrl_a, ctrl_b),
            change_summary="Initial publication",
            source_ref="https://www.nist.gov/",
            is_latest=True,
            ingested_at="2024-01-01T00:00:00Z",
        )
        report_v1 = ingestion.ingest_version(v1)
        assert report_v1.is_new_framework is True
        assert report_v1.controls_ingested == 2
        assert ingestion.get_latest_version("NIST_AI_RMF").version_id == "NIST_v1"

        # 3. Create mappings for both controls
        m_a = mapping.create_mapping(
            _mk_mapping("MAP_A", "NIST_AI_RMF", "NIST_v1", "NIST_AI_RMF_v1_CTRL_A")
        )
        m_b = mapping.create_mapping(
            _mk_mapping("MAP_B", "NIST_AI_RMF", "NIST_v1", "NIST_AI_RMF_v1_CTRL_B")
        )
        assert m_a.staleness == StalenessStatus.CURRENT
        assert m_b.staleness == StalenessStatus.CURRENT

        # 4. Check staleness — all current
        report_stale_1 = detector.check_staleness()
        assert report_stale_1.stale_count == 0
        assert report_stale_1.total_mappings == 2

        # 5. Ingest v2 with updated ctrl_a + new ctrl_c
        ctrl_a2 = _mk_ctrl(
            "NIST_AI_RMF_v1_CTRL_A",
            "NIST_AI_RMF",
            "NIST_v2",
            category=ControlCategory.RISK_MANAGEMENT,
        )
        ctrl_b2 = _mk_ctrl(
            "NIST_AI_RMF_v1_CTRL_B", "NIST_AI_RMF", "NIST_v2"
        )
        ctrl_c = _mk_ctrl("NIST_AI_RMF_v2_CTRL_C", "NIST_AI_RMF", "NIST_v2")
        v2 = FrameworkVersion(
            version_id="NIST_v2",
            framework_id="NIST_AI_RMF",
            version_label="NIST AI RMF v2.0",
            published_date="2024-06-01T00:00:00Z",
            effective_date="2024-08-01T00:00:00Z",
            controls=(ctrl_a2, ctrl_b2, ctrl_c),
            change_summary="Added CTRL_C, updated CTRL_A category",
            source_ref="https://www.nist.gov/",
            is_latest=True,
            ingested_at="2024-06-01T00:00:00Z",
        )
        report_v2 = ingestion.ingest_version(v2)
        assert report_v2.is_new_version is True
        assert report_v2.prior_version_id == "NIST_v1"
        assert report_v2.diff_from_prior is not None
        assert report_v2.diff_from_prior.summary != "No changes detected"

        # v1 demoted
        assert ingestion.get_version("NIST_v1").is_latest is False
        # v2 is latest
        assert ingestion.get_latest_version("NIST_AI_RMF").version_id == "NIST_v2"

        # 6. Check staleness — both mappings are stale (still at v1)
        report_stale_2 = detector.check_staleness()
        assert report_stale_2.stale_count == 2
        assert report_stale_2.total_mappings == 2
        stale_ids = {m.mapping_id for m in report_stale_2.stale_mappings}
        assert stale_ids == {"MAP_A", "MAP_B"}

        # 7. Flag stale mappings explicitly
        detector.flag_mapping("MAP_A", StalenessStatus.STALE)
        detector.flag_mapping("MAP_B", StalenessStatus.UNDER_REVIEW)

        assert mapping.get_mapping("MAP_A").staleness == StalenessStatus.STALE
        assert mapping.get_mapping("MAP_B").staleness == StalenessStatus.UNDER_REVIEW

        # get_stale_mappings convenience
        stale_list = detector.get_stale_mappings()
        assert len(stale_list) == 2

        # 8. Update mapping to v2 (bump)
        mapping.bump_mapping_to_latest_version("MAP_A", "NIST_v2")
        assert mapping.get_mapping("MAP_A").version_id == "NIST_v2"
        assert mapping.get_mapping("MAP_A").staleness == StalenessStatus.CURRENT

        # Clear flag on MAP_B
        detector.clear_flag("MAP_B")
        assert mapping.get_mapping("MAP_B").staleness == StalenessStatus.CURRENT

        # But MAP_B is still at v1, so check_staleness will still count it
        report_stale_3 = detector.check_staleness()
        assert report_stale_3.stale_count == 1  # MAP_B still at v1

        # 9. Verify audit trail
        history_a = mapping.get_mapping_history("MAP_A")
        assert len(history_a) == 1  # One bump
        assert history_a[0].version_number == 1
        assert "NIST_v1" in history_a[0].change_description
        assert "NIST_v2" in history_a[0].change_description

        # 10. Reverse lookup
        rule_mappings = mapping.get_mappings_for_rule("rule_MAP_A")
        assert len(rule_mappings) == 1
        assert rule_mappings[0].mapping_id == "MAP_A"

        # 11. Control lookup
        assert ingestion.get_control("NIST_AI_RMF_v1_CTRL_A") is not None
        assert ingestion.get_control("NIST_AI_RMF_v2_CTRL_C") is not None

        # 12. Version chain
        versions = ingestion.list_versions("NIST_AI_RMF")
        assert len(versions) == 2
        assert versions[0].version_id == "NIST_v1"
        assert versions[1].version_id == "NIST_v2"

    def test_multiple_frameworks(self):
        """Two independent frameworks, no cross-contamination."""
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        # Framework A
        ingestion.register_framework(_mk_fw("FW_A"))
        ingestion.ingest_version(_mk_ver("VA1", "FW_A", "CA1"))
        mapping.create_mapping(_mk_mapping("MA", "FW_A", "VA1", "CA1"))

        # Framework B
        ingestion.register_framework(
            FrameworkDefinition(
                framework_id="FW_B",
                name="B",
                jurisdiction="US",
                authority="Auth",
                description="d",
                created_at="t",
                updated_at="t",
            )
        )
        ingestion.ingest_version(_mk_ver("VB1", "FW_B", "CB1"))
        mapping.create_mapping(_mk_mapping("MB", "FW_B", "VB1", "CB1"))

        # List by jurisdiction
        assert len(ingestion.list_frameworks(jurisdiction="EU")) == 1
        assert ingestion.list_frameworks(jurisdiction="EU")[0].framework_id == "FW_A"

        # Scoped staleness
        report_a = detector.check_staleness(framework_id="FW_A")
        assert report_a.total_mappings == 1
        assert report_a.stale_count == 0

        # Scoped get_stale_mappings
        assert detector.get_stale_mappings(framework_id="FW_A") == ()

        # Mappings scoped to framework
        assert len(mapping.get_mappings_for_framework("FW_A")) == 1
        assert len(mapping.get_mappings_for_framework("FW_B")) == 1

    def test_empty_state_operations(self):
        """Verify safe operations on empty engines."""
        ingestion = IngestionEngine()
        mapping = MappingEngine()
        detector = StalenessDetector(ingestion, mapping)

        # All operations on empty state should return empty, not crash
        assert ingestion.list_frameworks() == ()
        assert detector.check_staleness().total_mappings == 0
        assert mapping.list_mappings() == ()
        assert detector.get_stale_mappings() == ()
        assert mapping.get_mappings_for_rule("nonexistent") == ()
        assert mapping.get_mappings_for_framework("nonexistent") == ()
