"""
Tests for DpiaFriaBridge — DPIA-FRIA mapping (Phase 3E).

Tests cover:
  - Full mapping with all fields populated
  - Per-stage mapping logic
  - Edge cases (empty answers, missing assessments, incomplete FRIA)
  - Error handling (invalid input types, missing imports)
  - Bucket registration
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.compliance.eu_ai_act.dpia_fria_bridge import (
    DpiaFriaBridge,
    _DPIA_AVAILABLE,
    _FRIA_AVAILABLE,
)
from src.protocols.runtime.compliance.eu_ai_act.art29_fria import ART29FRIAAssessment
from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire import FriaAnswer, FriaQuestionnaireEngine
from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire_engine import FriaQuestionnaireResult
from src.protocols.runtime.compliance.gdpr.art35.schema import (
    DPIAStage,
    Likelihood,
    MitigationMeasure,
    ProcessingDescription,
    Risk,
    RiskAssessment,
    Severity,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def bridge() -> DpiaFriaBridge:
    return DpiaFriaBridge()


@pytest.fixture
def sample_answers() -> tuple[FriaAnswer, ...]:
    return (
        FriaAnswer(question_id="fria_a_001", answer="Operate chatbot for customer support", compliant=True),
        FriaAnswer(question_id="fria_a_002", answer="Deployed on cloud infrastructure, EU region", compliant=True),
        FriaAnswer(question_id="fria_b_001", answer="12 months initial deployment", compliant=True),
        FriaAnswer(question_id="fria_b_002", answer="Daily usage during business hours", compliant=True),
        FriaAnswer(question_id="fria_c_001", answer="End users, customers, employees", compliant=True),
        FriaAnswer(question_id="fria_c_002", answer="Vulnerable groups: minors, elderly", compliant=True),
        FriaAnswer(question_id="fria_d_001", answer="Risk of exclusion: automated decisions may exclude vulnerable groups", compliant=True),
        FriaAnswer(question_id="fria_d_002", answer="Severity: high for vulnerable groups, likelihood: moderate", compliant=True),
        FriaAnswer(question_id="fria_e_001", answer="Human-in-the-loop review for all decisions", compliant=True),
        FriaAnswer(question_id="fria_e_002", answer="Weekly review cadence, escalation to DPO", compliant=True),
        FriaAnswer(question_id="fria_f_001", answer="Right to contest decisions via DPO", compliant=True),
        FriaAnswer(question_id="fria_f_002", answer="Formal appeals process within 30 days", compliant=True),
        FriaAnswer(question_id="fria_g_001", answer="No specific MS requirements applicable", compliant=True),
    )


@pytest.fixture
def full_assessment() -> ART29FRIAAssessment:
    return ART29FRIAAssessment(
        passed=True,
        risk_to_rights_assessed=True,
        mitigation_measures_defined=True,
        stakeholder_consultation_done=True,
        constraint_feasibility_confirmed=True,
        constraint_records=(),
        gap_description="",
        detected_at="2026-05-04T12:00:00Z",
    )


@pytest.fixture
def questionnaire(sample_answers) -> FriaQuestionnaireEngine:
    return FriaQuestionnaireEngine(
        assessment_id="test_fria_001",
        answers=sample_answers,
    )


@pytest.fixture
def fria_result(questionnaire, full_assessment) -> FriaQuestionnaireResult:
    return FriaQuestionnaireResult(
        assessment=full_assessment,
        bucket=MagicMock(),
        completed_questionnaire=questionnaire,
        config_path="bucket2_fria_questions.json",
        generated_at="2026-05-04T12:00:00Z",
    )


# ---------------------------------------------------------------------------
# Happy path — full mapping
# ---------------------------------------------------------------------------


class TestDpiaFriaBridge:
    """Full integration tests for DpiaFriaBridge."""

    def test_map_full_result(self, bridge, fria_result):
        """All FRIA fields populated — all 6 stages present in output."""
        result = bridge.map_to_dpia_inputs(fria_result)

        # DPIA has 8 members: 7 stages + ATTEST. Bridge maps 6 stages (excludes RE_EVALUATE_RESIDUAL_RISK and ATTEST)
        expected_keys = {
            DPIAStage.DESCRIBE_PROCESSING.value,
            DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY.value,
            DPIAStage.IDENTIFY_RISKS.value,
            DPIAStage.EVALUATE_RISKS.value,
            DPIAStage.DEFINE_MITIGATION.value,
            DPIAStage.DPO_CONSULTATION.value,
        }
        assert set(result.keys()) == expected_keys

    def test_map_describe_processing(self, bridge, fria_result):
        """ProcessingDescription populated from FRIA answers."""
        result = bridge.map_to_dpia_inputs(fria_result)
        desc = result[DPIAStage.DESCRIBE_PROCESSING.value]

        assert isinstance(desc, ProcessingDescription)
        assert desc.processing_activity_id == "fria_derived"
        # fria_a_* answers → purpose
        assert "chatbot" in desc.purpose
        assert "cloud infrastructure" in desc.purpose
        # fria_b_* answers → retention_period
        assert "12 months" in desc.retention_period
        # fria_c_* answers → data_categories
        assert "End users" in " ".join(desc.data_categories)
        assert desc.processing_operations == ("automated_decision_making",)

    def test_map_describe_processing_empty_answers(self, bridge):
        """No answers — bridge uses defaults."""
        empty_engine = FriaQuestionnaireEngine(assessment_id="empty")
        empty_result = FriaQuestionnaireResult(
            assessment=ART29FRIAAssessment(
                passed=False,
                risk_to_rights_assessed=False,
                mitigation_measures_defined=False,
                stakeholder_consultation_done=False,
                constraint_feasibility_confirmed=False,
                constraint_records=(),
                gap_description="No FRIA conducted",
                detected_at="2026-05-04T12:00:00Z",
            ),
            bucket=MagicMock(),
            completed_questionnaire=empty_engine,
        )
        result = bridge.map_to_dpia_inputs(empty_result)
        desc = result[DPIAStage.DESCRIBE_PROCESSING.value]

        assert isinstance(desc, ProcessingDescription)
        assert desc.purpose == "High-risk AI system deployment (per FRIA)"
        assert desc.retention_period == "Not specified in FRIA"
        assert desc.data_categories == ("data_subjects",)
        assert desc.processing_operations == ("automated_decision_making",)

    def test_map_necessity_proportionality_satisfied(self, bridge, fria_result):
        """constraint_feasibility_confirmed=True → verdict reflects feasibility."""
        result = bridge.map_to_dpia_inputs(fria_result)
        np_input = result[DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY.value]

        assert isinstance(np_input, dict)
        assert "justification" in np_input
        assert np_input["necessity_basis"] == "legal_obligation"
        assert "CONSTRAINT NOT FEASIBLE" not in np_input["justification"]

    def test_map_necessity_proportionality_not_satisfied(self, bridge):
        """constraint_feasibility_confirmed=False → flagged in justification."""
        assessment = ART29FRIAAssessment(
            passed=False,
            risk_to_rights_assessed=False,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=False,
            constraint_feasibility_confirmed=False,
            constraint_records=(),
            gap_description="Constraint enforcement not verified",
            detected_at="2026-05-04T12:00:00Z",
        )
        empty_engine = FriaQuestionnaireEngine(assessment_id="no_constraint")
        result_obj = FriaQuestionnaireResult(
            assessment=assessment, bucket=MagicMock(), completed_questionnaire=empty_engine
        )
        result = bridge.map_to_dpia_inputs(result_obj)
        np_input = result[DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY.value]

        assert "CONSTRAINT NOT FEASIBLE" in np_input["justification"]

    def test_map_identify_risks_assessed(self, bridge, fria_result):
        """risk_to_rights_assessed=True → list of Risk."""
        result = bridge.map_to_dpia_inputs(fria_result)
        risks = result[DPIAStage.IDENTIFY_RISKS.value]

        assert isinstance(risks, list)
        assert len(risks) == 1
        risk = risks[0]
        assert isinstance(risk, Risk)
        assert "exclusion" in risk.description
        assert risk.affected_data_subjects == ("data_subjects",)

    def test_map_identify_risks_not_assessed(self, bridge):
        """risk_to_rights_assessed=False → empty list."""
        assessment = ART29FRIAAssessment(
            passed=False,
            risk_to_rights_assessed=False,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=False,
            constraint_feasibility_confirmed=False,
            constraint_records=(),
            gap_description="No FRIA conducted",
            detected_at="2026-05-04T12:00:00Z",
        )
        empty_engine = FriaQuestionnaireEngine(assessment_id="no_risk")
        result_obj = FriaQuestionnaireResult(
            assessment=assessment, bucket=MagicMock(), completed_questionnaire=empty_engine
        )
        result = bridge.map_to_dpia_inputs(result_obj)
        assert result[DPIAStage.IDENTIFY_RISKS.value] == []

    def test_map_evaluate_risks_assessed(self, bridge, fria_result):
        """risk_to_rights_assessed=True → RiskAssessment with default POSSIBLE/CONSIDERABLE."""
        result = bridge.map_to_dpia_inputs(fria_result)
        assessments = result[DPIAStage.EVALUATE_RISKS.value]

        assert isinstance(assessments, list)
        assert len(assessments) == 1
        ra = assessments[0]
        assert isinstance(ra, RiskAssessment)
        assert ra.likelihood == Likelihood.POSSIBLE
        assert ra.severity == Severity.CONSIDERABLE

    def test_map_evaluate_risks_not_assessed(self, bridge):
        """risk_to_rights_assessed=False → empty list."""
        assessment = ART29FRIAAssessment(
            passed=False,
            risk_to_rights_assessed=False,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=False,
            constraint_feasibility_confirmed=False,
            constraint_records=(),
            gap_description="No FRIA conducted",
            detected_at="2026-05-04T12:00:00Z",
        )
        empty_engine = FriaQuestionnaireEngine(assessment_id="no_risk_eval")
        result_obj = FriaQuestionnaireResult(
            assessment=assessment, bucket=MagicMock(), completed_questionnaire=empty_engine
        )
        result = bridge.map_to_dpia_inputs(result_obj)
        assert result[DPIAStage.EVALUATE_RISKS.value] == []

    def test_map_define_mitigation_defined(self, bridge, fria_result):
        """mitigation_measures_defined=True → list of MitigationMeasure."""
        result = bridge.map_to_dpia_inputs(fria_result)
        measures = result[DPIAStage.DEFINE_MITIGATION.value]

        assert isinstance(measures, list)
        assert len(measures) == 1
        mm = measures[0]
        assert isinstance(mm, MitigationMeasure)
        assert "Human-in-the-loop" in mm.description
        assert mm.owner == "fria_assessment"
        assert mm.evidence_ref == "fria_questionnaire"

    def test_map_define_mitigation_not_defined(self, bridge):
        """mitigation_measures_defined=False → empty list."""
        assessment = ART29FRIAAssessment(
            passed=False,
            risk_to_rights_assessed=False,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=False,
            constraint_feasibility_confirmed=False,
            constraint_records=(),
            gap_description="No FRIA conducted",
            detected_at="2026-05-04T12:00:00Z",
        )
        empty_engine = FriaQuestionnaireEngine(assessment_id="no_mitigation")
        result_obj = FriaQuestionnaireResult(
            assessment=assessment, bucket=MagicMock(), completed_questionnaire=empty_engine
        )
        result = bridge.map_to_dpia_inputs(result_obj)
        assert result[DPIAStage.DEFINE_MITIGATION.value] == []

    def test_map_dpo_consultation_done(self, bridge, fria_result):
        """stakeholder_consultation_done=True → consultation dict."""
        result = bridge.map_to_dpia_inputs(fria_result)
        consultation = result[DPIAStage.DPO_CONSULTATION.value]

        assert isinstance(consultation, dict)
        assert consultation["consultation_done"] is True
        assert consultation["source"] == "fria"
        assert "Right to contest" in consultation["remedy_description"]

    def test_map_dpo_consultation_not_done(self, bridge):
        """stakeholder_consultation_done=False → None."""
        assessment = ART29FRIAAssessment(
            passed=False,
            risk_to_rights_assessed=False,
            mitigation_measures_defined=False,
            stakeholder_consultation_done=False,
            constraint_feasibility_confirmed=False,
            constraint_records=(),
            gap_description="No FRIA conducted",
            detected_at="2026-05-04T12:00:00Z",
        )
        empty_engine = FriaQuestionnaireEngine(assessment_id="no_consult")
        result_obj = FriaQuestionnaireResult(
            assessment=assessment, bucket=MagicMock(), completed_questionnaire=empty_engine
        )
        result = bridge.map_to_dpia_inputs(result_obj)
        assert result[DPIAStage.DPO_CONSULTATION.value] is None

    def test_map_processing_activity_id_custom(self, bridge, fria_result):
        """Custom processing_activity_id propagated through."""
        custom_id = "my_processing_activity_42"
        result = bridge.map_to_dpia_inputs(fria_result, processing_activity_id=custom_id)
        desc = result[DPIAStage.DESCRIBE_PROCESSING.value]
        assert desc.processing_activity_id == custom_id

    def test_output_dict_keys(self, bridge, fria_result):
        """All 6 expected stage keys present."""
        result = bridge.map_to_dpia_inputs(fria_result)
        assert DPIAStage.DESCRIBE_PROCESSING.value in result
        assert DPIAStage.ASSESS_NECESSITY_PROPORTIONALITY.value in result
        assert DPIAStage.IDENTIFY_RISKS.value in result
        assert DPIAStage.EVALUATE_RISKS.value in result
        assert DPIAStage.DEFINE_MITIGATION.value in result
        assert DPIAStage.DPO_CONSULTATION.value in result

    # ------------------------------------------------------------------
    # Bucket registration
    # ------------------------------------------------------------------

    def test_register_bucket(self, bridge):
        """register_bucket() calls default_registry().register()."""
        with patch("runtime.reporting.bucket_registry.default_registry") as mock_registry:
            mock_instance = MagicMock()
            mock_registry.return_value = mock_instance

            DpiaFriaBridge.register_bucket()

            mock_instance.register.assert_called_once_with("DPIA_FRIA", "matrix")

    # ------------------------------------------------------------------
    # Error handling
    # ------------------------------------------------------------------

    def test_map_invalid_result_type(self, bridge):
        """Non-FriaQuestionnaireResult raises TypeError."""
        with pytest.raises(TypeError, match="Expected FriaQuestionnaireResult"):
            bridge.map_to_dpia_inputs("not a FRIA result")  # type: ignore[arg-type]

    # ------------------------------------------------------------------
    # Answers by section
    # ------------------------------------------------------------------

    def test_map_answers_by_section(self, bridge, fria_result, sample_answers):
        """All 7 question sections (a-g) extract correctly."""
        # Use bridge's internal helper via a known property
        result = bridge.map_to_dpia_inputs(fria_result)

        # The processing description should contain data from sections a, b, c
        desc = result[DPIAStage.DESCRIBE_PROCESSING.value]
        # Section a answers should be in purpose
        section_a_answers = [a.answer for a in sample_answers if a.question_id.startswith("fria_a")]
        for ans in section_a_answers:
            assert ans in desc.purpose

        # Section b answers should be in retention_period
        section_b_answers = [a.answer for a in sample_answers if a.question_id.startswith("fria_b")]
        for ans in section_b_answers:
            assert ans in desc.retention_period

        # Section c answers should be in data_categories
        section_c_answers = [a.answer for a in sample_answers if a.question_id.startswith("fria_c")]
        for ans in section_c_answers:
            assert ans in " ".join(desc.data_categories)


# ---------------------------------------------------------------------------
# Import resilience tests
# ---------------------------------------------------------------------------


class TestDpiaFriaBridgeImportResilience:
    """Bridge loads even when FRIA or DPIA modules unavailable."""

    def test_import_fria_not_available(self):
        """Bridge module loads (but warns) when FRIA not available."""
        # The module-level _FRIA_AVAILABLE is True in test env — test the
        # RuntimeError path via instantiation guard
        bridge = DpiaFriaBridge()
        with patch("runtime.compliance.eu_ai_act.dpia_fria_bridge._FRIA_AVAILABLE", False):
            with pytest.raises(RuntimeError, match="FRIA modules not available"):
                bridge._check_imports()

    def test_import_dpia_not_available(self):
        """Bridge module loads (but warns) when DPIA not available."""
        bridge = DpiaFriaBridge()
        with patch("runtime.compliance.eu_ai_act.dpia_fria_bridge._DPIA_AVAILABLE", False):
            with pytest.raises(RuntimeError, match="DPIA modules not available"):
                bridge._check_imports()

    def test_register_bucket_skipped_when_not_available(self):
        """register_bucket() no-ops when FRIA or DPIA unavailable."""
        with (
            patch("runtime.compliance.eu_ai_act.dpia_fria_bridge._FRIA_AVAILABLE", False),
            patch("runtime.compliance.eu_ai_act.dpia_fria_bridge._DPIA_AVAILABLE", True),
        ):
            # Should not raise
            DpiaFriaBridge.register_bucket()
