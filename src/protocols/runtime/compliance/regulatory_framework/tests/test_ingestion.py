# WQ-UNI-3545
"""Tests for IngestionEngine — register, ingest versions, diff, controls."""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.regulatory_framework.ingestion import IngestionEngine
from src.protocols.runtime.compliance.regulatory_framework.schema import (
    Control,
    ControlCategory,
    FrameworkDefinition,
    FrameworkVersion,
)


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
    control_id: str = "C1",
    framework_id: str = "EU_AI_ACT",
    version_id: str = "V1",
    *,
    category: ControlCategory = ControlCategory.OTHER,
    description: str = "desc",
    title: str = "title",
) -> Control:
    return Control(
        control_id=control_id,
        framework_id=framework_id,
        version_id=version_id,
        control_ref=f"ref-{control_id}",
        title=title,
        description=description,
        category=category,
    )


def _mk_ver(
    version_id: str = "V1",
    framework_id: str = "EU_AI_ACT",
    controls: tuple[Control, ...] | None = None,
) -> FrameworkVersion:
    return FrameworkVersion(
        version_id=version_id,
        framework_id=framework_id,
        version_label=f"v-{version_id}",
        published_date="2024-01-01T00:00:00Z",
        effective_date="2024-06-01T00:00:00Z",
        controls=controls if controls is not None else (),
        change_summary="initial",
        source_ref="https://example.com",
        is_latest=True,
        ingested_at="2024-01-01T00:00:00Z",
    )


# ---------------------------------------------------------------------------
# Framework registration tests
# ---------------------------------------------------------------------------


