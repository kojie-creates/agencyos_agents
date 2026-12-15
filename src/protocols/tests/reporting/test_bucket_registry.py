"""Tests for bucket registry — template architecture for compliance report output.

Covers: Bucket1Matrix, Bucket2Assessment, Bucket3FixedFormat,
AssessmentQuestion, AssessmentSection, FixedSection, BucketRegistry.
"""

from __future__ import annotations

import json
import pytest

from src.protocols.runtime.reporting.bucket_registry import (
    AssessmentQuestion,
    AssessmentSection,
    Bucket1Matrix,
    Bucket2Assessment,
    Bucket3FixedFormat,
    BucketRegistry,
    FixedSection,
    default_registry,
)


# ---------------------------------------------------------------------------
# Bucket 1 — Matrix
# ---------------------------------------------------------------------------


class TestBucket1Matrix:
    def test_minimal(self):
        m = Bucket1Matrix(
            matrix_id="m1",
            framework_id="SOC3",
            columns=("Domain",),
            rows=(),
        )
        assert m.matrix_id == "m1"
        assert m.framework_id == "SOC3"
        assert m.generated_at == ""

    def test_with_rows(self):
        m = Bucket1Matrix(
            matrix_id="m2",
            framework_id="EU_AI_ACT",
            columns=("Article", "Status"),
            rows=(
                {"Article": "Art 9", "Status": "PASS"},
                {"Article": "Art 10", "Status": "FAIL"},
            ),
            legend={"PASS": "green", "FAIL": "red"},
        )
        assert len(m.rows) == 2
        assert m.legend["PASS"] == "green"

    def test_to_dict(self):
        m = Bucket1Matrix(
            matrix_id="m3",
            framework_id="UK_FCA",
            columns=("Rule", "Score"),
            rows=({"Rule": "SYSC 4.1", "Score": "0.92"},),
            generated_at="2026-05-04T12:00:00Z",
        )
        d = m.to_dict()
        assert d["matrix_id"] == "m3"
        assert d["framework_id"] == "UK_FCA"
        assert d["columns"] == ["Rule", "Score"]
        assert len(d["rows"]) == 1

    def test_to_sections(self):
        m = Bucket1Matrix(
            matrix_id="m4",
            framework_id="SOC3",
            columns=("Control", "Result"),
            rows=({"Control": "C1", "Result": "PASS"},),
        )
        sections = m.to_sections()
        assert len(sections) == 1
        assert "SOC3" in sections[0].heading
        assert sections[0].table is not None
        headers, rows = sections[0].table
        assert headers == ("Control", "Result")
        assert rows[0] == ("C1", "PASS")

    def test_frozen(self):
        m = Bucket1Matrix(matrix_id="f", framework_id="T", columns=("c",), rows=())
        with pytest.raises(AttributeError):
            m.matrix_id = "changed"  # type: ignore


# ---------------------------------------------------------------------------
# Bucket 2 — Assessment
# ---------------------------------------------------------------------------


class TestAssessmentQuestion:
    def test_minimal(self):
        q = AssessmentQuestion(question_id="q1", question_text="Is the system compliant?")
        assert q.answer == ""
        assert q.evidence_ref is None
        assert not q.compliant

    def test_full(self):
        q = AssessmentQuestion(
            question_id="q2",
            question_text="Is there a risk management process?",
            answer="Yes, documented in RMP-001",
            evidence_ref="RMP-001",
            compliant=True,
        )
        assert q.compliant
        assert q.evidence_ref == "RMP-001"

    def test_frozen(self):
        q = AssessmentQuestion(question_id="q", question_text="test")
        with pytest.raises(AttributeError):
            q.question_text = "changed"  # type: ignore


class TestAssessmentSection:
    def test_empty(self):
        sec = AssessmentSection(section_id="s1", heading="Section 1")
        assert sec.questions == ()

    def test_with_questions(self):
        q = AssessmentQuestion(question_id="q1", question_text="Test?")
        sec = AssessmentSection(section_id="s1", heading="Section 1", questions=(q,))
        assert len(sec.questions) == 1
        assert sec.questions[0].question_id == "q1"

    def test_frozen(self):
        sec = AssessmentSection(section_id="s", heading="H")
        with pytest.raises(AttributeError):
            sec.heading = "changed"  # type: ignore


