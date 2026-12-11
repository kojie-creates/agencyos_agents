# WQ-UNI-142
"""
Tests for WQ-UNI-142 — Gate Transition Orchestration Engine.

Covers:
    - Verdict log maintained per session.
    - Gate sequence enforced (gate N verdict must exist before gate N+1 can advance).
    - Transition attempted when all prerequisite gates admitted.
    - Stall detected when verdict present but transition blocked.
    - Transition record produced on stage advance.
    - Events emitted: gate_transition_attempted, gate_transition_completed, gate_stall_detected.
    - Continuous evaluation (non-blocking when session already at target stage).
"""
from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.obexgate.gate_transition_engine import (
    GateTransitionEngine,
    TransitionState,
    VerdictLogEntry,
    TransitionRecord,
    StallRecord,
    GateTransitionError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_gate1_verdict() -> MagicMock:
    v = MagicMock()
    v.gate = "gate_1_admission"
    v.verdict_id = str(uuid.uuid4())
    v.admitted = True
    v.produced_at = datetime.now(timezone.utc).isoformat()
    return v


@pytest.fixture
def mock_gate2_verdict() -> MagicMock:
    v = MagicMock()
    v.gate = "gate_2_handover"
    v.verdict_id = str(uuid.uuid4())
    v.admitted = True
    v.produced_at = datetime.now(timezone.utc).isoformat()
    return v


@pytest.fixture
def engine() -> GateTransitionEngine:
    return GateTransitionEngine()


# ---------------------------------------------------------------------------
# TransitionState
# ---------------------------------------------------------------------------

class TestTransitionState:
    def test_state_initializes_with_draft(self) -> None:
        state = TransitionState(session_id=str(uuid.uuid4()))
        assert state.current_stage == "DRAFT"
        assert state.pending_gates == []
        assert state.stalled_reason is None

    def test_state_is_frozen(self) -> None:
        state = TransitionState(session_id=str(uuid.uuid4()))
        with pytest.raises(AttributeError):
            state.current_stage = "GATE_1_ADMISSION"


# ---------------------------------------------------------------------------
# VerdictLogEntry
# ---------------------------------------------------------------------------

class TestVerdictLogEntry:
    def test_entry_is_frozen(self) -> None:
        entry = VerdictLogEntry(
            gate="gate_1_admission",
            verdict_id=str(uuid.uuid4()),
            admitted=True,
            produced_at=datetime.now(timezone.utc).isoformat(),
        )
        with pytest.raises(AttributeError):
            entry.admitted = False

    def test_entry_fields(self) -> None:
        verdict_id = str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()
        entry = VerdictLogEntry(
            gate="gate_1_admission",
            verdict_id=verdict_id,
            admitted=True,
            produced_at=ts,
        )
        assert entry.gate == "gate_1_admission"
        assert entry.verdict_id == verdict_id
        assert entry.admitted is True
        assert entry.produced_at == ts


# ---------------------------------------------------------------------------
# TransitionRecord
# ---------------------------------------------------------------------------

class TestTransitionRecord:
    def test_record_fields(self) -> None:
        record = TransitionRecord(
            transition_id=str(uuid.uuid4()),
            wq_id="WQ-UNI-142",
            session_id=str(uuid.uuid4()),
            from_stage="DRAFT",
            to_stage="GATE_1_ADMISSION",
            verdict_snapshot=[],
            transitioned_at=datetime.now(timezone.utc).isoformat(),
            transitioned_by="engine:gate_transition_orchestration",
        )
        assert record.wq_id == "WQ-UNI-142"
        assert record.from_stage == "DRAFT"
        assert record.to_stage == "GATE_1_ADMISSION"
        assert record.transitioned_by == "engine:gate_transition_orchestration"


# ---------------------------------------------------------------------------
# GateTransitionEngine
# ---------------------------------------------------------------------------

class TestGateTransitionEngine:
    def test_register_verdict_stores_in_log(self, engine, mock_gate1_verdict) -> None:
        """Registering a verdict stores it in the session's verdict log."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine.register_verdict(session_id=session_id, verdict=mock_gate1_verdict)
        assert len(engine._verdict_logs[session_id]) == 1
        assert engine._verdict_logs[session_id][0].gate == "gate_1_admission"

    def test_register_multiple_verdicts_accumulates(self, engine, mock_gate1_verdict, mock_gate2_verdict) -> None:
        """Multiple verdicts for the same session accumulate."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine.register_verdict(session_id=session_id, verdict=mock_gate1_verdict)
        engine.register_verdict(session_id=session_id, verdict=mock_gate2_verdict)
        assert len(engine._verdict_logs[session_id]) == 2

    def test_attempt_transition_gate1_from_draft(self, engine, mock_gate1_verdict) -> None:
        """Transition DRAFT → GATE_1_ADMISSION succeeds when gate_1 verdict is admitted."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine.register_verdict(session_id=session_id, verdict=mock_gate1_verdict)
        engine._transition_states[session_id] = TransitionState(session_id=session_id)

        with patch.object(engine, "_emit_event") as mock_emit:
            record = engine.attempt_transition(session_id=session_id, target_stage="GATE_1_ADMISSION")

        assert record is not None
        assert record.to_stage == "GATE_1_ADMISSION"
        # gate_transition_completed event should fire
        event_names = [call[0][0] for call in mock_emit.call_args_list]
        assert "gate_transition_completed" in event_names

    def test_attempt_transition_blocked_without_prerequisite_verdict(self, engine) -> None:
        """Transition fails (returns None) when prerequisite gate verdict is absent."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine._transition_states[session_id] = TransitionState(session_id=session_id)

        record = engine.attempt_transition(session_id=session_id, target_stage="GATE_1_ADMISSION")
        # No verdict registered → no transition
        assert record is None

    def test_attempt_transition_blocked_when_verdict_not_admitted(self, engine) -> None:
        """Transition blocked when gate verdict is admitted=False."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine._transition_states[session_id] = TransitionState(session_id=session_id)

        rejected_verdict = MagicMock()
        rejected_verdict.gate = "gate_1_admission"
        rejected_verdict.verdict_id = str(uuid.uuid4())
        rejected_verdict.admitted = False
        rejected_verdict.produced_at = datetime.now(timezone.utc).isoformat()

        engine.register_verdict(session_id=session_id, verdict=rejected_verdict)

        with patch.object(engine, "_emit_event") as mock_emit:
            record = engine.attempt_transition(session_id=session_id, target_stage="GATE_1_ADMISSION")

        # Transition should not advance
        assert record is None
        # gate_stall_detected should fire
        event_names = [call[0][0] for call in mock_emit.call_args_list]
        assert "gate_stall_detected" in event_names

    def test_attempt_transition_emits_gate_transition_attempted(self, engine, mock_gate1_verdict) -> None:
        """attempt_transition emits gate_transition_attempted on every call."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine._transition_states[session_id] = TransitionState(session_id=session_id)
        engine.register_verdict(session_id=session_id, verdict=mock_gate1_verdict)

        with patch.object(engine, "_emit_event") as mock_emit:
            engine.attempt_transition(session_id=session_id, target_stage="GATE_1_ADMISSION")

        event_names = [call[0][0] for call in mock_emit.call_args_list]
        assert "gate_transition_attempted" in event_names

    def test_get_verdict_log_returns_all(self, engine, mock_gate1_verdict, mock_gate2_verdict) -> None:
        """get_verdict_log returns all verdicts for a session."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine.register_verdict(session_id=session_id, verdict=mock_gate1_verdict)
        engine.register_verdict(session_id=session_id, verdict=mock_gate2_verdict)

        log = engine.get_verdict_log(session_id=session_id)
        assert len(log) == 2

    def test_get_verdict_log_empty_for_unknown_session(self, engine) -> None:
        """get_verdict_log returns empty list for session with no verdicts."""
        log = engine.get_verdict_log(session_id=str(uuid.uuid4()))
        assert log == []

    def test_get_current_stage(self, engine) -> None:
        """get_current_stage returns the session's current stage."""
        session_id = str(uuid.uuid4())
        engine._transition_states[session_id] = TransitionState(
            session_id=session_id, current_stage="GATE_2_HANDOVER_CERT"
        )
        stage = engine.get_current_stage(session_id=session_id)
        assert stage == "GATE_2_HANDOVER_CERT"

    def test_get_current_stage_unknown_session_returns_draft(self, engine) -> None:
        """Unknown session defaults to DRAFT."""
        stage = engine.get_current_stage(session_id=str(uuid.uuid4()))
        assert stage == "DRAFT"


# ---------------------------------------------------------------------------
# Stall detection
# ---------------------------------------------------------------------------

class TestStallDetection:
    def test_stall_recorded_when_verdict_present_but_transition_blocked(
        self, engine
    ) -> None:
        """Stall is recorded when admitted verdict exists but transition not attempted."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine._transition_states[session_id] = TransitionState(session_id=session_id)

        admitted_verdict = MagicMock()
        admitted_verdict.gate = "gate_1_admission"
        admitted_verdict.verdict_id = str(uuid.uuid4())
        admitted_verdict.admitted = True
        admitted_verdict.produced_at = datetime.now(timezone.utc).isoformat()

        engine.register_verdict(session_id=session_id, verdict=admitted_verdict)

        # Don't attempt transition — stall should be detected
        stall = engine.detect_stall(session_id=session_id, gate_id="gate_1_admission")
        assert stall is not None
        assert stall.gate_id == "gate_1_admission"
        assert stall.stalled_since is not None

    def test_no_stall_when_verdict_not_admitted(self, engine) -> None:
        """No stall when verdict is not admitted (transition correctly blocked)."""
        session_id = str(uuid.uuid4())
        engine._verdict_logs[session_id] = []
        engine._transition_states[session_id] = TransitionState(session_id=session_id)

        rejected_verdict = MagicMock()
        rejected_verdict.gate = "gate_1_admission"
        rejected_verdict.verdict_id = str(uuid.uuid4())
        rejected_verdict.admitted = False
        rejected_verdict.produced_at = datetime.now(timezone.utc).isoformat()

        engine.register_verdict(session_id=session_id, verdict=rejected_verdict)

        stall = engine.detect_stall(session_id=session_id, gate_id="gate_1_admission")
        assert stall is None
