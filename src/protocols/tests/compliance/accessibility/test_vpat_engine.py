"""Tests for VpatEngine — VPAT 2.5 Accessibility Conformance Report."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.accessibility.vpat_engine import (
    VpatEngine,
    VpatCriterion,
    VpatSection,
    VpatResult,
    VpatMetaField,
    VpatMetaResult,
    VpatOverview,
    VALID_CONFORMANCE,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def config_path() -> str:
    """Path to VPAT 2.5 template."""
    return os.path.join(
        os.path.dirname(__file__),  # tests/compliance/accessibility/
        "..", "..", "..",
        "runtime", "reporting", "templates", "bucket3_vpat_template.json",
    )


@pytest.fixture
def engine(config_path: str) -> VpatEngine:
    """Fresh engine instance."""
    return VpatEngine(config_path=config_path)


@pytest.fixture
def sample_aa_criterion() -> str:
    """A known Level AA criterion ID."""
    return "1.3.4"  # Orientation


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


class TestConstruction:
    """Engine construction and config loading."""

    def test_create_engine(self, config_path: str):
        """Engine loads config and sets defaults."""
        eng = VpatEngine(config_path=config_path)
        assert eng.config_path == config_path
        assert eng.framework_id == "WCAG_VPAT"
        assert eng.template_id == "vpat_2.5_rev_wcag_v1"
        assert len(eng.sections) == 5
        assert isinstance(eng.format_id, str)
        assert uuid.UUID(eng.format_id)

    def test_create_engine_default_config(self):
        """Default config path resolves."""
        eng = VpatEngine()
        assert eng.framework_id == "WCAG_VPAT"
        assert len(eng.sections) == 5

    def test_engine_is_frozen(self, engine: VpatEngine):
        """Engine is immutable."""
        with pytest.raises(AttributeError):
            engine.format_id = "override"  # type: ignore

    def test_generated_at_set_on_creation(self, engine: VpatEngine):
        """Timestamp is set at construction."""
        assert engine.generated_at
        parsed = datetime.fromisoformat(engine.generated_at)
        assert parsed.tzinfo is not None

    def test_conformance_levels_loaded(self, engine: VpatEngine):
        """4 conformance levels loaded from template."""
        assert len(engine.conformance_levels) == 4
        assert "Supports" in engine.conformance_levels
        assert "Partially Supports" in engine.conformance_levels
        assert "Does Not Support" in engine.conformance_levels
        assert "Not Applicable" in engine.conformance_levels

    def test_section_structure(self, engine: VpatEngine):
        """Sections have criteria loaded from template."""
        section_ids = {s.section_id for s in engine.sections}
        assert section_ids == {"wcag_2.2_a", "wcag_2.2_aa", "wcag_2.2_aaa", "section_508", "en_301_549"}


# ---------------------------------------------------------------------------
# Query
# ---------------------------------------------------------------------------


class TestQuery:
    """Criterion and section query operations."""

    def test_get_criterion_found(self, engine: VpatEngine):
        """Get known criterion by ID."""
        cr = engine.get_criterion("1.1.1")
        assert cr is not None
        assert cr.criterion_id == "1.1.1"
        assert cr.title == "Non-text Content"
        assert cr.level == "A"

    def test_get_criterion_not_found(self, engine: VpatEngine):
        """Unknown criterion returns None."""
        assert engine.get_criterion("nonexistent") is None

    def test_get_by_level_a(self, engine: VpatEngine):
        """Get all Level A criteria."""
        criteria = engine.get_by_level("A")
        assert len(criteria) >= 25  # WCAG 2.2 Level A has 30
        for cr in criteria:
            assert cr.level == "A"

    def test_get_by_level_aa(self, engine: VpatEngine):
        """Get all Level AA criteria."""
        criteria = engine.get_by_level("AA")
        assert len(criteria) >= 18  # WCAG 2.2 Level AA has ~22
        for cr in criteria:
            assert cr.level == "AA"


# ---------------------------------------------------------------------------
# Mutation (immutable)
# ---------------------------------------------------------------------------


class TestMutation:
    """Immutable state mutation via set_conformance."""

    def test_set_conformance(self, engine: VpatEngine, sample_aa_criterion: str):
        """Set conformance returns new engine with updated criterion."""
        new_engine = engine.set_conformance(sample_aa_criterion, "Supports", notes="Test note")
        assert new_engine is not engine

        cr = new_engine.get_criterion(sample_aa_criterion)
        assert cr is not None
        assert cr.conformance == "Supports"
        assert cr.notes == "Test note"

        # Original unchanged
        original_cr = engine.get_criterion(sample_aa_criterion)
        assert original_cr is not None
        assert original_cr.conformance == ""

    def test_set_conformance_all_valid_values(self, engine: VpatEngine):
        """All 4 conformance values accepted."""
        for i, val in enumerate(["Supports", "Partially Supports", "Does Not Support", "Not Applicable"]):
            eng = engine.set_conformance("1.1.1", val)
            cr = eng.get_criterion("1.1.1")
            assert cr is not None
            assert cr.conformance == val

    def test_set_conformance_empty_string(self, engine: VpatEngine):
        """Empty string clears conformance."""
        eng = engine.set_conformance("1.1.1", "Supports")
        eng2 = eng.set_conformance("1.1.1", "")
        cr = eng2.get_criterion("1.1.1")
        assert cr is not None
        assert cr.conformance == ""

    def test_set_conformance_invalid_value(self, engine: VpatEngine):
        """Invalid conformance value raises ValueError."""
        with pytest.raises(ValueError):
            engine.set_conformance("1.1.1", "InvalidValue")

    def test_set_conformance_unknown_criterion(self, engine: VpatEngine):
        """Unknown criterion_id raises ValueError."""
        with pytest.raises(ValueError):
            engine.set_conformance("nonexistent", "Supports", notes="")


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------


class TestEvaluation:
    """Section and full evaluation."""

    def test_evaluate_section_all_default(self, engine: VpatEngine):
        """Section with no conformance set shows all unset."""
        result = engine.evaluate_section("wcag_2.2_a")
        assert result is not None
        assert result.section == "wcag_2.2_a"
        assert result.total > 0
        # Default: no conformance = not counted in any bucket
        assert result.supports == 0
        assert result.partial == 0
        assert result.does_not_support == 0
        assert result.not_applicable == 0

    def test_evaluate_section_partial(self, engine: VpatEngine):
        """Section with mixed conformance returns correct counts."""
        eng = engine.set_conformance("1.1.1", "Supports")
        eng = eng.set_conformance("1.2.1", "Partially Supports")
        eng = eng.set_conformance("1.3.1", "Does Not Support")
        eng = eng.set_conformance("1.4.1", "Not Applicable")

        result = eng.evaluate_section("wcag_2.2_a")
        assert result is not None
        assert result.supports == 1
        assert result.partial == 1
        assert result.does_not_support == 1
        assert result.not_applicable == 1
        assert result.total > 4  # Section has 30 criteria

    def test_evaluate_section_not_found(self, engine: VpatEngine):
        """Unknown section returns None."""
        assert engine.evaluate_section("nonexistent") is None

    def test_evaluate_all_empty(self, engine: VpatEngine):
        """evaluate_all returns 5 results, all zero counts."""
        results = engine.evaluate_all()
        assert len(results) == 5
        for r in results:
            assert r.supports == 0
            assert r.partial == 0
            assert r.does_not_support == 0
            assert r.not_applicable == 0
            assert r.total > 0

    def test_evaluate_all_populated(self, engine: VpatEngine):
        """evaluate_all returns correct counts after setting conformance."""
        # Set Level A section to all Supports
        eng = engine
        for cr in engine.get_by_level("A"):
            eng = eng.set_conformance(cr.criterion_id, "Supports")

        results = eng.evaluate_all()
        wcag_a = [r for r in results if r.section == "wcag_2.2_a"][0]
        assert wcag_a.supports == wcag_a.total
        assert wcag_a.partial == 0


# ---------------------------------------------------------------------------
# Control Violation Writer
# ---------------------------------------------------------------------------


class TestControlViolationWriter:
    """CVW integration for non-supporting criteria."""

    def test_cvw_emits_for_does_not_support(self, engine: VpatEngine):
        """Does Not Support criteria emit CVW violations."""
        mock_writer = MagicMock()
        eng = engine.set_conformance("1.1.1", "Does Not Support")
        eng = VpatEngine.__new__(VpatEngine)
        object.__setattr__(eng, "config_path", engine.config_path)
        object.__setattr__(eng, "format_id", engine.format_id)
        object.__setattr__(eng, "generated_at", engine.generated_at)
        object.__setattr__(eng, "sections", engine.sections)
        object.__setattr__(eng, "template_id", engine.template_id)
        object.__setattr__(eng, "framework_id", engine.framework_id)
        object.__setattr__(eng, "template_version", engine.template_version)
        object.__setattr__(eng, "conformance_levels", engine.conformance_levels)
        object.__setattr__(eng, "control_writer", mock_writer)
        object.__setattr__(eng, "meta_fields", engine.meta_fields)
        object.__setattr__(eng, "metadata", engine.metadata)

        # Set conformance again on the engine with mock writer
        eng_with_violation = eng.set_conformance("1.1.1", "Does Not Support")
        eng_with_violation.evaluate_section("wcag_2.2_a")
        assert mock_writer.write.called

    def test_cvw_not_emitted_for_supports(self, engine: VpatEngine):
        """Supports criteria do not emit CVW violations."""
        mock_writer = MagicMock()
        eng = engine.set_conformance("1.1.1", "Supports")
        eng = VpatEngine.__new__(VpatEngine)
        object.__setattr__(eng, "config_path", engine.config_path)
        object.__setattr__(eng, "format_id", engine.format_id)
        object.__setattr__(eng, "generated_at", engine.generated_at)
        object.__setattr__(eng, "sections", engine.sections)
        object.__setattr__(eng, "template_id", engine.template_id)
        object.__setattr__(eng, "framework_id", engine.framework_id)
        object.__setattr__(eng, "template_version", engine.template_version)
        object.__setattr__(eng, "conformance_levels", engine.conformance_levels)
        object.__setattr__(eng, "control_writer", mock_writer)
        object.__setattr__(eng, "meta_fields", engine.meta_fields)
        object.__setattr__(eng, "metadata", engine.metadata)

        eng_with_violation = eng.set_conformance("1.1.1", "Supports")
        eng_with_violation.evaluate_section("wcag_2.2_a")
        assert not mock_writer.write.called


# ---------------------------------------------------------------------------
# Conversion
# ---------------------------------------------------------------------------


class TestConversion:
    """Bucket3FixedFormat conversion."""

    def test_to_fixed_format(self, engine: VpatEngine):
        """Engine converts to Bucket3FixedFormat."""
        fmt = engine.to_fixed_format()
        assert fmt.framework_id == "WCAG_VPAT"
        assert len(fmt.sections) == 5
        assert fmt.sha256_hash
        assert fmt.signed_content

    def test_to_fixed_format_with_conformance(self, engine: VpatEngine):
        """Conformance values appear in fixed format sections."""
        eng = engine.set_conformance("1.1.1", "Supports")
        fmt = eng.to_fixed_format()
        wcag_a = [s for s in fmt.sections if s.section_id == "wcag_2.2_a"][0]
        assert "1.1.1" in wcag_a.body
        assert "Supports" in wcag_a.body

    def test_to_fixed_format_signed_content(self, engine: VpatEngine):
        """Signed content produces consistent hash."""
        fmt1 = engine.to_fixed_format()
        # Same engine state should produce same hash (same format_id = different format,
        # but sections identical)
        fmt2 = engine.to_fixed_format()
        assert fmt1.sha256_hash == fmt2.sha256_hash


# ---------------------------------------------------------------------------
# Edge Cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Edge cases and error handling."""

    def test_invalid_config_path(self):
        """Invalid config path raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            VpatEngine(config_path="/nonexistent/path.json")

    def test_empty_config_path_string(self, tmp_path: str):
        """Empty file path raises expected error."""
        bad_path = os.path.join(tmp_path, "empty.json")
        with open(bad_path, "w") as f:
            f.write("{}")
        eng = VpatEngine(config_path=bad_path)
        assert len(eng.sections) == 0

    def test_vpat_result_dataclass(self):
        """VpatResult stores correct values."""
        result = VpatResult(
            section="wcag_2.2_a",
            section_title="WCAG 2.2 Level A",
            total=30,
            supports=10,
            partial=5,
            does_not_support=2,
            not_applicable=13,
        )
        assert result.section == "wcag_2.2_a"
        assert result.supports == 10
        assert result.total == 30

    def test_vpat_criterion_defaults(self):
        """VpatCriterion has sensible defaults."""
        cr = VpatCriterion(criterion_id="test", title="Test Criterion")
        assert cr.conformance == ""
        assert cr.notes == ""
        assert cr.level == "N/A"


# ---------------------------------------------------------------------------
# Phase 3D — Metadata
# ---------------------------------------------------------------------------


class TestMetadata:
    """VPAT metadata operations (Phase 3D)."""

    def test_set_metadata(self, engine: VpatEngine):
        """set_metadata returns new engine with updated metadata."""
        eng = engine.set_metadata("product_name", "TestProduct")
        assert eng is not engine
        assert eng.metadata.get("product_name") == "TestProduct"
        assert "product_name" not in engine.metadata  # original unchanged

    def test_set_metadata_all_fields(self, engine: VpatEngine):
        """All 7 meta fields can be set."""
        eng = engine
        vals = {
            "product_name": "P", "version": "1", "vendor_name": "V",
            "evaluation_date": "2026-05-04", "contact_email": "a@b.com",
            "vpat_url": "https://example.com/vpat", "remarks": "OK",
        }
        for fid, val in vals.items():
            eng = eng.set_metadata(fid, val)
        for fid, val in vals.items():
            assert eng.metadata.get(fid) == val

    def test_set_metadata_unknown_field(self, engine: VpatEngine):
        """Unknown field_id raises ValueError."""
        with pytest.raises(ValueError, match="Unknown metadata field_id"):
            engine.set_metadata("nonexistent", "value")

    def test_validate_metadata_all_present(self, engine: VpatEngine):
        """All required fields filled returns all_present=True."""
        eng = engine
        for fid in ("product_name", "version", "vendor_name", "evaluation_date"):
            eng = eng.set_metadata(fid, "present")
        result = eng.validate_metadata()
        assert result.all_present is True
        assert len(result.missing) == 0
        assert result.total == 4
        assert result.present_count == 4

    def test_validate_metadata_missing(self, engine: VpatEngine):
        """No metadata set returns all_present=False, 4 missing."""
        result = engine.validate_metadata()
        assert result.all_present is False
        assert len(result.missing) == 4
        assert result.total == 4
        assert result.present_count == 0

    def test_validate_metadata_partial(self, engine: VpatEngine):
        """Partial metadata returns correct missing list."""
        eng = engine.set_metadata("product_name", "P")
        result = eng.validate_metadata()
        assert result.all_present is False
        assert "product_name" not in result.missing
        assert "version" in result.missing
        assert result.present_count == 1
        assert result.total == 4

    def test_meta_field_dataclass(self):
        """VpatMetaField stores correct values."""
        f = VpatMetaField("test_id", "Test Label", required=True, description="Desc")
        assert f.field_id == "test_id"
        assert f.label == "Test Label"
        assert f.required is True
        assert f.description == "Desc"

    def test_meta_field_optional_default(self):
        """VpatMetaField defaults required=True."""
        f = VpatMetaField("id", "Label")
        assert f.required is True

    def test_meta_result_dataclass(self):
        """VpatMetaResult stores correct values."""
        r = VpatMetaResult(all_present=False, missing=("a", "b"), total=4, present_count=2)
        assert r.all_present is False
        assert r.missing == ("a", "b")
        assert r.total == 4
        assert r.present_count == 2


# ---------------------------------------------------------------------------
# Phase 3D — Overview
# ---------------------------------------------------------------------------


class TestOverview:
    """VPAT overall conformance summary (Phase 3D)."""

    def test_get_overview_empty(self, engine: VpatEngine):
        """No conformance set → non_compliant, all zeros."""
        ov = engine.get_overview()
        assert ov.total_criteria > 0
        assert ov.supports == 0
        assert ov.partial == 0
        assert ov.does_not_support == 0
        assert ov.not_applicable == 0
        assert ov.overall_result == "non_compliant"

    def test_get_overview_fully_compliant(self, engine: VpatEngine):
        """All criteria Supports → compliant."""
        eng = engine
        for cr in engine.get_by_level("A"):
            eng = eng.set_conformance(cr.criterion_id, "Supports")
        ov = eng.get_overview()
        assert ov.supports > 0
        assert ov.overall_result == "compliant"

    def test_get_overview_partial(self, engine: VpatEngine):
        """Some Partially Supports → partial."""
        eng = engine.set_conformance("1.1.1", "Supports")
        eng = eng.set_conformance("1.2.1", "Partially Supports")
        ov = eng.get_overview()
        assert ov.supports == 1
        assert ov.partial == 1
        assert ov.overall_result == "partial"

    def test_get_overview_non_compliant(self, engine: VpatEngine):
        """Any Does Not Support → non_compliant."""
        eng = engine.set_conformance("1.1.1", "Does Not Support")
        ov = eng.get_overview()
        assert ov.does_not_support == 1
        assert ov.overall_result == "non_compliant"

    def test_overview_dataclass(self):
        """VpatOverview defaults."""
        ov = VpatOverview()
        assert ov.total_criteria == 0
        assert ov.overall_result == "non_compliant"