class TestBucket2Assessment:
    def test_minimal(self):
        a = Bucket2Assessment(assessment_id="a1", framework_id="EU_AI_ACT")
        assert a.overall_result == "non_compliant"
        assert a.sections == ()

    def test_with_sections(self):
        q = AssessmentQuestion(question_id="q1", question_text="Compliant?", compliant=True)
        sec = AssessmentSection(section_id="s1", heading="Risks", questions=(q,))
        a = Bucket2Assessment(
            assessment_id="a2",
            framework_id="EU_AI_ACT",
            config_path="bucket2_fria_questions.json",
            sections=(sec,),
            overall_result="compliant",
            generated_at="2026-05-04T12:00:00Z",
        )
        assert a.overall_result == "compliant"
        assert a.config_path == "bucket2_fria_questions.json"

    def test_to_dict(self):
        q = AssessmentQuestion(question_id="q1", question_text="Test?", answer="Yes", compliant=True)
        sec = AssessmentSection(section_id="s1", heading="Section 1", questions=(q,))
        a = Bucket2Assessment(assessment_id="a3", framework_id="GDPR", config_path="", sections=(sec,))
        d = a.to_dict()
        assert d["assessment_id"] == "a3"
        assert len(d["sections"]) == 1
        assert d["sections"][0]["questions"][0]["compliant"] is True

    def test_to_sections(self):
        q = AssessmentQuestion(question_id="q1", question_text="Risk assessed?", answer="Yes", compliant=True)
        sec = AssessmentSection(section_id="s1", heading="Risk Assessment", questions=(q,))
        a = Bucket2Assessment(assessment_id="a4", framework_id="EU_AI_ACT", sections=(sec,))
        sections = a.to_sections()
        assert len(sections) == 2  # header + one section
        assert "EU_AI_ACT" in sections[0].heading
        assert sections[1].heading == "Risk Assessment"
        # table: (headers, (rows...)) -> first row -> third col = PASS/FAIL
        assert sections[1].table is not None
        assert sections[1].table[1][0][2] == "PASS"

    def test_to_sections_empty_section(self):
        sec = AssessmentSection(section_id="s1", heading="Empty Section")
        a = Bucket2Assessment(assessment_id="a5", framework_id="T", sections=(sec,))
        sections = a.to_sections()
        assert len(sections) == 2
        assert "No questions" in sections[1].content

    def test_frozen(self):
        a = Bucket2Assessment(assessment_id="a", framework_id="F")
        with pytest.raises(AttributeError):
            a.overall_result = "compliant"  # type: ignore


# ---------------------------------------------------------------------------
# Bucket 3 — Fixed Format
# ---------------------------------------------------------------------------


class TestFixedSection:
    def test_minimal(self):
        sec = FixedSection(section_id="sec1", title="Section 1")
        assert sec.body == ""

    def test_frozen(self):
        sec = FixedSection(section_id="s", title="T")
        with pytest.raises(AttributeError):
            sec.title = "changed"  # type: ignore


