# coding: utf-8
# WQ-UNI-3125
"""JesterLoop x Art25Bridge wiring tests."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

from src.protocols.runtime.reflect.agent_registry import AgentRegistry
from src.protocols.runtime.reflect.jester_loop import JesterLoop
from src.protocols.runtime.reflect.models import DriftSignal


def _sig(dim="action", severity=0.5):
    return DriftSignal(
        agent_id="a-1",
        dimension=dim,
        severity=severity,
        divergence=0.5,
        baseline={},
        observed={},
        evidence_refs=[],
        detected_at=datetime.now(timezone.utc),
    )


def _registry(ids):
    r = AgentRegistry()
    r.bulk_register(ids)
    return r


def test_default_no_bridge_behavior_unchanged():
    detector = MagicMock()
    detector.detect_all.return_value = [_sig(severity=0.2)]
    loop = JesterLoop(detector, registry=_registry(["a-1"]), interval_seconds=999)
    # Just exercise one cycle synchronously.
    loop._cycle()
    detector.detect_all.assert_called_once()


def test_bridge_consume_called_per_signal():
    detector = MagicMock()
    detector.detect_all.return_value = [
        _sig("action", 0.3),
        _sig("target", 0.4),
        _sig("temporal", 0.5),
    ]
    bridge = MagicMock()
    loop = JesterLoop(
        detector,
        registry=_registry(["a-1"]),
        interval_seconds=999,
        art25_bridge=bridge,
        system_id="sys-001",
    )
    loop._cycle()
    assert bridge.consume.call_count == 3
    # First positional arg is the signal; kwargs carry sys_id + agent_id
    for call in bridge.consume.call_args_list:
        args, kwargs = call
        # consume(sig, sys_id, agent_id) positional form
        assert args[1] == "sys-001"
        assert args[2] == "a-1"


def test_bridge_default_system_id_is_agent_id():
    detector = MagicMock()
    detector.detect_all.return_value = [_sig("action", 0.3)]
    bridge = MagicMock()
    loop = JesterLoop(
        detector,
        registry=_registry(["a-1"]),
        interval_seconds=999,
        art25_bridge=bridge,
        # no system_id -> defaults to agent_id
    )
    loop._cycle()
    args, _ = bridge.consume.call_args
    assert args[1] == "a-1"
    assert args[2] == "a-1"


def test_bridge_consume_raise_continues_loop():
    detector = MagicMock()
    detector.detect_all.return_value = [
        _sig("action", 0.3),
        _sig("target", 0.4),
    ]
    bridge = MagicMock()
    bridge.consume.side_effect = [RuntimeError("boom"), None]
    loop = JesterLoop(
        detector,
        registry=_registry(["a-1"]),
        interval_seconds=999,
        art25_bridge=bridge,
        system_id="sys-001",
    )
    # Should not raise
    loop._cycle()
    assert bridge.consume.call_count == 2


def test_bridge_not_called_when_no_signals():
    detector = MagicMock()
    detector.detect_all.return_value = []
    bridge = MagicMock()
    loop = JesterLoop(
        detector,
        registry=_registry(["a-1"]),
        interval_seconds=999,
        art25_bridge=bridge,
        system_id="sys-001",
    )
    loop._cycle()
    bridge.consume.assert_not_called()
