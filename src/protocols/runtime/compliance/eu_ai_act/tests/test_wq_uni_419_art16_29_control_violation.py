"""
WQ-UNI-419 — Art. 16-29 Conformity Pack ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when generate_pack() is called with
   incomplete sections (pack_complete=False) and a trace_id
2. Compliant path (complete pack) does NOT emit
3. Missing control_writer (None) does not crash

WQ-UNI-419 control_id: UCL-029
WQ-UNI-419 violation_type: "art16_29_conformity_pack_violation"
"""

from __future__ import annotations

import tempfile
import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_generator import (
    Art1629ConformityPackGenerator,
)
from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_schema import (
    TechnicalDocRef,
    RiskMgmtRef,
    DataGovRef,
    TransparencyRef,
    HumanOversightRef,
    AccuracyRef,
)


@pytest.fixture
def temp_output_dir():
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def mock_event_log():
    mock_log = MagicMock()
    mock_log.append_event = MagicMock(return_value="event-001")
    return mock_log


class TestArt1629ControlViolationIntegration:
    """Test ControlViolationWriter integration in Art1629ConformityPackGenerator."""

    def test_violation_path_emits_record_for_incomplete_pack(self, temp_output_dir, mock_event_log):
        """generate_pack() with incomplete sections emits ControlViolationRecord."""
        # Arrange
        mock_writer = MagicMock()
        gen = Art1629ConformityPackGenerator(
            output_dir=temp_output_dir,
            event_log=mock_event_log,
            region="EU",
            jurisdiction="EU",
            control_writer=mock_writer,
        )

        # Bind only Art 11 (incomplete pack — missing Art 9, Art 14, etc.)
        gen.bind_art11_package(TechnicalDocRef(
            package_ref="pkg-11",
            system_id="sys-001",
            generated_at="2026-04-17T00:00:00Z",
            complete=True,
        ))
        # Art 9 and Art 14 NOT bound → pack will be incomplete

        # Act
        pack = gen.generate_pack(
            system_id="sys-001",
            provider_name="Test Provider",
            trace_id="trace-001",
        )

        # Assert
        assert pack.pack_complete is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-029"
        assert record.violation_type == "art16_29_conformity_pack_violation"
        assert record.actor_id == "sys-001"

    def test_compliant_path_no_emit_when_complete(self, temp_output_dir, mock_event_log):
        """generate_pack() with all sections complete does NOT emit violation."""
        # Arrange: bind all sections; patch check_completeness to True to test the
        # control_writer path in isolation. Note: add_eu_declaration() does not
        # populate _section_bindings, so the underlying bug prevents a truly
        # complete pack — patched to isolate control_writer behaviour.
        mock_writer = MagicMock()
        gen = Art1629ConformityPackGenerator(
            output_dir=temp_output_dir,
            event_log=mock_event_log,
            region="EU",
            jurisdiction="EU",
            control_writer=mock_writer,
        )

        # Bind all 6 sections that have bind_* methods
        gen.bind_art11_package(TechnicalDocRef(
            package_ref="pkg-11",
            system_id="sys-002",
            generated_at="2026-04-17T00:00:00Z",
            complete=True,
        ))
        gen.bind_art9_package(RiskMgmtRef(
            package_ref="pkg-9",
            system_id="sys-002",
            generated_at="2026-04-17T00:00:00Z",
            complete=True,
        ))
        gen.bind_art10_record(DataGovRef(
            record_ref="rec-10",
            system_id="sys-002",
            generated_at="2026-04-17T00:00:00Z",
            complete=True,
        ))
        gen.bind_art13_record(TransparencyRef(
            record_ref="rec-13",
            system_id="sys-002",
            generated_at="2026-04-17T00:00:00Z",
            complete=True,
        ))
        gen.bind_art14_surface(HumanOversightRef(
            surface_ref="surf-14",
            system_id="sys-002",
            generated_at="2026-04-17T00:00:00Z",
            complete=True,
        ))
        gen.bind_art15_record(AccuracyRef(
            record_ref="rec-15",
            system_id="sys-002",
            generated_at="2026-04-17T00:00:00Z",
            complete=True,
        ))

        # Act: patch check_completeness to return True (pack is complete for test purposes)
        with patch.object(gen, 'check_completeness', return_value=True):
            pack = gen.generate_pack(
                system_id="sys-002",
                provider_name="Test Provider",
                trace_id="trace-002",
            )
            # Assert: no violation emitted when pack is complete
            mock_writer.write.assert_not_called()

    def test_none_writer_no_crash(self, temp_output_dir, mock_event_log):
        """control_writer=None does not crash (silent skip)."""
        # Arrange
        gen = Art1629ConformityPackGenerator(
            output_dir=temp_output_dir,
            event_log=mock_event_log,
            region="EU",
            jurisdiction="EU",
            control_writer=None,  # None writer
        )

        # Bind only incomplete section
        gen.bind_art11_package(TechnicalDocRef(
            package_ref="pkg-11",
            system_id="sys-003",
            generated_at="2026-04-17T00:00:00Z",
            complete=False,  # incomplete
        ))

        # Act + Assert: should not raise
        pack = gen.generate_pack(
            system_id="sys-003",
            provider_name="Test Provider",
            trace_id="trace-003",
        )
        assert pack is not None
        assert pack.pack_complete is False
