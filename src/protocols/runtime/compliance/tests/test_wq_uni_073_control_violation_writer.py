"""
Tests for ControlViolationWriter — WQ-UNI-073.

Validates:
  - write() appends a ucl_control_violation event to ImmutableEventLog
  - event_type matches UCL_CONTROL_VIOLATION constant
  - payload mirrors ControlViolationRecord fields plus source
  - write failure propagates as exception (no silent failures)
  - EVENT_TYPE class constant equals the registered constant from causal_trace
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.control_violation_writer import (
    ControlViolationRecord,
    ControlViolationWriter,
)
from src.protocols.runtime.diagnostics.causal_trace import UCL_CONTROL_VIOLATION


# ---------------------------------------------------------------------------
# Minimal ImmutableEventLog stub — avoids filesystem I/O in unit tests
# ---------------------------------------------------------------------------


class _StubEventLog:
    """Records all append_event calls without touching the filesystem."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        event_id: str | None = None,
        **kwargs: object,
    ) -> str:
        call = {
            "trace_id": trace_id,
            "turn_number": turn_number,
            "sequence": sequence,
            "event_type": event_type,
            "payload": dict(payload),
        }
        self.calls.append(call)
        return f"stub_event_{len(self.calls)}"


class _RaisingEventLog:
    """Always raises on append_event — used to verify failure propagation."""

    def append_event(self, **kwargs) -> str:  # type: ignore[override]
        raise OSError("simulated write failure")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def stub_log() -> _StubEventLog:
    return _StubEventLog()


@pytest.fixture
def violation() -> ControlViolationRecord:
    return ControlViolationRecord(
        control_id="ucl_ctrl_004",
        rule_id="rule_restrict_pii_export",
        actor_id="user_abc123",
        violation_type="prohibited_action",
        detected_at="2026-04-14T12:00:00+00:00",
        blocked=True,
        consequence_owner="engineering",
        accountable_role="architect",
        ownership_basis="UCL control policy assigns engineering as consequence owner for prohibited_action violations",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestControlViolationWriterEventType:
    def test_event_type_constant_matches_registered_constant(self) -> None:
        assert ControlViolationWriter.EVENT_TYPE == UCL_CONTROL_VIOLATION

    def test_event_type_value(self) -> None:
        assert ControlViolationWriter.EVENT_TYPE == "ucl_control_violation"


class TestControlViolationWriterWrite:
    def test_write_appends_one_event(
        self, stub_log: _StubEventLog, violation: ControlViolationRecord
    ) -> None:
        writer = ControlViolationWriter(event_log=stub_log)
        writer.write(
            violation=violation,
            trace_id="trace_001",
            turn_number=1,
            sequence=1,
        )
        assert len(stub_log.calls) == 1

    def test_write_event_type_is_ucl_control_violation(
        self, stub_log: _StubEventLog, violation: ControlViolationRecord
    ) -> None:
        writer = ControlViolationWriter(event_log=stub_log)
        writer.write(
            violation=violation,
            trace_id="trace_001",
            turn_number=1,
            sequence=1,
        )
        assert stub_log.calls[0]["event_type"] == UCL_CONTROL_VIOLATION

    def test_write_trace_id_and_turn_number_forwarded(
        self, stub_log: _StubEventLog, violation: ControlViolationRecord
    ) -> None:
        writer = ControlViolationWriter(event_log=stub_log)
        writer.write(
            violation=violation,
            trace_id="trace_xyz",
            turn_number=7,
            sequence=3,
        )
        call = stub_log.calls[0]
        assert call["trace_id"] == "trace_xyz"
        assert call["turn_number"] == 7
        assert call["sequence"] == 3

    def test_write_payload_mirrors_violation_fields(
        self, stub_log: _StubEventLog, violation: ControlViolationRecord
    ) -> None:
        writer = ControlViolationWriter(event_log=stub_log)
        writer.write(
            violation=violation,
            trace_id="trace_001",
            turn_number=1,
            sequence=1,
        )
        payload = stub_log.calls[0]["payload"]
        assert payload["control_id"] == violation.control_id
        assert payload["rule_id"] == violation.rule_id
        assert payload["actor_id"] == violation.actor_id
        assert payload["violation_type"] == violation.violation_type
        assert payload["detected_at"] == violation.detected_at
        assert payload["blocked"] == violation.blocked

    def test_write_payload_includes_source(
        self, stub_log: _StubEventLog, violation: ControlViolationRecord
    ) -> None:
        writer = ControlViolationWriter(event_log=stub_log)
        writer.write(
            violation=violation,
            trace_id="trace_001",
            turn_number=1,
            sequence=1,
        )
        assert stub_log.calls[0]["payload"]["source"] == "runtime.compliance"

    def test_write_returns_event_id(
        self, stub_log: _StubEventLog, violation: ControlViolationRecord
    ) -> None:
        writer = ControlViolationWriter(event_log=stub_log)
        result = writer.write(
            violation=violation,
            trace_id="trace_001",
            turn_number=1,
            sequence=1,
        )
        assert result == "stub_event_1"

    def test_write_blocked_false_is_preserved(
        self, stub_log: _StubEventLog
    ) -> None:
        observation_only = ControlViolationRecord(
            control_id="ucl_ctrl_009",
            rule_id="rule_audit_log_access",
            actor_id="user_def456",
            violation_type="threshold_breach",
            detected_at="2026-04-14T13:00:00+00:00",
            blocked=False,
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="UCL control policy assigns engineering as consequence owner for threshold_breach violations",
        )
        writer = ControlViolationWriter(event_log=stub_log)
        writer.write(
            violation=observation_only,
            trace_id="trace_002",
            turn_number=2,
            sequence=1,
        )
        assert stub_log.calls[0]["payload"]["blocked"] is False


class TestControlViolationWriterFailurePropagation:
    def test_write_failure_propagates_as_exception(
        self, violation: ControlViolationRecord
    ) -> None:
        """Write failure must not be silently swallowed."""
        writer = ControlViolationWriter(event_log=_RaisingEventLog())
        with pytest.raises(OSError, match="simulated write failure"):
            writer.write(
                violation=violation,
                trace_id="trace_fail",
                turn_number=1,
                sequence=1,
            )


class TestControlViolationRecord:
    def test_record_is_frozen(self, violation: ControlViolationRecord) -> None:
        with pytest.raises((AttributeError, TypeError)):
            violation.control_id = "modified"  # type: ignore[misc]

    def test_record_fields(self, violation: ControlViolationRecord) -> None:
        assert violation.control_id == "ucl_ctrl_004"
        assert violation.rule_id == "rule_restrict_pii_export"
        assert violation.actor_id == "user_abc123"
        assert violation.violation_type == "prohibited_action"
        assert violation.detected_at == "2026-04-14T12:00:00+00:00"
        assert violation.blocked is True
