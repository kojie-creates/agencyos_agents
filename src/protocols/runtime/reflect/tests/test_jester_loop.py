"""Tests for runtime/reflect/jester_loop.py — JesterLoop."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from src.protocols.runtime.reflect.jester_loop import JesterLoop, ACCUMULATION_THRESHOLD
from src.protocols.runtime.reflect.models import DriftSignal


# -- helpers ----------------------------------------------------------------


def _make_drift(
    agent_id: str = "agent-001",
    dimension: str = "action",
    severity: float = 0.5,
) -> DriftSignal:
    return DriftSignal(
        agent_id=agent_id,
        dimension=dimension,
        severity=severity,
        baseline={},
        observed={},
        divergence=0.3,
        evidence_refs=[],
        detected_at=datetime.now(timezone.utc),
    )


# -- tests ------------------------------------------------------------------


class TestJesterLoop:
    def test_start_creates_daemon_thread(self):
        """start() should create and start a daemon thread."""
        detector = MagicMock()
        loop = JesterLoop(detector, interval_seconds=0.01)
        assert loop.running is False
        loop.start()
        assert loop.running is True
        assert loop._thread is not None
        assert loop._thread.daemon is True
        loop.stop()

    def test_stop_joins_thread(self):
        """stop() should signal and join the thread."""
        detector = MagicMock()
        loop = JesterLoop(detector, interval_seconds=0.01)
        loop.start()
        assert loop.running is True
        loop.stop()
        assert loop.running is False
        assert loop._thread is None

    def test_start_idempotent(self):
        """Calling start() twice should not create a second thread."""
        detector = MagicMock()
        loop = JesterLoop(detector, interval_seconds=0.01)
        loop.start()
        thread_id = id(loop._thread)
        loop.start()  # second call, no-op
        assert id(loop._thread) == thread_id
        loop.stop()

    def test_stop_when_not_started(self):
        """Calling stop() before start() should be a no-op."""
        detector = MagicMock()
        loop = JesterLoop(detector)
        loop.stop()  # should not raise
        assert loop._thread is None

    def test_stop_idempotent(self):
        """Calling stop() twice should be safe."""
        detector = MagicMock()
        loop = JesterLoop(detector, interval_seconds=0.01)
        loop.start()
        loop.stop()
        loop.stop()  # second call, no-op

    def test_running_property(self):
        """running should reflect thread state."""
        detector = MagicMock()
        loop = JesterLoop(detector, interval_seconds=0.01)
        assert loop.running is False
        loop.start()
        assert loop.running is True
        loop.stop()
        assert loop.running is False

    def test_cycle_calls_detector(self):
        """_cycle should call detector.detect_all for each agent."""
        detector = MagicMock()
        detector.detect_all.return_value = []
        loop = JesterLoop(
            detector,
            agent_ids=["agent-001", "agent-002"],
            window=(datetime.now(timezone.utc), datetime.now(timezone.utc)),
            interval_seconds=0.01,
        )
        loop._cycle()
        assert detector.detect_all.call_count == 2

    def test_cycle_no_agents(self):
        """_cycle with no agents should not call detector but not error."""
        detector = MagicMock()
        loop = JesterLoop(detector, interval_seconds=0.01)
        loop._cycle()  # should not raise
        detector.detect_all.assert_not_called()

    def test_emit_jester_dissent_when_threshold_exceeded(self):
        """jester_dissent should be emitted when accumulation exceeds threshold."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        detector = MagicMock()
        # Return signals with total severity > ACCUMULATION_THRESHOLD
        detector.detect_all.return_value = [
            _make_drift(severity=1.0),
            _make_drift(severity=1.0),
        ]
        loop = JesterLoop(
            detector,
            agent_ids=["agent-001"],
            interval_seconds=0.01,
            emit=fake_emit,
        )
        loop._cycle()
        assert len(emitted) == 1
        assert emitted[0][0] == "jester_dissent"
        assert emitted[0][1]["agent_id"] == "agent-001"

    def test_no_emit_below_threshold(self):
        """jester_dissent should NOT be emitted when total is below threshold."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        detector = MagicMock()
        detector.detect_all.return_value = [
            _make_drift(severity=0.3),
        ]
        loop = JesterLoop(
            detector,
            agent_ids=["agent-001"],
            interval_seconds=0.01,
            emit=fake_emit,
        )
        loop._cycle()
        assert len(emitted) == 0

    def test_cycle_detector_exception_logged(self):
        """Exception from detector should be caught and not crash loop."""
        detector = MagicMock()
        detector.detect_all.side_effect = RuntimeError("test error")
        loop = JesterLoop(
            detector,
            agent_ids=["agent-001"],
            interval_seconds=0.01,
        )
        # Should not raise
        loop._cycle()

    def test_full_lifecycle_integration(self):
        """Full start -> one cycle -> stop should succeed."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        detector = MagicMock()
        detector.detect_all.return_value = [
            _make_drift(severity=0.8),
        ]

        loop = JesterLoop(
            detector,
            agent_ids=["agent-001"],
            interval_seconds=0.01,
            emit=fake_emit,
        )
        loop.start()
        # Give the thread time to run one cycle
        time.sleep(0.05)
        loop.stop()

        assert detector.detect_all.called
        assert loop.running is False

    def test_default_interval(self):
        """Default interval should be 300 seconds."""
        detector = MagicMock()
        loop = JesterLoop(detector)
        assert loop._interval == 300
