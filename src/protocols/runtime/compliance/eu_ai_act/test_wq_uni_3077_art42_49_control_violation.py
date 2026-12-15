"""
WQ-UNI-3077 — ART4249ConformityEngine ControlViolationWriter Integration Tests.

Tests verify:
1. conformity_assessment_non_conform violation path emits ControlViolationRecord
2. certificate_revoked violation path emits ControlViolationRecord
3. Compliant path (standards_applied with >=3) does NOT emit
4. Missing control_writer (None) does not crash

WQ-UNI-3077 design reference: implementation handoff from Engineering
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art42_49_conformity import (
    ART4249ConformityEngine,
)


class TestART4249ConformityEngineControlViolationIntegration:
    """Test ControlViolationWriter integration in ART4249ConformityEngine."""

    def test_conformity_assessment_non_conform_emits_record(self):
        """Non-conform assessment emits ControlViolationRecord with correct type."""
        # Arrange
        mock_writer = MagicMock()
        mock_log = MagicMock()
        engine = ART4249ConformityEngine(
            event_log=mock_log,
            provider_name="TestProvider",
            system_id="test-system-001",
            region="EU",
            jurisdiction="EU",
            control_writer=mock_writer,
        )

        # Act: Assess with no standards applied to trigger non_conform
        result = engine.assess_conformity(
            standards_applied=[],
            assessor_body="EU-Notified-Body-001",
            trace_id="trace-001",
        )

        # Assert
        assert result.result == "non_conform"
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "EU-AI-ACT-ART43"
        assert record.violation_type == "conformity_assessment_non_conform"
        assert record.blocked is False

    def test_certificate_revoked_emits_record(self):
        """Certificate revocation emits ControlViolationRecord with correct type."""
        # Arrange
        mock_writer = MagicMock()
        mock_log = MagicMock()
        engine = ART4249ConformityEngine(
            event_log=mock_log,
            provider_name="TestProvider",
            system_id="test-system-001",
            region="EU",
            jurisdiction="EU",
            control_writer=mock_writer,
        )

        # First designate a notified body and issue a certificate
        engine.designate_body(
            name="EU-Notified-Body-001",
            scope="High-risk AI systems",
            designated_by="EU-Commission",
            trace_id="trace-001",
        )
        cert = engine.issue_certificate(
            body_id=list(engine._bodies.keys())[0],
            standards_refs=["EN-ISO-42001", "EN-ISO-42002"],
            trace_id="trace-001",
        )

        # Act: Revoke the certificate
        mock_writer.reset_mock()
        result = engine.revoke_certificate(
            cert_id=cert.cert_id,
            trace_id="trace-002",
        )

        # Assert
        assert result.status == "revoked"
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "EU-AI-ACT-ART46"
        assert record.violation_type == "certificate_revoked"
        assert record.blocked is False

    def test_compliant_path_no_emit(self):
        """Assessment with >=3 standards applied does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        mock_log = MagicMock()
        engine = ART4249ConformityEngine(
            event_log=mock_log,
            provider_name="TestProvider",
            system_id="test-system-001",
            region="EU",
            jurisdiction="EU",
            control_writer=mock_writer,
        )

        # Act: Assess with sufficient standards coverage
        result = engine.assess_conformity(
            standards_applied=["EN-ISO-42001", "EN-ISO-42002", "EN-ISO-42003"],
            assessor_body="EU-Notified-Body-001",
            trace_id="trace-001",
        )

        # Assert
        assert result.result == "conform"
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        mock_log = MagicMock()
        engine = ART4249ConformityEngine(
            event_log=mock_log,
            provider_name="TestProvider",
            system_id="test-system-001",
            region="EU",
            jurisdiction="EU",
            control_writer=None,
        )

        # Act + Assert: Should not raise
        result = engine.assess_conformity(
            standards_applied=[],
            assessor_body="EU-Notified-Body-001",
            trace_id="trace-001",
        )
        assert result.result == "non_conform"

    def test_missing_control_writer_revoke_no_crash(self):
        """Revoke with control_writer=None does not crash."""
        # Arrange
        mock_log = MagicMock()
        engine = ART4249ConformityEngine(
            event_log=mock_log,
            provider_name="TestProvider",
            system_id="test-system-001",
            region="EU",
            jurisdiction="EU",
            control_writer=None,
        )

        # Set up body and certificate
        engine.designate_body(
            name="EU-Notified-Body-001",
            scope="High-risk AI systems",
            designated_by="EU-Commission",
            trace_id="trace-001",
        )
        cert = engine.issue_certificate(
            body_id=list(engine._bodies.keys())[0],
            standards_refs=["EN-ISO-42001"],
            trace_id="trace-001",
        )

        # Act + Assert: Revoke with no control_writer should not raise
        result = engine.revoke_certificate(
            cert_id=cert.cert_id,
            trace_id="trace-002",
        )
        assert result.status == "revoked"