class TestRegisterFramework:
    def test_register_new_framework(self):
        engine = IngestionEngine()
        fw = _mk_fw("EU_AI_ACT")
        result = engine.register_framework(fw)
        assert result.framework_id == "EU_AI_ACT"
        assert engine.get_framework("EU_AI_ACT") == fw

    def test_duplicate_framework_raises(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("EU_AI_ACT"))
        with pytest.raises(ValueError, match="already registered"):
            engine.register_framework(_mk_fw("EU_AI_ACT"))

    def test_get_framework_missing_raises(self):
        engine = IngestionEngine()
        with pytest.raises(KeyError, match="not found"):
            engine.get_framework("NONEXISTENT")

    def test_list_frameworks_all(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("FW_A"))
        engine.register_framework(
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
        fws = engine.list_frameworks()
        assert len(fws) == 2

    def test_list_frameworks_filtered(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("FW_EU"))
        engine.register_framework(
            FrameworkDefinition(
                framework_id="FW_US",
                name="US FW",
                jurisdiction="US",
                authority="A",
                description="d",
                created_at="t",
                updated_at="t",
            )
        )
        eu = engine.list_frameworks(jurisdiction="EU")
        assert len(eu) == 1
        assert eu[0].framework_id == "FW_EU"

    def test_list_frameworks_empty(self):
        engine = IngestionEngine()
        assert engine.list_frameworks() == ()


# ---------------------------------------------------------------------------
# Version ingestion tests
# ---------------------------------------------------------------------------


class TestIngestVersion:
    def test_ingest_first_version(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("EU_AI_ACT"))
        ctrl = _mk_ctrl("C1", "EU_AI_ACT", "V1")
        ver = _mk_ver("V1", "EU_AI_ACT", controls=(ctrl,))

        report = engine.ingest_version(ver)
        assert report.is_new_framework is True
        assert report.is_new_version is False
        assert report.prior_version_id is None
        assert report.controls_ingested == 1
        assert report.diff_from_prior is None

        latest = engine.get_latest_version("EU_AI_ACT")
        assert latest.version_id == "V1"
        assert latest.is_latest is True

    def test_ingest_second_version_demotes_prior(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("EU_AI_ACT"))

        c1 = _mk_ctrl("C1", "EU_AI_ACT", "V1")
        engine.ingest_version(_mk_ver("V1", "EU_AI_ACT", controls=(c1,)))

        c2 = _mk_ctrl("C2", "EU_AI_ACT", "V2")
        c2_also = _mk_ctrl("C1", "EU_AI_ACT", "V2", description="updated")
        report = engine.ingest_version(
            _mk_ver("V2", "EU_AI_ACT", controls=(c2, c2_also))
        )

        # V2 is now latest
        latest = engine.get_latest_version("EU_AI_ACT")
        assert latest.version_id == "V2"
        assert latest.is_latest is True

        # V1 is demoted
        v1 = engine.get_version("V1")
        assert v1.is_latest is False

        # Report
        assert report.is_new_framework is False
        assert report.is_new_version is True
        assert report.prior_version_id == "V1"
        assert report.diff_from_prior is not None
        assert report.diff_from_prior.summary != "No changes detected"

    def test_ingest_duplicate_version_raises(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("EU_AI_ACT"))
        engine.ingest_version(_mk_ver("V1"))
        with pytest.raises(ValueError, match="already exists"):
            engine.ingest_version(_mk_ver("V1"))

    def test_ingest_unregistered_framework_raises(self):
        engine = IngestionEngine()
        with pytest.raises(ValueError, match="not registered"):
            engine.ingest_version(_mk_ver("V1", "UNREG"))

    def test_ingest_version_with_is_latest_false_becomes_true(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("EU_AI_ACT"))
        ver = FrameworkVersion(
            version_id="V1",
            framework_id="EU_AI_ACT",
            version_label="v1",
            published_date="2024-01-01T00:00:00Z",
            effective_date="2024-01-01T00:00:00Z",
            controls=(),
            change_summary="",
            source_ref="",
            is_latest=False,  # caller set False, engine forces True
            ingested_at="2024-01-01T00:00:00Z",
        )
        engine.ingest_version(ver)
        stored = engine.get_version("V1")
        assert stored.is_latest is True

    def test_list_versions(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("EU_AI_ACT"))
        engine.ingest_version(_mk_ver("V1"))
        engine.ingest_version(_mk_ver("V2"))
        versions = engine.list_versions("EU_AI_ACT")
        assert len(versions) == 2
        assert versions[0].version_id == "V1"
        assert versions[1].version_id == "V2"
        assert versions[1].is_latest is True

    def test_get_latest_version_on_empty_raises(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("FW"))
        with pytest.raises(KeyError, match="No versions ingested"):
            engine.get_latest_version("FW")

    def test_list_versions_nonexistent_framework(self):
        engine = IngestionEngine()
        # Framework not registered, version_chain has no entry
        assert engine.list_versions("UNREG") == ()


# ---------------------------------------------------------------------------
# Diff tests
# ---------------------------------------------------------------------------


class TestDiff:
    def test_diff_added_control(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        engine.ingest_version(_mk_ver("V1", "F", controls=(_mk_ctrl("C1", "F", "V1"),)))
        engine.ingest_version(
            _mk_ver(
                "V2",
                "F",
                controls=(_mk_ctrl("C1", "F", "V2"), _mk_ctrl("C2", "F", "V2")),
            )
        )
        diff = engine.get_diff("V1", "V2")
        assert len(diff.controls_added) == 1
        assert diff.controls_added[0].control_id == "C2"
        assert len(diff.controls_removed) == 0

    def test_diff_removed_control(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        engine.ingest_version(
            _mk_ver(
                "V1",
                "F",
                controls=(_mk_ctrl("C1", "F", "V1"), _mk_ctrl("C2", "F", "V1")),
            )
        )
        engine.ingest_version(
            _mk_ver("V2", "F", controls=(_mk_ctrl("C1", "F", "V2"),))
        )
        diff = engine.get_diff("V1", "V2")
        assert len(diff.controls_removed) == 1
        assert diff.controls_removed[0].control_id == "C2"

    def test_diff_modified_control(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        engine.ingest_version(
            _mk_ver("V1", "F", controls=(_mk_ctrl("C1", "F", "V1", description="old"),))
        )
        engine.ingest_version(
            _mk_ver("V2", "F", controls=(_mk_ctrl("C1", "F", "V2", description="new"),))
        )
        diff = engine.get_diff("V1", "V2")
        assert len(diff.controls_modified) == 1
        assert diff.controls_modified[0].description == "new"

    def test_diff_modified_title(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        engine.ingest_version(
            _mk_ver("V1", "F", controls=(_mk_ctrl("C1", "F", "V1", title="T1"),))
        )
        engine.ingest_version(
            _mk_ver("V2", "F", controls=(_mk_ctrl("C1", "F", "V2", title="T2"),))
        )
        diff = engine.get_diff("V1", "V2")
        assert len(diff.controls_modified) == 1

    def test_diff_modified_category(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        engine.ingest_version(
            _mk_ver(
                "V1",
                "F",
                controls=(_mk_ctrl("C1", "F", "V1", category=ControlCategory.OTHER),),
            )
        )
        engine.ingest_version(
            _mk_ver(
                "V2",
                "F",
                controls=(
                    _mk_ctrl(
                        "C1", "F", "V2", category=ControlCategory.RISK_MANAGEMENT
                    ),
                ),
            )
        )
        diff = engine.get_diff("V1", "V2")
        assert len(diff.controls_modified) == 1

    def test_diff_no_changes(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        engine.ingest_version(_mk_ver("V1", "F", controls=(_mk_ctrl("C1", "F", "V1"),)))
        engine.ingest_version(_mk_ver("V2", "F", controls=(_mk_ctrl("C1", "F", "V2"),)))
        diff = engine.get_diff("V1", "V2")
        assert diff.summary == "No changes detected"

    def test_diff_cross_framework_raises(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("FA"))
        engine.register_framework(_mk_fw("FB"))
        engine.ingest_version(_mk_ver("VA", "FA"))
        engine.ingest_version(_mk_ver("VB", "FB"))
        with pytest.raises(ValueError, match="different frameworks"):
            engine.get_diff("VA", "VB")


# ---------------------------------------------------------------------------
# Control access tests
# ---------------------------------------------------------------------------


class TestControlAccess:
    def test_get_controls_all(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        ctrl = _mk_ctrl("C1", "F", "V1")
        engine.ingest_version(_mk_ver("V1", "F", controls=(ctrl,)))
        controls = engine.get_controls("V1")
        assert len(controls) == 1

    def test_get_controls_filtered(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        c1 = _mk_ctrl("C1", "F", "V1", category=ControlCategory.PROHIBITED_PRACTICE)
        c2 = _mk_ctrl("C2", "F", "V1", category=ControlCategory.OTHER)
        engine.ingest_version(_mk_ver("V1", "F", controls=(c1, c2)))
        prohibited = engine.get_controls("V1", category=ControlCategory.PROHIBITED_PRACTICE)
        assert len(prohibited) == 1
        assert prohibited[0].control_id == "C1"

    def test_get_control_found(self):
        engine = IngestionEngine()
        engine.register_framework(_mk_fw("F"))
        ctrl = _mk_ctrl("C1", "F", "V1")
        engine.ingest_version(_mk_ver("V1", "F", controls=(ctrl,)))
        result = engine.get_control("C1")
        assert result == ctrl

    def test_get_control_missing_raises(self):
        engine = IngestionEngine()
        with pytest.raises(KeyError, match="not found"):
            engine.get_control("NONEXISTENT")

    def test_get_version_missing_raises(self):
        engine = IngestionEngine()
        with pytest.raises(KeyError, match="not found"):
            engine.get_version("NONEXISTENT")
