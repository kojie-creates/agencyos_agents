"""
Tests for FRIA questionnaire engine — FriaQuestionnaireEngine.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.protocols.runtime.compliance.eu_ai_act.fria_questionnaire import (
    FriaAnswer,
    FriaQuestionnaireEngine,
)


def _make_minimal_config(tmp_path: Path) -> str:
    """Write a minimal FRIA question config and return path."""
    config = {
        "template_id": "test_fria_v1",
        "framework": "EU_AI_ACT",
        "description": "Test config",
        "version": "1.0",
        "sections": [
            {
                "section_id": "test_sec_1",
                "heading": "Test Section 1",
                "paragraph": "27_1_a",
                "questions": [
                    {
                        "id": "test_q_001",
                        "question": "Test required question 1?",
                        "response_type": "text",
                        "required": True,
                        "evidence_required": True,
                    },
                    {
                        "id": "test_q_002",
                        "question": "Test optional question?",
                        "response_type": "text",
                        "required": False,
                        "evidence_required": False,
                    },
                ],
            },
            {
                "section_id": "test_sec_2",
                "heading": "Test Section 2",
                "paragraph": "27_1_b",
                "questions": [
                    {
                        "id": "test_q_003",
                        "question": "Another required question?",
                        "response_type": "text",
                        "required": True,
                        "evidence_required": False,
                    },
                ],
            },
        ],
    }
    config_path = tmp_path / "test_fria_config.json"
    with open(config_path, "w") as f:
        json.dump(config, f)
    return str(config_path)


class TestFriaQuestionnaireEngine(unittest.TestCase):
    """FriaQuestionnaireEngine construction and configuration."""

    def test_default_construction(self):
        """Engine constructs with default config path."""
        engine = FriaQuestionnaireEngine()
        self.assertEqual(engine.framework_id, "EU_AI_ACT")
        self.assertEqual(engine.config_path, "bucket2_fria_questions.json")
        self.assertEqual(engine.answers, ())
        self.assertTrue(len(engine.assessment_id) > 0)
        self.assertTrue(len(engine.generated_at) > 0)

    def test_custom_framework_id(self):
        """Can set custom framework ID."""
        engine = FriaQuestionnaireEngine(framework_id="GDPR_DPIA")
        self.assertEqual(engine.framework_id, "GDPR_DPIA")

    def test_custom_assessment_id(self):
        """Can set custom assessment ID."""
        engine = FriaQuestionnaireEngine(assessment_id="test-123")
        self.assertEqual(engine.assessment_id, "test-123")

    def test_immutable_defaults(self):
        """Default-constructed engine is frozen."""
        engine = FriaQuestionnaireEngine()
        with self.assertRaises(AttributeError):
            engine.assessment_id = "changed"


class TestFriaAnswerQuestion(unittest.TestCase):
    """FriaQuestionnaireEngine.answer_question behaviour."""

    def setUp(self):
        self.engine = FriaQuestionnaireEngine()

    def test_answer_question_returns_new_instance(self):
        """answer_question() returns new engine, does not mutate."""
        q_id = "fria_a_001"
        engine2 = self.engine.answer_question(q_id, "Test answer", compliant=True)
        self.assertIsNot(engine2, self.engine)
        # Original unchanged
        self.assertEqual(len(self.engine.answers), 0)
        # New has answer
        self.assertEqual(len(engine2.answers), 1)

    def test_answer_question_stores_answer(self):
        """Answer is stored correctly."""
        engine = self.engine.answer_question(
            "fria_a_001", "Processes documented.", evidence_ref="doc:v1", compliant=True
        )
        ans = engine.answers[0]
        self.assertEqual(ans.question_id, "fria_a_001")
        self.assertEqual(ans.answer, "Processes documented.")
        self.assertEqual(ans.evidence_ref, "doc:v1")
        self.assertTrue(ans.compliant)

    def test_answer_question_updates_existing(self):
        """Re-answering same question replaces previous answer."""
        engine = self.engine.answer_question("fria_a_001", "First answer", compliant=False)
        engine2 = engine.answer_question("fria_a_001", "Updated answer", compliant=True)
        self.assertEqual(len(engine2.answers), 1)
        self.assertEqual(engine2.answers[0].answer, "Updated answer")
        self.assertTrue(engine2.answers[0].compliant)

    def test_answer_question_multiple(self):
        """Can answer multiple different questions."""
        engine = self.engine
        engine = engine.answer_question("fria_a_001", "Answer 1", compliant=True)
        engine = engine.answer_question("fria_b_001", "Answer 2", compliant=False)
        self.assertEqual(len(engine.answers), 2)

    def test_frozen_instance_guarantee(self):
        """Engine instances are frozen."""
        with self.assertRaises(AttributeError):
            self.engine.answers = ()

    def test_fria_answer_frozen(self):
        """FriaAnswer instances are frozen."""
        ans = FriaAnswer(question_id="q1", answer="test", compliant=True)
        with self.assertRaises(AttributeError):
            ans.answer = "changed"


class TestFriaEvaluate(unittest.TestCase):
    """FriaQuestionnaireEngine.evaluate() compliance result."""

    def setUp(self):
        self.engine = FriaQuestionnaireEngine()

    def test_no_answers_returns_partial(self):
        """No answers -> partial."""
        self.assertEqual(self.engine.evaluate(), "partial")

    def test_all_compliant_returns_compliant(self):
        """All answers compliant -> compliant."""
        engine = self.engine
        engine = engine.answer_question("q1", "ok", compliant=True)
        engine = engine.answer_question("q2", "ok", compliant=True)
        self.assertEqual(engine.evaluate(), "compliant")

    def test_any_non_compliant_returns_non_compliant(self):
        """Any non-compliant answer -> non_compliant."""
        engine = self.engine
        engine = engine.answer_question("q1", "ok", compliant=True)
        engine = engine.answer_question("q2", "fail", compliant=False)
        self.assertEqual(engine.evaluate(), "non_compliant")

    def test_all_non_compliant_returns_non_compliant(self):
        """All non-compliant -> non_compliant."""
        engine = self.engine
        engine = engine.answer_question("q1", "fail", compliant=False)
        self.assertEqual(engine.evaluate(), "non_compliant")


class TestFriaGetAnswer(unittest.TestCase):
    """FriaQuestionnaireEngine.get_answer() and get_unanswered()."""

    def setUp(self):
        self.engine = FriaQuestionnaireEngine()

    def test_get_answer_existing(self):
        """get_answer returns answer for existing question."""
        engine = self.engine.answer_question("q1", "some answer", compliant=True)
        ans = engine.get_answer("q1")
        self.assertIsNotNone(ans)
        self.assertEqual(ans.answer, "some answer")

    def test_get_answer_missing(self):
        """get_answer returns None for unanswered question."""
        ans = self.engine.get_answer("nonexistent")
        self.assertIsNone(ans)

    def test_get_answer_empty_engine(self):
        """get_answer returns None when no answers at all."""
        ans = self.engine.get_answer("q1")
        self.assertIsNone(ans)

    def test_get_unanswered_with_answers(self):
        """get_unanswered excludes answered required questions."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = _make_minimal_config(Path(tmpdir))
            engine = FriaQuestionnaireEngine(config_path=cfg)
            engine = engine.answer_question("test_q_001", "answered", compliant=True)
            remaining = engine.get_unanswered()
            ids = [q["id"] for q in remaining]
            self.assertNotIn("test_q_001", ids)
            # test_q_003 is still unanswered
            self.assertIn("test_q_003", ids)


