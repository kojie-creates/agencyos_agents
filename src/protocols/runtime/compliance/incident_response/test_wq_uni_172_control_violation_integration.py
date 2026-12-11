# WQ-UNI-172
"""
Tests for ControlViolationWriter integration in IncidentResponseEngine.

Verifies:
  1. detect() with CRITICAL severity emits a ControlViolationRecord.
  2. detect() with HIGH severity emits a ControlViolationRecord.
  3. detect() with MEDIUM severity does NOT emit a ControlViolationRecord.
  4. detect() with LOW severity does NOT emit a ControlViolationRecord.
  5. Emitted record has correct fields (control_id, rule_id, violation_type, blocked).
  6. Engine without control_writer does not raise on CRITICAL/HIGH detection.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
from src.protocols.runtime.compliance.incident_response.schema import (
    DetectionInput,
    IncidentCategory,
    IncidentSeverity,
    IncidentSource,
)
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_detection_input(source: IncidentSource = IncidentSource.WQ_UNI_007_UCL) -> DetectionInput:
    return DetectionInput(
        input_id=f"inp-test-{source.value}",
        source=source,
        source_alert_id="alert-001",
        detected_at=datetime.now(timezone.utc).isoformat(),
        surface_id=None,
        control_id=None,
        description="Test detection input",
        raw_payload={},
    )


def _make_mock_writer() -> MagicMock:
    writer = MagicMock(spec=ControlViolationWriter)
    writer.write.return_value = "evt-test-001"
    return writer


# ---------------------------------------------------------------------------
# Tests: violation path (CRITICAL / HIGH)
# ---------------------------------------------------------------------------

class TestIncidentResponseViolationPath:
    """detect() with CRITICAL or HIGH severity must emit a ControlViolationRecord."""

    def test_critical_severity_emits_violation(self) -> None:
        writer = _make_mock_writer()
        engine = IncidentResponseEngine(control_writer=writer)

        # UCL_014_AUDIT maps to UNAUTHORIZED_ACCESS → HIGH
        # sec_reg_sci_flag=True forces CRITICAL
        engine.detect(
            title="SEC Reg SCI incident",
            description="Regulatory notification required",
            detection_inputs=[_make_detection_input(IncidentSource.UCL_014_AUDIT)],
            assigned_responder="responder-001",
            sec_reg_sci_flag=True,
        )

        writer.write.assert_called_once()
        _args, kwargs = writer.write.call_args
        violation: ControlViolationRecord = kwargs["violation"]

        assert violation.control_id == "UCL-014"
        assert violation.rule_id == "incident-response-unhandled"
        assert violation.violation_type == "incident_response_violation"
        assert violation.actor_id == "responder-001"
        assert violation.blocked is False

    def test_high_severity_emits_violation(self) -> None:
        writer = _make_mock_writer()
        engine = IncidentResponseEngine(control_writer=writer)

        # WQ_UNI_007_UCL maps to CONTROL_VIOLATION → HIGH
        engine.detect(
            title="Control violation incident",
            description="UCL control violated",
            detection_inputs=[_make_detection_input(IncidentSource.WQ_UNI_007_UCL)],
            assigned_responder="responder-002",
            sec_reg_sci_flag=False,
        )

        writer.write.assert_called_once()
        _args, kwargs = writer.write.call_args
        violation: ControlViolationRecord = kwargs["violation"]

        assert violation.control_id == "UCL-014"
        assert violation.violation_type == "incident_response_violation"
        assert violation.blocked is False

    def test_violation_record_trace_id_contains_incident_id(self) -> None:
        writer = _make_mock_writer()
        engine = IncidentResponseEngine(control_writer=writer)

        engine.detect(
            title="High severity incident",
            description="System intrusion",
            detection_inputs=[_make_detection_input(IncidentSource.WQ_UNI_007_UCL)],
            assigned_responder="responder-003",
        )

        _args, kwargs = writer.write.call_args
        assert kwargs["trace_id"].startswith("incident-response-")
        assert kwargs["turn_number"] == 1
        assert kwargs["sequence"] == 1


# ---------------------------------------------------------------------------
# Tests: non-violation path (MEDIUM / LOW)
# ---------------------------------------------------------------------------

class TestIncidentResponseNonViolationPath:
    """detect() with MEDIUM or LOW severity must NOT emit a ControlViolationRecord."""

    def test_medium_severity_does_not_emit(self) -> None:
        writer = _make_mock_writer()
        engine = IncidentResponseEngine(control_writer=writer)

        # MANUAL_REPORT maps to POLICY_VIOLATION → MEDIUM
        engine.detect(
            title="Policy violation",
            description="Minor policy breach",
            detection_inputs=[_make_detection_input(IncidentSource.MANUAL_REPORT)],
            assigned_responder="responder-004",
            sec_reg_sci_flag=False,
        )

        writer.write.assert_not_called()

    def test_low_severity_does_not_emit(self) -> None:
        writer = _make_mock_writer()
        engine = IncidentResponseEngine(control_writer=writer)

        # DRIFT_DETECTED source → LOW
        engine.detect(
            title="Drift detected",
            description="Performance drift",
            detection_inputs=[_make_detection_input(IncidentSource.WQ_UNI_006_SURF_003)],
            assigned_responder="responder-005",
            sec_reg_sci_flag=False,
        )

        writer.write.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: no control_writer — no exception
# ---------------------------------------------------------------------------

class TestIncidentResponseNoWriter:
    """Engine without control_writer must not raise on CRITICAL/HIGH detection."""

    def test_no_writer_critical_no_exception(self) -> None:
        engine = IncidentResponseEngine()  # no control_writer

        incident = engine.detect(
            title="Critical incident no writer",
            description="Test",
            detection_inputs=[_make_detection_input(IncidentSource.UCL_014_AUDIT)],
            assigned_responder="responder-006",
            sec_reg_sci_flag=True,
        )

        assert incident is not None
        assert incident.severity == IncidentSeverity.CRITICAL


# ---------------------------------------------------------------------------
# Tests: mapper integration
# ---------------------------------------------------------------------------

class TestIncidentResponseMapperEntry:
    """The violation_type must be resolvable via get_compliance_mapping."""

    def test_mapper_resolves_incident_response_violation(self) -> None:
        from src.protocols.runtime.compliance.invariant.compliance_violation_mapper import (
            get_compliance_mapping,
        )
        from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType

        entry = get_compliance_mapping("incident_response_violation")
        assert entry.control_id == "UCL-014"
        assert entry.resolution_type == ResolutionType.EXISTENCE
