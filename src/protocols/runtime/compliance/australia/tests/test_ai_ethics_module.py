# coding: utf-8
"""
Tests for runtime/compliance/australia/ai_ethics_module.py -- WQ-UNI-3071.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.australia.ai_ethics_module import (
    AIEthicsRecord,
    AIEthicsPrinciples,
    AIEthicsAssessmentEngine,
    assess_ai_ethics_principle,
    get_ai_ethics_assessments,
    generate_ai_ethics_report,
    configure_ethics_control_writer,
    _emit_ethics_violation,
    _ethics_control_writer,
    _get_engine,
)
from src.protocols.runtime.compliance.australia.schema import AUSTRALIA_FAILURE_TYPES


class TestAIEthicsPrinciples:
    """Tests for AIEthicsPrinciples enum."""

    def test_enum_has_eight_principles(self):
        """AIEthicsPrinciples has exactly 8 members."""
        assert len(AIEthicsPrinciples) == 8

    def test_enum_values_match_expected(self):
        """All 8 principle values match expected identifiers."""
        expected = {
            "human_social_wellbeing",
            "environmental_sustainability",
            "transparency_explainability",
            "fairness_non_discrimination",
            "accountability",
            "privacy_security",
            "contestability",
            "human_centred_values",
        }
        actual = {p.value for p in AIEthicsPrinciples}
        assert actual == expected

    def test_enum_values_classmethod(self):
        """values() classmethod returns all string values."""
        values = AIEthicsPrinciples.values()
        assert len(values) == 8
        assert "accountability" in values
        assert "contestability" in values

    def test_member_names(self):
        """Member names match 8 expected principles."""
        names = {m.name for m in AIEthicsPrinciples}
        expected_names = {
            "HUMAN_SOCIAL",
            "ENVIRONMENTAL",
            "TRANSPARENCY",
            "FAIRNESS",
            "ACCOUNTABILITY",
            "PRIVACY",
            "CONTESTABILITY",
            "HUMAN_CENTRED",
        }
        assert names == expected_names


class TestAIEthicsRecord:
    """Tests for AIEthicsRecord frozen dataclass."""

    def test_create_valid_record(self):
        """A fully populated record is accepted."""
        record = AIEthicsRecord(
            principle_name="accountability",
            score=4,
            assessment_notes="Good accountability practices in place.",
            assessed_at="2026-04-27T00:00:00Z",
        )
        assert record.principle_name == "accountability"
        assert record.score == 4
        assert record.assessment_notes == "Good accountability practices in place."
        assert record.assessed_at == "2026-04-27T00:00:00Z"

    def test_record_is_frozen(self):
        """AIEthicsRecord is immutable."""
        record = AIEthicsRecord(
            principle_name="fairness_non_discrimination",
            score=3,
            assessment_notes="Moderate.",
            assessed_at="2026-04-27T00:00:00Z",
        )
        with pytest.raises(Exception):
            record.score = 5  # type: ignore

    def test_minimal_record(self):
        """A minimal record with defaults is accepted."""
        record = AIEthicsRecord(
            principle_name="transparency_explainability",
            score=2,
            assessment_notes="Needs improvement.",
        )
        assert record.assessed_at == ""


class TestAIEthicsAssessmentEngine:
    """Tests for AIEthicsAssessmentEngine."""

    def test_assess_valid_principle(self):
        """Assessing a valid principle returns a record."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        record = engine.assess_principle(
            principle_name="accountability",
            score=4,
            notes="Accountability processes documented.",
            trace_id="trace-test-001",
        )
        assert record.principle_name == "accountability"
        assert record.score == 4
        assert record.assessment_notes == "Accountability processes documented."
        assert record.assessed_at != ""

    def test_assess_principle_invalid_name(self):
        """Invalid principle name raises ValueError."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        with pytest.raises(ValueError, match="principle_name must be one of"):
            engine.assess_principle(
                principle_name="invalid_principle",
                score=3,
                notes="N/A",
                trace_id="trace-invalid",
            )

    def test_assess_score_too_low(self):
        """Score below 1 raises ValueError."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        with pytest.raises(ValueError, match="score must be between 1 and 5"):
            engine.assess_principle(
                principle_name="accountability",
                score=0,
                notes="Invalid score.",
                trace_id="trace-low",
            )

    def test_assess_score_too_high(self):
        """Score above 5 raises ValueError."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        with pytest.raises(ValueError, match="score must be between 1 and 5"):
            engine.assess_principle(
                principle_name="accountability",
                score=6,
                notes="Invalid score.",
                trace_id="trace-high",
            )

    def test_get_assessments_all(self):
        """get_assessments returns all assessments when no filter provided."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        engine.assess_principle(
            principle_name="accountability",
            score=4,
            notes="Good.",
            trace_id="trace-get-all",
        )
        engine.assess_principle(
            principle_name="transparency_explainability",
            score=3,
            notes="Okay.",
            trace_id="trace-get-all",
        )
        results = engine.get_assessments(principle_name=None)
        assert len(results) >= 2

    def test_get_assessments_filtered(self):
        """get_assessments filters by principle_name."""
        import runtime.compliance.australia.ai_ethics_module as mod

        engine = AIEthicsAssessmentEngine(event_log=None)
        engine.assess_principle(
            principle_name="accountability",
            score=4,
            notes="Good.",
            trace_id="trace-filtered",
        )
        results = engine.get_assessments(principle_name="accountability")
        assert all(r.principle_name == "accountability" for r in results)

    def test_generate_ethics_report_empty(self):
        """Empty trace returns empty report."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        report = engine.generate_ethics_report(trace_id="trace-empty")
        assert report["total_principles_assessed"] == 0
        assert report["principles"] == []
        assert report["average_score"] == 0.0
        assert report["principles_below_threshold"] == []

    def test_generate_ethics_report_populated(self):
        """Populated trace returns summary with scores."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        engine.assess_principle(
            principle_name="accountability",
            score=4,
            notes="Good practices.",
            trace_id="trace-report-001",
        )
        engine.assess_principle(
            principle_name="fairness_non_discrimination",
            score=2,
            notes="Needs attention.",
            trace_id="trace-report-001",
        )
        report = engine.generate_ethics_report(trace_id="trace-report-001")
        assert report["total_principles_assessed"] == 2
        assert len(report["principles"]) == 2
        assert report["average_score"] == 3.0  # (4 + 2) / 2
        assert len(report["principles_below_threshold"]) == 1
        assert report["principles_below_threshold"][0]["principle_name"] == "fairness_non_discrimination"
        assert report["principles_below_threshold"][0]["score"] == 2
        assert report["generated_at"] != ""

    def test_generate_ethics_report_all_high_scores(self):
        """All scores >= 3 means no principles below threshold."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        engine.assess_principle(
            principle_name="accountability",
            score=5,
            notes="Excellent.",
            trace_id="trace-high-all",
        )
        engine.assess_principle(
            principle_name="transparency_explainability",
            score=4,
            notes="Good.",
            trace_id="trace-high-all",
        )
        report = engine.generate_ethics_report(trace_id="trace-high-all")
        assert report["total_principles_assessed"] == 2
        assert report["principles_below_threshold"] == []

    @pytest.mark.parametrize("principle", list(AIEthicsPrinciples))
    def test_all_principles_assessable(self, principle):
        """All 8 principles can be assessed."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        record = engine.assess_principle(
            principle_name=principle.value,
            score=3,
            notes=f"Assessment for {principle.name}.",
            trace_id=f"trace-all-{principle.name}",
        )
        assert record.principle_name == principle.value
        assert record.score == 3

    @pytest.mark.parametrize("valid_score", [1, 2, 3, 4, 5])
    def test_all_valid_scores_accepted(self, valid_score):
        """All scores 1-5 are accepted."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        record = engine.assess_principle(
            principle_name="accountability",
            score=valid_score,
            notes=f"Score {valid_score}.",
            trace_id=f"trace-score-{valid_score}",
        )
        assert record.score == valid_score

    def test_engine_initialization_with_control_writer(self):
        """Engine wires control writer on init."""
        mock_writer = MagicMock()
        engine = AIEthicsAssessmentEngine(
            event_log=None,
            control_writer=mock_writer,
        )
        import runtime.compliance.australia.ai_ethics_module as mod
        assert mod._ethics_control_writer is mock_writer


class TestControlViolationWriterIntegration:
    """Tests for ControlViolationWriter integration in AI Ethics module."""

    def test_emit_violation_no_writer(self):
        """_emit_ethics_violation is no-op when no writer configured."""
        _emit_ethics_violation(
            entity_id="entity-cv-001",
            violation_type="AU_AI_ETHICS_VIOLATION",
            detected_at="2026-04-27T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_ethics_violation writes violation when writer is configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-ethics-001"

        import runtime.compliance.australia.ai_ethics_module as mod
        with patch.object(mod, "_ethics_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_ethics_violation(
                    entity_id="entity-cv-002",
                    violation_type="AU_AI_ETHICS_VIOLATION",
                    detected_at="2026-04-27T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040b"
        assert record.violation_type == "AU_AI_ETHICS_VIOLATION"
        assert record.actor_id == "entity-cv-002"

    def test_assess_below_threshold_triggers_violation(self):
        """Score < 3 triggers ControlViolationWriter."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-below-001"

        import runtime.compliance.australia.ai_ethics_module as mod
        with patch.object(mod, "_ethics_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                engine = AIEthicsAssessmentEngine(event_log=None)
                engine.assess_principle(
                    principle_name="contestability",
                    score=2,
                    notes="Poor contestability mechanisms.",
                    trace_id="trace-below-threshold",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040b"
        assert record.violation_type == "AU_AI_ETHICS_VIOLATION"
        assert record.blocked is False

    def test_assess_above_threshold_no_violation(self):
        """Score >= 3 does NOT trigger ControlViolationWriter."""
        mock_writer = MagicMock()

        import runtime.compliance.australia.ai_ethics_module as mod
        with patch.object(mod, "_ethics_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                engine = AIEthicsAssessmentEngine(event_log=None)
                engine.assess_principle(
                    principle_name="accountability",
                    score=4,
                    notes="Good.",
                    trace_id="trace-above-threshold",
                )

        mock_writer.write.assert_not_called()

    def test_configure_control_writer(self):
        """configure_ethics_control_writer sets module-level writer."""
        mock_writer = MagicMock()
        configure_ethics_control_writer(mock_writer)
        import runtime.compliance.australia.ai_ethics_module as mod
        assert mod._ethics_control_writer is mock_writer


class TestFactoryFunctions:
    """Tests for module-level convenience factory functions."""

    def _reset_engine(self):
        """Reset the module-level engine singleton."""
        import runtime.compliance.australia.ai_ethics_module as mod
        mod._engine_instance = None

    def test_assess_ai_ethics_principle(self):
        """Factory function assess_ai_ethics_principle works."""
        self._reset_engine()
        record = assess_ai_ethics_principle(
            principle_name="accountability",
            score=4,
            notes="Good.",
            trace_id="trace-factory-001",
        )
        assert record.principle_name == "accountability"
        assert record.score == 4

    def test_get_ai_ethics_assessments(self):
        """Factory function get_ai_ethics_assessments works."""
        self._reset_engine()
        results = get_ai_ethics_assessments()
        # At minimum, returns an empty list
        assert isinstance(results, list)

    def test_generate_ai_ethics_report_empty(self):
        """Factory function generate_ai_ethics_report works with empty trace."""
        self._reset_engine()
        report = generate_ai_ethics_report(trace_id="trace-factory-empty")
        assert report["total_principles_assessed"] == 0
        assert report["average_score"] == 0.0

    def test_factory_round_trip(self):
        """Full round trip through factory functions."""
        self._reset_engine()
        assess_ai_ethics_principle(
            principle_name="transparency_explainability",
            score=2,
            notes="Needs improvement.",
            trace_id="trace-factory-rt",
        )
        assess_ai_ethics_principle(
            principle_name="accountability",
            score=5,
            notes="Excellent.",
            trace_id="trace-factory-rt",
        )
        report = generate_ai_ethics_report(trace_id="trace-factory-rt")
        assert report["total_principles_assessed"] == 2
        assert report["average_score"] == 3.5
        assert len(report["principles_below_threshold"]) == 1
        assert report["principles_below_threshold"][0]["principle_name"] == "transparency_explainability"

    def test_factory_with_control_writer(self):
        """Factory function accepts control_writer parameter."""
        self._reset_engine()
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-factory-001"

        import runtime.compliance.australia.ai_ethics_module as mod
        with patch.object(mod, "_ethics_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                record = assess_ai_ethics_principle(
                    principle_name="contestability",
                    score=1,
                    notes="Poor.",
                    trace_id="trace-factory-cv",
                    control_writer=mock_writer,
                )

        assert record.score == 1
        mock_writer.write.assert_called_once()


class TestFailureTypes:
    """Tests for AUSTRALIA_FAILURE_TYPES."""

    def test_failure_types_include_ai_ethics_violation(self):
        """AUSTRALIA_FAILURE_TYPES includes AI Ethics violation."""
        assert "AU_AI_ETHICS_VIOLATION" in AUSTRALIA_FAILURE_TYPES

    def test_failure_types_has_six_entries(self):
        """AUSTRALIA_FAILURE_TYPES has 6 entries after adding AI Ethics + Safety Standard."""
        assert len(AUSTRALIA_FAILURE_TYPES) == 6


class TestEventEmission:
    """Tests for event emission to ImmutableEventLog."""

    def test_emit_principle_assessed_no_log_returns_empty(self):
        """Event emission returns empty string when no log."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        result = engine._emit_principle_assessed_event(
            principle_name="accountability",
            score=4,
            notes="Good.",
            assessed_at="2026-04-27T00:00:00Z",
            trace_id="trace-event-001",
        )
        assert result == ""

    def test_emit_report_generated_no_log_returns_empty(self):
        """Report event emission returns empty string when no log."""
        engine = AIEthicsAssessmentEngine(event_log=None)
        result = engine._emit_report_generated_event(
            trace_id="trace-event-002",
            total=2,
            average=3.5,
            below=0,
        )
        assert result == ""


class TestGetEngine:
    """Tests for _get_engine internal helper."""

    def test_get_engine_creates_singleton(self):
        """_get_engine returns a singleton instance."""
        import runtime.compliance.australia.ai_ethics_module as mod
        mod._engine_instance = None

        engine1 = _get_engine()
        engine2 = _get_engine()
        assert engine1 is engine2
