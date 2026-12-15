# WQ-UNI-142
"""
Gate Transition Orchestration Engine — OBEXGATE.

Maintains the gate chain state machine, consumes gate verdicts from all gate
engines, and drives session stage transitions.

Design: team/handoffs/WQ-UNI-142_architect_design.md

Admissibility rules enforced:
  1. Sequencing authority: determines gate order and transition eligibility.
  2. Verdict-gated transitions: no transition unless prerequisite gate verdict admitted=true.
  3. Event-driven: publishes transition events for downstream systems.
  4. Stall-aware: detects and reports stalled transitions.
  5. Audit-complete: every transition attempt (succeed or fail) is logged.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

# ---------------------------------------------------------------------------
# Gate chain definition
# ---------------------------------------------------------------------------

# Gate chain as ordered list of (from_stage, to_stage, required_gate)
GATE_CHAIN = [
    ("DRAFT", "GATE_1_ADMISSION", "gate_1_admission"),
    ("GATE_1_ADMISSION", "GATE_2_HANDOVER_CERT", "gate_2_handover"),
    ("GATE_2_HANDOVER_CERT", "GATE_3_TRAINING", "gate_3_training"),
    ("GATE_3_TRAINING", "GATE_4_INTAKE_EXPECTATION", "gate_4_intake_expectation"),
    ("GATE_4_INTAKE_EXPECTATION", "IN_PROGRESS", "gate_4_intake_expectation"),
]

_STAGE_TO_REQUIRED_GATE: dict[str, str] = {
    "GATE_1_ADMISSION": "gate_1_admission",
    "GATE_2_HANDOVER_CERT": "gate_2_handover",
    "GATE_3_TRAINING": "gate_3_training",
    "GATE_4_INTAKE_EXPECTATION": "gate_4_intake_expectation",
    "IN_PROGRESS": "gate_4_intake_expectation",  # same gate as prior stage
}

_POLICY_PATH = "runtime/compliance/policy/gate_chain_definition.md"


# ---------------------------------------------------------------------------
# Protocols
# ---------------------------------------------------------------------------

class EventEmitterProtocol(Protocol):
    """Protocol for event emission."""

    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        ...


class DefaultEventEmitter:
    """Default event emitter — logs to stdout."""

    def emit(self, event_name: str, payload: dict[str, Any]) -> None:
        import sys
        print(f"[gate_transition_event] {event_name}: {payload}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class VerdictLogEntry:
    """
    A gate verdict received for a session.

    Fields:
        gate:         Gate identifier (e.g., "gate_1_admission").
        verdict_id:   Stable identifier of the verdict.
        admitted:     True if gate passed, False if not.
        produced_at:  ISO8601 UTC timestamp of verdict production.
    """
    gate: str
    verdict_id: str
    admitted: bool
    produced_at: str


@dataclass(frozen=True)
class TransitionState:
    """
    Current transition state for a session.

    Fields:
        session_id:       Session this state belongs to.
        current_stage:     Current stage name.
        pending_gates:     List of gates awaiting verdict.
        stalled_reason:    None if not stalled, else reason string.
    """
    session_id: str
    current_stage: str = "DRAFT"
    pending_gates: list[str] = field(default_factory=list)
    stalled_reason: str | None = None


@dataclass(frozen=True)
class TransitionRecord:
    """
    Record of an attempted or completed stage transition.

    Fields:
        transition_id:     Stable unique identifier.
        wq_id:            Work queue item identifier.
        session_id:       Session being transitioned.
        from_stage:       Stage before transition.
        to_stage:         Stage after transition.
        verdict_snapshot:  Gate verdicts used in this transition.
        transitioned_at:  ISO8601 UTC timestamp.
        transitioned_by:  Producer identifier.
    """
    transition_id: str
    wq_id: str
    session_id: str
    from_stage: str
    to_stage: str
    verdict_snapshot: list[VerdictLogEntry]
    transitioned_at: str
    transitioned_by: str


@dataclass(frozen=True)
class StallRecord:
    """
    Record of a detected stall condition.

    Fields:
        stall_id:      Stable unique identifier.
        session_id:    Session that stalled.
        gate_id:       Gate that produced the stall.
        stalled_since: ISO8601 UTC timestamp when stall was first detected.
        blocker:       Human-readable block description.
        reported_at:   ISO8601 UTC timestamp of stall report.
    """
    stall_id: str
    session_id: str
    gate_id: str
    stalled_since: str
    blocker: str
    reported_at: str


# ---------------------------------------------------------------------------
# Gate Transition Engine
# ---------------------------------------------------------------------------

class GateTransitionEngine:
    """
    Gate chain sequencing authority.

    Maintains verdict logs and transition state per session, evaluates gate
    readiness, and drives stage transitions based on gate verdicts.

    Parameters
    ----------
    event_emitter:
        EventEmitterProtocol instance. Defaults to DefaultEventEmitter.
    gate_chain:
        List of (from_stage, to_stage, required_gate) tuples defining the
        gate chain order. Defaults to the standard OBEXGATE chain.
    """

    def __init__(
        self,
        event_emitter: EventEmitterProtocol | None = None,
        gate_chain: list[tuple[str, str, str]] | None = None,
    ) -> None:
        self._emitter = event_emitter or DefaultEventEmitter()
        self._gate_chain = gate_chain or GATE_CHAIN
        # Per-session verdict log: session_id -> list of VerdictLogEntry
        self._verdict_logs: dict[str, list[VerdictLogEntry]] = {}
        # Per-session transition state: session_id -> TransitionState
        self._transition_states: dict[str, TransitionState] = {}
        # Stall records: session_id -> StallRecord
        self._stall_records: dict[str, StallRecord] = {}

    # ------------------------------------------------------------------
    # Verdict consumption
    # ------------------------------------------------------------------

    def register_verdict(self, session_id: str, verdict: Any) -> None:
        """
        Register a gate verdict for a session.

        Called by gate engines (WQ-UNI-141, 145, 151, 155, 169) when verdicts
        are produced.

        Parameters
        ----------
        session_id:
            The session this verdict applies to.
        verdict:
            Any object with attributes: gate, verdict_id, admitted, produced_at.
        """
        if session_id not in self._verdict_logs:
            self._verdict_logs[session_id] = []
        entry = VerdictLogEntry(
            gate=verdict.gate,
            verdict_id=verdict.verdict_id,
            admitted=verdict.admitted,
            produced_at=verdict.produced_at,
        )
        self._verdict_logs[session_id].append(entry)

    def get_verdict_log(self, session_id: str) -> list[VerdictLogEntry]:
        """Return all verdicts registered for a session."""
        return list(self._verdict_logs.get(session_id, []))

    def get_verdict_for_gate(self, session_id: str, gate: str) -> VerdictLogEntry | None:
        """Return the most recent verdict for a specific gate, or None."""
        verdicts = self._verdict_logs.get(session_id, [])
        matching = [v for v in verdicts if v.gate == gate]
        if not matching:
            return None
        return matching[-1]  # most recent

    # ------------------------------------------------------------------
    # State access
    # ------------------------------------------------------------------

    def get_current_stage(self, session_id: str) -> str:
        """Return the current stage for a session, defaulting to DRAFT."""
        state = self._transition_states.get(session_id)
        if state is None:
            return "DRAFT"
        return state.current_stage

    def get_state(self, session_id: str) -> TransitionState:
        """Return the full transition state for a session."""
        if session_id not in self._transition_states:
            self._transition_states[session_id] = TransitionState(session_id=session_id)
        return self._transition_states[session_id]

    # ------------------------------------------------------------------
    # Transition evaluation
    # ------------------------------------------------------------------

    def _get_required_gate(self, to_stage: str) -> str | None:
        """Return the gate that must be admitted for a given stage transition."""
        for from_stage, stage, required_gate in self._gate_chain:
            if stage == to_stage:
                return required_gate
        return None

    def _get_transition_pair(self, to_stage: str) -> tuple[str, str] | None:
        """Return (from_stage, to_stage) for a target stage, or None."""
        for from_stage, stage, required_gate in self._gate_chain:
            if stage == to_stage:
                return (from_stage, to_stage)
        return None

    def attempt_transition(
        self,
        session_id: str,
        target_stage: str,
    ) -> TransitionRecord | None:
        """
        Attempt to advance a session to target_stage.

        Evaluates whether all prerequisite gate verdicts are admitted.
        If yes: produces a TransitionRecord and advances the session stage.
        If no: emits gate_stall_detected and returns None.

        Parameters
        ----------
        session_id:
            The session to transition.
        target_stage:
            The stage to advance to (e.g., "GATE_1_ADMISSION").

        Returns
        -------
        TransitionRecord if transition succeeded, None if blocked or no verdict.
        """
        now = datetime.now(timezone.utc).isoformat()
        transition_id = str(uuid.uuid4())

        # Get current state
        if session_id not in self._transition_states:
            self._transition_states[session_id] = TransitionState(session_id=session_id)
        state = self._transition_states[session_id]

        # Determine prerequisite gate
        required_gate = self._get_required_gate(target_stage)
        if required_gate is None:
            return None  # Unknown target stage

        # Get the verdict for the required gate
        verdict = self.get_verdict_for_gate(session_id=session_id, gate=required_gate)

        # Emit gate_transition_attempted
        self._emit_event("gate_transition_attempted", {
            "session_id": session_id,
            "from_stage": state.current_stage,
            "to_stage": target_stage,
            "required_gate": required_gate,
            "verdict": {
                "gate": verdict.gate if verdict else None,
                "admitted": verdict.admitted if verdict else None,
            } if verdict else None,
        })

        if verdict is None:
            # No verdict yet — cannot transition
            return None

        if not verdict.admitted:
            # Verdict present but not admitted — stall
            self._emit_event("gate_stall_detected", {
                "session_id": session_id,
                "gate_id": required_gate,
                "verdict_id": verdict.verdict_id,
                "blocker": f"Gate {required_gate} produced admitted=False verdict",
                "stalled_since": now,
            })
            return None

        # All prerequisites met — transition
        pair = self._get_transition_pair(target_stage)
        if pair is None:
            return None

        from_stage, to_stage = pair

        # Verify current_stage matches from_stage
        if state.current_stage != from_stage:
            # Not at the expected stage — cannot transition
            return None

        # Build verdict snapshot
        all_verdicts = self.get_verdict_log(session_id=session_id)
        verdict_snapshot = list(all_verdicts)

        record = TransitionRecord(
            transition_id=transition_id,
            wq_id="WQ-UNI-142",
            session_id=session_id,
            from_stage=from_stage,
            to_stage=to_stage,
            verdict_snapshot=verdict_snapshot,
            transitioned_at=now,
            transitioned_by="engine:gate_transition_orchestration",
        )

        # Advance state
        self._transition_states[session_id] = TransitionState(
            session_id=session_id,
            current_stage=to_stage,
            pending_gates=[],
            stalled_reason=None,
        )

        # Emit gate_transition_completed
        self._emit_event("gate_transition_completed", {
            "transition_id": transition_id,
            "session_id": session_id,
            "from_stage": from_stage,
            "to_stage": to_stage,
            "transitioned_at": now,
        })

        return record

    def detect_stall(
        self,
        session_id: str,
        gate_id: str,
    ) -> StallRecord | None:
        """
        Detect whether a session is stalled at a gate.

        A stall occurs when a gate verdict exists (admitted=True) but the
        session has not transitioned within the expected window.

        Parameters
        ----------
        session_id:
            The session to check.
        gate_id:
            The gate to check for stall.

        Returns
        -------
        StallRecord if stall detected, None otherwise.
        """
        verdict = self.get_verdict_for_gate(session_id=session_id, gate=gate_id)
        if verdict is None:
            return None  # No verdict → not stalled

        if not verdict.admitted:
            return None  # Verdict rejected → correctly blocked, not stalled

        # Find which target stage requires this gate
        target_stage_for_gate: str | None = None
        for from_stage, to_stage, required_gate in self._gate_chain:
            if required_gate == gate_id:
                target_stage_for_gate = to_stage
                break

        if target_stage_for_gate is None:
            return None  # No stage requires this gate

        # Check if session has already reached that stage
        current = self.get_current_stage(session_id=session_id)
        if current != target_stage_for_gate and current != self._get_from_stage(target_stage_for_gate):
            # Session has moved past the gate or hasn't reached the pre-gate stage yet
            return None

        # Stall detected: verdict admitted but session hasn't transitioned
        now = datetime.now(timezone.utc).isoformat()
        stall = StallRecord(
            stall_id=str(uuid.uuid4()),
            session_id=session_id,
            gate_id=gate_id,
            stalled_since=verdict.produced_at,
            blocker=f"Gate {gate_id} admitted=True but session not transitioned",
            reported_at=now,
        )
        self._stall_records[session_id] = stall

        self._emit_event("gate_stall_detected", {
            "stall_id": stall.stall_id,
            "session_id": session_id,
            "gate_id": gate_id,
            "verdict_id": verdict.verdict_id,
            "stalled_since": stall.stalled_since,
            "blocker": stall.blocker,
            "reported_at": stall.reported_at,
        })

        return stall

    def _get_from_stage(self, to_stage: str) -> str | None:
        """Return the stage that precedes to_stage in the gate chain."""
        for from_stage, stage, _ in self._gate_chain:
            if stage == to_stage:
                return from_stage
        return None

    def get_stall_record(self, session_id: str) -> StallRecord | None:
        """Return the stall record for a session, if any."""
        return self._stall_records.get(session_id)

    # ------------------------------------------------------------------
    # Event emission
    # ------------------------------------------------------------------

    def _emit_event(self, event_name: str, payload: dict[str, Any]) -> None:
        """Emit an event to the event bus."""
        self._emitter.emit(event_name, payload)


class GateTransitionError(RuntimeError):
    """Raised for unexpected failures within GateTransitionEngine."""