class TestBucket3FixedFormat:
    def test_minimal(self):
        f = Bucket3FixedFormat(format_id="f1", framework_id="SOC2")
        assert f.sections == ()
        assert f.sha256_hash == ""

    def test_full(self):
        sec = FixedSection(section_id="sec1", title="System Description", body="The system includes...")
        f = Bucket3FixedFormat(
            format_id="f2",
            framework_id="SOC2",
            template_path="bucket3_soc2_section3.json",
            sections=(sec,),
            signed_content="sec1:The system includes...",
            sha256_hash="abc",
            generated_at="2026-05-04T12:00:00Z",
        )
        assert f.sha256_hash == "abc"
        assert len(f.sections) == 1

    def test_to_dict(self):
        sec = FixedSection(section_id="sec1", title="Title", body="Body")
        f = Bucket3FixedFormat(format_id="f3", framework_id="SOC2", sections=(sec,), sha256_hash="hash123")
        d = f.to_dict()
        assert d["format_id"] == "f3"
        assert d["sha256_hash"] == "hash123"
        assert len(d["sections"]) == 1

    def test_assemble_signed_content(self):
        secs = (
            FixedSection(section_id="a", title="A", body="body1"),
            FixedSection(section_id="b", title="B", body="body2"),
        )
        result = Bucket3FixedFormat._assemble_signed_content(secs)
        assert result == "a:body1|b:body2"

    def test_assemble_signed_content_empty(self):
        result = Bucket3FixedFormat._assemble_signed_content(())
        assert result == ""

    def test_to_sections(self):
        sec = FixedSection(section_id="sec1", title="System Boundary", body="The boundary includes...")
        f = Bucket3FixedFormat(format_id="f4", framework_id="SOC2", sections=(sec,))
        sections = f.to_sections()
        assert len(sections) == 1
        assert sections[0].heading == "System Boundary"
        assert sections[0].content == "The boundary includes..."

    def test_frozen(self):
        f = Bucket3FixedFormat(format_id="f", framework_id="F")
        with pytest.raises(AttributeError):
            f.format_id = "changed"  # type: ignore


# ---------------------------------------------------------------------------
# BucketRegistry
# ---------------------------------------------------------------------------


class TestBucketRegistry:
    def test_register_and_lookup(self):
        reg = BucketRegistry()
        reg.register("TEST_FW", "matrix")
        entry = reg.lookup("TEST_FW")
        assert entry is not None
        assert entry["bucket_type"] == "matrix"

    def test_lookup_missing(self):
        reg = BucketRegistry()
        assert reg.lookup("DOES_NOT_EXIST") is None

    def test_bucket_type(self):
        reg = BucketRegistry()
        reg.register("TEST_FW", "assessment", config_path="questions.json")
        assert reg.bucket_type("TEST_FW") == "assessment"
        assert reg.bucket_type("MISSING") is None

    def test_invalid_bucket_type(self):
        reg = BucketRegistry()
        with pytest.raises(ValueError, match="bucket_type must be one of"):
            reg.register("BAD", "invalid_type")

    def test_list_registrations(self):
        reg = BucketRegistry()
        reg.register("FW1", "matrix")
        reg.register("FW2", "fixed")
        all_reg = reg.list_registrations()
        assert "FW1" in all_reg
        assert "FW2" in all_reg
        assert all_reg["FW1"]["bucket_type"] == "matrix"

    def test_list_registrations_isolation(self):
        """Returned dict should not allow mutation of internal state."""
        reg = BucketRegistry()
        reg.register("FW", "matrix")
        d = reg.list_registrations()
        d["FW"]["bucket_type"] = "assessment"  # mutate copy
        assert reg.bucket_type("FW") == "matrix"  # original unchanged

    def test_load_config_missing(self):
        reg = BucketRegistry()
        result = reg.load_config("nonexistent_file.json")
        assert result is None

    def test_save_and_load_config(self, tmp_path):
        reg = BucketRegistry(config_dir=str(tmp_path))
        data = {"key": "value", "number": 42}
        reg.save_config("test_config.json", data)
        loaded = reg.load_config("test_config.json")
        assert loaded == data

    def test_double_register_overwrites(self):
        reg = BucketRegistry()
        reg.register("FW", "matrix")
        reg.register("FW", "fixed")
        assert reg.bucket_type("FW") == "fixed"


class TestDefaultRegistry:
    def test_default_registry_populated(self):
        reg = default_registry()
        assert reg.lookup("EU_AI_ACT") is not None
        assert reg.lookup("SOC2") is not None
        assert reg.lookup("WCAG_VPAT") is not None

    def test_default_registry_types(self):
        reg = default_registry()
        assert reg.bucket_type("EU_AI_ACT") == "assessment"
        assert reg.bucket_type("SOC2") == "fixed"
        assert reg.bucket_type("SOC3") == "matrix"

    def test_default_registry_singleton(self):
        assert default_registry() is default_registry()
