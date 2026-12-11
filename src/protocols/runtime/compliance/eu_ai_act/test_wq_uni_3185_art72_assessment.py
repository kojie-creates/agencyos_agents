"""
WQ-UNI-3185 / WQ-UNI-3467 -- ART-72 Post-Market Assessment Engine Tests.

Tests verify:
1. All monitoring in place -> passed=True
2. No monitoring plan -> passed=False, emits violation
3. No data collection -> passed=False
4. No review intervals -> passed=False
5. No incident feedback -> passed=False
6. Missing control_writer (None) does not crash
7. High-risk system with all checks passes

WQ-UNI-3185 design reference: team/handoffs/WQ-UNI-3185_architect_design.md
WQ-UNI-3467 relocation reference: team/handoffs/WQ-UNI-3467_architect_design.md
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_assessment import (
    ART72PostMarketAssessmentEngine,
    ART72PostMarketAssessmentInput,
)


class TestART72PostMarketAssessmentEngine:
    """Test ART72PostMarketAssessmentEngine compliance assessment."""

    def test_all_monitoring_in_place_passes(self):
        """All monitoring fields True -> passed=True, no emission."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART72PostMarketAssessmentEngine(control_writer=mock_writer)
        inp = ART72PostMarketAssessmentInput(
            system_id="sys-001",
            risk_classification="high-risk",
            monitoring_plan_exists=True,
            data_collection_active=True,
            review_intervals_set=True,
            incident_feedback_loop=True,
        )

        # Act
        assessment = engine.check(inp)

        # Assert
        assert assessment.passed is True
        assert assessment.gap_description == "all_obligations_met"
        mock_writer.write.assert_not_called()

    def test_no_monitoring_plan_emits_violation(self):
        """No monitoring plan -> passed=False, emits ControlViolationRecord."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART72PostMarketAssessmentEngine(control_writer=mock_writer)
        inp = ART72PostMarketAssessmentInput(
            system_id="sys-002",
            risk_classification="high-risk",
            monitoring_plan_exists=False,
            data_collection_active=True,
            review_intervals_set=True,
            incident_feedback_loop=True,
        )

        # Act
        assessment = engine.check(inp)

        # Assert
        assert assessment.passed is False
        assert "no_monitoring_plan" in assessment.gap_description
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-025"
        assert record.violation_type == "eu_ai_act_art72_post_market_assessment_violation"

    def test_no_data_collection_fails(self):
        """No active data collection -> passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART72PostMarketAssessmentEngine(control_writer=mock_writer)
        inp = ART72PostMarketAssessmentInput(
            system_id="sys-003",
            risk_classification="high-risk",
            monitoring_plan_exists=True,
            data_collection_active=False,
            review_intervals_set=True,
            incident_feedback_loop=True,
        )

        # Act
        assessment = engine.check(inp)

        # Assert
        assert assessment.passed is False
        assert "no_data_collection" in assessment.gap_description
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-025"

    def test_no_review_intervals_fails(self):
        """No review intervals set -> passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART72PostMarketAssessmentEngine(control_writer=mock_writer)
        inp = ART72PostMarketAssessmentInput(
            system_id="sys-004",
            risk_classification="high-risk",
            monitoring_plan_exists=True,
            data_collection_active=True,
            review_intervals_set=False,
            incident_feedback_loop=True,
        )

        # Act
        assessment = engine.check(inp)

        # Assert
        assert assessment.passed is False
        assert "no_review_intervals" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_no_incident_feedback_fails(self):
        """No incident feedback loop -> passed=False, emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART72PostMarketAssessmentEngine(control_writer=mock_writer)
        inp = ART72PostMarketAssessmentInput(
            system_id="sys-005",
            risk_classification="high-risk",
            monitoring_plan_exists=True,
            data_collection_active=True,
            review_intervals_set=True,
            incident_feedback_loop=False,
        )

        # Act
        assessment = engine.check(inp)

        # Assert
        assert assessment.passed is False
        assert "no_incident_feedback_loop" in assessment.gap_description
        mock_writer.write.assert_called_once()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART72PostMarketAssessmentEngine(control_writer=None)
        inp = ART72PostMarketAssessmentInput(
            system_id="sys-006",
            risk_classification="high-risk",
            monitoring_plan_exists=False,
            data_collection_active=False,
            review_intervals_set=False,
            incident_feedback_loop=False,
        )

        # Act + Assert: Should not raise
        assessment = engine.check(inp)
        assert assessment.passed is False
        assert "no_monitoring_plan" in assessment.gap_description

    def test_high_risk_all_checks_passes(self):
        """High-risk system with all monitoring in place -> passed=True."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART72PostMarketAssessmentEngine(control_writer=mock_writer)
        inp = ART72PostMarketAssessmentInput(
            system_id="sys-007",
            risk_classification="high-risk",
            monitoring_plan_exists=True,
            data_collection_active=True,
            review_intervals_set=True,
            incident_feedback_loop=True,
        )

        # Act
        assessment = engine.check(inp)

        # Assert
        assert assessment.passed is True
        assert assessment.risk_classification == "high-risk"
        assert assessment.monitoring_plan_exists is True
        assert assessment.data_collection_active is True
        assert assessment.review_intervals_set is True
        assert assessment.incident_feedback_loop is True
        mock_writer.write.assert_not_called()
