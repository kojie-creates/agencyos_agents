"""
Causal trace emitter — WQ-198.

In-memory, per-turn trace layer for agent-layer transitions.
Schema authority: context/governance/causal_trace_schema.md
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

# ---------------------------------------------------------------------------
# Section 2 — Failure cause labels (closed taxonomy)
# ---------------------------------------------------------------------------
ROUTING_MISS = "routing_miss"
GATE_REJECTION = "gate_rejection"
MISSING_OWNER = "missing_owner"
INVALID_HANDOFF_PACKET = "invalid_handoff_packet"
VERIFIER_FAILURE = "verifier_failure"
TOOL_EXECUTION_FAILURE = "tool_execution_failure"
OUTCOME_BOUNDARY_FAILURE = "outcome_boundary_failure"
DISPATCH_CHOKE = "dispatch_choke"
ATTESTATION_FAILURE = "attestation_failure"
UCL_CONTROL_VIOLATION = "ucl_control_violation"
RTK_CONTROL_ALERT = "rtk_control_alert"
VALIDITY_EVALUATION = "validity_evaluation"
DRIFT_DETECTED = "drift_detected"

FAILURE_CAUSES = frozenset(
    {
        ROUTING_MISS,
        GATE_REJECTION,
        MISSING_OWNER,
        INVALID_HANDOFF_PACKET,
        VERIFIER_FAILURE,
        TOOL_EXECUTION_FAILURE,
        OUTCOME_BOUNDARY_FAILURE,
        DISPATCH_CHOKE,
        ATTESTATION_FAILURE,
        UCL_CONTROL_VIOLATION,
    }
)

# ---------------------------------------------------------------------------
# Section 1.2 — Event type constants
# ---------------------------------------------------------------------------
INGRESS_EVENT = "ingress_event"
ROUTING_DECISION = "routing_decision"
GATE_EVALUATION = "gate_evaluation"
OWNERSHIP_STATE = "ownership_state"
HANDOFF_PACKET_MUTATION = "handoff_packet_mutation"
EXECUTION_ATTEMPT = "execution_attempt"
VERIFIER_RESULT = "verifier_result"
OUTCOME_BOUNDARY_VERDICT = "outcome_boundary_verdict"
RECOVERY_ACTION = "recovery_action"
RULE_EVALUATION = "rule_evaluation"
RULE_DECISION = "rule_decision"
RTK_CROSS_FRAMEWORK_VIOLATION = "rtk_cross_framework_violation"
RTK_CONTROL_ALERT = "rtk_control_alert"
INTEGRITY_VALIDATION = "integrity_validation"
ADMISSIBILITY_CHECK = "admissibility_check"

EVENT_TYPES = frozenset(
    {
        INGRESS_EVENT,
        ROUTING_DECISION,
        GATE_EVALUATION,
        OWNERSHIP_STATE,
        HANDOFF_PACKET_MUTATION,
        EXECUTION_ATTEMPT,
        VERIFIER_RESULT,
        OUTCOME_BOUNDARY_VERDICT,
        RECOVERY_ACTION,
        RULE_EVALUATION,
        RULE_DECISION,
        RTK_CROSS_FRAMEWORK_VIOLATION,
        RTK_CONTROL_ALERT,
        INTEGRITY_VALIDATION,
        ADMISSIBILITY_CHECK,
    }
)


class UnregisteredEventTypeError(ValueError):
    """Raised when TraceEmitter.emit() receives an event_type not in EVENT_TYPES.

    UCL-019: EVENT_TYPES is the authoritative closed registry of governed action
    types. Any event_type not present in that frozenset must be rejected at emit
    time. Register a new constant in EVENT_TYPES before dispatching.
    """

# ---------------------------------------------------------------------------
# Section 1.3 — Turn registry for cross-turn trace retrieval
# ---------------------------------------------------------------------------
_turn_registry: dict[int, list[TraceEvent]] = {}

# ---------------------------------------------------------------------------
# Section 1.1 — TraceEvent record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TraceEvent:
    trace_id: str
    turn_number: int
    sequence: int
    timestamp: str
    event_type: str
    actor: str
    input_state: dict
    output_state: dict
    verdict: str
    cause: str | None
    rule_version_id: Optional[str] = None


# ---------------------------------------------------------------------------
# TraceEmitter — append-only, in-memory, per-turn
# ---------------------------------------------------------------------------


class TraceEmitter:
    """Collects trace events for a single turn. Reset between turns."""

    def __init__(self) -> None:
        self._events: list[TraceEvent] = []
        self._sequence: int = 0

    def emit(
        self,
        event_type: str,
        actor: str,
        input_state: dict,
        output_state: dict,
        verdict: str,
        cause: str | None = None,
        turn_number: int = 0,
        rule_version_id: Optional[str] = None,
    ) -> TraceEvent:
        # UCL-019: EVENT_TYPES is the closed registry gate. Unknown types are
        # rejected fail-closed before any sequence number is allocated.
        if event_type not in EVENT_TYPES:
            raise UnregisteredEventTypeError(
                f"Unknown event_type {event_type!r}. "
                f"Register it in EVENT_TYPES before dispatching. "
                f"Registered types: {sorted(EVENT_TYPES)}"
            )
        self._sequence += 1
        event = TraceEvent(
            trace_id=f"trace_{turn_number}_{self._sequence}",
            turn_number=turn_number,
            sequence=self._sequence,
            timestamp=datetime.now(timezone.utc).isoformat(),
            event_type=event_type,
            actor=actor,
            input_state=dict(input_state),
            output_state=dict(output_state),
            verdict=verdict,
            cause=cause,
            rule_version_id=rule_version_id,
        )
        self._events.append(event)
        return event

    def get_trace(self) -> list[TraceEvent]:
        return list(self._events)

    def get_first_failure(self) -> TraceEvent | None:
        for event in self._events:
            if event.verdict != "pass":
                return event
        return None

    def reset(self) -> None:
        # Persist current turn's trace to the module-level registry before clearing
        if self._events:
            turn_num = self._events[0].turn_number
            _turn_registry[turn_num] = list(self._events)
            # WQ-241: also append to the persistent causal_trace.jsonl log
            try:
                from src.protocols.runtime.state.causal_trace_log import append_trace_events
                append_trace_events([ev.__dict__ for ev in self._events])
            except Exception:
                # Fire-and-forget — trace availability is observability, not enforcement
                pass
        self._events.clear()
        self._sequence = 0


def get_trace_for_turn(turn_number: int) -> list[TraceEvent]:
    """Retrieve all trace events for a given turn number."""
    return list(_turn_registry.get(turn_number, []))
