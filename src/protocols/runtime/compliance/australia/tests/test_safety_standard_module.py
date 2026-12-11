# coding: utf-8
"""
Tests for runtime/compliance/australia/safety_standard_module.py -- WQ-UNI-3086.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.australia.safety_standard_module import (
    SafetyStandardRecord,
    SafetyStandardGuardrails,
    SafetyStandardAssessmentEngine,
    assess_safety_standard_guardrail,
    get_safety_standard_assessments,
    generate_safety_standard_report,
    configure_safety_control_writer,
    _emit_safety_violation,
    _safety_control_writer,
    _get_engine,
)
from src.protocols.runtime.compliance.australia.schema import AUSTRALIA_FAILURE_TYPES


class TestSafetyStandardGuardrails:
    """Tests for SafetyStandardGuardrails enum."""

    def test_enum_has_ten_guardrails(self):
        """SafetyStandardGuardrails has exactly 10 members."""
        assert len(SafetyStandardGuardrails) == 10

    def test_enum_values_match_expected(self):
        """All 10 guardrail values match expected identifiers."""
        expected = {
            "data_quality_relevance",
            "privacy_protection",
            "transparency_explainability",
            "human_oversight_intervention",
            "accountability_governance",
            "safety_testing_monitoring",
            "security_robustness",
            "fairness_bias_management",
            "environmental_impact",
            "incident_reporting_response",
        }
        actual = {g.value for g in SafetyStandardGuardrails}
        assert actual == expected

    def test_enum_values_classmethod(self):
        """values() classmethod returns all string values."""
        values = SafetyStandardGuardrails.values()
        assert len(values) == 10
        assert "accountability_governance" in values
        assert "safety_testing_monitoring" in values

    def test_member_names(self):
        """Member names match 10 expected guardrails."""
        names = {m.name for m in SafetyStandardGuardrails}
        expected_names = {
            "DATA_QUALITY",
            "PRIVACY",
            "TRANSPARENCY",
            "HUMAN_OVERSIGHT",
            "ACCOUNTABILITY",
            "SAFETY_TESTING",
            "SECURITY",
            "FAIRNESS",
            "ENVIRONMENTAL",
            "REPORTING",
        }
        assert names == expected_names


class TestSafetyStandardRecord:
    """Tests for SafetyStandardRecord frozen dataclass."""

    def test_create_valid_record(self):
        """A fully populated record is accepted."""
        record = SafetyStandardRecord(
            guardrail_name="accountability_governance",
            score=4,
            assessment_notes="Good accountability governance in place.",
            assessed_at="2026-04-28T00:00:00Z",
        )
        assert record.guardrail_name == "accountability_governance"
        assert record.score == 4
        assert record.assessment_notes == "Good accountability governance in place."
        assert record.assessed_at == "2026-04-28T00:00:00Z"

    def test_record_is_frozen(self):
        """SafetyStandardRecord is immutable."""
        record = SafetyStandardRecord(
            guardrail_name="fairness_bias_management",
            score=3,
            assessment_notes="Moderate.",
            assessed_at="2026-04-28T00:00:00Z",
        )
        with pytest.raises(Exception):
            record.score = 5  # type: ignore

    def test_minimal_record(self):
        """A minimal record with defaults is accepted."""
        record = SafetyStandardRecord(
            guardrail_name="transparency_explainability",
            score=2,
            assessment_notes="Needs improvement.",
        )
        assert record.assessed_at == ""


class TestSafetyStandardAssessmentEngine:
    """Tests for SafetyStandardAssessmentEngine."""

    def test_assess_valid_guardrail(self):
        """Assessing a valid guardrail returns a record."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        record = engine.assess_guardrail(
            guardrail_name="accountability_governance",
            score=4,
            notes="Governance processes documented.",
            trace_id="trace-test-001",
        )
        assert record.guardrail_name == "accountability_governance"
        assert record.score == 4
        assert record.assessment_notes == "Governance processes documented."
        assert record.assessed_at != ""

    def test_assess_guardrail_invalid_name(self):
        """Invalid guardrail name raises ValueError."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        with pytest.raises(ValueError, match="guardrail_name must be one of"):
            engine.assess_guardrail(
                guardrail_name="invalid_guardrail",
                score=3,
                notes="N/A",
                trace_id="trace-invalid",
            )

    def test_assess_score_too_low(self):
        """Score below 1 raises ValueError."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        with pytest.raises(ValueError, match="score must be between 1 and 5"):
            engine.assess_guardrail(
                guardrail_name="accountability_governance",
                score=0,
                notes="Invalid score.",
                trace_id="trace-low",
            )

    def test_assess_score_too_high(self):
        """Score above 5 raises ValueError."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        with pytest.raises(ValueError, match="score must be between 1 and 5"):
            engine.assess_guardrail(
                guardrail_name="accountability_governance",
                score=6,
                notes="Invalid score.",
                trace_id="trace-high",
            )

    def test_get_assessments_all(self):
        """get_assessments returns all assessments when no filter provided."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        engine.assess_guardrail(
            guardrail_name="accountability_governance",
            score=4,
            notes="Good.",
            trace_id="trace-get-all",
        )
        engine.assess_guardrail(
            guardrail_name="transparency_explainability",
            score=3,
            notes="Okay.",
            trace_id="trace-get-all",
        )
        results = engine.get_assessments(guardrail_name=None)
        assert len(results) >= 2

    def test_get_assessments_filtered(self):
        """get_assessments filters by guardrail_name."""
        import runtime.compliance.australia.safety_standard_module as mod

        engine = SafetyStandardAssessmentEngine(event_log=None)
        engine.assess_guardrail(
            guardrail_name="accountability_governance",
            score=4,
            notes="Good.",
            trace_id="trace-filtered",
        )
        results = engine.get_assessments(guardrail_name="accountability_governance")
        assert all(r.guardrail_name == "accountability_governance" for r in results)

    def test_generate_safety_report_empty(self):
        """Empty trace returns empty report."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        report = engine.generate_safety_report(trace_id="trace-empty")
        assert report["total_guardrails_assessed"] == 0
        assert report["guardrails"] == []
        assert report["average_score"] == 0.0
        assert report["guardrails_below_threshold"] == []

    def test_generate_safety_report_populated(self):
        """Populated trace returns summary with scores."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        engine.assess_guardrail(
            guardrail_name="accountability_governance",
            score=4,
            notes="Good practices.",
            trace_id="trace-report-001",
        )
        engine.assess_guardrail(
            guardrail_name="fairness_bias_management",
            score=2,
            notes="Needs attention.",
            trace_id="trace-report-001",
        )
        report = engine.generate_safety_report(trace_id="trace-report-001")
        assert report["total_guardrails_assessed"] == 2
        assert len(report["guardrails"]) == 2
        assert report["average_score"] == 3.0  # (4 + 2) / 2
        assert len(report["guardrails_below_threshold"]) == 1
        assert report["guardrails_below_threshold"][0]["guardrail_name"] == "fairness_bias_management"
        assert report["guardrails_below_threshold"][0]["score"] == 2
        assert report["generated_at"] != ""

    def test_generate_safety_report_all_high_scores(self):
        """All scores >= 3 means no guardrails below threshold."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        engine.assess_guardrail(
            guardrail_name="accountability_governance",
            score=5,
            notes="Excellent.",
            trace_id="trace-high-all",
        )
        engine.assess_guardrail(
            guardrail_name="transparency_explainability",
            score=4,
            notes="Good.",
            trace_id="trace-high-all",
        )
        report = engine.generate_safety_report(trace_id="trace-high-all")
        assert report["total_guardrails_assessed"] == 2
        assert report["guardrails_below_threshold"] == []

    @pytest.mark.parametrize("guardrail", list(SafetyStandardGuardrails))
    def test_all_guardrails_assessable(self, guardrail):
        """All 10 guardrails can be assessed."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        record = engine.assess_guardrail(
            guardrail_name=guardrail.value,
            score=3,
            notes=f"Assessment for {guardrail.name}.",
            trace_id=f"trace-all-{guardrail.name}",
        )
        assert record.guardrail_name == guardrail.value
        assert record.score == 3

    @pytest.mark.parametrize("valid_score", [1, 2, 3, 4, 5])
    def test_all_valid_scores_accepted(self, valid_score):
        """All scores 1-5 are accepted."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        record = engine.assess_guardrail(
            guardrail_name="accountability_governance",
            score=valid_score,
            notes=f"Score {valid_score}.",
            trace_id=f"trace-score-{valid_score}",
        )
        assert record.score == valid_score

    def test_engine_initialization_with_control_writer(self):
        """Engine wires control writer on init."""
        mock_writer = MagicMock()
        engine = SafetyStandardAssessmentEngine(
            event_log=None,
            control_writer=mock_writer,
        )
        import runtime.compliance.australia.safety_standard_module as mod
        assert mod._safety_control_writer is mock_writer


class TestControlViolationWriterIntegration:
    """Tests for ControlViolationWriter integration in Safety Standard module."""

    def test_emit_violation_no_writer(self):
        """_emit_safety_violation is no-op when no writer configured."""
        _emit_safety_violation(
            entity_id="entity-cv-001",
            violation_type="AU_SAFETY_STANDARD_VIOLATION",
            detected_at="2026-04-28T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_safety_violation writes violation when writer is configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-safety-001"

        import runtime.compliance.australia.safety_standard_module as mod
        with patch.object(mod, "_safety_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_safety_violation(
                    entity_id="entity-cv-002",
                    violation_type="AU_SAFETY_STANDARD_VIOLATION",
                    detected_at="2026-04-28T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040c"
        assert record.violation_type == "AU_SAFETY_STANDARD_VIOLATION"
        assert record.actor_id == "entity-cv-002"

    def test_assess_below_threshold_triggers_violation(self):
        """Score < 3 triggers ControlViolationWriter."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-below-001"

        import runtime.compliance.australia.safety_standard_module as mod
        with patch.object(mod, "_safety_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                engine = SafetyStandardAssessmentEngine(event_log=None)
                engine.assess_guardrail(
                    guardrail_name="safety_testing_monitoring",
                    score=2,
                    notes="Poor safety testing mechanisms.",
                    trace_id="trace-below-threshold",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040c"
        assert record.violation_type == "AU_SAFETY_STANDARD_VIOLATION"
        assert record.blocked is False

    def test_assess_above_threshold_no_violation(self):
        """Score >= 3 does NOT trigger ControlViolationWriter."""
        mock_writer = MagicMock()

        import runtime.compliance.australia.safety_standard_module as mod
        with patch.object(mod, "_safety_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                engine = SafetyStandardAssessmentEngine(event_log=None)
                engine.assess_guardrail(
                    guardrail_name="accountability_governance",
                    score=4,
                    notes="Good.",
                    trace_id="trace-above-threshold",
                )

        mock_writer.write.assert_not_called()

    def test_configure_control_writer(self):
        """configure_safety_control_writer sets module-level writer."""
        mock_writer = MagicMock()
        configure_safety_control_writer(mock_writer)
        import runtime.compliance.australia.safety_standard_module as mod
        assert mod._safety_control_writer is mock_writer


class TestFactoryFunctions:
    """Tests for module-level convenience factory functions."""

    def _reset_engine(self):
        """Reset the module-level engine singleton."""
        import runtime.compliance.australia.safety_standard_module as mod
        mod._engine_instance = None

    def test_assess_safety_standard_guardrail(self):
        """Factory function assess_safety_standard_guardrail works."""
        self._reset_engine()
        record = assess_safety_standard_guardrail(
            guardrail_name="accountability_governance",
            score=4,
            notes="Good.",
            trace_id="trace-factory-001",
        )
        assert record.guardrail_name == "accountability_governance"
        assert record.score == 4

    def test_get_safety_standard_assessments(self):
        """Factory function get_safety_standard_assessments works."""
        self._reset_engine()
        results = get_safety_standard_assessments()
        assert isinstance(results, list)

    def test_generate_safety_standard_report_empty(self):
        """Factory function generate_safety_standard_report works with empty trace."""
        self._reset_engine()
        report = generate_safety_standard_report(trace_id="trace-factory-empty")
        assert report["total_guardrails_assessed"] == 0
        assert report["average_score"] == 0.0

    def test_factory_round_trip(self):
        """Full round trip through factory functions."""
        self._reset_engine()
        assess_safety_standard_guardrail(
            guardrail_name="transparency_explainability",
            score=2,
            notes="Needs improvement.",
            trace_id="trace-factory-rt",
        )
        assess_safety_standard_guardrail(
            guardrail_name="accountability_governance",
            score=5,
            notes="Excellent.",
            trace_id="trace-factory-rt",
        )
        report = generate_safety_standard_report(trace_id="trace-factory-rt")
        assert report["total_guardrails_assessed"] == 2
        assert report["average_score"] == 3.5
        assert len(report["guardrails_below_threshold"]) == 1
        assert report["guardrails_below_threshold"][0]["guardrail_name"] == "transparency_explainability"

    def test_factory_with_control_writer(self):
        """Factory function accepts control_writer parameter."""
        self._reset_engine()
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-factory-001"

        import runtime.compliance.australia.safety_standard_module as mod
        with patch.object(mod, "_safety_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                record = assess_safety_standard_guardrail(
                    guardrail_name="safety_testing_monitoring",
                    score=1,
                    notes="Poor.",
                    trace_id="trace-factory-cv",
                    control_writer=mock_writer,
                )

        assert record.score == 1
        mock_writer.write.assert_called_once()


class TestFailureTypes:
    """Tests for AUSTRALIA_FAILURE_TYPES."""

    def test_failure_types_include_safety_standard_violation(self):
        """AUSTRALIA_FAILURE_TYPES includes Safety Standard violation."""
        assert "AU_SAFETY_STANDARD_VIOLATION" in AUSTRALIA_FAILURE_TYPES

    def test_failure_types_has_six_entries(self):
        """AUSTRALIA_FAILURE_TYPES has 6 entries after adding Safety Standard."""
        assert len(AUSTRALIA_FAILURE_TYPES) == 6


class TestEventEmission:
    """Tests for event emission to ImmutableEventLog."""

    def test_emit_assessed_no_log_returns_empty(self):
        """Event emission returns empty string when no log."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
        result = engine._emit_assessed_event(
            guardrail_name="accountability_governance",
            score=4,
            notes="Good.",
            assessed_at="2026-04-28T00:00:00Z",
            trace_id="trace-event-001",
        )
        assert result == ""

    def test_emit_report_generated_no_log_returns_empty(self):
        """Report event emission returns empty string when no log."""
        engine = SafetyStandardAssessmentEngine(event_log=None)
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
        import runtime.compliance.australia.safety_standard_module as mod
        mod._engine_instance = None

        engine1 = _get_engine()
        engine2 = _get_engine()
        assert engine1 is engine2
