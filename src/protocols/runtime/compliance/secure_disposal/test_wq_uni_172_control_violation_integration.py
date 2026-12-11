# WQ-UNI-172
"""
Tests for ControlViolationWriter integration in DisposalEngine.

Verifies:
  1. destroy_key() with empty cbom_asset_id emits a ControlViolationRecord before raising.
  2. destroy_key() with valid args does NOT emit a ControlViolationRecord.
  3. dispose_data() with empty data_asset_id emits a ControlViolationRecord before raising.
  4. dispose_data() with empty retention_schedule emits a ControlViolationRecord before raising.
  5. dispose_data() with valid args does NOT emit a ControlViolationRecord.
  6. Emitted records have correct fields (control_id, rule_id, violation_type, blocked).
  7. Engine without control_writer does not suppress the original ValueError.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.compliance.secure_disposal.engine import DisposalEngine
from src.protocols.runtime.compliance.secure_disposal.schema import (
    DisposalMethod,
    KeyDestructionMethod,
)
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_mock_event_log() -> MagicMock:
    log = MagicMock()
    log.append_event.return_value = "evt-log-test-001"
    return log


def _make_mock_writer() -> MagicMock:
    writer = MagicMock(spec=ControlViolationWriter)
    writer.write.return_value = "evt-test-disposal-001"
    return writer


# ---------------------------------------------------------------------------
# Tests: destroy_key — violation path
# ---------------------------------------------------------------------------

class TestDestroyKeyViolationPath:
    """destroy_key() with empty cbom_asset_id must emit ControlViolationRecord then raise."""

    def test_empty_cbom_asset_id_emits_violation_before_raise(self) -> None:
        writer = _make_mock_writer()
        engine = DisposalEngine(
            event_log=_make_mock_event_log(),
            control_writer=writer,
        )

        with pytest.raises(ValueError, match="cbom_asset_id is required"):
            engine.destroy_key(
                key_id="key-001",
                cbom_asset_id="",
                destruction_method=KeyDestructionMethod.ZEROIZATION,
                destroyed_by="actor-001",
                reason="Test disposal",
            )

        writer.write.assert_called_once()
        _args, kwargs = writer.write.call_args
        violation: ControlViolationRecord = kwargs["violation"]

        assert violation.control_id == "UCL-003"
        assert violation.rule_id == "secure-disposal-failure"
        assert violation.violation_type == "secure_disposal_violation"
        assert violation.actor_id == "actor-001"
        assert violation.blocked is False

    def test_destroy_key_trace_id_contains_key_id(self) -> None:
        writer = _make_mock_writer()
        engine = DisposalEngine(
            event_log=_make_mock_event_log(),
            control_writer=writer,
        )

        with pytest.raises(ValueError):
            engine.destroy_key(
                key_id="key-xyz",
                cbom_asset_id="",
                destruction_method=KeyDestructionMethod.ZEROIZATION,
                destroyed_by="actor-002",
                reason="Test",
            )

        _args, kwargs = writer.write.call_args
        assert "key-xyz" in kwargs["trace_id"]
        assert kwargs["turn_number"] == 1
        assert kwargs["sequence"] == 1


# ---------------------------------------------------------------------------
# Tests: destroy_key — non-violation path
# ---------------------------------------------------------------------------

class TestDestroyKeyNonViolationPath:
    """destroy_key() with valid args must NOT emit a ControlViolationRecord."""

    def test_valid_destroy_key_does_not_emit(self) -> None:
        writer = _make_mock_writer()
        engine = DisposalEngine(
            event_log=_make_mock_event_log(),
            control_writer=writer,
        )

        record = engine.destroy_key(
            key_id="key-valid",
            cbom_asset_id="cbom-asset-001",
            destruction_method=KeyDestructionMethod.ZEROIZATION,
            destroyed_by="actor-003",
            reason="Scheduled rotation",
        )

        assert record.key_id == "key-valid"
        writer.write.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: dispose_data — violation path
# ---------------------------------------------------------------------------

class TestDisposeDataViolationPath:
    """dispose_data() with missing required fields must emit ControlViolationRecord then raise."""

    def test_empty_data_asset_id_emits_violation(self) -> None:
        writer = _make_mock_writer()
        engine = DisposalEngine(
            event_log=_make_mock_event_log(),
            control_writer=writer,
        )

        with pytest.raises(ValueError, match="data_asset_id is required"):
            engine.dispose_data(
                data_asset_id="",
                disposal_method=DisposalMethod.SECURE_OVERWRITE,
                disposed_by="actor-004",
                verification_material=b"proof",
                retention_schedule="schedule-001",
                data_classification="confidential",
            )

        writer.write.assert_called_once()
        _args, kwargs = writer.write.call_args
        violation: ControlViolationRecord = kwargs["violation"]
        assert violation.violation_type == "secure_disposal_violation"
        assert violation.control_id == "UCL-003"
        assert violation.blocked is False

    def test_empty_retention_schedule_emits_violation(self) -> None:
        writer = _make_mock_writer()
        engine = DisposalEngine(
            event_log=_make_mock_event_log(),
            control_writer=writer,
        )

        with pytest.raises(ValueError, match="retention_schedule is required"):
            engine.dispose_data(
                data_asset_id="asset-001",
                disposal_method=DisposalMethod.SECURE_OVERWRITE,
                disposed_by="actor-005",
                verification_material=b"proof",
                retention_schedule="",
                data_classification="confidential",
            )

        writer.write.assert_called_once()
        _args, kwargs = writer.write.call_args
        violation: ControlViolationRecord = kwargs["violation"]
        assert violation.violation_type == "secure_disposal_violation"
        assert violation.actor_id == "actor-005"


# ---------------------------------------------------------------------------
# Tests: dispose_data — non-violation path
# ---------------------------------------------------------------------------

class TestDisposeDataNonViolationPath:
    """dispose_data() with valid args must NOT emit a ControlViolationRecord."""

    def test_valid_dispose_data_does_not_emit(self) -> None:
        writer = _make_mock_writer()
        engine = DisposalEngine(
            event_log=_make_mock_event_log(),
            control_writer=writer,
        )

        record = engine.dispose_data(
            data_asset_id="asset-valid",
            disposal_method=DisposalMethod.SECURE_OVERWRITE,
            disposed_by="actor-006",
            verification_material=b"proof-data",
            retention_schedule="schedule-valid",
            data_classification="confidential",
        )

        assert record.data_asset_id == "asset-valid"
        writer.write.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: no control_writer — ValueError still raised
# ---------------------------------------------------------------------------

class TestDisposalNoWriter:
    """Engine without control_writer must still raise the original ValueError."""

    def test_no_writer_empty_cbom_still_raises(self) -> None:
        engine = DisposalEngine(event_log=_make_mock_event_log())

        with pytest.raises(ValueError, match="cbom_asset_id is required"):
            engine.destroy_key(
                key_id="key-nowriter",
                cbom_asset_id="",
                destruction_method=KeyDestructionMethod.ZEROIZATION,
                destroyed_by="actor-007",
                reason="Test",
            )

    def test_no_writer_empty_data_asset_still_raises(self) -> None:
        engine = DisposalEngine(event_log=_make_mock_event_log())

        with pytest.raises(ValueError, match="data_asset_id is required"):
            engine.dispose_data(
                data_asset_id="",
                disposal_method=DisposalMethod.SECURE_OVERWRITE,
                disposed_by="actor-008",
                verification_material=b"proof",
                retention_schedule="schedule-001",
                data_classification="confidential",
            )


# ---------------------------------------------------------------------------
# Tests: mapper integration
# ---------------------------------------------------------------------------

class TestSecureDisposalMapperEntry:
    """The violation_type must be resolvable via get_compliance_mapping."""

    def test_mapper_resolves_secure_disposal_violation(self) -> None:
        from src.protocols.runtime.compliance.invariant.compliance_violation_mapper import (
            get_compliance_mapping,
        )
        from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType

        entry = get_compliance_mapping("secure_disposal_violation")
        assert entry.control_id == "UCL-003"
        assert entry.resolution_type == ResolutionType.VALIDITY
