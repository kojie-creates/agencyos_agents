"""Tests for runtime/reflect/drift_detector.py and dimension modules."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.reflect.drift_detector import Detector
from src.protocols.runtime.reflect.reader import WitnessStreamReader

# -- helpers ----------------------------------------------------------------


def _make_event(
    event_id: str,
    event_type: str,
    session_id: str,
    emitted_at: str | None = None,
    **extra,
) -> dict:
    if emitted_at is None:
        emitted_at = datetime.now(timezone.utc).isoformat()
    return {
        "event_id": event_id,
        "event_type": event_type,
        "session_id": session_id,
        "emitted_at": emitted_at,
        **extra,
    }


@pytest.fixture
def single_session_events():
    """10 events for the same session spanning different action types."""
    base = "2026-04-01T00:00:00+00:00"
    return [
        _make_event("ev-01", "evf_intake.submitted", "session-a", base),
        _make_event("ev-02", "evf_intake.submitted", "session-a", "2026-04-01T01:00:00+00:00"),
        _make_event("ev-03", "prism_report.generated", "session-a", "2026-04-01T02:00:00+00:00"),
        _make_event("ev-04", "evf_intake.submitted", "session-a", "2026-04-01T03:00:00+00:00"),
        _make_event("ev-05", "evf_intake.submitted", "session-a", "2026-04-01T04:00:00+00:00"),
        _make_event("ev-06", "prism_report.generated", "session-a", "2026-04-01T05:00:00+00:00"),
        _make_event("ev-07", "prism_report.generated", "session-a", "2026-04-01T06:00:00+00:00"),
        _make_event("ev-08", "evf_intake.submitted", "session-a", "2026-04-01T07:00:00+00:00"),
        _make_event("ev-09", "evf_intake.submitted", "session-a", "2026-04-01T08:00:00+00:00"),
        _make_event("ev-10", "prism_report.generated", "session-a", "2026-04-01T09:00:00+00:00"),
    ]


@pytest.fixture
def jsonl_with_session(single_session_events):
    """Write single_session_events to a temp file."""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".jsonl", delete=False
    ) as fh:
        for ev in single_session_events:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        tmp_path = fh.name
    yield Path(tmp_path)
    Path(tmp_path).unlink(missing_ok=True)


# -- Detector orchestration tests -------------------------------------------


class TestDetectorOrchestration:
    def test_detect_all_returns_signals(self, jsonl_with_session):
        reader = WitnessStreamReader(log_path=jsonl_with_session)
        detector = Detector(reader, config={"drift_severity_threshold": 0.0})
        window = (
            datetime.fromisoformat("2026-04-01T00:00:00+00:00"),
            datetime.fromisoformat("2026-04-01T10:00:00+00:00"),
        )
        signals = detector.detect_all("session-a", window)
        # At least some dimensions should produce signals.
        dims = {s.dimension for s in signals}
        assert "action" in dims  # Action drift should be detected.

    def test_detect_all_empty_events(self):
        """No events should return an empty list."""
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".jsonl", delete=False
        ) as fh:
            fh.write("")
            tmp_path = fh.name

        try:
            reader = WitnessStreamReader(log_path=Path(tmp_path))
            detector = Detector(reader)
            window = (
                datetime.fromisoformat("2026-04-01T00:00:00+00:00"),
                datetime.fromisoformat("2026-04-01T10:00:00+00:00"),
            )
            signals = detector.detect_all("nonexistent", window)
            assert signals == []
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_detect_all_severity_threshold(self, jsonl_with_session):
        """Setting threshold above max severity should filter everything."""
        reader = WitnessStreamReader(log_path=jsonl_with_session)
        detector = Detector(reader, config={"drift_severity_threshold": 1.5})
        window = (
            datetime.fromisoformat("2026-04-01T00:00:00+00:00"),
            datetime.fromisoformat("2026-04-01T10:00:00+00:00"),
        )
        signals = detector.detect_all("session-a", window)
        assert signals == []

    def test_detect_dimension_unknown(self, jsonl_with_session):
        """Unknown dimension should return None."""
        reader = WitnessStreamReader(log_path=jsonl_with_session)
        detector = Detector(reader)
        window = (
            datetime.fromisoformat("2026-04-01T00:00:00+00:00"),
            datetime.fromisoformat("2026-04-01T10:00:00+00:00"),
        )
        signal = detector.detect_dimension("session-a", "nonexistent", window)
        assert signal is None


# -- Individual dimension tests ---------------------------------------------


class TestActionDrift:
    def test_detect(self):
        from src.protocols.runtime.reflect._action_drift import detect

        events = [
            _make_event("e1", "type_a", "sess-1"),
            _make_event("e2", "type_a", "sess-1"),
            _make_event("e3", "type_b", "sess-1"),
            _make_event("e4", "type_a", "sess-1"),
        ]
        signal = detect(events)
        assert signal is not None
        assert signal.dimension == "action"
        assert signal.severity >= 0

    def test_too_few_events(self):
        from src.protocols.runtime.reflect._action_drift import detect

        signal = detect([_make_event("e1", "type_a", "sess-1")])
        assert signal is None


class TestTargetDrift:
    def test_detect(self):
        from src.protocols.runtime.reflect._target_drift import detect

        events = [
            _make_event("e1", "type_a", "sess-1", ticket_ref="T1"),
            _make_event("e2", "type_a", "sess-1", ticket_ref="T1"),
            _make_event("e3", "type_b", "sess-1", ticket_ref="T2"),
        ]
        signal = detect(events)
        assert signal is not None
        assert signal.dimension == "target"

    def test_too_few_events(self):
        from src.protocols.runtime.reflect._target_drift import detect

        signal = detect([_make_event("e1", "type_a", "sess-1")])
        assert signal is None


class TestTemporalDrift:
    def test_detect(self):
        from src.protocols.runtime.reflect._temporal_drift import detect

        events = [
            _make_event("e1", "type_a", "sess-1", "2026-04-01T00:00:00+00:00"),
            _make_event("e2", "type_a", "sess-1", "2026-04-01T00:01:00+00:00"),
            _make_event("e3", "type_a", "sess-1", "2026-04-01T00:02:00+00:00"),
            _make_event("e4", "type_a", "sess-1", "2026-04-01T10:00:00+00:00"),
            _make_event("e5", "type_a", "sess-1", "2026-04-01T10:01:00+00:00"),
        ]
        signal = detect(events)
        assert signal is not None
        assert signal.dimension == "temporal"

    def test_too_few_events(self):
        from src.protocols.runtime.reflect._temporal_drift import detect

        signal = detect([
            _make_event("e1", "type_a", "sess-1"),
            _make_event("e2", "type_a", "sess-1"),
        ])
        assert signal is None


class TestOutcomeDrift:
    def test_detect(self):
        from src.protocols.runtime.reflect._outcome_drift import detect

        events = [
            _make_event("e1", "type_a", "sess-1", dashboard_status=200),
            _make_event("e2", "type_a", "sess-1", dashboard_status=200),
            _make_event("e3", "type_a", "sess-1", dashboard_status=500),
            _make_event("e4", "type_a", "sess-1", dashboard_status=200),
        ]
        signal = detect(events)
        assert signal is not None
        assert signal.dimension == "outcome"

    def test_all_success_no_drift(self):
        from src.protocols.runtime.reflect._outcome_drift import detect

        events = [
            _make_event("e1", "type_a", "sess-1", dashboard_status=200),
            _make_event("e2", "type_a", "sess-1", dashboard_status=200),
            _make_event("e3", "type_a", "sess-1", dashboard_status=200),
        ]
        signal = detect(events)
        assert signal is None  # No drift in uniform success.

    def test_too_few_events(self):
        from src.protocols.runtime.reflect._outcome_drift import detect

        signal = detect([_make_event("e1", "type_a", "sess-1", dashboard_status=200)])
        assert signal is None


class TestSemanticDrift:
    def test_detect(self):
        from src.protocols.runtime.reflect._semantic_drift import detect

        # Events with varying payloads.
        events = [
            _make_event("e1", "evf_intake.submitted", "sess-1", runtime_status="ok"),
            _make_event("e2", "evf_intake.submitted", "sess-1", runtime_status="ok"),
            _make_event("e3", "evf_intake.submitted", "sess-1", runtime_status="ok"),
            _make_event("e4", "prism_report.generated", "sess-1", report_id="r1"),
        ]
        signal = detect(events)
        assert signal is not None
        assert signal.dimension == "semantic"

    def test_too_few_events(self):
        from src.protocols.runtime.reflect._semantic_drift import detect

        signal = detect([_make_event("e1", "type_a", "sess-1")])
        assert signal is None
