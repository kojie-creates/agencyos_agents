"""
Tests for WQ-262 — Decision Replay & Reproducibility.

Uses in-process stubs for the event log and version store so no
disk I/O or real runtime state is required.
"""
from __future__ import annotations

import pytest
from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.replay import ReplayEngine, ReplayResult, ReplayNotFound, ReplayBlocker


# ---------------------------------------------------------------------------
# Minimal stubs
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _StubRecord:
    trace_id: str
    turn_number: int
    sequence: int
    timestamp: str
    event_type: str
    actor: str
    input_state: dict
    output_state: dict
    verdict: str
    cause: Optional[str]
    rule_version_id: Optional[str] = None


@dataclass(frozen=True)
class _StubVersionEntry:
    rule_id: str
    version: str


class _StubEventLog:
    """In-memory event log stub keyed by trace_id."""

    def __init__(self, records: list[_StubRecord]) -> None:
        self._records = records

    def get_trace_events(self, trace_id: str) -> list[_StubRecord]:
        return [r for r in self._records if r.trace_id == trace_id]


class _StubVersionStore:
    """In-memory version store stub."""

    def __init__(self, entries: list[_StubVersionEntry]) -> None:
        self._entries = entries

    def get_history(self, rule_id: str) -> list[_StubVersionEntry]:
        return [e for e in self._entries if e.rule_id == rule_id]


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

_TRACE_ID_PASS = "trace_1_1"
_TRACE_ID_DIVERGE = "trace_2_1"
_RULE_VERSION_ID = "GOV-R001:1.0.0"

_RECORD_PASS = _StubRecord(
    trace_id=_TRACE_ID_PASS,
    turn_number=1,
    sequence=1,
    timestamp="2026-04-12T00:00:00+00:00",
    event_type="rule_evaluation",
    actor="rule_engine",
    input_state={"consent_given": True},
    output_state={"verdict": "pass"},
    verdict="pass",
    cause=None,
    rule_version_id=_RULE_VERSION_ID,
)

_RECORD_DIVERGE = _StubRecord(
    trace_id=_TRACE_ID_DIVERGE,
    turn_number=2,
    sequence=1,
    timestamp="2026-04-12T00:01:00+00:00",
    event_type="rule_evaluation",
    actor="rule_engine",
    input_state={"consent_given": False},
    # output_state deliberately returns "pass" to simulate a divergence
    # (original verdict was "block" but re-evaluation returns "pass")
    output_state={"verdict": "pass"},
    verdict="block",
    cause="consent_missing",
    rule_version_id=_RULE_VERSION_ID,
)

_RECORD_NO_VERSION = _StubRecord(
    trace_id="trace_3_1",
    turn_number=3,
    sequence=1,
    timestamp="2026-04-12T00:02:00+00:00",
    event_type="rule_evaluation",
    actor="rule_engine",
    input_state={},
    output_state={},
    verdict="pass",
    cause=None,
    rule_version_id=None,
)

_VERSION_ENTRY = _StubVersionEntry(rule_id="GOV-R001", version="1.0.0")


def _make_engine(records: list[_StubRecord]) -> ReplayEngine:
    log = _StubEventLog(records)
    store = _StubVersionStore([_VERSION_ENTRY])
    return ReplayEngine(event_log=log, version_store=store)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestReplayConsistent:
    def test_returns_replay_result(self):
        engine = _make_engine([_RECORD_PASS])
        result = engine.replay(_TRACE_ID_PASS)
        assert isinstance(result, ReplayResult)

    def test_trace_id_preserved(self):
        engine = _make_engine([_RECORD_PASS])
        result = engine.replay(_TRACE_ID_PASS)
        assert result.trace_id == _TRACE_ID_PASS

    def test_original_outcome_preserved(self):
        engine = _make_engine([_RECORD_PASS])
        result = engine.replay(_TRACE_ID_PASS)
        assert result.original_outcome == "pass"

    def test_replayed_outcome_pass(self):
        engine = _make_engine([_RECORD_PASS])
        result = engine.replay(_TRACE_ID_PASS)
        # output_state['verdict'] == 'pass'
        assert result.replayed_outcome == "pass"

    def test_is_consistent_true(self):
        engine = _make_engine([_RECORD_PASS])
        result = engine.replay(_TRACE_ID_PASS)
        assert result.is_consistent is True

    def test_rule_version_id_set(self):
        engine = _make_engine([_RECORD_PASS])
        result = engine.replay(_TRACE_ID_PASS)
        assert result.rule_version_id == _RULE_VERSION_ID

    def test_replayed_at_is_iso_string(self):
        engine = _make_engine([_RECORD_PASS])
        result = engine.replay(_TRACE_ID_PASS)
        # Should parse without error
        from datetime import datetime
        datetime.fromisoformat(result.replayed_at)


class TestReplayDivergence:
    def test_detects_divergence(self):
        engine = _make_engine([_RECORD_DIVERGE])
        result = engine.replay(_TRACE_ID_DIVERGE)
        assert result.is_consistent is False

    def test_original_outcome_block(self):
        engine = _make_engine([_RECORD_DIVERGE])
        result = engine.replay(_TRACE_ID_DIVERGE)
        assert result.original_outcome == "block"

    def test_replayed_outcome_pass(self):
        engine = _make_engine([_RECORD_DIVERGE])
        result = engine.replay(_TRACE_ID_DIVERGE)
        # output_state['verdict'] == 'pass' triggers divergence
        assert result.replayed_outcome == "pass"


class TestReplayNotFound:
    def test_raises_on_unknown_trace_id(self):
        engine = _make_engine([_RECORD_PASS])
        with pytest.raises(ReplayNotFound):
            engine.replay("trace_999_1")

    def test_error_message_contains_trace_id(self):
        engine = _make_engine([_RECORD_PASS])
        with pytest.raises(ReplayNotFound, match="trace_999_1"):
            engine.replay("trace_999_1")


class TestReplayBlocker:
    def test_raises_when_rule_version_id_is_none(self):
        engine = _make_engine([_RECORD_NO_VERSION])
        with pytest.raises(ReplayBlocker):
            engine.replay("trace_3_1")

    def test_error_message_contains_trace_id(self):
        engine = _make_engine([_RECORD_NO_VERSION])
        with pytest.raises(ReplayBlocker, match="trace_3_1"):
            engine.replay("trace_3_1")
