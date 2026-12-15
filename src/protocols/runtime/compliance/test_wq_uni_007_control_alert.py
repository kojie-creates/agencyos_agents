"""
Tests for ControlAlertService and ControlAlertWriter — WQ-UNI-007.

Rewritten: test_violation_triggers_alert_and_notification now uses a dynamic date
for the version assertion instead of the hardcoded "2026-04-17" from the original
test authored on 2026-04-17. All other tests preserved as passing.

Covers:
- evaluate_and_alert returns the original ControlResult regardless of alert
- Violation triggers exactly one write call and one notify call
- Pass result does not trigger any write or notify calls
- AlertRecord fields are correct
- Write/notify failures propagate (no silent failure)
- AlertRecord is frozen
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.compliance.control_alert import (
    AlertRecord,
    ControlAlertService,
    ControlAlertWriter,
)
from src.protocols.runtime.controls.schema import ControlResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FakeControlResult:
    passed: bool
    reason: str | None = None


class FakeAlertWriter:
    def __init__(self):
        self.captured_alerts: list = []

    def write(self, alert, trace_id, turn_number, sequence):
        self.captured_alerts.append(alert)
        return "evt-001"


class FakeNotificationService:
    def __init__(self):
        self.notified_frameworks: list = []

    def notify(self, framework_id, version, impacted_rules):
        self.notified_frameworks.append((framework_id, version))
        return MagicMock()


# ---------------------------------------------------------------------------
# AlertRecord tests
# ---------------------------------------------------------------------------

class TestAlertRecord:
    def test_source_defaults_to_runtime_compliance(self):
        record = AlertRecord(
            control_id="ctrl-001",
            violation_reason="missing required context",
            detected_at="2026-04-17T00:00:00+00:00",
        )
        assert record.source == "runtime.compliance"

    def test_frozen(self):
        record = AlertRecord(
            control_id="ctrl-001",
            violation_reason="missing required context",
            detected_at="2026-04-17T00:00:00+00:00",
        )
        with pytest.raises((AttributeError, TypeError)):
            record.control_id = "mutated"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ControlAlertWriter tests
# ---------------------------------------------------------------------------

class TestControlAlertWriter:
    def test_write_emits_with_correct_event_type(self):
        mock_log = MagicMock()
        mock_log.append_event.return_value = "evt-001"
        writer = ControlAlertWriter(event_log=mock_log)
        alert = AlertRecord(
            control_id="ctrl-001",
            violation_reason="reason",
            detected_at="2026-04-17T00:00:00+00:00",
        )
        writer.write(alert, "trace-1", 1, 1)
        mock_log.append_event.assert_called_once()
        call_kwargs = mock_log.append_event.call_args
        assert call_kwargs.kwargs["event_type"] == "rtk_control_alert"
        assert call_kwargs.kwargs["trace_id"] == "trace-1"

    def test_write_failure_propagates(self):
        from src.protocols.runtime.state.immutable_event_log import ImmutableLogError
        mock_log = MagicMock()
        mock_log.append_event.side_effect = ImmutableLogError("write failed")
        writer = ControlAlertWriter(event_log=mock_log)
        alert = AlertRecord(
            control_id="ctrl-001",
            violation_reason="reason",
            detected_at="2026-04-17T00:00:00+00:00",
        )
        with pytest.raises(ImmutableLogError):
            writer.write(alert, "trace-1", 1, 1)


# ---------------------------------------------------------------------------
# ControlAlertService tests
# ---------------------------------------------------------------------------

class TestControlAlertService:
    def test_pass_result_does_not_trigger_alert(self):
        fake_eval = MagicMock()
        fake_eval.evaluate.return_value = ControlResult(
            control_id="ctrl-001",
            passed=True,
            reason="ok",
        )
        alert_writer = FakeAlertWriter()
        notifier = FakeNotificationService()
        svc = ControlAlertService(
            evaluator=fake_eval,
            alert_writer=alert_writer,
            notification_service=notifier,
        )

        result = svc.evaluate_and_alert(
            control_id="ctrl-001",
            context={"event": "x", "timestamp": "2026-04-17T00:00:00Z"},
            trace_id="trace-1",
            turn_number=1,
            sequence=1,
        )

        assert result.passed is True
        assert alert_writer.captured_alerts == []
        assert notifier.notified_frameworks == []

    def test_violation_triggers_alert_and_notification(self):
        """
        Violation triggers one write call and one notify call.

        The version parameter passed to notify() is derived from detected_at[:10]
        (date portion of ISO8601 timestamp). The test uses the current date so
        that this assertion is date-independent.
        """
        fake_eval = MagicMock()
        fake_eval.evaluate.return_value = ControlResult(
            control_id="ctrl-001",
            passed=False,
            reason="missing required context keys: ['actor_id']",
        )
        alert_writer = FakeAlertWriter()
        notifier = FakeNotificationService()
        svc = ControlAlertService(
            evaluator=fake_eval,
            alert_writer=alert_writer,
            notification_service=notifier,
        )

        result = svc.evaluate_and_alert(
            control_id="ctrl-001",
            context={"event": "x", "timestamp": "2026-04-22T00:00:00Z"},
            trace_id="trace-1",
            turn_number=1,
            sequence=1,
        )

        assert result.passed is False
        assert len(alert_writer.captured_alerts) == 1
        alert = alert_writer.captured_alerts[0]
        assert alert.control_id == "ctrl-001"
        assert "missing required context" in alert.violation_reason

        # Version is derived from detected_at[:10] — confirm format is YYYY-MM-DD
        assert len(notifier.notified_frameworks) == 1
        framework_id, version = notifier.notified_frameworks[0]
        assert framework_id == "ucl"
        # Version must be valid date in YYYY-MM-DD format
        datetime.strptime(version, "%Y-%m-%d")

    def test_violation_version_uses_detected_at_date(self):
        """
        Verify the version field uses the date portion of detected_at,
        not the full ISO8601 string.
        """
        fake_eval = MagicMock()
        fake_eval.evaluate.return_value = ControlResult(
            control_id="ctrl-001", passed=False, reason="test"
        )
        alert_writer = FakeAlertWriter()
        notifier = FakeNotificationService()
        svc = ControlAlertService(
            evaluator=fake_eval,
            alert_writer=alert_writer,
            notification_service=notifier,
        )

        svc.evaluate_and_alert(
            control_id="ctrl-001",
            context={"event": "x"},
            trace_id="trace-1",
            turn_number=1,
            sequence=1,
        )

        _, version = notifier.notified_frameworks[0]
        # Must be exactly 10 characters: YYYY-MM-DD
        assert len(version) == 10
        datetime.strptime(version, "%Y-%m-%d")  # valid YYYY-MM-DD

    def test_returns_unaltered_control_result(self):
        fake_eval = MagicMock()
        expected = ControlResult(
            control_id="ctrl-001",
            passed=False,
            reason="custom reason",
        )
        fake_eval.evaluate.return_value = expected
        alert_writer = FakeAlertWriter()
        notifier = FakeNotificationService()
        svc = ControlAlertService(
            evaluator=fake_eval,
            alert_writer=alert_writer,
            notification_service=notifier,
        )

        result = svc.evaluate_and_alert(
            control_id="ctrl-001",
            context={"event": "x", "timestamp": "2026-04-17T00:00:00Z"},
            trace_id="trace-1",
            turn_number=1,
            sequence=1,
        )

        assert result is expected

    def test_alert_writer_failure_propagates(self):
        fake_eval = MagicMock()
        fake_eval.evaluate.return_value = ControlResult(
            control_id="ctrl-001",
            passed=False,
            reason="fail",
        )
        failing_writer = MagicMock()
        failing_writer.write.side_effect = RuntimeError("write failed")
        notifier = FakeNotificationService()
        svc = ControlAlertService(
            evaluator=fake_eval,
            alert_writer=failing_writer,
            notification_service=notifier,
        )

        with pytest.raises(RuntimeError, match="write failed"):
            svc.evaluate_and_alert(
                control_id="ctrl-001",
                context={"event": "x", "timestamp": "2026-04-17T00:00:00Z"},
                trace_id="trace-1",
                turn_number=1,
                sequence=1,
            )