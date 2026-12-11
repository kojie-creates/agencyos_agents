"""Tests for Section3DescriptionEngine — SOC 2 Section III system description."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.soc2.section3_system_description import (
    Section3DescriptionEngine,
    Section3Element,
    Section3DescriptionResult,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def config_path() -> str:
    """Path to enhanced SOC 2 Section III template."""
    return os.path.join(
        os.path.dirname(__file__),  # tests/compliance/soc2/
        "..", "..", "..",
        "runtime", "reporting", "templates", "bucket3_soc2_section3.json",
    )


@pytest.fixture
def engine(config_path: str) -> Section3DescriptionEngine:
    """Fresh engine instance."""
    return Section3DescriptionEngine(config_path=config_path)


@pytest.fixture
def sample_body() -> dict[str, str]:
    """Sample content for all 5 elements."""
    return {
        "org_description": "FinTech SaaS providing payment processing to 500+ merchants.",
        "system_boundary": "System spans AWS us-east-1, payment gateway, and internal API layer.",
        "system_components": "Hardware: AWS EC2 c5.xlarge. Software: Python 3.12, PostgreSQL 16.",
        "control_environment": "COSO 2013 framework adopted. Board oversight via audit committee.",
        "monitoring": "Continuous monitoring via Datadog. Quarterly SOC 2 audits.",
    }


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------

class TestConstruction:
    """Engine construction and config loading."""

    def test_create_engine(self, config_path: str):
        """Engine loads config and sets defaults."""
        eng = Section3DescriptionEngine(config_path=config_path)
        assert eng.config_path == config_path
        assert eng.framework_id == "SOC2"
        assert eng.template_id == "soc2_section3_v1"
        assert len(eng.elements) == 5
        assert isinstance(eng.format_id, str)
        assert uuid.UUID(eng.format_id)

    def test_create_engine_default_config(self):
        """Default config path resolves."""
        eng = Section3DescriptionEngine()
        assert eng.framework_id == "SOC2"
        assert len(eng.elements) == 5

    def test_engine_is_frozen(self, engine: Section3DescriptionEngine):
        """Engine is immutable."""
        with pytest.raises(AttributeError):
            engine.format_id = "override"  # type: ignore

    def test_generated_at_set_on_creation(self, engine: Section3DescriptionEngine):
        """Timestamp set at construction."""
        assert engine.generated_at
        # parse ISO8601
        datetime.fromisoformat(engine.generated_at)


# ---------------------------------------------------------------------------
# Elements
# ---------------------------------------------------------------------------

class TestElements:
    """Element metadata and state."""

    def test_elements_have_required_fields(self, engine: Section3DescriptionEngine):
        """Each element has section_id, title, body, sub_elements."""
        for el in engine.elements:
            assert el.section_id
            assert el.title
            assert hasattr(el, "body")
            assert el.body == ""  # default empty
            assert isinstance(el.sub_elements, tuple)

    def test_element_ids_match_template(self, engine: Section3DescriptionEngine):
        """Element IDs correspond to template sections."""
        ids = [el.section_id for el in engine.elements]
        assert ids == [
            "org_description",
            "system_boundary",
            "system_components",
            "control_environment",
            "monitoring",
        ]

    def test_get_element_by_id_found(self, engine: Section3DescriptionEngine):
        """get_element returns matching element."""
        el = engine.get_element("system_boundary")
        assert el is not None
        assert el.section_id == "system_boundary"
        assert el.title == "System Boundary"

    def test_get_element_by_id_not_found(self, engine: Section3DescriptionEngine):
        """get_element returns None for unknown ID."""
        assert engine.get_element("nonexistent") is None

    def test_get_element_by_id_empty(self, engine: Section3DescriptionEngine):
        """get_element returns None for empty string."""
        assert engine.get_element("") is None


# ---------------------------------------------------------------------------
# Mutation — immutable pattern
# ---------------------------------------------------------------------------

class TestMutation:
    """set_element creates new instance with updated content."""

    def test_set_element_returns_new_instance(self, engine: Section3DescriptionEngine):
        """set_element returns new engine, original unchanged."""
        updated = engine.set_element("org_description", "Test content.")
        assert updated is not engine
        # original unchanged
        assert engine.get_element("org_description").body == ""
        # updated has content
        assert updated.get_element("org_description").body == "Test content."

    def test_set_element_preserves_other_elements(self, engine: Section3DescriptionEngine):
        """Setting one element leaves others unchanged."""
        updated = engine.set_element("org_description", "New content.")
        for el in updated.elements:
            if el.section_id == "org_description":
                assert el.body == "New content."
            else:
                assert el.body == ""

    def test_set_element_invalid_id(self, engine: Section3DescriptionEngine):
        """set_element with unknown ID raises ValueError."""
        with pytest.raises(ValueError, match="Unknown element"):
            engine.set_element("bad_id", "content")

    def test_set_element_empty_body(self, engine: Section3DescriptionEngine):
        """Empty body is allowed (clears content)."""
        updated = engine.set_element("org_description", "Something.")
        cleared = updated.set_element("org_description", "")
        assert cleared.get_element("org_description").body == ""

    def test_set_element_updates_timestamp(self, engine: Section3DescriptionEngine):
        """set_element updates generated_at."""
        updated = engine.set_element("monitoring", "Content.")
        # Can't guarantee strictly greater, but different
        assert updated.generated_at != engine.generated_at


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

class TestEvaluate:
    """Completeness evaluation."""

    def test_evaluate_all_empty(self, engine: Section3DescriptionEngine):
        """All elements empty -> non_compliant."""
        result = engine.evaluate()
        assert result == "non_compliant"

    def test_evaluate_partial(self, engine: Section3DescriptionEngine):
        """Some elements filled -> partial."""
        updated = (
            engine
            .set_element("org_description", "Org desc.")
            .set_element("system_boundary", "Boundary.")
        )
        result = updated.evaluate()
        assert result == "partial"

    def test_evaluate_all_filled(self, engine: Section3DescriptionEngine, sample_body: dict[str, str]):
        """All 5 elements filled -> compliant."""
        updated = engine
        for sid, body in sample_body.items():
            updated = updated.set_element(sid, body)
        result = updated.evaluate()
        assert result == "compliant"

    def test_evaluate_single_element(self, engine: Section3DescriptionEngine):
        """Single filled element -> partial."""
        updated = engine.set_element("org_description", "Content.")
        assert updated.evaluate() == "partial"

    def test_evaluate_four_of_five(self, engine: Section3DescriptionEngine, sample_body: dict[str, str]):
        """4 of 5 filled -> partial (not compliant)."""
        updated = engine
        for sid in list(sample_body.keys())[:4]:
            updated = updated.set_element(sid, sample_body[sid])
        assert updated.evaluate() == "partial"


# ---------------------------------------------------------------------------
# Get unanswered
# ---------------------------------------------------------------------------

class TestGetUnanswered:
    """Identify elements without content."""

    def test_get_unanswered_all(self, engine: Section3DescriptionEngine):
        """All elements unanswered when empty."""
        unanswered = engine.get_unanswered()
        assert len(unanswered) == 5

    def test_get_unanswered_partial(self, engine: Section3DescriptionEngine):
        """Returns only empty elements."""
        updated = engine.set_element("org_description", "Content.")
        unanswered = updated.get_unanswered()
        assert len(unanswered) == 4
        assert all(el.section_id != "org_description" for el in unanswered)

    def test_get_unanswered_none(self, engine: Section3DescriptionEngine, sample_body: dict[str, str]):
        """All filled -> nothing unanswered."""
        updated = engine
        for sid, body in sample_body.items():
            updated = updated.set_element(sid, body)
        assert updated.get_unanswered() == []


# ---------------------------------------------------------------------------
# Convert to Bucket3FixedFormat
# ---------------------------------------------------------------------------

class TestToFixedFormat:
    """Conversion to Bucket3FixedFormat."""

    def test_to_fixed_format_basic(self, engine: Section3DescriptionEngine):
        """to_fixed_format returns Bucket3FixedFormat with correct structure."""
        ff = engine.to_fixed_format()
        assert ff.framework_id == "SOC2"
        assert ff.format_id == engine.format_id
        assert len(ff.sections) == 5
        assert ff.generated_at == engine.generated_at
        assert ff.template_path == engine.config_path

    def test_to_fixed_format_section_content(self, engine: Section3DescriptionEngine, sample_body: dict[str, str]):
        """Sections carry correct body content."""
        updated = engine
        for sid, body in sample_body.items():
            updated = updated.set_element(sid, body)
        ff = updated.to_fixed_format()
        sections_by_id = {s.section_id: s for s in ff.sections}
        assert sections_by_id["org_description"].body == sample_body["org_description"]
        assert sections_by_id["monitoring"].body == sample_body["monitoring"]

    def test_to_fixed_format_has_hash(self, engine: Section3DescriptionEngine):
        """Fixed format includes SHA256 hash."""
        ff = engine.to_fixed_format()
        assert ff.sha256_hash
        assert len(ff.sha256_hash) == 64  # hex-encoded SHA256

    def test_to_fixed_format_to_sections_works(self, engine: Section3DescriptionEngine):
        """to_sections produces ReportSection-compatible list."""
        ff = engine.to_fixed_format()
        sections = ff.to_sections()
        assert len(sections) == 5
        for s in sections:
            assert hasattr(s, "heading")
            assert hasattr(s, "content")

    def test_to_dict(self, engine: Section3DescriptionEngine):
        """to_dict produces serializable dict."""
        d = engine.to_fixed_format().to_dict()
        assert d["framework_id"] == "SOC2"
        assert isinstance(d["sections"], list)
        assert len(d["sections"]) == 5


# ---------------------------------------------------------------------------
# AICPA Disclosure Fields — Phase 3B
# ---------------------------------------------------------------------------

class TestDisclosureFields:
    """AICPA-mandated disclosure field validation."""

    def test_disclosure_fields_loaded_from_config(self, engine: Section3DescriptionEngine):
        """Disclosure fields populated from template."""
        assert len(engine.disclosure_fields) == 6
        field_ids = [f.field_id for f in engine.disclosure_fields]
        assert "service_organization_name" in field_ids
        assert "report_type" in field_ids
        assert "report_period_start" in field_ids
        assert "report_period_end" in field_ids
        assert "service_auditor_name" in field_ids
        assert "responsible_party" in field_ids

    def test_disclosure_fields_have_labels(self, engine: Section3DescriptionEngine):
        """Each disclosure field has label and description."""
        for f in engine.disclosure_fields:
            assert f.label
            assert f.description

    def test_disclosures_initially_empty(self, engine: Section3DescriptionEngine):
        """Disclosures dict starts empty."""
        assert engine.disclosures == {}

    def test_set_disclosure_returns_new_instance(self, engine: Section3DescriptionEngine):
        """set_disclosure creates new engine with updated disclosure."""
        updated = engine.set_disclosure("service_organization_name", "Acme Corp")
        assert updated is not engine
        assert updated.disclosures["service_organization_name"] == "Acme Corp"
        assert engine.disclosures == {}  # original unchanged

    def test_set_disclosure_unknown_id(self, engine: Section3DescriptionEngine):
        """set_disclosure with unknown ID raises ValueError."""
        with pytest.raises(ValueError, match="Unknown disclosure"):
            engine.set_disclosure("nonexistent", "value")

    def test_set_disclosure_preserves_existing(self, engine: Section3DescriptionEngine):
        """Setting one disclosure preserves others."""
        e1 = engine.set_disclosure("service_organization_name", "Acme")
        e2 = e1.set_disclosure("report_type", "Type II")
        assert e2.disclosures["service_organization_name"] == "Acme"
        assert e2.disclosures["report_type"] == "Type II"

    def test_validate_disclosures_all_missing(self, engine: Section3DescriptionEngine):
        """All required fields missing when none set."""
        result = engine.validate_disclosures()
        assert not result.all_present
        assert len(result.missing) == 5  # 5 required, 1 optional
        assert result.total == 5
        assert result.present_count == 0

    def test_validate_disclosures_partial(self, engine: Section3DescriptionEngine):
        """Some required fields filled."""
        e = engine.set_disclosure("service_organization_name", "Acme")
        result = e.validate_disclosures()
        assert not result.all_present
        assert len(result.missing) == 4
        assert result.present_count == 1

    def test_validate_disclosures_all_present(self, engine: Section3DescriptionEngine):
        """All required fields filled."""
        e = engine
        for fid in ["service_organization_name", "report_type",
                     "report_period_start", "report_period_end",
                     "responsible_party"]:
            e = e.set_disclosure(fid, f"value-{fid}")
        result = e.validate_disclosures()
        assert result.all_present
        assert result.missing == ()
        assert result.present_count == 5

    def test_optional_field_not_required(self, engine: Section3DescriptionEngine):
        """service_auditor_name is optional, not in required count."""
        result = engine.validate_disclosures()
        assert "service_auditor_name" not in result.missing


# ---------------------------------------------------------------------------
# ControlViolationWriter integration — Phase 3B
# ---------------------------------------------------------------------------

class TestControlViolationWriter:
    """CVW injection and violation emission."""

    def test_control_writer_default_none(self, engine: Section3DescriptionEngine):
        """control_writer defaults to None."""
        assert engine.control_writer is None

    def test_control_writer_passed_through_set_element(self, engine: Section3DescriptionEngine):
        """control_writer preserved across immutable mutation."""
        mock_writer = MagicMock()
        eng_with_writer = Section3DescriptionEngine(
            config_path=engine.config_path,
            control_writer=mock_writer,
        )
        updated = eng_with_writer.set_element("org_description", "Content.")
        assert updated.control_writer is mock_writer

    def test_evaluate_no_writer_no_error(self, engine: Section3DescriptionEngine):
        """evaluate works without control_writer."""
        result = engine.evaluate()
        assert result == "non_compliant"

    def test_evaluate_with_writer_emits_violations(self, engine: Section3DescriptionEngine):
        """evaluate emits violations for unanswered elements when writer set."""
        mock_writer = MagicMock()
        eng = Section3DescriptionEngine(
            config_path=engine.config_path,
            control_writer=mock_writer,
        )
        result = eng.evaluate()
        assert result == "non_compliant"
        assert mock_writer.write.call_count == 5

    def test_evaluate_partial_emits_partial_violations(self, engine: Section3DescriptionEngine):
        """evaluate with partial content emits only unanswered violations."""
        mock_writer = MagicMock()
        eng = Section3DescriptionEngine(
            config_path=engine.config_path,
            control_writer=mock_writer,
        )
        updated = eng.set_element("org_description", "Content.")
        result = updated.evaluate()
        assert result == "partial"
        assert mock_writer.write.call_count == 4

    def test_evaluate_compliant_no_violations(self, engine: Section3DescriptionEngine, sample_body):
        """evaluate with all filled emits no violations."""
        mock_writer = MagicMock()
        eng = Section3DescriptionEngine(
            config_path=engine.config_path,
            control_writer=mock_writer,
        )
        updated = eng
        for sid, body in sample_body.items():
            updated = updated.set_element(sid, body)
        result = updated.evaluate()
        assert result == "compliant"
        mock_writer.write.assert_not_called()

    def test_evaluate_full_also_emits_violations(self, engine: Section3DescriptionEngine):
        """evaluate_full also emits CVW violations."""
        mock_writer = MagicMock()
        eng = Section3DescriptionEngine(
            config_path=engine.config_path,
            control_writer=mock_writer,
        )
        result = eng.evaluate_full()
        assert result.overall_result == "non_compliant"
        assert mock_writer.write.call_count == 5

    def test_violation_record_fields(self, engine: Section3DescriptionEngine):
        """Emitted violations have correct control_id."""
        mock_writer = MagicMock()
        eng = Section3DescriptionEngine(
            config_path=engine.config_path,
            control_writer=mock_writer,
        )
        eng.evaluate()
        call_kwargs = mock_writer.write.call_args[1]
        record = call_kwargs["violation"]
        assert record.control_id == "SOC2-SECTION3"
        assert record.blocked is False