class TestFriaToAssessment(unittest.TestCase):
    """FriaQuestionnaireEngine.to_assessment() Bucket2Assessment conversion."""

    def test_to_assessment_without_bucket(self):
        """to_assessment returns Bucket2Assessment when module available."""
        engine = FriaQuestionnaireEngine()
        result = engine.to_assessment()
        # Bucket registry is available in test env
        if hasattr(result, "framework_id"):
            self.assertEqual(result.framework_id, "EU_AI_ACT")
        else:
            self.assertIsInstance(result, dict)

    def test_to_assessment_reflects_answers(self):
        """to_assessment includes answer data."""
        engine = FriaQuestionnaireEngine()
        engine = engine.answer_question("q1", "my answer", compliant=True)
        # Will use fallback dict since no real config sections loaded
        result = engine.to_assessment()
        if isinstance(result, dict):
            self.assertTrue(len(result.get("answers", [])) > 0)


class TestFriaLoadConfig(unittest.TestCase):
    """FriaQuestionnaireEngine config loading."""

    def test_load_from_explicit_path(self):
        """Can load config from explicit path."""
        engine = FriaQuestionnaireEngine(
            config_path="bucket2_fria_questions.json"
        )
        data = engine.config_data
        self.assertIn("template_id", data)
        self.assertEqual(data["template_id"], "fria_art27_questionnaire_v1")
        self.assertIn("sections", data)
        self.assertEqual(len(data["sections"]), 7)

    def test_config_sections_have_questions(self):
        """Loaded config sections contain questions."""
        engine = FriaQuestionnaireEngine(
            config_path="bucket2_fria_questions.json"
        )
        for sec in engine.config_data.get("sections", []):
            self.assertIn("questions", sec)
            self.assertTrue(len(sec["questions"]) > 0, f"no questions in {sec['section_id']}")

    def test_config_includes_evidence_requirements(self):
        """Questions specify evidence_required correctly."""
        engine = FriaQuestionnaireEngine(
            config_path="bucket2_fria_questions.json"
        )
        evidence_required_ids = ["fria_a_001", "fria_d_001", "fria_e_001", "fria_f_001"]
        for sec in engine.config_data.get("sections", []):
            for q in sec.get("questions", []):
                if q["id"] in evidence_required_ids:
                    self.assertTrue(q["evidence_required"], f"{q['id']} should need evidence")
