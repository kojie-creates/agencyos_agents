"""WQ-UNI-3124 — JesterLoop ↔ AgentRegistry integration tests."""

from __future__ import annotations

import threading
import warnings
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.reflect.agent_registry import AgentRegistry
from src.protocols.runtime.reflect.jester_loop import JesterLoop
from src.protocols.runtime.reflect.models import DriftSignal


def _make_drift(severity: float = 0.5, dimension: str = "action") -> DriftSignal:
    return DriftSignal(
        agent_id="x",
        dimension=dimension,
        severity=severity,
        baseline={},
        observed={},
        divergence=0.3,
        evidence_refs=[],
        detected_at=datetime.now(timezone.utc),
    )


class TestSnapshotOnTick:
    def test_cycle_uses_registry_snapshot(self):
        registry = AgentRegistry()
        registry.register("a")
        registry.register("b")
        detector = MagicMock()
        detector.detect_all.return_value = []
        loop = JesterLoop(detector, registry=registry, interval_seconds=0.01)
        loop._cycle()
        assert detector.detect_all.call_count == 2

    def test_empty_registry_no_detector_call(self):
        registry = AgentRegistry()
        detector = MagicMock()
        loop = JesterLoop(detector, registry=registry, interval_seconds=0.01)
        loop._cycle()
        detector.detect_all.assert_not_called()

    def test_registration_between_cycles_takes_effect(self):
        registry = AgentRegistry()
        detector = MagicMock()
        detector.detect_all.return_value = []
        loop = JesterLoop(detector, registry=registry, interval_seconds=0.01)

        loop._cycle()
        assert detector.detect_all.call_count == 0

        registry.register("agent-new")
        loop._cycle()
        assert detector.detect_all.call_count == 1
        called_agents = [c.args[0] for c in detector.detect_all.call_args_list]
        assert "agent-new" in called_agents

    def test_registration_during_tick_does_not_appear_in_current_tick(self):
        registry = AgentRegistry()
        registry.register("a")

        seen_during_tick: list[tuple[str, ...]] = []

        def fake_detect_all(agent_id, window):
            # Mid-iteration mutation: must NOT affect current tick.
            registry.register("mid-tick-late")
            seen_during_tick.append(registry.snapshot())
            return []

        detector = MagicMock()
        detector.detect_all.side_effect = fake_detect_all
        loop = JesterLoop(detector, registry=registry, interval_seconds=0.01)
        loop._cycle()
        # Only one detector call on this tick — for "a" only.
        assert detector.detect_all.call_count == 1
        # Next tick will see the late registration.
        loop._cycle()
        called_agents = sorted(c.args[0] for c in detector.detect_all.call_args_list)
        assert "mid-tick-late" in called_agents

    def test_deregister_mid_tick_completes_in_flight_then_drops(self):
        registry = AgentRegistry()
        registry.register("a")
        registry.register("b")

        emitted: list = []

        def fake_emit(name, payload):
            emitted.append((name, payload))

        def fake_detect_all(agent_id, window):
            # While processing 'a', deregister 'a'. The current tick must still
            # complete detection for 'a' (audit completeness).
            if agent_id == "a":
                registry.unregister("a")
            return [_make_drift(severity=1.0), _make_drift(severity=1.0)]

        detector = MagicMock()
        detector.detect_all.side_effect = fake_detect_all
        loop = JesterLoop(
            detector,
            registry=registry,
            interval_seconds=0.01,
            emit=fake_emit,
        )
        # Tick 1: snapshot was {a, b}; both detected, both emit.
        loop._cycle()
        agents_emitted = [p["agent_id"] for _, p in emitted]
        assert "a" in agents_emitted
        assert "b" in agents_emitted
        assert detector.detect_all.call_count == 2

        # Tick 2: snapshot only contains 'b'; 'a' is gone.
        emitted.clear()
        detector.detect_all.reset_mock()
        # Override to simple stub
        detector.detect_all.side_effect = None
        detector.detect_all.return_value = []
        loop._cycle()
        called_agents = [c.args[0] for c in detector.detect_all.call_args_list]
        assert called_agents == ["b"]


class TestLegacyAgentIdsKwarg:
    def test_agent_ids_kwarg_emits_deprecation_warning(self):
        detector = MagicMock()
        detector.detect_all.return_value = []
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            loop = JesterLoop(
                detector,
                agent_ids=["legacy-1", "legacy-2"],
                interval_seconds=0.01,
            )
        assert any(issubclass(w.category, DeprecationWarning) for w in caught)
        # Legacy IDs flowed into an internal registry.
        assert set(loop._registry.snapshot()) == {"legacy-1", "legacy-2"}
        loop._cycle()
        assert detector.detect_all.call_count == 2

    def test_both_registry_and_agent_ids_warns_registry_wins(self):
        registry = AgentRegistry()
        registry.register("real")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            loop = JesterLoop(
                MagicMock(),
                registry=registry,
                agent_ids=["legacy-ignored"],
                interval_seconds=0.01,
            )
        assert any(issubclass(w.category, DeprecationWarning) for w in caught)
        assert set(loop._registry.snapshot()) == {"real"}

    def test_no_agents_no_warning(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            loop = JesterLoop(MagicMock(), interval_seconds=0.01)
        assert not any(
            issubclass(w.category, DeprecationWarning) for w in caught
        )
        assert len(loop._registry) == 0
