"""
Orchestrator recovery state machine — WQ-199.

Deterministic recovery contract for agent-layer failures.
Schema authority: context/governance/orchestrator_recovery_contract.md
Upstream: runtime/diagnostics/causal_trace.py (WQ-198)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .causal_trace import (
    TraceEvent,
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
)


# ---------------------------------------------------------------------------
# Section 1 — Recovery states
# ---------------------------------------------------------------------------


class RecoveryState(Enum):
    detect = "detect"
    classify = "classify"
    retry_same_path = "retry_same_path"
    reroute = "reroute"
    degrade = "degrade"
    stop_with_reason = "stop_with_reason"


# ---------------------------------------------------------------------------
# Recovery result record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RecoveryResult:
    terminal_state: RecoveryState
    cause: str
    action_detail: str
    retry_count: int


# ---------------------------------------------------------------------------
# Section 2 — Recovery rules (closed, deterministic)
# ---------------------------------------------------------------------------

_RECOVERY_RULES: dict[str, RecoveryState] = {
    ROUTING_MISS: RecoveryState.stop_with_reason,  # §2.9 default (no fallback detection here)
    GATE_REJECTION: RecoveryState.stop_with_reason,  # §2.5
    MISSING_OWNER: RecoveryState.stop_with_reason,  # §2.1
    INVALID_HANDOFF_PACKET: RecoveryState.stop_with_reason,  # §2.2
    VERIFIER_FAILURE: RecoveryState.degrade,  # §2.3
    TOOL_EXECUTION_FAILURE: RecoveryState.retry_same_path,  # §2.7 first attempt
    OUTCOME_BOUNDARY_FAILURE: RecoveryState.stop_with_reason,  # §2.8
    DISPATCH_CHOKE: RecoveryState.stop_with_reason,  # §2.6
    ATTESTATION_FAILURE: RecoveryState.stop_with_reason,  # §2.6
    UCL_CONTROL_VIOLATION: RecoveryState.stop_with_reason,  # §2.10 UCL enforcement gate
}


# ---------------------------------------------------------------------------
# State machine entry point
# ---------------------------------------------------------------------------


def recover(trace_event: TraceEvent, retry_count: int = 0) -> RecoveryResult:
    """Run the recovery state machine for a non-pass trace event.

    detect -> classify -> terminal state.

    Rules:
    - Cause label looked up in _RECOVERY_RULES.
    - Unknown cause -> stop_with_reason.
    - retry_same_path with retry_count >= 1 -> stop_with_reason (§2.7).
    """
    cause = trace_event.cause or "unknown"

    # detect -> classify
    terminal = _RECOVERY_RULES.get(cause, RecoveryState.stop_with_reason)

    # §2.7 retry constraint: max 1 retry per tool per turn
    if terminal == RecoveryState.retry_same_path and retry_count >= 1:
        terminal = RecoveryState.stop_with_reason

    action_detail = (
        f"cause={cause} event_type={trace_event.event_type} "
        f"trace_id={trace_event.trace_id} terminal={terminal.value}"
    )

    return RecoveryResult(
        terminal_state=terminal,
        cause=cause,
        action_detail=action_detail,
        retry_count=retry_count,
    )
