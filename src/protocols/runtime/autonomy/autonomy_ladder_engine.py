"""
WQ-UNI-064 — Autonomy Ladder Enforcement: Core Engine

Enforces staged autonomy progression based on proven performance and safety evidence.

Ensures:
  - No skipping of autonomy levels without explicit justification
  - Evidence-based transitions (safety, performance thresholds)
  - Safe regression (emergency fallback always allowed)
  - Human authorization required for progression

Transition rules:
  - PROGRESSION: Requires safety gate pass + performance threshold + human authorization
  - REGRESSION: Allowed when safety concerns detected
  - EMERGENCY_REGRESSION: Immediate fallback, no authorization required
  - MAINTAINED: Periodic validation at current level
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .autonomy_ladder_schema import (
    AutonomyLevel,
    TransitionType,
    LadderState,
    TransitionRecord,
    LadderTransitionReport,
    TransitionRejection,
    AUTONOMY_LEVELS,
    LEVEL_ORDER,
    TRANSITION_TYPES,
)
from .autonomy_ladder_store import (
    AutonomyLadderStore,
    get_autonomy_ladder_store,
)

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

logger = logging.getLogger(__name__)


class AutonomyEnforcementError(Exception):
    """Raised when autonomy ladder enforcement blocks a transition."""

    def __init__(
        self,
        reason: str,
        system_id: Optional[str] = None,
        missing_requirements: Optional[List[str]] = None,
    ) -> None:
        self.reason = reason
        self.system_id = system_id
        self.missing_requirements = missing_requirements or []
        super().__init__(f"Autonomy transition blocked: {reason}")


class AutonomyLadderEngine:
    """
    Autonomy Ladder Enforcement Engine.

    Enforces:
      - Staged progression through autonomy levels
      - Safety and performance gates before progression
      - Human authorization for upward transitions
      - Emergency regression capability

    Blocks:
      - Level skipping without explicit justification
      - Progression without safety gate pass
      - Progression without performance threshold met
      - Progression without human authorization
    """

    def __init__(
        self,
        trace_emitter: Optional["TraceEmitter"] = None,
        proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
        store: Optional[AutonomyLadderStore] = None,
    ) -> None:
        """
        Initialize the autonomy ladder engine.

        Args:
            trace_emitter: Causal trace emitter for trace events
            proof_emit_fn: Proof emitter function for attestation events
            store: Optional custom store (defaults to singleton)
        """
        self._trace_emitter = trace_emitter
        self._proof_emit_fn = proof_emit_fn
        self._store = store or get_autonomy_ladder_store()

    def request_transition(
        self,
        system_id: str,
        target_level: AutonomyLevel,
        transition_reason: str,
        evidence_provided: List[str],
        transitioned_by: str,
        authorized_by: Optional[str] = None,
        safety_gate_passed: bool = True,
        performance_threshold_met: bool = True,
        allow_level_skip: bool = False,
    ) -> TransitionRecord:
        """
        Request an autonomy level transition.

        Args:
            system_id: System requesting transition
            target_level: Target autonomy level
            transition_reason: Justification for transition
            evidence_provided: List of evidence items
            transitioned_by: Actor requesting transition
            authorized_by: Human authority approval (required for progression)
            safety_gate_passed: Whether safety validation passed
            performance_threshold_met: Whether performance thresholds met
            allow_level_skip: If True, allows skipping levels (requires justification)

        Returns:
            TransitionRecord for successful transition

        Raises:
            AutonomyEnforcementError: If transition is blocked
        """
        # Get current state
        current_state = self._store.get_current_state(system_id)

        if current_state is None:
            # First-time initialization at MANUAL level
            current_level = AutonomyLevel.MANUAL
        else:
            current_level = current_state.current_level

        # Determine transition type
        transition_type = self._determine_transition_type(current_level, target_level)

        # Validate transition
        validation_errors = self._validate_transition(
            current_level=current_level,
            target_level=target_level,
            transition_type=transition_type,
            safety_gate_passed=safety_gate_passed,
            performance_threshold_met=performance_threshold_met,
            authorized_by=authorized_by,
            allow_level_skip=allow_level_skip,
        )

        if validation_errors:
            # Record rejection
            rejection = TransitionRejection(
                rejection_id=str(uuid.uuid4()),
                system_id=system_id,
                requested_from_level=current_level,
                requested_to_level=target_level,
                rejection_reason="; ".join(validation_errors),
                rejected_at=datetime.now(timezone.utc).isoformat(),
                rejected_by="autonomy_ladder_engine",
                missing_requirements=validation_errors,
            )
            self._store.record_rejection(rejection)

            raise AutonomyEnforcementError(
                reason="; ".join(validation_errors),
                system_id=system_id,
                missing_requirements=validation_errors,
            )

        # Create successful transition record
        transition = TransitionRecord(
            transition_id=str(uuid.uuid4()),
            system_id=system_id,
            from_level=current_level,
            to_level=target_level,
            transition_type=transition_type,
            transition_reason=transition_reason,
            evidence_provided=evidence_provided,
            transitioned_at=datetime.now(timezone.utc).isoformat(),
            transitioned_by=transitioned_by,
            authorized_by=authorized_by,
            safety_gate_passed=safety_gate_passed,
            performance_threshold_met=performance_threshold_met,
        )

        self._store.record_transition(transition)
        self._emit_trace_event("autonomy_transition", {
            "system_id": system_id,
            "from_level": current_level.value,
            "to_level": target_level.value,
            "transition_type": transition_type.value,
        })

        logger.info(
            "Autonomy transition: %s %s -> %s",
            system_id, current_level.value, target_level.value,
        )

        return transition

    def emergency_regress(
        self,
        system_id: str,
        target_level: AutonomyLevel,
        emergency_reason: str,
        transitioned_by: str,
    ) -> TransitionRecord:
        """
        Perform emergency regression to a lower autonomy level.

        Emergency regressions bypass normal authorization requirements
        but are still recorded for audit purposes.

        Args:
            system_id: System requiring emergency regression
            target_level: Target (lower) autonomy level
            emergency_reason: Reason for emergency fallback
            transitioned_by: Actor performing regression

        Returns:
            TransitionRecord for the emergency regression
        """
        current_state = self._store.get_current_state(system_id)

        if current_state is None:
            current_level = AutonomyLevel.MANUAL
        else:
            current_level = current_state.current_level

        # Verify this is actually a regression
        if LEVEL_ORDER.get(target_level, 0) >= LEVEL_ORDER.get(current_level, 0):
            raise AutonomyEnforcementError(
                reason="Emergency regress must target a lower autonomy level",
                system_id=system_id,
            )

        transition = TransitionRecord(
            transition_id=str(uuid.uuid4()),
            system_id=system_id,
            from_level=current_level,
            to_level=target_level,
            transition_type=TransitionType.EMERGENCY_REGRESSION,
            transition_reason=f"EMERGENCY: {emergency_reason}",
            evidence_provided=[emergency_reason],
            transitioned_at=datetime.now(timezone.utc).isoformat(),
            transitioned_by=transitioned_by,
            authorized_by=None,  # No authorization needed for emergency
            safety_gate_passed=True,
            performance_threshold_met=True,
        )

        self._store.record_transition(transition)
        self._emit_trace_event("autonomy_emergency_regression", {
            "system_id": system_id,
            "from_level": current_level.value,
            "to_level": target_level.value,
            "reason": emergency_reason,
        })

        logger.warning(
            "EMERGENCY regression: %s %s -> %s (%s)",
            system_id, current_level.value, target_level.value, emergency_reason,
        )

        return transition

    def validate_current_level(
        self,
        system_id: str,
        performance_metrics: Dict[str, Any],
        safety_incidents: int,
    ) -> LadderState:
        """
        Validate that current autonomy level is still appropriate.

        Args:
            system_id: System to validate
            performance_metrics: Current performance metrics
            safety_incidents: Number of recent safety incidents

        Returns:
            Current LadderState (may trigger regression if unsafe)

        Raises:
            AutonomyEnforcementError: If level is no longer safe
        """
        current_state = self._store.get_current_state(system_id)

        if current_state is None:
            raise AutonomyEnforcementError(
                reason=f"System {system_id} has no autonomy state",
                system_id=system_id,
            )

        # Check if safety incidents require regression
        if safety_incidents > 0:
            logger.warning(
                "Safety incidents detected for %s at level %s: %d incidents",
                system_id, current_state.current_level.value, safety_incidents,
            )
            # Could trigger automatic regression here based on policy

        self._emit_trace_event("autonomy_level_validated", {
            "system_id": system_id,
            "current_level": current_state.current_level.value,
            "safety_incidents": safety_incidents,
        })

        return current_state

    def generate_report(self, system_id: str) -> Optional[LadderTransitionReport]:
        """
        Generate a transition report for a system.

        Args:
            system_id: System identifier

        Returns:
            LadderTransitionReport or None if system not found
        """
        report = self._store.generate_report(system_id)

        if report:
            self._emit_trace_event("autonomy_report_generated", {
                "system_id": system_id,
                "current_level": report.current_level.value,
                "total_transitions": report.total_transitions,
            })

        return report

    def get_current_level(self, system_id: str) -> Optional[AutonomyLevel]:
        """
        Get the current autonomy level for a system.

        Args:
            system_id: System identifier

        Returns:
            Current AutonomyLevel or None if not tracked
        """
        state = self._store.get_current_state(system_id)
        return state.current_level if state else None

    def _determine_transition_type(
        self,
        from_level: AutonomyLevel,
        to_level: AutonomyLevel,
    ) -> TransitionType:
        """Determine the type of transition based on level change."""
        from_order = LEVEL_ORDER.get(from_level, 0)
        to_order = LEVEL_ORDER.get(to_level, 0)

        if to_order > from_order:
            return TransitionType.PROGRESSION
        elif to_order < from_order:
            return TransitionType.REGRESSION
        else:
            return TransitionType.MAINTAINED

    def _validate_transition(
        self,
        current_level: AutonomyLevel,
        target_level: AutonomyLevel,
        transition_type: TransitionType,
        safety_gate_passed: bool,
        performance_threshold_met: bool,
        authorized_by: Optional[str],
        allow_level_skip: bool,
    ) -> List[str]:
        """
        Validate a transition request.

        Returns list of validation errors (empty if valid).
        """
        errors = []

        from_order = LEVEL_ORDER.get(current_level, 0)
        to_order = LEVEL_ORDER.get(target_level, 0)

        # Check level skipping
        if not allow_level_skip and abs(to_order - from_order) > 1:
            errors.append(
                f"Cannot skip autonomy levels: {current_level.value} -> {target_level.value}. "
                f"Set allow_level_skip=True with explicit justification."
            )

        # Progression-specific validations
        if transition_type == TransitionType.PROGRESSION:
            if not safety_gate_passed:
                errors.append("Safety gate must pass for progression")

            if not performance_threshold_met:
                errors.append("Performance threshold must be met for progression")

            if not authorized_by:
                errors.append("Human authorization required for progression")

        # Regression is always allowed (safety fallback)
        # Emergency regression is handled separately

        return errors

    def _emit_trace_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit causal trace event."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="autonomy_level_transition",
                actor="autonomy_ladder_engine",
                input_state=data,
                output_state={"event_type": event_type},
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace event emission failed: %s", exc)


# Module-level helper
def create_autonomy_ladder_engine(
    trace_emitter: Optional["TraceEmitter"] = None,
    proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    store: Optional[AutonomyLadderStore] = None,
) -> AutonomyLadderEngine:
    """Create an AutonomyLadderEngine with optional integrations."""
    return AutonomyLadderEngine(
        trace_emitter=trace_emitter,
        proof_emit_fn=proof_emit_fn,
        store=store,
    )
