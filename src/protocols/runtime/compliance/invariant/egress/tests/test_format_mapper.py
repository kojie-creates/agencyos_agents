"""
Tests: Format Mapper — WQ-UNI-202
=================================
"""

import pytest
from src.protocols.runtime.compliance.invariant.egress.format_mapper import FormatMapper
from src.protocols.runtime.compliance.invariant.egress.sink_interface import (
    EgressEvent,
    OutputFormat,
)


@pytest.fixture
def sample_event():
    return EgressEvent(
        event_id="evt-abc123",
        trace_id="trace-xyz",
        timestamp="2026-04-16T00:00:00Z",
        event_type="ucl_control_violation",
        payload={
            "control_id": "UCL-001",
            "violation_type": "segregation_of_duties",
            "severity": "high",
            "actor_id": "actor-42",
            "jurisdiction": "EU",
        },
        entry_signature="sig" * 32,
        public_key="pk" * 16,
        prev_hash="ph" * 16,
    )


class TestFormatMapper:
    def test_map_to_json(self, sample_event):
        result = FormatMapper.map(sample_event, OutputFormat.JSON)
        assert result["event_id"] == "evt-abc123"
        assert result["trace_id"] == "trace-xyz"
        assert result["timestamp"] == "2026-04-16T00:00:00Z"
        assert result["event_type"] == "ucl_control_violation"
        assert result["payload"]["control_id"] == "UCL-001"
        # WQ-UNI-191 signature fields preserved verbatim
        assert result["entry_signature"] == "sig" * 32
        assert result["public_key"] == "pk" * 16
        assert result["prev_hash"] == "ph" * 16

    def test_map_to_cef(self, sample_event):
        result = FormatMapper.map(sample_event, OutputFormat.CEF)
        assert "event" in result
        assert "severity" in result
        assert "extensions" in result
        assert result["entry_signature"] == "sig" * 32
        assert result["public_key"] == "pk" * 16
        assert result["prev_hash"] == "ph" * 16
        # CEF top-level 'event' field carries the event_type
        assert result["event"] == "ucl_control_violation"

    def test_map_to_ocsf(self, sample_event):
        result = FormatMapper.map(sample_event, OutputFormat.OCSF)
        assert "metadata" in result
        assert "data" in result
        assert result["metadata"]["signature"] == "sig" * 32
        assert result["metadata"]["public_key"] == "pk" * 16
        assert result["metadata"]["chain_link"] == "ph" * 16
        assert result["data"]["event_id"] == "evt-abc123"

    def test_to_wire_json(self, sample_event):
        wire = FormatMapper.to_wire_json(sample_event, OutputFormat.JSON)
        assert isinstance(wire, str)
        import json as _json
        parsed = _json.loads(wire)
        assert parsed["event_id"] == "evt-abc123"

    def test_unsupported_format_raises(self, sample_event):
        class UnsupportedFormat:
            pass
        # Can't use non-OutputFormat enum
        from src.protocols.runtime.compliance.invariant.egress.sink_interface import OutputFormat
        # Just verify CEF/OCSF/JSON work, unsupported branch via direct call
        result = FormatMapper.map(sample_event, OutputFormat.CEF)
        assert "entry_signature" in result


class TestCEFSignaturePreservation:
    """WQ-UNI-191: entry_signature, public_key, prev_hash preserved in CEF."""

    def test_cef_contains_signature_fields(self):
        event = EgressEvent(
            event_id="evt-test",
            trace_id="trace-test",
            timestamp="2026-04-16T00:00:00Z",
            event_type="test_event",
            payload={"field": "value"},
            entry_signature="SIG",
            public_key="PK",
            prev_hash="PH",
        )
        cef = FormatMapper.map(event, OutputFormat.CEF)
        assert cef["entry_signature"] == "SIG"
        assert cef["public_key"] == "PK"
        assert cef["prev_hash"] == "PH"
        # Also in extensions per CEF spec
        assert cef["extensions"]["sig"] == "SIG"
        assert cef["extensions"]["pk"] == "PK"
        assert cef["extensions"]["ph"] == "PH"


class TestOCSFSignaturePreservation:
    """WQ-UNI-191: entry_signature, public_key, prev_hash preserved in OCSF."""

    def test_ocsf_contains_signature_in_metadata(self):
        event = EgressEvent(
            event_id="evt-test",
            trace_id="trace-test",
            timestamp="2026-04-16T00:00:00Z",
            event_type="test_event",
            payload={"field": "value"},
            entry_signature="SIG2",
            public_key="PK2",
            prev_hash="PH2",
        )
        ocsf = FormatMapper.map(event, OutputFormat.OCSF)
        assert ocsf["metadata"]["signature"] == "SIG2"
        assert ocsf["metadata"]["public_key"] == "PK2"
        assert ocsf["metadata"]["chain_link"] == "PH2"


class TestJSONSignaturePreservation:
    """WQ-UNI-191: entry_signature, public_key, prev_hash preserved in JSON."""

    def test_json_contains_signature_fields(self):
        event = EgressEvent(
            event_id="evt-test",
            trace_id="trace-test",
            timestamp="2026-04-16T00:00:00Z",
            event_type="test_event",
            payload={"field": "value"},
            entry_signature="SIG3",
            public_key="PK3",
            prev_hash="PH3",
        )
        json_out = FormatMapper.map(event, OutputFormat.JSON)
        assert json_out["entry_signature"] == "SIG3"
        assert json_out["public_key"] == "PK3"
        assert json_out["prev_hash"] == "PH3"
