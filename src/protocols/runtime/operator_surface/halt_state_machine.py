"""
runtime/operator_surface/halt_state_machine.py -- WQ-UNI-208

EU AI Act Article 14 Human Oversight Surface — Fail-Closed Halt State Machine.

Authority: WQ-UNI-208 engineering handoff packet (2026-04-16)

Invariant: halt cannot be auto-cleared by time or inactivity. The only way
to exit halted state is an explicit ResumeAction with the correct token.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict

from src.protocols.runtime.operator_surface.exceptions import (
    AlreadyHaltedError,
    InvalidResumeTokenError,
    NotHaltedError,
    SystemHaltedError,
)
from src.protocols.runtime.operator_surface.schemas import (
    HaltAction,
    HaltResult,
    ResumeAction,
    ResumeResult,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


class HaltStateMachine:
    """
    Fail-closed halt state machine.

    State:
      - NOT_HALTED: normal execution
      - HALTED: execution blocked; only ResumeAction accepted

    Invariant: halt cannot be auto-cleared. Only ResumeAction exits HALTED.

    Parameters
    ----------
    event_log:
        ImmutableEventLog instance for emitting Art-14 halt/resume events.
    region:
        WQ-UNI-204 region binding (e.g. "EU").
    jurisdiction:
        WQ-UNI-204 jurisdiction binding (e.g. "EU").
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        region: str,
        jurisdiction: str,
    ) -> None:
        self._state: dict[str, str] = {}   # trace_id -> "halted" | "not_halted"
        self._resume_tokens: dict[str, str] = {}  # trace_id -> resume_token
        self._event_log = event_log
        self._region = region
        self._jurisdiction = jurisdiction

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def enter_halted(self, action: HaltAction, resume_token: str) -> HaltResult:
        """
        Transition the given trace_id into halted state.

        Raises AlreadyHaltedError if the trace_id is already halted.
        Emits an art14_halt event to ImmutableEventLog.
        """
        if self._state.get(action.trace_id) == "halted":
            raise AlreadyHaltedError(
                f"trace_id {action.trace_id!r} is already in halted state"
            )

        self._state[action.trace_id] = "halted"
        self._resume_tokens[action.trace_id] = resume_token

        halted_at = action.temporal_context

        # Emit art14_halt event to ImmutableEventLog
        self._event_log.append_event(
            trace_id=action.trace_id,
            turn_number=action.turn_number,
            sequence=action.sequence,
            event_type="art14_halt",
            payload={
                "halt_id": action.action_id,
                "operator_role": action.operator_role,
                "halt_scope": action.halt_scope,
                "justification": action.justification,
                "consequence_owner": action.consequence_owner,
                "halted_at": halted_at,
                "resume_token": resume_token,
                "art14_binding": "EU_AI_ACT_ART14",
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return HaltResult(
            halt_id=action.action_id,
            halted_by=action.operator_role,
            halt_scope=action.halt_scope,
            halted_at=halted_at,
            resume_token=resume_token,
            art14_binding="EU_AI_ACT_ART14",
        )

    def can_proceed(self, trace_id: str) -> bool:
        """
        Returns False if trace_id is in halted state.

        This method must be called at the entry point of every operator action
        (interpret, override, halt, handover). If it returns False, the action
        is rejected with SystemHaltedError before any other processing.
        """
        return self._state.get(trace_id) != "halted"

    def execute_resume(self, action: ResumeAction) -> ResumeResult:
        """
        Execute a resume action, exiting the halted state for the given trace_id.

        Raises NotHaltedError if the trace_id is not in halted state.
        Raises InvalidResumeTokenError if the token does not match.

        Emits an art14_resume event to ImmutableEventLog.
        """
        if self._state.get(action.trace_id) != "halted":
            raise NotHaltedError(
                f"trace_id {action.trace_id!r} is not in halted state"
            )

        stored_token = self._resume_tokens.get(action.trace_id)
        if stored_token != action.resume_token:
            raise InvalidResumeTokenError(
                f"resume_token does not match for trace_id {action.trace_id!r}"
            )

        self._state[action.trace_id] = "not_halted"
        # Do NOT delete resume_token — it remains valid for audit

        resumed_at = action.temporal_context

        # Emit art14_resume event to ImmutableEventLog
        self._event_log.append_event(
            trace_id=action.trace_id,
            turn_number=0,
            sequence=0,
            event_type="art14_resume",
            payload={
                "resume_id": action.action_id,
                "operator_role": action.operator_role,
                "halt_id": action.trace_id,  # trace_id is the halt context identifier
                "consequence_owner": action.consequence_owner,
                "resumed_at": resumed_at,
                "art14_binding": "EU_AI_ACT_ART14",
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

        return ResumeResult(
            resume_id=action.action_id,
            resumed_by=action.operator_role,
            resumed_at=resumed_at,
            art14_binding="EU_AI_ACT_ART14",
        )

    # ------------------------------------------------------------------
    # Query API
    # ------------------------------------------------------------------

    def is_halted(self, trace_id: str) -> bool:
        """Returns True if the given trace_id is in halted state."""
        return self._state.get(trace_id) == "halted"
