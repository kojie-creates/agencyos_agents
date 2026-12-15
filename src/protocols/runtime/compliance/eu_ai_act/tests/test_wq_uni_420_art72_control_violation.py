"""
WQ-UNI-420 — Art. 72 Post-Market Monitoring ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when assemble_incident_report()
   is called with a reportable severity (SERIOUS or CRITICAL)
2. Compliant path (MINOR/MAJOR severity — non-reportable) does NOT emit
3. Missing control_writer (None) does not crash

WQ-UNI-420 control_id: UCL-030
WQ-UNI-420 violation_type: "art72_post_market_violation"
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring import (
    ART72PostMarketMonitoringEngine,
)
from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring_schema import (
    IncidentSeverity,
    REPORTABLE_SEVERITIES,
)


class TestArt72ControlViolationIntegration:
    """Test ControlViolationWriter integration in ART72PostMarketMonitoringEngine."""

    def test_violation_path_emits_record_for_serious_incident(self):
        """assemble_incident_report() with SERIOUS severity emits ControlViolationRecord."""
        # Arrange
        mock_log = MagicMock()
        mock_log.append_event = MagicMock(return_value="event-001")
        mock_writer = MagicMock()

        engine = ART72PostMarketMonitoringEngine(
            event_log=mock_log,
            provider_name="Test Provider",
            system_id="sys-001",
            control_writer=mock_writer,
        )

        # Act: report a SERIOUS incident (reportable per REPORTABLE_SEVERITIES)
        report = engine.assemble_incident_report(
            incident_type="bias_in_outcomes",
            description="System produced biased decisions across protected groups",
            circumstances="Model deployed to production without fairness evaluation",
            corrective_actions="Halted deployment; initiating fairness audit",
            severity=IncidentSeverity.SERIOUS,
            trace_id="trace-001",
        )

        # Assert
        assert report.severity == IncidentSeverity.SERIOUS
        assert report.reportable_deadline != ""  # deadline set for serious incidents
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-030"
        assert record.violation_type == "art72_post_market_violation"
        assert record.actor_id == "sys-001"

    def test_violation_path_emits_record_for_critical_incident(self):
        """assemble_incident_report() with CRITICAL severity emits ControlViolationRecord."""
        # Arrange
        mock_log = MagicMock()
        mock_log.append_event = MagicMock(return_value="event-001")
        mock_writer = MagicMock()

        engine = ART72PostMarketMonitoringEngine(
            event_log=mock_log,
            provider_name="Test Provider",
            system_id="sys-002",
            control_writer=mock_writer,
        )

        # Act: report a CRITICAL incident
        report = engine.assemble_incident_report(
            incident_type="safety_violation",
            description="AI system approved loan applications beyond credit limit without human review",
            circumstances="Human oversight requirement bypassed due to system error",
            corrective_actions="Immediate rollback to previous version; incident investigation initiated",
            severity=IncidentSeverity.CRITICAL,
            trace_id="trace-002",
        )

        # Assert
        assert report.severity == IncidentSeverity.CRITICAL
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-030"
        assert record.violation_type == "art72_post_market_violation"

    def test_compliant_path_no_emit_for_minor_incident(self):
        """assemble_incident_report() with MINOR severity does NOT emit violation."""
        # Arrange
        mock_log = MagicMock()
        mock_log.append_event = MagicMock(return_value="event-001")
        mock_writer = MagicMock()

        engine = ART72PostMarketMonitoringEngine(
            event_log=mock_log,
            provider_name="Test Provider",
            system_id="sys-003",
            control_writer=mock_writer,
        )

        # Act: report a MINOR incident (not reportable)
        report = engine.assemble_incident_report(
            incident_type="minor_issue",
            description="Minor logging inconsistency observed",
            circumstances="Rare edge case in input processing",
            corrective_actions="Logged for monitoring",
            severity=IncidentSeverity.MINOR,
            trace_id="trace-003",
        )

        # Assert
        assert report.reportable_deadline == ""  # no deadline for minor
        mock_writer.write.assert_not_called()

    def test_compliant_path_no_emit_for_major_incident(self):
        """assemble_incident_report() with MAJOR severity does NOT emit violation."""
        # Arrange
        mock_log = MagicMock()
        mock_log.append_event = MagicMock(return_value="event-001")
        mock_writer = MagicMock()

        engine = ART72PostMarketMonitoringEngine(
            event_log=mock_log,
            provider_name="Test Provider",
            system_id="sys-004",
            control_writer=mock_writer,
        )

        # Act: report a MAJOR incident (not reportable)
        report = engine.assemble_incident_report(
            incident_type="major_issue",
            description="Significant accuracy degradation observed",
            circumstances="Model performance below threshold on validation set",
            corrective_actions="Retraining initiated",
            severity=IncidentSeverity.MAJOR,
            trace_id="trace-004",
        )

        # Assert
        assert report.reportable_deadline == ""  # no deadline for major
        mock_writer.write.assert_not_called()

    def test_none_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange
        mock_log = MagicMock()
        mock_log.append_event = MagicMock(return_value="event-001")

        engine = ART72PostMarketMonitoringEngine(
            event_log=mock_log,
            provider_name="Test Provider",
            system_id="sys-005",
            control_writer=None,  # None writer
        )

        # Act + Assert: should not raise
        report = engine.assemble_incident_report(
            incident_type="critical_failure",
            description="Critical safety incident",
            circumstances="Human oversight bypassed",
            corrective_actions="Immediate halt",
            severity=IncidentSeverity.CRITICAL,
            trace_id="trace-005",
        )
        assert report is not None
        assert report.severity == IncidentSeverity.CRITICAL
