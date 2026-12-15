"""
WQ-UNI-175 — ART-13 Transparency Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when complete=False
2. Complete package does NOT emit
3. Missing control_writer (None) does not crash
"""

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art13_transparency import (
    ART13TransparencyEngine,
    InstructionsForUseRecord,
    TransparencyElement,
)


class TestART13TransparencyControlViolationIntegration:
    """Test ControlViolationWriter integration in ART13TransparencyEngine."""

    def test_violation_path_emits_record(self):
        """Incomplete package emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = ART13TransparencyEngine(control_writer=mock_writer)

        # Add only one element (leaving 6 missing → incomplete)
        record = InstructionsForUseRecord(
            element=TransparencyElement.INTENDED_PURPOSE,
            description="Test description",
            provided=True,
            article_ref="Art. 13(3)(a)",
        )
        engine.add_instruction(record)

        # Act
        package = engine.generate_package(system_id="test-system-001")

        # Assert
        assert package.complete is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-017"
        assert record.violation_type == "art13_transparency_violation"
        assert record.blocked is False

    def test_complete_package_no_emit(self):
        """Complete package does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART13TransparencyEngine(control_writer=mock_writer)

        # Add all required elements as provided
        for element in TransparencyElement:
            record = InstructionsForUseRecord(
                element=element,
                description="Test description",
                provided=True,
                article_ref=f"Art. 13(3)({element.value})",
            )
            engine.add_instruction(record)

        # Act
        package = engine.generate_package(system_id="test-system-001")

        # Assert
        assert package.complete is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART13TransparencyEngine(control_writer=None)

        # Add only one element (incomplete package)
        record = InstructionsForUseRecord(
            element=TransparencyElement.INTENDED_PURPOSE,
            description="Test description",
            provided=True,
            article_ref="Art. 13(3)(a)",
        )
        engine.add_instruction(record)

        # Act + Assert: Should not raise
        package = engine.generate_package(system_id="test-system-001")
        assert package.complete is False
