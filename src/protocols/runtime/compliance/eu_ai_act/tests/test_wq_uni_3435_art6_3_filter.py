# coding: utf-8
# WQ-UNI-3435
"""
Tests for EU AI Act Article 6(3) filter mechanism.

Covers the four exemption conditions listed in Article 6(3) and the
FilterAssessment schema required by WQ-UNI-3435.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act import (
    Art63FilterCondition,
    Art63FilterEngine,
    FilterAssessment,
    assess_art6_3_filter,
)


class TestFilterAssessmentSchema:
    def test_valid_exempt_assessment_to_dict(self):
        assessment = FilterAssessment(
            system_id="sys-3435",
            condition_applied=Art63FilterCondition.NARROW_PROCEDURAL_TASK,
            exempted=True,
            reasoning="Article 6(3)(a): narrow procedural task.",
            assessed_at=datetime(2026, 5, 19, 12, 0, 0, tzinfo=timezone.utc),
        )

        assert assessment.to_dict() == {
            "system_id": "sys-3435",
            "condition_applied": "NARROW_PROCEDURAL_TASK",
            "exempted": True,
            "reasoning": "Article 6(3)(a): narrow procedural task.",
            "assessed_at": "2026-05-19T12:00:00+00:00",
        }

    def test_valid_non_exempt_assessment(self):
        assessment = FilterAssessment(
            system_id="sys-3435",
            condition_applied=Art63FilterCondition.NONE,
            exempted=False,
            reasoning="Article 6(3): no exemption condition matched.",
            assessed_at=datetime.now(timezone.utc),
        )

        assert assessment.condition_applied == Art63FilterCondition.NONE
        assert assessment.exempted is False

    def test_exempted_requires_exemption_condition(self):
        with pytest.raises(ValueError, match="exempted=True requires"):
            FilterAssessment(
                system_id="sys-3435",
                condition_applied=Art63FilterCondition.NONE,
                exempted=True,
                reasoning="Invalid",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_non_exempt_must_use_none_condition(self):
        with pytest.raises(ValueError, match="exempted=False requires"):
            FilterAssessment(
                system_id="sys-3435",
                condition_applied=Art63FilterCondition.PREPARATORY_TASK,
                exempted=False,
                reasoning="Invalid",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_empty_system_id_raises(self):
        with pytest.raises(ValueError, match="system_id is required"):
            FilterAssessment(
                system_id="",
                condition_applied=Art63FilterCondition.NONE,
                exempted=False,
                reasoning="Article 6(3): no exemption condition matched.",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_empty_reasoning_raises(self):
        with pytest.raises(ValueError, match="reasoning is required"):
            FilterAssessment(
                system_id="sys-3435",
                condition_applied=Art63FilterCondition.NONE,
                exempted=False,
                reasoning="",
                assessed_at=datetime.now(timezone.utc),
            )

    def test_naive_assessed_at_raises(self):
        with pytest.raises(ValueError, match="assessed_at must be timezone-aware"):
            FilterAssessment(
                system_id="sys-3435",
                condition_applied=Art63FilterCondition.NONE,
                exempted=False,
                reasoning="Article 6(3): no exemption condition matched.",
                assessed_at=datetime.now(),
            )


class TestArt63FilterEngine:
    @pytest.fixture
    def engine(self):
        return Art63FilterEngine()

    def test_narrow_procedural_task_exemption(self, engine):
        result = engine.assess(
            system_id="proc-001",
            intended_use="The system only performs a narrow procedural task: clerical sorting and routing of complete applications.",
        )

        assert result.exempted is True
        assert result.condition_applied == Art63FilterCondition.NARROW_PROCEDURAL_TASK
        assert "Article 6(3)(a)" in result.reasoning

    def test_improves_previously_completed_human_activity_exemption(self, engine):
        result = engine.assess(
            system_id="human-activity-001",
            intended_use="The tool improves a previously completed human activity by formatting and checking a report already completed by a human reviewer.",
        )

        assert result.exempted is True
        assert result.condition_applied == Art63FilterCondition.IMPROVES_COMPLETED_HUMAN_ACTIVITY
        assert "Article 6(3)(b)" in result.reasoning

    def test_detects_decision_patterns_or_deviations_exemption(self, engine):
        result = engine.assess(
            system_id="pattern-001",
            intended_use="The system detects decision-making patterns and deviations across prior human decisions for audit review.",
        )

        assert result.exempted is True
        assert result.condition_applied == Art63FilterCondition.DETECTS_DECISION_PATTERNS
        assert "Article 6(3)(c)" in result.reasoning

    def test_preparatory_task_to_assessment_exemption(self, engine):
        result = engine.assess(
            system_id="prep-001",
            intended_use="The system performs a preparatory task to an assessment by organizing evidence for a later human assessment.",
        )

        assert result.exempted is True
        assert result.condition_applied == Art63FilterCondition.PREPARATORY_TASK
        assert "Article 6(3)(d)" in result.reasoning

    def test_no_condition_returns_non_exempt(self, engine):
        result = engine.assess(
            system_id="decision-001",
            intended_use="The system autonomously ranks applicants and produces a decision recommendation for admission.",
        )

        assert result.exempted is False
        assert result.condition_applied == Art63FilterCondition.NONE
        assert "no Article 6(3) exemption condition matched" in result.reasoning

    def test_empty_system_id_raises(self, engine):
        with pytest.raises(ValueError, match="system_id is required"):
            engine.assess(system_id="", intended_use="narrow procedural task")

    def test_empty_intended_use_raises(self, engine):
        with pytest.raises(ValueError, match="intended_use is required"):
            engine.assess(system_id="sys-3435", intended_use="")

    def test_convenience_function(self):
        result = assess_art6_3_filter(
            system_id="convenience-001",
            intended_use="This performs a preparatory task to an assessment.",
        )

        assert result.exempted is True
        assert result.condition_applied == Art63FilterCondition.PREPARATORY_TASK

    def test_deterministic_result_fields_except_timestamp(self, engine):
        intended_use = "The system only performs a narrow procedural task for clerical routing."

        first = engine.assess(system_id="det-001", intended_use=intended_use)
        second = engine.assess(system_id="det-001", intended_use=intended_use)

        assert first.system_id == second.system_id
        assert first.condition_applied == second.condition_applied
        assert first.exempted == second.exempted
        assert first.reasoning == second.reasoning
        assert first.assessed_at.tzinfo is not None
        assert second.assessed_at.tzinfo is not None
