"""
WQ-UNI-174 — Posture Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when overall_status == NON_COMPLIANT
2. Clean path (COMPLIANT or UNDER_REVIEW) does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.posture_engine import (
    generate_posture_report,
    FrameworkMissingError,
)


class TestPostureEngineControlViolationIntegration:
    """Test ControlViolationWriter integration in PostureEngine."""

    def test_violation_path_emits_record(self):
        """NON_COMPLIANT overall status emits ControlViolationRecord."""
        # Arrange: Create mock control_writer
        mock_writer = MagicMock()

        framework_ids = ["NIS2", "GDPR"]
        coverage_snapshot = {
            "NIS2": {"covered": 10, "total": 100, "status": "NON_COMPLIANT"},
            "GDPR": {"covered": 50, "total": 100, "status": "COMPLIANT"},
        }
        framework_registry = {
            "NIS2": {"name": "NIS2 Directive"},
            "GDPR": {"name": "General Data Protection Regulation"},
        }

        # Act
        report = generate_posture_report(
            framework_ids=framework_ids,
            coverage_snapshot=coverage_snapshot,
            framework_registry=framework_registry,
            window_start="2026-04-15T00:00:00Z",
            window_end="2026-04-15T23:59:59Z",
            control_writer=mock_writer,
        )

        # Assert
        assert report.overall_status() == "NON_COMPLIANT"
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-013"
        assert record.violation_type == "posture_non_compliance"
        assert record.blocked is False

    def test_clean_path_compliant_no_emit(self):
        """COMPLIANT overall status does NOT emit."""
        # Arrange
        mock_writer = MagicMock()

        framework_ids = ["NIS2", "GDPR"]
        coverage_snapshot = {
            "NIS2": {"covered": 100, "total": 100, "status": "COMPLIANT"},
            "GDPR": {"covered": 100, "total": 100, "status": "COMPLIANT"},
        }
        framework_registry = {
            "NIS2": {"name": "NIS2 Directive"},
            "GDPR": {"name": "General Data Protection Regulation"},
        }

        # Act
        report = generate_posture_report(
            framework_ids=framework_ids,
            coverage_snapshot=coverage_snapshot,
            framework_registry=framework_registry,
            window_start="2026-04-15T00:00:00Z",
            window_end="2026-04-15T23:59:59Z",
            control_writer=mock_writer,
        )

        # Assert
        assert report.overall_status() == "COMPLIANT"
        mock_writer.write.assert_not_called()

    def test_clean_path_under_review_no_emit(self):
        """UNDER_REVIEW overall status does NOT emit."""
        # Arrange
        mock_writer = MagicMock()

        framework_ids = ["NIS2"]
        coverage_snapshot = {
            "NIS2": {"covered": 50, "total": 100, "status": "UNDER_REVIEW"},
        }
        framework_registry = {
            "NIS2": {"name": "NIS2 Directive"},
        }

        # Act
        report = generate_posture_report(
            framework_ids=framework_ids,
            coverage_snapshot=coverage_snapshot,
            framework_registry=framework_registry,
            window_start="2026-04-15T00:00:00Z",
            window_end="2026-04-15T23:59:59Z",
            control_writer=mock_writer,
        )

        # Assert
        assert report.overall_status() == "UNDER_REVIEW"
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange
        framework_ids = ["NIS2"]
        coverage_snapshot = {
            "NIS2": {"covered": 10, "total": 100, "status": "NON_COMPLIANT"},
        }
        framework_registry = {
            "NIS2": {"name": "NIS2 Directive"},
        }

        # Act + Assert: Should not raise
        report = generate_posture_report(
            framework_ids=framework_ids,
            coverage_snapshot=coverage_snapshot,
            framework_registry=framework_registry,
            window_start="2026-04-15T00:00:00Z",
            window_end="2026-04-15T23:59:59Z",
            control_writer=None,
        )

        assert report.overall_status() == "NON_COMPLIANT"
