"""
Tests for SandboxTraceLinker — WQ-263.

Validates that sandbox execution metadata is correctly translated into
governance trace events. Uses StubSandboxAdapter so no real sandbox is needed.

Run with:
    python -m pytest runtime/sandbox/test_trace_linker.py -v
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from src.protocols.runtime.sandbox.interface import SandboxStatus
from src.protocols.runtime.sandbox.metadata import SandboxMetadata
from src.protocols.runtime.sandbox.stub_adapter import StubSandboxAdapter
from src.protocols.runtime.sandbox.trace_linker import SandboxTraceLinker, _status_to_verdict


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_metadata(
    status: SandboxStatus = SandboxStatus.SUCCESS,
    trace_id: str = "trace_1_1",
    execution_id: str = "exec_test_001",
    workflow_id: str = "wf_test",
    outputs: dict | None = None,
    error_detail: str | None = None,
) -> SandboxMetadata:
    return SandboxMetadata.build(
        execution_id=execution_id,
        workflow_id=workflow_id,
        trace_id=trace_id,
        endpoint="https://stub.sandbox.invalid/execute",
        status=status.value,
        inputs={"expression": "1 + 1"},
        outputs=outputs or {"result": 2},
        duration_ms=10,
        error_detail=error_detail,
        provider_meta={"adapter": "stub"},
    )


# ---------------------------------------------------------------------------
# _status_to_verdict unit tests
# ---------------------------------------------------------------------------


class TestStatusToVerdict:
    def test_success_maps_to_pass(self):
        assert _status_to_verdict("success") == "pass"

    def test_failure_maps_to_block(self):
        assert _status_to_verdict("failure") == "block"

    def test_timeout_maps_to_block(self):
        assert _status_to_verdict("timeout") == "block"

    def test_rejected_maps_to_block(self):
        assert _status_to_verdict("rejected") == "block"

    def test_unknown_maps_to_error(self):
        assert _status_to_verdict("unknown") == "error"

    def test_unmapped_value_defaults_to_error(self):
        assert _status_to_verdict("something_new") == "error"


# ---------------------------------------------------------------------------
# SandboxTraceLinker.record() — event structure
# ---------------------------------------------------------------------------


class TestSandboxTraceLinkerRecord:
    def test_record_returns_dict(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata()
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)
        assert isinstance(event, dict)

    def test_event_contains_required_trace_fields(self):
        linker = SandboxTraceLinker(turn_number=2)
        metadata = _make_metadata(trace_id="trace_2_5")
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)

        assert event["trace_id"] == "trace_2_5"
        assert event["turn_number"] == 2
        assert event["sequence"] == 1
        assert event["event_type"] == "execution_attempt"
        assert event["actor"] == "sandbox_adapter"
        assert "timestamp" in event

    def test_event_verdict_pass_on_success(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata(status=SandboxStatus.SUCCESS)
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)
        assert event["verdict"] == "pass"
        assert event["cause"] is None

    def test_event_verdict_block_on_failure(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata(
            status=SandboxStatus.FAILURE,
            error_detail="script raised RuntimeError",
        )
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)
        assert event["verdict"] == "block"
        assert event["cause"] == "sandbox_failure"

    def test_event_verdict_block_on_timeout(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata(status=SandboxStatus.TIMEOUT)
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)
        assert event["verdict"] == "block"
        assert event["cause"] == "sandbox_timeout"

    def test_event_verdict_block_on_rejected(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata(status=SandboxStatus.REJECTED)
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)
        assert event["verdict"] == "block"
        assert event["cause"] == "sandbox_rejected"

    def test_event_verdict_error_on_unknown(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata(status=SandboxStatus.UNKNOWN)
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)
        assert event["verdict"] == "error"
        assert event["cause"] == "sandbox_unknown"

    def test_input_state_captures_execution_context(self):
        linker = SandboxTraceLinker(turn_number=3)
        metadata = _make_metadata(execution_id="exec_xyz", workflow_id="wf_abc")
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)

        input_state = event["input_state"]
        assert input_state["execution_id"] == "exec_xyz"
        assert input_state["workflow_id"] == "wf_abc"
        assert input_state["endpoint"] == "https://stub.sandbox.invalid/execute"
        assert "inputs" in input_state
        assert "dispatched_at" in input_state

    def test_output_state_captures_result(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata(
            status=SandboxStatus.SUCCESS,
            outputs={"answer": 42},
        )
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)

        output_state = event["output_state"]
        assert output_state["status"] == "success"
        assert output_state["outputs"] == {"answer": 42}
        assert output_state["duration_ms"] == 10
        assert "record_id" in output_state

    def test_extra_context_merged_into_input_state(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata()
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata, extra_context={"policy_ref": "POL-001"})
        assert event["input_state"]["policy_ref"] == "POL-001"

    def test_sequence_increments_across_calls(self):
        linker = SandboxTraceLinker(turn_number=1)
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            e1 = linker.record(_make_metadata(execution_id="exec_1"))
            e2 = linker.record(_make_metadata(execution_id="exec_2"))
        assert e1["sequence"] == 1
        assert e2["sequence"] == 2

    def test_sequence_property_tracks_calls(self):
        linker = SandboxTraceLinker(turn_number=1)
        assert linker.sequence == 0
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            linker.record(_make_metadata())
        assert linker.sequence == 1


# ---------------------------------------------------------------------------
# SandboxTraceLinker — persistence call
# ---------------------------------------------------------------------------


class TestSandboxTraceLinkerPersistence:
    def test_append_trace_events_called_once_per_record(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata()
        with patch(
            "runtime.state.causal_trace_log.append_trace_events"
        ) as mock_append:
            linker.record(metadata)
        mock_append.assert_called_once()

    def test_append_called_with_list_containing_event(self):
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata(trace_id="trace_9_9")
        with patch(
            "runtime.state.causal_trace_log.append_trace_events"
        ) as mock_append:
            linker.record(metadata)
        call_args = mock_append.call_args[0][0]
        assert isinstance(call_args, list)
        assert len(call_args) == 1
        assert call_args[0]["trace_id"] == "trace_9_9"

    def test_record_does_not_raise_when_trace_log_fails(self):
        """linker must be fire-and-forget — trace failure must not block caller."""
        linker = SandboxTraceLinker(turn_number=1)
        metadata = _make_metadata()
        with patch(
            "runtime.state.causal_trace_log.append_trace_events",
            side_effect=OSError("disk full"),
        ):
            # Must not raise
            event = linker.record(metadata)
        assert event["trace_id"] == metadata.trace_id


# ---------------------------------------------------------------------------
# StubSandboxAdapter integration with TraceLinker
# ---------------------------------------------------------------------------


class TestStubAdapterWithTraceLinker:
    def test_full_round_trip_success(self):
        adapter = StubSandboxAdapter(
            endpoint="https://stub.sandbox.invalid/execute",
            canned_status=SandboxStatus.SUCCESS,
            canned_outputs={"score": 0.99},
        )
        linker = SandboxTraceLinker(turn_number=5)
        metadata = adapter.execute(
            execution_id="exec_round_trip",
            workflow_id="wf_001",
            trace_id="trace_5_2",
            inputs={"data": "test"},
        )
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)

        assert metadata.status == "success"
        assert metadata.outputs == {"score": 0.99}
        assert event["verdict"] == "pass"
        assert event["trace_id"] == "trace_5_2"

    def test_full_round_trip_failure(self):
        adapter = StubSandboxAdapter(
            canned_status=SandboxStatus.FAILURE,
            error_detail="assertion error in sandbox",
        )
        linker = SandboxTraceLinker(turn_number=5)
        metadata = adapter.execute(
            execution_id="exec_fail",
            workflow_id="wf_002",
            trace_id="trace_5_3",
            inputs={"code": "raise AssertionError"},
        )
        with patch("runtime.state.causal_trace_log.append_trace_events"):
            event = linker.record(metadata)

        assert event["verdict"] == "block"
        assert event["output_state"]["error_detail"] == "assertion error in sandbox"

    def test_stub_call_log_records_invocations(self):
        adapter = StubSandboxAdapter()
        adapter.execute(
            execution_id="e1",
            workflow_id="wf",
            trace_id="t1",
            inputs={"x": 1},
        )
        adapter.execute(
            execution_id="e2",
            workflow_id="wf",
            trace_id="t1",
            inputs={"x": 2},
        )
        assert adapter.call_count == 2
        assert adapter.call_log[0]["execution_id"] == "e1"
        assert adapter.call_log[1]["execution_id"] == "e2"

    def test_stub_health_check_returns_true(self):
        adapter = StubSandboxAdapter()
        assert adapter.health_check() is True
