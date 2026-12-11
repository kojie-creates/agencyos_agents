"""
WQ-UNI-043 — External Action Inventory: Logger

Logs external actions and emits traceability events.

Integrates with:
  - external_action_hold.py: Log actions when holds are confirmed
  - causal_trace.py: Emit EXTERNAL_ACTION_EXECUTED trace events
  - proof_emitter.py: Emit attestation events

Usage:
    logger = ExternalActionLogger(trace_emitter, proof_emitter)
    logger.log_action(
        integration_id="slack",
        action_type=ExternalActionType.NOTIFY,
        action_description="Send incident alert",
        originating_decision_id="dec_123",
        input_state={"incident_id": "INC-001"},
        output_state={"message_id": "msg_456"},
        affected_systems=["slack"],
        affected_data=["incident_alert"],
        stakeholders=["oncall"],
        trace_id="trace_789",
    )
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .external_action_schema import ExternalActionType, ExternalActionRecord
from .external_action_inventory import record_external_action

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

logger = logging.getLogger(__name__)


class ExternalActionLogger:
    """
    Logger for external actions with traceability emission.

    Emits:
      - Inventory records (append-only)
      - Causal trace events (EXTERNAL_ACTION_EXECUTED)
      - Proof emitter events (external_action_logged)
    """

    def __init__(
        self,
        trace_emitter: Optional["TraceEmitter"] = None,
        proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        """
        Initialize the logger.

        Args:
            trace_emitter: Causal trace emitter for trace events
            proof_emit_fn: Proof emitter function for attestation events
        """
        self._trace_emitter = trace_emitter
        self._proof_emit_fn = proof_emit_fn

    def log_action(
        self,
        *,
        integration_id: str,
        action_type: ExternalActionType,
        action_description: str,
        originating_decision_id: str,
        input_state: Dict[str, Any],
        output_state: Dict[str, Any],
        affected_systems: List[str],
        affected_data: List[str],
        stakeholders: List[str],
        trace_id: str,
        hold_id: Optional[str] = None,
        error: Optional[str] = None,
    ) -> ExternalActionRecord:
        """
        Log an external action with full traceability.

        Args:
            integration_id: Target external system
            action_type: Action classification
            action_description: Human-readable description
            originating_decision_id: Trace to decision
            input_state: Input that triggered action
            output_state: Result from external system
            affected_systems: Impacted systems
            affected_data: Modified data elements
            stakeholders: Affected parties
            trace_id: Correlation to causal trace
            hold_id: Optional correlation to hold
            error: Optional error message

        Returns:
            Created ExternalActionRecord
        """
        action = ExternalActionRecord(
            action_id=str(uuid.uuid4()),
            integration_id=integration_id,
            action_type=action_type,
            action_description=action_description,
            originating_decision_id=originating_decision_id,
            input_state=input_state,
            output_state=output_state,
            affected_systems=affected_systems,
            affected_data=affected_data,
            stakeholders=stakeholders,
            executed_at=datetime.now(timezone.utc).isoformat(),
            trace_id=trace_id,
            hold_id=hold_id,
            error=error,
        )

        # Append to inventory
        record_external_action(action)

        # Emit causal trace event
        self._emit_trace_event(action)

        # Emit proof attestation
        self._emit_proof_event(action)

        logger.info(
            "External action logged: %s (%s) -> %s",
            action.integration_id,
            action.action_type.value,
            action.action_description,
        )

        return action

    def _emit_trace_event(self, action: ExternalActionRecord) -> None:
        """Emit causal trace event for the action."""
        if self._trace_emitter is None:
            return

        try:
            # Import here to avoid circular dependency
            from src.protocols.runtime.diagnostics.causal_trace import VALIDITY_EVALUATION, DRIFT_DETECTED

            self._trace_emitter.emit(
                event_type="external_action_executed",
                actor="external_action_logger",
                input_state=action.input_state,
                output_state=action.output_state,
                verdict="pass" if not action.error else "error",
                cause=action.error if action.error else None,
            )
        except Exception as exc:
            logger.warning("Trace event emission failed: %s", exc)

    def _emit_proof_event(self, action: ExternalActionRecord) -> None:
        """Emit proof attestation event for the action."""
        if self._proof_emit_fn is None:
            return

        try:
            self._proof_emit_fn(
                "external_action_logged",
                {
                    "action_id": action.action_id,
                    "integration_id": action.integration_id,
                    "action_type": action.action_type.value,
                    "trace_id": action.trace_id,
                    "logged_at": action.executed_at,
                },
            )
        except Exception as exc:
            logger.warning("Proof event emission failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level helper
# ---------------------------------------------------------------------------

def create_logger(
    trace_emitter: Optional["TraceEmitter"] = None,
    proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> ExternalActionLogger:
    """Create an ExternalActionLogger with optional integrations."""
    return ExternalActionLogger(
        trace_emitter=trace_emitter,
        proof_emit_fn=proof_emit_fn,
    )
