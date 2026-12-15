"""
WQ-UNI-174 — CRA Compliance Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when NON_COMPLIANT
2. Non-violation path does NOT emit when compliant
3. Missing control_writer (None) does not crash
"""

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.cra_compliance import (
    CRAComplianceEngine,
    CRASecurityLevel,
    SecurityControl,
    VulnerabilityRecord,
    VulnerabilitySeverity,
    VulnerabilityStatus,
)


class TestCRAControlViolationIntegration:
    """Test ControlViolationWriter integration in CRAComplianceEngine."""

    def test_violation_path_emits_record(self):
        """NON_COMPLIANT security level emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = CRAComplianceEngine(control_writer=mock_writer)

        # Create controls that result in NON_COMPLIANT (no mandatory controls validated)
        controls = [
            SecurityControl(
                control_id="CRA-SC-001",
                cra_article="Art. 7",
                control_name="Secure Development Policy",
                description="Documented secure development lifecycle",
                validated=False,  # Not validated → NON_COMPLIANT
                mandatory=True,
            ),
        ]
        vulnerabilities = []

        # Act
        report = engine.assess(
            product_id="test-product",
            controls=controls,
            vulnerabilities=vulnerabilities,
        )

        # Assert
        assert report.security_level == CRASecurityLevel.NON_COMPLIANT
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-011"
        assert record.rule_id == "cra-non-compliant"
        assert record.actor_id == "test-product"
        assert record.violation_type == "cra_vulnerability_violation"
        assert record.blocked is False

    def test_non_violation_path_no_emit(self):
        """COMPLIANT security level does NOT emit ControlViolationRecord."""
        # Arrange
        mock_writer = MagicMock()
        engine = CRAComplianceEngine(control_writer=mock_writer)

        # Create controls that result in BASIC (all mandatory validated)
        controls = [
            SecurityControl(
                control_id="CRA-SC-001",
                cra_article="Art. 7",
                control_name="Secure Development Policy",
                description="Documented secure development lifecycle",
                validated=True,  # Validated → potentially compliant
                mandatory=True,
            ),
        ]
        vulnerabilities = []

        # Act
        report = engine.assess(
            product_id="test-product",
            controls=controls,
            vulnerabilities=vulnerabilities,
        )

        # Assert
        assert report.security_level != CRASecurityLevel.NON_COMPLIANT
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = CRAComplianceEngine(control_writer=None)

        controls = [
            SecurityControl(
                control_id="CRA-SC-001",
                cra_article="Art. 7",
                control_name="Secure Development Policy",
                description="Test",
                validated=False,
                mandatory=True,
            ),
        ]
        vulnerabilities = []

        # Act + Assert: Should not raise
        report = engine.assess(
            product_id="test-product",
            controls=controls,
            vulnerabilities=vulnerabilities,
        )

        assert report.security_level == CRASecurityLevel.NON_COMPLIANT
