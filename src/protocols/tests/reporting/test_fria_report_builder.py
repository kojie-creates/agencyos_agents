"""
Tests for FRIA report builder — FriaReportBuilder + orchestrator integration.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire import (
    FriaQuestionnaireEngine,
)
from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire_engine import (
    FriaOrchestrator,
    FriaQuestionnaireResult,
)
from src.protocols.runtime.reporting.bucket_registry import (
    AssessmentQuestion,
    AssessmentSection,
    Bucket2Assessment,
)
from src.protocols.runtime.reporting.fria_report_builder import (
    FriaReportBuilder,
    FriaReportConfig,
)
from src.protocols.runtime.reporting.shared_chrome import (
    ChromeConfig,
    ChromePalette,
    ChromeTypography,
    ReportSection,
)


def _is_pdf(data: bytes) -> bool:
    """Check if bytes are PDF format."""
    return data.startswith(b"%PDF")


def _render_text(builder: FriaReportBuilder, assessment) -> str:
    """Get text content, handling PDF vs text fallback."""
    data = builder.build_report(assessment)
    if _is_pdf(data):
        # Use standalone text fallback directly
        return builder._render_standalone_text(assessment).decode("utf-8")
    return data.decode("utf-8")


class TestFriaReportBuilder(unittest.TestCase):
    """FriaReportBuilder construction and configuration."""

    def test_default_construction(self):
        """Builder constructs with default config."""
        builder = FriaReportBuilder()
        self.assertIsNotNone(builder)

    def test_custom_config(self):
        """Builder accepts custom FriaReportConfig."""
        custom = FriaReportConfig(
            classification="CONFIDENTIAL",
            output_dir="/tmp/fria_reports",
        )
        builder = FriaReportBuilder(config=custom)
        self.assertIsNotNone(builder)

    def test_config_defaults(self):
        """FriaReportConfig has sensible defaults."""
        cfg = FriaReportConfig()
        self.assertEqual(cfg.classification, "PUBLIC")
        self.assertEqual(cfg.output_dir, "runtime_state/reports")
        self.assertTrue(cfg.show_cover)


class TestFriaReportBuilderRender(unittest.TestCase):
    """FriaReportBuilder render methods."""

    def setUp(self):
        self.builder = FriaReportBuilder()
        self.assessment = Bucket2Assessment(
            assessment_id="test-fria-001",
            framework_id="EU_AI_ACT",
            config_path="bucket2_fria_questions.json",
            sections=(
                AssessmentSection(
                    section_id="test_section",
                    heading="Test Section",
                    questions=(
                        AssessmentQuestion(
                            question_id="test_q_001",
                            question_text="Test question?",
                            answer="Test answer.",
                            compliant=True,
                        ),
                    ),
                ),
            ),
            overall_result="compliant",
            generated_at="2026-05-04T12:00:00+00:00",
        )

    def test_build_report_returns_bytes(self):
        """build_report returns non-empty bytes."""
        result = self.builder.build_report(self.assessment)
        self.assertIsInstance(result, bytes)
        self.assertTrue(len(result) > 0)

    def test_build_report_to_file_writes_file(self):
        """build_report_to_file writes output file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = FriaReportConfig(output_dir=tmpdir)
            builder = FriaReportBuilder(config=cfg)
            result = builder.build_report_to_file(self.assessment, output_path=None)
            files = list(Path(tmpdir).iterdir())
            self.assertTrue(len(files) > 0)

    def test_build_report_to_file_explicit_path(self):
        """build_report_to_file writes to explicit path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = os.path.join(tmpdir, "my_fria_report.txt")
            builder = FriaReportBuilder()
            result = builder.build_report_to_file(
                self.assessment, output_path=out_path
            )
            self.assertTrue(os.path.exists(out_path))

    def test_build_report_text_fallback(self):
        """build_report produces readable text via fallback."""
        text = _render_text(self.builder, self.assessment)
        self.assertIn("FUNDAMENTAL RIGHTS IMPACT ASSESSMENT", text)
        self.assertIn("EU AI Act", text)

    def test_build_report_includes_assessment_id(self):
        """Report text includes the assessment ID."""
        text = _render_text(self.builder, self.assessment)
        self.assertIn("test-fria-001", text)

    def test_build_report_includes_result(self):
        """Report text includes overall result."""
        text = _render_text(self.builder, self.assessment)
        self.assertIn("COMPLIANT", text.upper())

    def test_build_report_non_compliant_result(self):
        """Report reflects non-compliant assessment."""
        bad_assessment = Bucket2Assessment(
            assessment_id="test-fria-002",
            framework_id="EU_AI_ACT",
            overall_result="non_compliant",
        )
        text = _render_text(self.builder, bad_assessment)
        self.assertIn("NON_COMPLIANT", text.upper())

    def test_standalone_text_fallback_bytes(self):
        """_render_standalone_text returns utf-8 bytes."""
        text_bytes = self.builder._render_standalone_text(self.assessment)
        self.assertIsInstance(text_bytes, bytes)
        text_bytes.decode("utf-8")  # should not raise


class TestFriaReportBuilderSections(unittest.TestCase):
    """FriaReportBuilder section conversion and metadata."""

    def setUp(self):
        self.builder = FriaReportBuilder()

    def test_assessment_to_sections_preserves_questions(self):
        """to_sections preserves question content."""
        assessment = Bucket2Assessment(
            assessment_id="sec-test",
            framework_id="EU_AI_ACT",
            sections=(
                AssessmentSection(
                    section_id="s1",
                    heading="Risk Assessment",
                    questions=(
                        AssessmentQuestion(
                            question_id="q1",
                            question_text="What risks?",
                            answer="All risks assessed.",
                            compliant=True,
                        ),
                    ),
                ),
            ),
            overall_result="compliant",
        )
        text = _render_text(self.builder, assessment)
        self.assertIn("RISK ASSESSMENT", text.upper())

    def test_assessment_with_dict_fallback(self):
        """build_report handles dict assessment (bucket fallback)."""
        dict_assessment = {
            "assessment_id": "dict-test",
            "framework_id": "EU_AI_ACT",
            "overall_result": "partial",
            "generated_at": "2026-01-01T00:00:00+00:00",
            "answers": [
                {"question_id": "q1", "answer": "Partial answer", "compliant": True},
                {"question_id": "q2", "answer": "Missing evidence", "compliant": False},
            ],
        }
        text = _render_text(self.builder, dict_assessment)
        self.assertIn("PARTIAL", text.upper())

    def test_empty_assessment(self):
        """build_report handles minimal assessment."""
        empty = Bucket2Assessment(
            assessment_id="empty",
            framework_id="EU_AI_ACT",
            overall_result="not_assessed",
        )
        result = self.builder.build_report(empty)
        self.assertTrue(len(result) > 0)

    def test_build_report_pdf_or_bytes(self):
        """build_report returns valid PDF or text bytes."""
        assessment = Bucket2Assessment(
            assessment_id="pdf-test",
            framework_id="EU_AI_ACT",
            overall_result="compliant",
        )
        result = self.builder.build_report(assessment)
        is_pdf = _is_pdf(result)
        is_text = result.startswith(b"=") or result.startswith(b"FUNDAMENTAL")
        self.assertTrue(is_pdf or is_text)


class TestFriaOrchestrator(unittest.TestCase):
    """FriaOrchestrator integration with FRIA engine."""

    def test_orchestrator_constructs(self):
        """FriaOrchestrator constructs with default engines."""
        orch = FriaOrchestrator()
        self.assertIsNotNone(orch)

    def test_orchestrator_with_questionnaire_only(self):
        """Orchestrator works with questionnaire engine only."""
        q_engine = FriaQuestionnaireEngine()
        orch = FriaOrchestrator(questionnaire_engine=q_engine)
        result = orch.check_with_questionnaire(None)
        self.assertIsInstance(result, FriaQuestionnaireResult)
        self.assertIsNone(result.assessment)

    def test_questionnaire_maps_assessment_with_evidence(self):
        """check_with_questionnaire with evidence record passes."""
        from src.protocols.runtime.compliance.eu_ai_act.art29_fria import (
            ART29FRIAEngine,
            ART29FRIAInput,
        )

        # Create mock evidence with enforceable constraint
        class MockConstraint:
            constraint_id = "c1"
            required_control = "block_execution"
            enforceability = "enforceable"
            severity_if_unmet = "high"
            gap_description = None
            required_remediation = None

        class MockEvidenceRecord:
            constraint_feasibility = [MockConstraint()]

        engine = ART29FRIAEngine()
        inp = ART29FRIAInput(
            system_id="test-system",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=True,
            evidence_record=MockEvidenceRecord(),
        )
        q_engine = FriaQuestionnaireEngine()
        orch = FriaOrchestrator(
            fria_engine=engine,
            questionnaire_engine=q_engine,
        )
        result = orch.check_with_questionnaire(inp)
        self.assertIsInstance(result, FriaQuestionnaireResult)
        self.assertIsNotNone(result.assessment)
        self.assertTrue(result.assessment.passed,
                        f"Expected passed=True, got passed=False with gaps: {result.assessment.gap_description}")

    def test_questionnaire_maps_assessment_no_evidence(self):
        """check_with_questionnaire without evidence returns not-passed."""
        from src.protocols.runtime.compliance.eu_ai_act.art29_fria import (
            ART29FRIAEngine,
            ART29FRIAInput,
        )

        engine = ART29FRIAEngine()
        inp = ART29FRIAInput(
            system_id="test-system",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=True,
            evidence_record=None,
        )
        q_engine = FriaQuestionnaireEngine()
        orch = FriaOrchestrator(fria_engine=engine, questionnaire_engine=q_engine)
        result = orch.check_with_questionnaire(inp)
        self.assertIsInstance(result, FriaQuestionnaireResult)
        self.assertIsNotNone(result.assessment)
        # No evidence -> constraint_feasibility=False -> overall not passed
        self.assertFalse(result.assessment.passed)

    def test_orchestrator_to_dict(self):
        """FriaQuestionnaireResult.to_dict serializes correctly."""
        from src.protocols.runtime.compliance.eu_ai_act.art29_fria import (
            ART29FRIAEngine,
            ART29FRIAInput,
        )

        engine = ART29FRIAEngine()
        inp = ART29FRIAInput(
            system_id="test-system",
            risk_to_rights_assessed=False,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=False,
            evidence_record=None,
        )
        q_engine = FriaQuestionnaireEngine()
        orch = FriaOrchestrator(fria_engine=engine, questionnaire_engine=q_engine)
        result = orch.check_with_questionnaire(inp)
        d = result.to_dict()
        self.assertIn("passed", d)
        self.assertIn("overall_result", d)
        self.assertEqual(d["passed"], False)

    def test_check_with_questionnaire_on_engine(self):
        """ART29FRIAEngine.check_with_questionnaire() returns tuple."""
        from src.protocols.runtime.compliance.eu_ai_act.art29_fria import (
            ART29FRIAEngine,
            ART29FRIAInput,
        )

        engine = ART29FRIAEngine()
        inp = ART29FRIAInput(
            system_id="test",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=True,
            evidence_record=None,
        )
        result = engine.check_with_questionnaire(inp)
        self.assertEqual(len(result), 2)  # (assessment, bucket)

    def test_questionnaire_answers_mapped_correctly(self):
        """check_with_questionnaire maps all 13 questions."""
        from src.protocols.runtime.compliance.eu_ai_act.art29_fria import (
            ART29FRIAEngine,
            ART29FRIAInput,
        )

        class MockConstraint:
            constraint_id = "c1"
            required_control = "block_execution"
            enforceability = "enforceable"
            severity_if_unmet = "high"
            gap_description = None
            required_remediation = None

        class MockEvidenceRecord:
            constraint_feasibility = [MockConstraint()]

        engine = ART29FRIAEngine()
        inp = ART29FRIAInput(
            system_id="test",
            risk_to_rights_assessed=True,
            mitigation_measures_defined=True,
            stakeholder_consultation_done=True,
            evidence_record=MockEvidenceRecord(),
        )
        q_engine = FriaQuestionnaireEngine()
        orch = FriaOrchestrator(fria_engine=engine, questionnaire_engine=q_engine)
        result = orch.check_with_questionnaire(inp)

        # Verify all 13 questions auto-answered
        answers = result.completed_questionnaire.answers
        expected_ids = [
            "fria_a_001", "fria_a_002",
            "fria_b_001", "fria_b_002",
            "fria_c_001",
            "fria_d_001", "fria_d_002",
            "fria_e_001", "fria_e_002",
            "fria_f_001", "fria_f_002",
            "fria_g_001",
        ]
        answered_ids = [a.question_id for a in answers]
        for eid in expected_ids:
            self.assertIn(eid, answered_ids, f"Missing answer for {eid}")

        # All should be compliant since everything passed
        for a in answers:
            self.assertTrue(a.compliant, f"Question {a.question_id} should be compliant")


if __name__ == "__main__":
    unittest.main()
