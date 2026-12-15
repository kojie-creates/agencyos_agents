"""Tests for runtime/reflect/intelligence.py — IntelligenceLayer."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.reflect.intelligence import IntelligenceLayer
from src.protocols.runtime.reflect.models import IntelligencePattern


# -- helpers ----------------------------------------------------------------


def _make_event(
    event_id: str = "ev-001",
    severity: float | None = 0.5,
    dimension: str | None = "action",
    emitted_at: str | None = None,
) -> dict:
    if emitted_at is None:
        emitted_at = datetime.now(timezone.utc).isoformat()
    payload: dict = {}
    if severity is not None:
        payload["severity"] = severity
    if dimension is not None:
        payload["dimension"] = dimension
    return {
        "event_id": event_id,
        "event_type": "reflect.drift_signal",
        "emitted_at": emitted_at,
        "payload": payload,
    }


def _make_reader(events: list[dict]) -> MagicMock:
    reader = MagicMock()
    reader.query.return_value = events
    return reader


WINDOW = (
    datetime.fromisoformat("2026-04-01T00:00:00+00:00"),
    datetime.fromisoformat("2026-04-30T23:59:59+00:00"),
)


# -- tests ------------------------------------------------------------------


class TestIntelligenceLayer:
    def test_analyse_no_events_returns_empty(self):
        """No events should return empty list."""
        reader = _make_reader([])
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        assert results == []

    def test_analyse_escalation_pattern_detected(self):
        """Consecutive events with increasing severity should produce pattern."""
        events = [
            _make_event("ev-1", severity=0.3, emitted_at="2026-04-01T00:00:00+00:00"),
            _make_event("ev-2", severity=0.6, emitted_at="2026-04-01T01:00:00+00:00"),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        kinds = [p.pattern_kind for p in results]
        assert "escalation_pattern" in kinds

    def test_analyse_drift_cluster_detected(self):
        """Multiple events with same dimension should produce cluster."""
        events = [
            _make_event("ev-1", dimension="action"),
            _make_event("ev-2", dimension="action"),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        kinds = [p.pattern_kind for p in results]
        assert "drift_cluster" in kinds

    def test_analyse_policy_ineffectiveness_detected(self):
        """Multiple events with same dimension should produce ineffectiveness."""
        events = [
            _make_event("ev-1", dimension="temporal"),
            _make_event("ev-2", dimension="temporal"),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        kinds = [p.pattern_kind for p in results]
        assert "policy_ineffectiveness" in kinds

    def test_analyse_trust_correlation_detected(self):
        """Multiple events with severity should produce trust correlation."""
        events = [
            _make_event("ev-1", severity=0.5),
            _make_event("ev-2", severity=0.7),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        kinds = [p.pattern_kind for p in results]
        assert "trust_correlation" in kinds

    def test_analyse_all_four_detectors_run(self):
        """Events triggering all detectors should produce 4+ patterns."""
        events = [
            _make_event("ev-1", severity=0.3, dimension="action",
                        emitted_at="2026-04-01T00:00:00+00:00"),
            _make_event("ev-2", severity=0.6, dimension="action",
                        emitted_at="2026-04-01T01:00:00+00:00"),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        # ev-1 -> ev-2: escalation (delta 0.3 > 0.2) + cluster (2x action) +
        #     policy_ineffectiveness (2x action) + trust_correlation (2 sevs)
        kinds = set(p.pattern_kind for p in results)
        assert kinds == {
            "escalation_pattern",
            "drift_cluster",
            "policy_ineffectiveness",
            "trust_correlation",
        }

    def test_analyse_scope_in_patterns(self):
        """Scope should be propagated to all patterns."""
        events = [
            _make_event("ev-1", severity=0.5),
            _make_event("ev-2", severity=0.7),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("my-scope", WINDOW)
        for p in results:
            assert p.scope == "my-scope"

    def test_custom_emit_called(self):
        """Custom emit should be called for each pattern."""
        emitted: list = []

        def fake_emit(artefact_type, payload):
            emitted.append((artefact_type, payload))

        events = [
            _make_event("ev-1", severity=0.5),
            _make_event("ev-2", severity=0.7),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader, emit=fake_emit)
        results = layer.analyse("scope-a", WINDOW)
        assert len(emitted) == len(results)
        for artefact_type, _ in emitted:
            assert artefact_type == "intelligence_pattern"

    def test_reader_query_called_with_time_range(self):
        """Reader.query should be called with the provided time_range."""
        reader = _make_reader([])
        layer = IntelligenceLayer(reader)
        layer.analyse("scope-a", WINDOW)
        reader.query.assert_called_once_with(time_range=WINDOW)

    def test_escalation_not_triggered_by_small_delta(self):
        """Small severity increase should not trigger escalation."""
        events = [
            _make_event("ev-1", severity=0.5, emitted_at="2026-04-01T00:00:00+00:00"),
            _make_event("ev-2", severity=0.55, emitted_at="2026-04-01T01:00:00+00:00"),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        kinds = [p.pattern_kind for p in results]
        assert "escalation_pattern" not in kinds

    def test_drift_cluster_single_event_no_cluster(self):
        """Single event with a dimension should NOT produce a cluster."""
        events = [
            _make_event("ev-1", dimension="action"),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        kinds = [p.pattern_kind for p in results]
        assert "drift_cluster" not in kinds

    def test_non_drift_events_ignored(self):
        """Events without severity/dimension payload should be handled."""
        events = [
            {"event_id": "ev-other", "event_type": "reflect.other", "payload": {}},
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        assert results == []

    def test_events_missing_payload_field(self):
        """Events without 'payload' key should be handled gracefully."""
        events = [
            {"event_id": "ev-nopayload", "event_type": "reflect.test"},
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        assert results == []

    def test_event_id_generation_unique(self):
        """Each pattern should have a unique pattern_id."""
        events = [
            _make_event("ev-1", severity=0.5),
            _make_event("ev-2", severity=0.8),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        ids = [p.pattern_id for p in results]
        assert len(ids) == len(set(ids))

    def test_confidence_bounds(self):
        """Confidence should not exceed 1.0."""
        events = [
            _make_event("ev-1", severity=0.5),
            _make_event("ev-2", severity=0.6),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        for p in results:
            assert 0.0 <= p.confidence <= 1.0

    def test_evidence_refs_populated(self):
        """evidence_refs should reference event IDs."""
        events = [
            _make_event("ev-001", severity=0.5),
            _make_event("ev-002", severity=0.9),
        ]
        reader = _make_reader(events)
        layer = IntelligenceLayer(reader)
        results = layer.analyse("scope-a", WINDOW)
        for p in results:
            assert len(p.evidence_refs) > 0
            # At least one ref should match an event_id
            event_ids = {e["event_id"] for e in events}
            assert any(ref in event_ids for ref in p.evidence_refs)
