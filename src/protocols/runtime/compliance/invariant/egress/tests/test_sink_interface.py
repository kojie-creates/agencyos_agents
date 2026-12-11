"""
Tests: Sink Interface — WQ-UNI-202
==================================
"""

import pytest
from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    EgressResult,
    OutputFormat,
)


class TestOutputFormat:
    def test_format_values(self):
        assert OutputFormat.CEF.value == "cef"
        assert OutputFormat.OCSF.value == "ocsf"
        assert OutputFormat.JSON.value == "json"

    def test_format_is_string_enum(self):
        assert isinstance(OutputFormat.CEF, str)
        assert OutputFormat.CEF == "cef"


class TestEgressEvent:
    def test_egress_event_creation(self):
        event = EgressEvent(
            event_id="evt-123",
            trace_id="trace-abc",
            timestamp="2026-04-16T00:00:00Z",
            event_type="ucl_control_violation",
            payload={"control_id": "UCL-001", "severity": "high"},
            entry_signature="abcd" * 32,
            public_key="1234" * 16,
            prev_hash="5678" * 16,
        )
        assert event.event_id == "evt-123"
        assert event.trace_id == "trace-abc"
        assert event.event_type == "ucl_control_violation"
        assert event.payload["control_id"] == "UCL-001"
        assert event.entry_signature == "abcd" * 32
        assert event.public_key == "1234" * 16
        assert event.prev_hash == "5678" * 16
        assert event.egress_format == OutputFormat.JSON  # default

    def test_egress_event_with_format(self):
        event = EgressEvent(
            event_id="evt-123",
            trace_id="trace-abc",
            timestamp="2026-04-16T00:00:00Z",
            event_type="ucl_control_violation",
            payload={"control_id": "UCL-001"},
            entry_signature="sig",
            public_key="pk",
            prev_hash="ph",
            egress_format=OutputFormat.CEF,
        )
        cef_event = event.with_format(OutputFormat.CEF)
        assert cef_event.egress_format == OutputFormat.CEF
        assert cef_event.event_id == event.event_id
        assert cef_event.payload == event.payload

    def test_egress_event_is_frozen(self):
        event = EgressEvent(
            event_id="evt-123",
            trace_id="trace-abc",
            timestamp="2026-04-16T00:00:00Z",
            event_type="ucl_control_violation",
            payload={},
            entry_signature="sig",
            public_key="pk",
            prev_hash="ph",
        )
        with pytest.raises(AttributeError):
            event.event_id = "changed"


class TestEgressResult:
    def test_egress_result_acknowledged(self):
        result = EgressResult(
            acknowledged=True,
            sink_name="splunk_hec",
            delivery_timestamp="2026-04-16T00:01:00Z",
            sink_response="{\"text\":\"Success\"}",
        )
        assert result.acknowledged is True
        assert result.sink_name == "splunk_hec"
        assert result.delivery_timestamp == "2026-04-16T00:01:00Z"
        assert result.failure_reason is None

    def test_egress_result_transient_failure(self):
        result = EgressResult(
            acknowledged=False,
            sink_name="datadog_logs",
            failure_reason="timeout",
        )
        assert result.acknowledged is False
        assert result.is_transient_failure is True
        assert result.is_permanent_failure is False

    def test_egress_result_permanent_failure_auth(self):
        result = EgressResult(
            acknowledged=False,
            sink_name="splunk_hec",
            failure_reason="auth_failure",
        )
        assert result.acknowledged is False
        assert result.is_transient_failure is False
        assert result.is_permanent_failure is True

    def test_egress_result_permanent_failure_unsupported_format(self):
        result = EgressResult(
            acknowledged=False,
            sink_name="elastic",
            failure_reason="unsupported_format",
        )
        assert result.acknowledged is False
        assert result.is_transient_failure is False
        assert result.is_permanent_failure is True

    def test_egress_result_rate_limited_is_transient(self):
        result = EgressResult(
            acknowledged=False,
            sink_name="datadog_logs",
            failure_reason="rate_limited",
        )
        assert result.is_transient_failure is True

    def test_egress_result_max_retries_permanent(self):
        result = EgressResult(
            acknowledged=False,
            sink_name="splunk_hec",
            failure_reason="max_retries_exceeded",
        )
        # max_retries_exceeded is treated as permanent
        assert result.is_permanent_failure is True
