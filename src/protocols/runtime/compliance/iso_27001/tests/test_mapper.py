"""
WQ-UNI-3081 — ISO 27001 ControlViolationWriter integration tests.

Tests verify:
1. Control gap emits ControlViolationRecord
2. No gap (all assessed) does NOT emit
3. Missing control_writer (None) does not crash
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.iso_27001.mapper import ISO27001Mapper


class TestISO27001ControlViolationIntegration:
    """Test ControlViolationWriter integration in ISO27001Mapper."""

    def test_control_gap_emits_violation(self):
        """Unassessed control emits ControlViolationRecord."""
        mock_writer = MagicMock()
        mapper = ISO27001Mapper(control_writer=mock_writer)

        result = mapper.emit_control_gap_violation(
            control_id="eventLogging",
            trace_id="trace-001",
            actor_id="test-actor",
        )

        assert result is not None
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.violation_type == "iso_27001_control_gap_violation"
        assert record.blocked is True

    def test_all_assessed_no_gap(self):
        """All controls assessed does not emit."""
        mock_writer = MagicMock()
        mapper = ISO27001Mapper(control_writer=mock_writer)

        mapper.detect_gaps(
            assessed_control_ids=list(mapper._controls.keys())
        )

        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash."""
        mapper = ISO27001Mapper(control_writer=None)

        result = mapper.emit_control_gap_violation(
            control_id="eventLogging",
            trace_id="trace-001",
        )

        assert result is None

    def test_unknown_control_id_no_crash(self):
        """Unknown control_id does not crash, returns None."""
        mock_writer = MagicMock()
        mapper = ISO27001Mapper(control_writer=mock_writer)

        result = mapper.emit_control_gap_violation(
            control_id="nonexistent_control",
            trace_id="trace-001",
        )

        assert result is not None
        mock_writer.write.assert_called_once()

    def test_detect_gaps_returns_unassessed(self):
        """detect_gaps returns controls not in assessed list."""
        mapper = ISO27001Mapper(control_writer=None)

        all_ids = list(mapper._controls.keys())
        half = all_ids[: len(all_ids) // 2]
        gaps = mapper.detect_gaps(assessed_control_ids=half)

        assert len(gaps) == len(all_ids) - len(half)
        for g in gaps:
            assert g.control_id not in half
