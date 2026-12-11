"""
WQ-UNI-175 — ART-11 Technical Documentation Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when package_complete=False
2. Complete package does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art11_technical_documentation import (
    ART11TechnicalDocEngine,
    TechnicalDocumentRecord,
    DocumentationSection,
)


class TestART11TechnicalDocControlViolationIntegration:
    """Test ControlViolationWriter integration in ART11TechnicalDocEngine."""

    def test_violation_path_emits_record(self):
        """Incomplete package emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = ART11TechnicalDocEngine(control_writer=mock_writer)

        # Add only one section (leaving 7 missing → incomplete)
        record = TechnicalDocumentRecord(
            section=DocumentationSection.GENERAL_DESCRIPTION,
            content_summary="Test summary",
            last_updated="2026-04-15T00:00:00Z",
            complete=True,
            article_ref="Annex IV, Section 1",
        )
        engine.add_section(record)

        # Act
        package = engine.generate_package(system_id="test-system-001")

        # Assert
        assert package.package_complete is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-015"
        assert record.violation_type == "art11_documentation_violation"
        assert record.blocked is False

    def test_complete_package_no_emit(self):
        """Complete package does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART11TechnicalDocEngine(control_writer=mock_writer)

        # Add all required sections as complete
        for section in DocumentationSection:
            record = TechnicalDocumentRecord(
                section=section,
                content_summary="Test summary",
                last_updated="2026-04-15T00:00:00Z",
                complete=True,
                article_ref=f"Annex IV, Section {section.value}",
            )
            engine.add_section(record)

        # Act
        package = engine.generate_package(system_id="test-system-001")

        # Assert
        assert package.package_complete is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART11TechnicalDocEngine(control_writer=None)

        # Add only one section (incomplete package)
        record = TechnicalDocumentRecord(
            section=DocumentationSection.GENERAL_DESCRIPTION,
            content_summary="Test summary",
            last_updated="2026-04-15T00:00:00Z",
            complete=True,
            article_ref="Annex IV, Section 1",
        )
        engine.add_section(record)

        # Act + Assert: Should not raise
        package = engine.generate_package(system_id="test-system-001")
        assert package.package_complete is False
