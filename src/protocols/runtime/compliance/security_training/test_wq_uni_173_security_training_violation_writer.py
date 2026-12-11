# WQ-UNI-173
"""
WQ-UNI-173 — ControlViolationWriter integration tests for SecurityTrainingEngine.

Covers:
  - Violation path: track_completion() with status=failed emits record.
  - Violation path: track_completion() with status=overdue emits record.
  - Non-violation path: track_completion() with status=completed does NOT emit.
  - No control_writer: violation status does not raise (writer is optional).
  - ControlViolationRecord fields: control_id, rule_id, actor_id (personnel_id),
    violation_type, blocked=False.
"""

from __future__ import annotations

from unittest.mock import MagicMock
import pytest

from src.protocols.runtime.compliance.security_training.schema import (
    CompletionStatus,
    PersonnelCategory,
)
from src.protocols.runtime.compliance.security_training.engine import SecurityTrainingEngine
from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_writer() -> MagicMock:
    writer = MagicMock(spec=ControlViolationWriter)
    writer.write.return_value = "event-id-test"
    return writer


def _assign_and_get_record_id(engine: SecurityTrainingEngine) -> str:
    """Assign SEC-AWR-001 to a test employee and return the record_id."""
    records = engine.assign_training(
        personnel_id="test-personnel-173",
        personnel_category=PersonnelCategory.EMPLOYEE,
        requirement_ids=["SEC-AWR-001"],
    )
    return records[0].record_id


# ---------------------------------------------------------------------------
# Tests: violation path — failed
# ---------------------------------------------------------------------------

class TestSecurityTrainingFailedViolation:
    def test_failed_status_writes_violation_record(self):
        """track_completion() with failed emits one ControlViolationRecord."""
        writer = _make_mock_writer()
        engine = SecurityTrainingEngine(control_writer=writer)
        record_id = _assign_and_get_record_id(engine)

        # Transition to in_progress first (required by state machine)
        engine.track_completion(record_id, CompletionStatus.in_progress)
        writer.write.reset_mock()

        engine.track_completion(record_id, CompletionStatus.failed)

        writer.write.assert_called_once()

    def test_failed_violation_record_fields(self):
        """ControlViolationRecord has correct fields on failed transition."""
        writer = _make_mock_writer()
        engine = SecurityTrainingEngine(control_writer=writer)
        record_id = _assign_and_get_record_id(engine)
        engine.track_completion(record_id, CompletionStatus.in_progress)
        writer.write.reset_mock()

        engine.track_completion(record_id, CompletionStatus.failed)

        kwargs = writer.write.call_args.kwargs
        violation: ControlViolationRecord = kwargs["violation"]

        assert violation.control_id == "UCL-017"
        assert violation.rule_id == "security-training-overdue-or-failed"
        assert violation.violation_type == "security_training_violation"
        assert violation.actor_id == "test-personnel-173"
        assert violation.blocked is False

    def test_failed_write_trace_params(self):
        """write() receives trace_id, turn_number=1, sequence=1."""
        writer = _make_mock_writer()
        engine = SecurityTrainingEngine(control_writer=writer)
        record_id = _assign_and_get_record_id(engine)
        engine.track_completion(record_id, CompletionStatus.in_progress)
        writer.write.reset_mock()

        engine.track_completion(record_id, CompletionStatus.failed)

        kwargs = writer.write.call_args.kwargs
        assert kwargs["trace_id"].startswith("security-training-")
        assert kwargs["turn_number"] == 1
        assert kwargs["sequence"] == 1


# ---------------------------------------------------------------------------
# Tests: violation path — overdue
# ---------------------------------------------------------------------------

class TestSecurityTrainingOverdueViolation:
    def test_overdue_status_writes_violation_record(self):
        """track_completion() with overdue emits one ControlViolationRecord."""
        writer = _make_mock_writer()
        engine = SecurityTrainingEngine(control_writer=writer)
        record_id = _assign_and_get_record_id(engine)

        engine.track_completion(record_id, CompletionStatus.overdue)

        writer.write.assert_called_once()

    def test_overdue_violation_record_fields(self):
        """ControlViolationRecord fields are correct on overdue transition."""
        writer = _make_mock_writer()
        engine = SecurityTrainingEngine(control_writer=writer)
        record_id = _assign_and_get_record_id(engine)

        engine.track_completion(record_id, CompletionStatus.overdue)

        kwargs = writer.write.call_args.kwargs
        violation: ControlViolationRecord = kwargs["violation"]

        assert violation.control_id == "UCL-017"
        assert violation.violation_type == "security_training_violation"
        assert violation.actor_id == "test-personnel-173"
        assert violation.blocked is False

    def test_detected_at_is_iso8601(self):
        """detected_at is a parseable ISO8601 UTC string."""
        writer = _make_mock_writer()
        engine = SecurityTrainingEngine(control_writer=writer)
        record_id = _assign_and_get_record_id(engine)

        engine.track_completion(record_id, CompletionStatus.overdue)

        kwargs = writer.write.call_args.kwargs
        violation: ControlViolationRecord = kwargs["violation"]

        from datetime import datetime
        dt = datetime.fromisoformat(violation.detected_at)
        assert dt is not None


# ---------------------------------------------------------------------------
# Tests: non-violation path
# ---------------------------------------------------------------------------

class TestSecurityTrainingNonViolationPath:
    def test_completed_status_does_not_write_record(self):
        """Completing training successfully does NOT emit a violation record."""
        writer = _make_mock_writer()
        engine = SecurityTrainingEngine(control_writer=writer)
        record_id = _assign_and_get_record_id(engine)

        engine.track_completion(record_id, CompletionStatus.in_progress)
        writer.write.reset_mock()

        engine.track_completion(record_id, CompletionStatus.completed, score=90.0)

        writer.write.assert_not_called()

    def test_in_progress_status_does_not_write_record(self):
        """in_progress transition does NOT emit a violation record."""
        writer = _make_mock_writer()
        engine = SecurityTrainingEngine(control_writer=writer)
        record_id = _assign_and_get_record_id(engine)

        engine.track_completion(record_id, CompletionStatus.in_progress)

        writer.write.assert_not_called()

    def test_no_writer_failed_does_not_raise(self):
        """Failed transition with no writer set does not raise."""
        engine = SecurityTrainingEngine()
        record_id = _assign_and_get_record_id(engine)
        engine.track_completion(record_id, CompletionStatus.in_progress)
        # Must not raise
        record = engine.track_completion(record_id, CompletionStatus.failed)
        assert record.status == CompletionStatus.failed

    def test_engine_accepts_no_writer(self):
        """SecurityTrainingEngine can be constructed without control_writer."""
        engine = SecurityTrainingEngine()
        assert engine._control_writer is None
