# coding: utf-8
"""
Tests for runtime/compliance/uk/aisi_module.py -- WQ-UNI-225.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.uk.aisi_module import (
    record_aisi_alignment,
    get_alignment_record,
    AISIAlignmentMissing,
    _emit_aisi_alignment_event,
    _emit_aisi_violation,
    configure_aisi_control_writer,
    evaluate_aisi_alignment,
)


class TestAISIAlignment:
    """Tests for UK AI Safety Institute alignment recording."""

    def test_record_aisi_alignment_valid(self):
        """Valid alignment recording returns UKAISafetyInstituteAlignmentRecord."""
        record = record_aisi_alignment(
            system_id="test-system-aisi-001",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=("evidence-1", "evidence-2"),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

        assert record.alignment_id.startswith("aisi_align_")
        assert record.system_id == "test-system-aisi-001"
        assert record.safety_case_version == "1.0.0"
        assert record.safety_case_status == "approved"
        assert record.incident_reporting_enabled is True
        assert record.alignment_level == "aligned"

    def test_record_aisi_alignment_with_evaluation_ref(self):
        """Alignment recording with AISI evaluation reference."""
        record = record_aisi_alignment(
            system_id="test-system-aisi-002",
            aisi_evaluation_ref="AISI-EVAL-2024-001",
            safety_case_version="1.1.0",
            safety_case_status="submitted",
            incident_reporting_enabled=True,
            alignment_level="partially_aligned",
            alignment_evidence_refs=("eval-evidence",),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

        assert record.aisi_evaluation_ref == "AISI-EVAL-2024-001"
        assert record.safety_case_status == "submitted"

    def test_record_aisi_alignment_invalid_status(self):
        """Invalid safety_case_status raises AISIAlignmentMissing."""
        with pytest.raises(AISIAlignmentMissing):
            record_aisi_alignment(
                system_id="test-system-aisi-003",
                safety_case_version="1.0.0",
                safety_case_status="invalid_status",
                incident_reporting_enabled=False,
                alignment_level="aligned",
                alignment_evidence_refs=(),
                alignment_reviewed_by="TechnicalSafetyLead",
            )

    def test_record_aisi_alignment_invalid_level(self):
        """Invalid alignment_level raises AISIAlignmentMissing."""
        with pytest.raises(AISIAlignmentMissing):
            record_aisi_alignment(
                system_id="test-system-aisi-004",
                safety_case_version="1.0.0",
                safety_case_status="approved",
                incident_reporting_enabled=False,
                alignment_level="invalid_level",
                alignment_evidence_refs=(),
                alignment_reviewed_by="TechnicalSafetyLead",
            )


class TestAISIQueryOperations:
    """Tests for AISI query operations."""

    def test_get_alignment_record_not_found(self):
        """Returns None for system without alignment."""
        result = get_alignment_record("nonexistent-system-aisi")
        assert result is None

    def test_get_alignment_record_found(self):
        """Returns alignment record when found."""
        record_aisi_alignment(
            system_id="test-system-aisi-005",
            safety_case_version="2.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=("evidence-a", "evidence-b"),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

        result = get_alignment_record("test-system-aisi-005")
        assert result is not None
        assert result.system_id == "test-system-aisi-005"
        assert result.alignment_level == "aligned"


class TestAISISafetyCaseStatuses:
    """Tests for all valid safety case statuses."""

    @pytest.mark.parametrize("status", ["draft", "submitted", "approved", "superseded"])
    def test_valid_safety_case_statuses(self, status):
        """All valid safety case statuses are accepted."""
        record = record_aisi_alignment(
            system_id=f"test-system-aisi-status-{status}",
            safety_case_version="1.0.0",
            safety_case_status=status,
            incident_reporting_enabled=False,
            alignment_level="not_aligned",
            alignment_evidence_refs=(),
            alignment_reviewed_by="TechnicalSafetyLead",
        )
        assert record.safety_case_status == status


class TestAISIAlignmentLevels:
    """Tests for all valid alignment levels."""

    @pytest.mark.parametrize("level", ["aligned", "partially_aligned", "not_aligned"])
    def test_valid_alignment_levels(self, level):
        """All valid alignment levels are accepted."""
        record = record_aisi_alignment(
            system_id=f"test-system-aisi-level-{level}",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=False,
            alignment_level=level,
            alignment_evidence_refs=(),
            alignment_reviewed_by="TechnicalSafetyLead",
        )
        assert record.alignment_level == level


class TestAISIIncidentReporting:
    """Tests for incident reporting flag."""

    def test_incident_reporting_enabled(self):
        """Incident reporting enabled is recorded correctly."""
        record = record_aisi_alignment(
            system_id="test-system-aisi-incident-enabled",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=("incident-evidence",),
            alignment_reviewed_by="TechnicalSafetyLead",
        )
        assert record.incident_reporting_enabled is True

    def test_incident_reporting_disabled(self):
        """Incident reporting disabled is recorded correctly."""
        record = record_aisi_alignment(
            system_id="test-system-aisi-incident-disabled",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=False,
            alignment_level="aligned",
            alignment_evidence_refs=(),
            alignment_reviewed_by="TechnicalSafetyLead",
        )
        assert record.incident_reporting_enabled is False


class TestAISIEvidenceRefs:
    """Tests for alignment evidence references."""

    def test_multiple_evidence_refs(self):
        """Multiple evidence references are recorded correctly."""
        record = record_aisi_alignment(
            system_id="test-system-aisi-evidence-multi",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=(
                "safety-case-doc",
                "evaluation-report",
                "incident-log",
                "test-results",
            ),
            alignment_reviewed_by="TechnicalSafetyLead",
        )
        assert len(record.alignment_evidence_refs) == 4

    def test_empty_evidence_refs(self):
        """Empty evidence references are allowed."""
        record = record_aisi_alignment(
            system_id="test-system-aisi-evidence-empty",
            safety_case_version="1.0.0",
            safety_case_status="draft",
            incident_reporting_enabled=False,
            alignment_level="not_aligned",
            alignment_evidence_refs=(),
            alignment_reviewed_by="TechnicalSafetyLead",
        )
        assert len(record.alignment_evidence_refs) == 0


class TestAISIDifferentSystems:
    """Tests for multiple systems."""

    def test_multiple_systems_independent(self):
        """Multiple systems have independent alignment records."""
        record_aisi_alignment(
            system_id="test-system-aisi-multi-001",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=("evidence-1",),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

        record_aisi_alignment(
            system_id="test-system-aisi-multi-002",
            safety_case_version="2.0.0",
            safety_case_status="draft",
            incident_reporting_enabled=False,
            alignment_level="partially_aligned",
            alignment_evidence_refs=("evidence-2",),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

        result1 = get_alignment_record("test-system-aisi-multi-001")
        result2 = get_alignment_record("test-system-aisi-multi-002")

        assert result1 is not None
        assert result2 is not None
        assert result1.system_id == "test-system-aisi-multi-001"
        assert result2.system_id == "test-system-aisi-multi-002"
        assert result1.safety_case_version == "1.0.0"
        assert result2.safety_case_version == "2.0.0"


class TestAISIEventEmission:
    """Tests for ImmutableEventLog event emission."""

    def test_emit_aisi_alignment_event_success(self):
        """_emit_aisi_alignment_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import UKAISafetyInstituteAlignmentRecord

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-aisi-001"

        record = UKAISafetyInstituteAlignmentRecord(
            alignment_id="aisi-emit-001",
            system_id="test-system-aisi-emit",
            aisi_evaluation_ref="eval-aisi-001",
            safety_case_version="1.0.0",
            safety_case_status="approved",
            incident_reporting_enabled=True,
            alignment_level="aligned",
            alignment_evidence_refs=("evidence-aisi-1",),
            alignment_reviewed_by="TechnicalSafetyLead",
            aligned_at="2026-04-19T00:00:00Z",
        )

        with patch("runtime.compliance.uk.aisi_module._get_event_log", return_value=mock_log):
            result = _emit_aisi_alignment_event(
                record=record,
                trace_id="trace-aisi-001",
                turn_number=9,
                sequence=90,
                region="UK",
                jurisdiction="UK",
            )

        assert result == "event-aisi-001"
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "uk_aisi_alignment_recorded"
        assert call_kwargs["payload"]["alignment_id"] == "aisi-emit-001"

    def test_emit_aisi_alignment_event_no_log_returns_empty(self):
        """_emit_aisi_alignment_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import UKAISafetyInstituteAlignmentRecord

        record = UKAISafetyInstituteAlignmentRecord(
            alignment_id="aisi-no-log-001",
            system_id="test-system-aisi-no-log",
            aisi_evaluation_ref="eval-aisi-no-log",
            safety_case_version="1.0.0",
            safety_case_status="draft",
            incident_reporting_enabled=False,
            alignment_level="not_aligned",
            alignment_evidence_refs=(),
            alignment_reviewed_by="TechnicalSafetyLead",
            aligned_at="2026-04-19T00:00:00Z",
        )

        with patch("runtime.compliance.uk.aisi_module._get_event_log", return_value=None):
            result = _emit_aisi_alignment_event(
                record=record,
                trace_id="trace-aisi-002",
                turn_number=10,
                sequence=100,
                region="UK",
                jurisdiction="UK",
            )

        assert result == ""


# ---------------------------------------------------------------------------
# WQ-UNI-430: ControlViolationWriter wiring tests
# ---------------------------------------------------------------------------

class TestAISIControlViolationWriterWiring:
    """WQ-UNI-430: Tests for control_violation_writer wiring."""

    def test_emit_violation_no_writer(self):
        """_emit_aisi_violation is no-op when no writer configured."""
        _emit_aisi_violation(
            system_id="test-system-aisi",
            violation_type="uk_aisi_violation",
            detected_at="2026-04-22T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_aisi_violation writes violation record when writer configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-aisi-001"

        import runtime.compliance.uk.aisi_module as mod
        with patch.object(mod, "_aisi_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_aisi_violation(
                    system_id="test-system-aisi-cv",
                    violation_type="uk_aisi_violation",
                    detected_at="2026-04-22T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040"
        assert record.violation_type == "uk_aisi_violation"
        assert record.actor_id == "test-system-aisi-cv"
        assert record.rule_id == "uk-aisi-alignment-gap"

    def test_configure_control_writer(self):
        """configure_aisi_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_aisi_control_writer(mock_writer)
        import runtime.compliance.uk.aisi_module as mod
        assert mod._aisi_control_writer is mock_writer

    def test_evaluate_returns_false_on_violation(self):
        """evaluate_aisi_alignment() returns False when no alignment on file."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-aisi-eval-001"

        import runtime.compliance.uk.aisi_module as mod
        with patch.object(mod, "_aisi_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = evaluate_aisi_alignment(system_id="test-system-no-alignment")

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040"
        assert record.violation_type == "uk_aisi_violation"

    def test_evaluate_returns_true_when_alignment_exists(self):
        """evaluate_aisi_alignment() returns True when alignment record exists."""
        record_aisi_alignment(
            system_id="test-system-with-alignment",
            safety_case_version="1.0.0",
            safety_case_status="draft",
            incident_reporting_enabled=False,
            alignment_level="not_aligned",
            alignment_evidence_refs=(),
            alignment_reviewed_by="TechnicalSafetyLead",
        )

        result = evaluate_aisi_alignment(system_id="test-system-with-alignment")

        assert result is True
