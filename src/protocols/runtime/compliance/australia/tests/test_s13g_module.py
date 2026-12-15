# coding: utf-8
"""
Tests for runtime/compliance/australia/s13g_module.py -- WQ-UNI-3078.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.australia.s13g_module import (
    S13GViolationRecord,
    S13GAssessmentRecord,
    S13GAssessmentEngine,
    S13G_MAX_PENALTY_AUD,
    detect_s13g_violation,
    assess_s13g_entity,
    get_s13g_violations,
    get_s13g_assessment,
    _emit_s13g_violation,
    configure_s13g_control_writer,
    _violations,
    _assessments,
)


# ---------------------------------------------------------------------------
# Fixtures: clear global state before each test
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clear_state():
    """Clear module-level stores between tests."""
    _violations.clear()
    _assessments.clear()


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------


class TestS13GViolationRecord:
    """Tests for S13GViolationRecord creation and validation."""

    def test_valid_violation(self):
        """Valid violation record is created."""
        record = S13GViolationRecord(
            violation_id="s13g-test-001",
            entity_id="entity-001",
            interference_type="serious",
            severity="high",
            description="Unauthorised disclosure of sensitive health data",
            estimated_penalty_aud=500_000,
            detected_at="2026-04-27T00:00:00Z",
        )
        assert record.violation_id == "s13g-test-001"
        assert record.entity_id == "entity-001"
        assert record.interference_type == "serious"
        assert record.severity == "high"
        assert record.estimated_penalty_aud == 500_000
        assert record.oaic_notified is False
        assert record.enforcement_action == "none"

    def test_repeated_interference(self):
        """Repeated interference type is accepted."""
        record = S13GViolationRecord(
            violation_id="s13g-test-002",
            entity_id="entity-002",
            interference_type="repeated",
            severity="medium",
            description="Repeated marketing emails without consent",
            estimated_penalty_aud=50_000,
            detected_at="2026-04-27T00:00:00Z",
        )
        assert record.interference_type == "repeated"

    def test_invalid_interference_type_raises(self):
        """Invalid interference_type raises ValueError."""
        with pytest.raises(ValueError, match="interference_type must be"):
            S13GViolationRecord(
                violation_id="s13g-bad-001",
                entity_id="entity-bad",
                interference_type="invalid_type",
                severity="low",
                description="Test",
                estimated_penalty_aud=1_000,
                detected_at="2026-04-27T00:00:00Z",
            )

    def test_invalid_severity_raises(self):
        """Invalid severity raises ValueError."""
        with pytest.raises(ValueError, match="severity must be one of"):
            S13GViolationRecord(
                violation_id="s13g-bad-002",
                entity_id="entity-bad",
                interference_type="serious",
                severity="extreme",
                description="Test",
                estimated_penalty_aud=1_000,
                detected_at="2026-04-27T00:00:00Z",
            )

    def test_negative_penalty_raises(self):
        """Negative estimated_penalty_aud raises ValueError."""
        with pytest.raises(ValueError, match="estimated_penalty_aud must be >= 0"):
            S13GViolationRecord(
                violation_id="s13g-neg-001",
                entity_id="entity-neg",
                interference_type="repeated",
                severity="low",
                description="Test",
                estimated_penalty_aud=-1,
                detected_at="2026-04-27T00:00:00Z",
            )

    @pytest.mark.parametrize("action", [
        "none", "oaic_investigation", "oaic_warning",
        "federal_court_application", "penalty_ordered",
    ])
    def test_valid_enforcement_actions(self, action):
        """All valid enforcement actions are accepted."""
        record = S13GViolationRecord(
            violation_id="s13g-action-001",
            entity_id="entity-action",
            interference_type="serious",
            severity="high",
            description="Test",
            estimated_penalty_aud=10_000,
            detected_at="2026-04-27T00:00:00Z",
            enforcement_action=action,
        )
        assert record.enforcement_action == action

    def test_invalid_enforcement_action_raises(self):
        """Invalid enforcement action raises ValueError."""
        with pytest.raises(ValueError, match="enforcement_action must be one of"):
            S13GViolationRecord(
                violation_id="s13g-bad-action",
                entity_id="entity-bad",
                interference_type="serious",
                severity="low",
                description="Test",
                estimated_penalty_aud=1_000,
                detected_at="2026-04-27T00:00:00Z",
                enforcement_action="invalid_action",
            )


class TestS13GAssessmentRecord:
    """Tests for S13GAssessmentRecord creation."""

    def test_valid_assessment(self):
        """Valid assessment record is created."""
        assessment = S13GAssessmentRecord(
            entity_id="entity-001",
            total_violations=3,
            total_estimated_penalty_aud=1_500_000,
            highest_severity="critical",
            oaic_notified=True,
            assessed_at="2026-04-27T00:00:00Z",
        )
        assert assessment.entity_id == "entity-001"
        assert assessment.total_violations == 3
        assert assessment.total_estimated_penalty_aud == 1_500_000
        assert assessment.highest_severity == "critical"
        assert assessment.oaic_notified is True


# ---------------------------------------------------------------------------
# S13G Violation Detection Tests
# ---------------------------------------------------------------------------


class TestS13GViolationDetection:
    """Tests for s13G violation detection via engine and convenience function."""

    def test_detect_serious_violation(self):
        """Serious interference violation is correctly detected."""
        engine = S13GAssessmentEngine()
        record = engine.detect_violation(
            entity_id="entity-det-001",
            interference_type="serious",
            severity="high",
            description="Unauthorised disclosure of health records",
            estimated_penalty_aud=2_000_000,
        )
        assert record.interference_type == "serious"
        assert record.severity == "high"
        assert record.estimated_penalty_aud == 2_000_000
        assert record.violation_id.startswith("s13g-")

        # Verify it's stored
        stored = engine.get_violations(entity_id="entity-det-001")
        assert len(stored) == 1
        assert stored[0].violation_id == record.violation_id

    def test_detect_repeated_violation(self):
        """Repeated interference violation is correctly detected."""
        engine = S13GAssessmentEngine()
        record = engine.detect_violation(
            entity_id="entity-det-002",
            interference_type="repeated",
            severity="medium",
            description="Repeated unsolicited marketing",
            estimated_penalty_aud=100_000,
        )
        assert record.interference_type == "repeated"
        assert record.severity == "medium"

    def test_penalty_capped_at_max(self):
        """Estimated penalty above AUD 50M is capped at S13G_MAX_PENALTY_AUD."""
        engine = S13GAssessmentEngine()
        record = engine.detect_violation(
            entity_id="entity-cap-001",
            interference_type="serious",
            severity="critical",
            description="Massive data breach",
            estimated_penalty_aud=100_000_000,
        )
        assert record.estimated_penalty_aud == S13G_MAX_PENALTY_AUD

    def test_penalty_at_exact_max(self):
        """Estimated penalty at exactly AUD 50M is accepted."""
        engine = S13GAssessmentEngine()
        record = engine.detect_violation(
            entity_id="entity-exact-001",
            interference_type="serious",
            severity="high",
            description="Large-scale breach",
            estimated_penalty_aud=S13G_MAX_PENALTY_AUD,
        )
        assert record.estimated_penalty_aud == S13G_MAX_PENALTY_AUD

    def test_convenience_function(self):
        """detect_s13g_violation convenience function works."""
        record = detect_s13g_violation(
            entity_id="entity-conv-001",
            interference_type="repeated",
            severity="low",
            description="Minor repeated issue",
            estimated_penalty_aud=5_000,
        )
        assert record.entity_id == "entity-conv-001"
        assert record.interference_type == "repeated"


# ---------------------------------------------------------------------------
# S13G Entity Assessment Tests
# ---------------------------------------------------------------------------


class TestS13GEntityAssessment:
    """Tests for s13G entity-level penalty assessment."""

    def test_no_violations_returns_empty_assessment(self):
        """Entity with no violations returns assessment with zero counts."""
        engine = S13GAssessmentEngine()
        assessment = engine.assess_entity(entity_id="entity-clean-001")
        assert assessment.total_violations == 0
        assert assessment.total_estimated_penalty_aud == 0
        assert assessment.highest_severity == "low"
        assert assessment.oaic_notified is False

    def test_single_violation_assessment(self):
        """Single violation is correctly reflected in assessment."""
        engine = S13GAssessmentEngine()
        engine.detect_violation(
            entity_id="entity-single-001",
            interference_type="serious",
            severity="high",
            description="Single serious breach",
            estimated_penalty_aud=1_000_000,
        )
        assessment = engine.assess_entity(entity_id="entity-single-001")
        assert assessment.total_violations == 1
        assert assessment.total_estimated_penalty_aud == 1_000_000
        assert assessment.highest_severity == "high"
        assert assessment.oaic_notified is True  # high severity triggers OAIC

    def test_multiple_violations_aggregated(self):
        """Multiple violations are aggregated correctly."""
        engine = S13GAssessmentEngine()
        engine.detect_violation(
            entity_id="entity-multi-001",
            interference_type="serious",
            severity="high",
            description="First breach",
            estimated_penalty_aud=2_000_000,
        )
        engine.detect_violation(
            entity_id="entity-multi-001",
            interference_type="repeated",
            severity="medium",
            description="Second breach",
            estimated_penalty_aud=500_000,
        )
        assessment = engine.assess_entity(entity_id="entity-multi-001")
        assert assessment.total_violations == 2
        assert assessment.total_estimated_penalty_aud == 2_500_000
        assert assessment.highest_severity == "high"

    def test_assessment_across_entities_isolated(self):
        """Assessments for different entities are isolated."""
        engine = S13GAssessmentEngine()
        engine.detect_violation(
            entity_id="entity-a-001",
            interference_type="serious",
            severity="critical",
            description="Entity A breach",
            estimated_penalty_aud=10_000_000,
        )
        engine.detect_violation(
            entity_id="entity-b-001",
            interference_type="repeated",
            severity="low",
            description="Entity B issue",
            estimated_penalty_aud=1_000,
        )
        assessment_a = engine.assess_entity(entity_id="entity-a-001")
        assessment_b = engine.assess_entity(entity_id="entity-b-001")
        assert assessment_a.total_violations == 1
        assert assessment_a.total_estimated_penalty_aud == 10_000_000
        assert assessment_b.total_violations == 1
        assert assessment_b.total_estimated_penalty_aud == 1_000

    def test_convenience_assess_function(self):
        """assess_s13g_entity convenience function works."""
        engine = S13GAssessmentEngine()
        engine.detect_violation(
            entity_id="entity-conv-assess-001",
            interference_type="serious",
            severity="critical",
            description="Test breach",
            estimated_penalty_aud=5_000_000,
        )
        assessment = assess_s13g_entity(entity_id="entity-conv-assess-001")
        assert assessment.total_violations == 1


# ---------------------------------------------------------------------------
# OAIC Notification Logic Tests
# ---------------------------------------------------------------------------


class TestS13GOAICNotification:
    """Tests for OAIC notification trigger logic."""

    def test_high_severity_triggers_notification(self):
        """High severity violation triggers OAIC notification."""
        engine = S13GAssessmentEngine()
        engine.detect_violation(
            entity_id="entity-oaic-001",
            interference_type="serious",
            severity="high",
            description="High severity breach",
            estimated_penalty_aud=100_000,
        )
        assessment = engine.assess_entity(entity_id="entity-oaic-001")
        assert assessment.oaic_notified is True

    def test_critical_severity_triggers_notification(self):
        """Critical severity violation triggers OAIC notification."""
        engine = S13GAssessmentEngine()
        engine.detect_violation(
            entity_id="entity-oaic-002",
            interference_type="serious",
            severity="critical",
            description="Critical severity breach",
            estimated_penalty_aud=500_000,
        )
        assessment = engine.assess_entity(entity_id="entity-oaic-002")
        assert assessment.oaic_notified is True

    def test_low_severity_below_threshold_no_notification(self):
        """Low severity below threshold does not trigger notification."""
        engine = S13GAssessmentEngine()
        engine.detect_violation(
            entity_id="entity-oaic-003",
            interference_type="repeated",
            severity="low",
            description="Minor issue",
            estimated_penalty_aud=1_000,
        )
        assessment = engine.assess_entity(entity_id="entity-oaic-003")
        assert assessment.oaic_notified is False

    def test_penalty_above_threshold_triggers_notification(self):
        """Estimated penalty above S13G_SERIOUS_INTERFERENCE_THRESHOLD triggers OAIC."""
        engine = S13GAssessmentEngine()
        engine.detect_violation(
            entity_id="entity-oaic-004",
            interference_type="repeated",
            severity="medium",
            description="Repeated minor breaches",
            estimated_penalty_aud=50_000,  # Above 10K threshold
        )
        assessment = engine.assess_entity(entity_id="entity-oaic-004")
        assert assessment.oaic_notified is True


# ---------------------------------------------------------------------------
# Violation Lifecycle Tests
# ---------------------------------------------------------------------------


class TestS13GViolationLifecycle:
    """Tests for s13G violation lifecycle (OAIC notify, court escalation)."""

    def test_notify_oaic_updates_violation(self):
        """notify_oaic marks violation as OAIC-notified with investigation."""
        engine = S13GAssessmentEngine()
        record = engine.detect_violation(
            entity_id="entity-life-001",
            interference_type="serious",
            severity="high",
            description="Test breach",
            estimated_penalty_aud=1_000_000,
        )
        result = engine.notify_oaic(violation_id=record.violation_id)
        assert result is True

        updated = engine.get_violations(entity_id="entity-life-001")[0]
        assert updated.oaic_notified is True
        assert updated.enforcement_action == "oaic_investigation"

    def test_notify_nonexistent_returns_false(self):
        """notify_oaic on nonexistent violation returns False."""
        engine = S13GAssessmentEngine()
        result = engine.notify_oaic(violation_id="nonexistent")
        assert result is False

    def test_escalate_to_federal_court(self):
        """Escalation to Federal Court updates enforcement action."""
        engine = S13GAssessmentEngine()
        record = engine.detect_violation(
            entity_id="entity-court-001",
            interference_type="serious",
            severity="critical",
            description="Massive breach needing court action",
            estimated_penalty_aud=30_000_000,
        )
        # First notify OAIC
        engine.notify_oaic(violation_id=record.violation_id)
        # Then escalate to court
        result = engine.escalate_to_federal_court(violation_id=record.violation_id)
        assert result is True

        updated = engine.get_violations(entity_id="entity-court-001")[0]
        assert updated.enforcement_action == "federal_court_application"


# ---------------------------------------------------------------------------
# ControlViolationWriter Integration Tests
# ---------------------------------------------------------------------------


class TestS13GControlViolationWriter:
    """Tests for ControlViolationWriter wiring in s13G module."""

    def test_emit_violation_no_writer(self):
        """_emit_s13g_violation is no-op when no writer configured."""
        _emit_s13g_violation(
            entity_id="entity-cv-001",
            violation_type="au_s13g_civil_penalty_violation",
            detected_at="2026-04-27T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_s13g_violation writes violation when writer is configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-s13g-001"

        import runtime.compliance.australia.s13g_module as mod
        with patch.object(mod, "_s13g_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_s13g_violation(
                    entity_id="entity-cv-002",
                    violation_type="au_s13g_civil_penalty_violation",
                    detected_at="2026-04-27T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040f"
        assert record.violation_type == "au_s13g_civil_penalty_violation"
        assert record.actor_id == "entity-cv-002"

    def test_emit_violation_with_writer_via_engine(self):
        """Engine emits ControlViolationRecord when control_writer is configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-s13g-002"

        engine = S13GAssessmentEngine(control_writer=mock_writer)
        engine.detect_violation(
            entity_id="entity-cv-003",
            interference_type="serious",
            severity="high",
            description="Test with writer",
            estimated_penalty_aud=100_000,
        )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040f"
        assert record.violation_type == "au_s13g_civil_penalty_violation"

    def test_configure_control_writer(self):
        """configure_s13g_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_s13g_control_writer(mock_writer)
        import runtime.compliance.australia.s13g_module as mod
        assert mod._s13g_control_writer is mock_writer

    def test_no_crash_with_none_control_writer(self):
        """Engine does not crash when control_writer is None."""
        engine = S13GAssessmentEngine(control_writer=None)
        record = engine.detect_violation(
            entity_id="entity-none-writer",
            interference_type="serious",
            severity="low",
            description="No writer test",
            estimated_penalty_aud=5_000,
        )
        assert record is not None
        assert record.entity_id == "entity-none-writer"


# ---------------------------------------------------------------------------
# Convenience Function Tests
# ---------------------------------------------------------------------------


class TestS13GConvenienceFunctions:
    """Tests for module-level convenience functions."""

    def test_get_violations_empty(self):
        """get_s13g_violations returns empty list when no violations."""
        result = get_s13g_violations()
        assert isinstance(result, list)
        assert len(result) == 0

    def test_get_assessment_nonexistent(self):
        """get_s13g_assessment returns None for unknown entity."""
        result = get_s13g_assessment(entity_id="nonexistent")
        assert result is None

    def test_full_lifecycle_convenience(self):
        """Complete lifecycle via convenience functions works."""
        # Detect
        violation = detect_s13g_violation(
            entity_id="entity-full-001",
            interference_type="serious",
            severity="critical",
            description="Full lifecycle test breach",
            estimated_penalty_aud=10_000_000,
        )
        assert violation is not None

        # Retrieve violations
        violations = get_s13g_violations(entity_id="entity-full-001")
        assert len(violations) == 1

        # Assess
        assessment = assess_s13g_entity(entity_id="entity-full-001")
        assert assessment.total_violations == 1
        assert assessment.total_estimated_penalty_aud == 10_000_000
        assert assessment.highest_severity == "critical"
        assert assessment.oaic_notified is True

        # Retrieve assessment
        stored_assessment = get_s13g_assessment(entity_id="entity-full-001")
        assert stored_assessment is not None
        assert stored_assessment.entity_id == "entity-full-001"
