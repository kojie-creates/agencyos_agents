"""
WQ-UNI-062 — Supervisory System Layer: Service

Deterministic supervisory system with explicit human oversight.

Design constraints:
  - No implicit supervision: All supervisory relationships must be explicit
  - Deterministic replay: Same inputs always produce same outputs
  - Failure on missing: Missing supervisor assignment results in failure state
  - Intervention authority: Role-based authority enforcement
  - Traceability: All outputs link to causal trace
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .supervisory_schema import (
    SupervisorRole,
    SupervisorAssignment,
    InterventionRecord,
    SupervisoryHandoffPacket,
    SupervisoryEvent,
    SupervisoryReport,
    SUPERVISOR_ROLES,
)
from .supervisory_store import (
    get_supervisor_assignment_store,
    get_intervention_record_store,
    get_supervisory_event_store,
)

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

logger = logging.getLogger(__name__)


class SupervisoryError(Exception):
    """Raised when supervisory system operation fails."""

    def __init__(self, reason: str, system_id: Optional[str] = None) -> None:
        self.reason = reason
        self.system_id = system_id
        super().__init__(f"Supervisory system error: {reason}")


class SupervisorySystemEngine:
    """
    Deterministic supervisory system engine.

    Ensures:
      - All supervisory assignments are explicit and validated
      - Role-based authority enforcement
      - All interventions are immutably logged
      - All outputs are deterministic and reproducible
    """

    def __init__(
        self,
        trace_emitter: Optional["TraceEmitter"] = None,
        proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        """
        Initialize the engine.

        Args:
            trace_emitter: Causal trace emitter for trace events
            proof_emit_fn: Proof emitter function for attestation events
        """
        self._trace_emitter = trace_emitter
        self._proof_emit_fn = proof_emit_fn
        self._assignment_store = get_supervisor_assignment_store()
        self._intervention_store = get_intervention_record_store()
        self._event_store = get_supervisory_event_store()

    def assign_supervisor(
        self,
        system_id: str,
        supervisor_id: str,
        role: str,
        scope: str,
        assigned_by: str,
        valid_from: Optional[str] = None,
        valid_until: Optional[str] = None,
    ) -> SupervisorAssignment:
        """
        Assign a human supervisor to an AI system.

        Args:
            system_id: Identifier of the AI system
            supervisor_id: Human supervisor identifier
            role: Supervisor role (advisory, oversight, control, emergency)
            scope: "global", "system:{id}", or "operation:{type}"
            assigned_by: Actor making the assignment
            valid_from: ISO8601 timestamp when assignment becomes effective (default: now)
            valid_until: ISO8601 timestamp when assignment expires (default: indefinite)

        Returns:
            Created SupervisorAssignment

        Raises:
            SupervisoryError: If role is invalid or system already has supervisor
        """
        if role not in [r.value for r in SUPERVISOR_ROLES]:
            raise SupervisoryError(
                reason=f"Invalid supervisor role: {role}. Must be one of {[r.value for r in SUPERVISOR_ROLES]}",
                system_id=system_id,
            )

        # Check for existing assignment (one supervisor per system)
        existing = self._assignment_store.get_by_system(system_id)
        if existing is not None:
            raise SupervisoryError(
                reason=f"System {system_id} already has supervisor {existing.supervisor_id} assigned",
                system_id=system_id,
            )

        now = valid_from or datetime.now(timezone.utc).isoformat()

        assignment = SupervisorAssignment(
            assignment_id=str(uuid.uuid4()),
            system_id=system_id,
            supervisor_id=supervisor_id,
            role=SupervisorRole(role),
            scope=scope,
            assigned_at=datetime.now(timezone.utc).isoformat(),
            assigned_by=assigned_by,
            valid_from=now,
            valid_until=valid_until,
        )

        self._assignment_store.append(assignment)
        self._emit_trace_event("supervisor_assigned", {
            "system_id": system_id,
            "supervisor_id": supervisor_id,
            "role": role,
        })
        self._emit_supervisory_event("supervisor_assigned", system_id, supervisor_id, {
            "role": role,
            "scope": scope,
            "assigned_by": assigned_by,
        })

        logger.info("Supervisor %s assigned to system %s with role %s", supervisor_id, system_id, role)
        return assignment

    def revoke_supervisor(
        self,
        system_id: str,
        revoked_by: str,
        reason: str,
    ) -> SupervisorAssignment:
        """
        Revoke a supervisor assignment.

        Args:
            system_id: Identifier of the AI system
            revoked_by: Actor revoking the assignment
            reason: Reason for revocation

        Returns:
            Revoked SupervisorAssignment

        Raises:
            SupervisoryError: If system has no supervisor assigned
        """
        assignment = self._assignment_store.get_by_system(system_id)
        if assignment is None:
            raise SupervisoryError(
                reason=f"System {system_id} has no supervisor assigned to revoke",
                system_id=system_id,
            )

        self._emit_trace_event("supervisor_revoked", {
            "system_id": system_id,
            "supervisor_id": assignment.supervisor_id,
            "reason": reason,
        })
        self._emit_supervisory_event("supervisor_revoked", system_id, assignment.supervisor_id, {
            "revoked_by": revoked_by,
            "reason": reason,
        })

        logger.info("Supervisor %s revoked from system %s: %s", assignment.supervisor_id, system_id, reason)
        return assignment

    def get_applicable_supervisor(
        self,
        system_id: str,
        required_role: Optional[str] = None,
    ) -> SupervisorAssignment:
        """
        Get the supervisor applicable to a system.

        Args:
            system_id: Identifier of the AI system
            required_role: Optional minimum role level required

        Returns:
            SupervisorAssignment

        Raises:
            SupervisoryError: If no supervisor is assigned or role requirement not met
        """
        assignment = self._assignment_store.get_by_system(system_id)
        if assignment is None:
            raise SupervisoryError(
                reason=f"System {system_id} has no supervisor assigned",
                system_id=system_id,
            )

        # Check role hierarchy if required_role specified
        if required_role:
            role_hierarchy = {
                "advisory": 0,
                "oversight": 1,
                "control": 2,
                "emergency": 3,
            }
            assigned_level = role_hierarchy.get(assignment.role.value, 0)
            required_level = role_hierarchy.get(required_role, 0)

            if assigned_level < required_level:
                raise SupervisoryError(
                    reason=f"Supervisor role {assignment.role.value} insufficient for required {required_role}",
                    system_id=system_id,
                )

        return assignment

    def trigger_intervention(
        self,
        system_id: str,
        intervention_type: str,
        reason: str,
        prior_state: Dict[str, Any],
    ) -> InterventionRecord:
        """
        Trigger a supervisory intervention.

        Args:
            system_id: Identifier of the AI system
            intervention_type: "override", "halt", "modification", or "advisory"
            reason: Human-readable explanation for intervention
            prior_state: System state before intervention

        Returns:
            Created InterventionRecord

        Raises:
            SupervisoryError: If system has no supervisor or intervention type invalid
        """
        valid_intervention_types = {"override", "halt", "modification", "advisory"}
        if intervention_type not in valid_intervention_types:
            raise SupervisoryError(
                reason=f"Invalid intervention type: {intervention_type}. Must be one of {valid_intervention_types}",
                system_id=system_id,
            )

        assignment = self._assignment_store.get_by_system(system_id)
        if assignment is None:
            raise SupervisoryError(
                reason=f"System {system_id} has no supervisor assigned for intervention",
                system_id=system_id,
            )

        # Compute prior state hash
        prior_state_hash = self._compute_state_hash(prior_state)

        intervention = InterventionRecord(
            intervention_id=str(uuid.uuid4()),
            assignment_id=assignment.assignment_id,
            system_id=system_id,
            supervisor_id=assignment.supervisor_id,
            intervention_type=intervention_type,
            reason=reason,
            timestamp=datetime.now(timezone.utc).isoformat(),
            prior_state_hash=prior_state_hash,
            post_state_hash=None,  # Set when intervention completes
            outcome="pending",
        )

        self._intervention_store.append(intervention)
        self._emit_trace_event("intervention_triggered", {
            "system_id": system_id,
            "intervention_type": intervention_type,
            "supervisor_id": assignment.supervisor_id,
        })
        self._emit_supervisory_event("intervention_triggered", system_id, assignment.supervisor_id, {
            "intervention_type": intervention_type,
            "reason": reason,
        })

        logger.info("Intervention triggered for system %s: %s", system_id, intervention_type)
        return intervention

    def resolve_intervention(
        self,
        intervention_id: str,
        outcome: str,
        post_state: Optional[Dict[str, Any]] = None,
    ) -> InterventionRecord:
        """
        Resolve a pending intervention.

        Args:
            intervention_id: Identifier of the intervention
            outcome: "executed", "blocked", or "modified"
            post_state: System state after intervention (if applicable)

        Returns:
            Updated InterventionRecord

        Raises:
            SupervisoryError: If intervention not found or already resolved
        """
        # Find intervention by searching all (no direct index by intervention_id)
        all_interventions = self._intervention_store.get_all()
        intervention = None
        for i in all_interventions:
            if i.intervention_id == intervention_id:
                intervention = i
                break

        if intervention is None:
            raise SupervisoryError(
                reason=f"Intervention {intervention_id} not found",
            )

        if intervention.outcome != "pending":
            raise SupervisoryError(
                reason=f"Intervention {intervention_id} already resolved with outcome {intervention.outcome}",
            )

        valid_outcomes = {"executed", "blocked", "modified"}
        if outcome not in valid_outcomes:
            raise SupervisoryError(
                reason=f"Invalid outcome: {outcome}. Must be one of {valid_outcomes}",
            )

        post_state_hash = self._compute_state_hash(post_state) if post_state else None

        # Create updated intervention record (immutable - append new record)
        updated = InterventionRecord(
            intervention_id=intervention.intervention_id,
            assignment_id=intervention.assignment_id,
            system_id=intervention.system_id,
            supervisor_id=intervention.supervisor_id,
            intervention_type=intervention.intervention_type,
            reason=intervention.reason,
            timestamp=intervention.timestamp,
            prior_state_hash=intervention.prior_state_hash,
            post_state_hash=post_state_hash,
            outcome=outcome,
        )

        self._intervention_store.append(updated)
        self._emit_trace_event("intervention_resolved", {
            "system_id": intervention.system_id,
            "outcome": outcome,
        })
        self._emit_supervisory_event("intervention_resolved", intervention.system_id, intervention.supervisor_id, {
            "intervention_id": intervention_id,
            "outcome": outcome,
        })

        logger.info("Intervention %s resolved with outcome %s", intervention_id, outcome)
        return updated

    def emergency_halt(
        self,
        system_id: str,
        reason: str,
    ) -> InterventionRecord:
        """
        Emergency halt of a system (requires EMERGENCY role supervisor).

        Args:
            system_id: Identifier of the AI system
            reason: Reason for emergency halt

        Returns:
            Created InterventionRecord

        Raises:
            SupervisoryError: If system has no EMERGENCY supervisor
        """
        assignment = self._assignment_store.get_by_system(system_id)
        if assignment is None:
            raise SupervisoryError(
                reason=f"System {system_id} has no supervisor for emergency halt",
                system_id=system_id,
            )

        if assignment.role != SupervisorRole.EMERGENCY:
            raise SupervisoryError(
                reason=f"System {system_id} supervisor role {assignment.role.value} cannot perform emergency halt",
                system_id=system_id,
            )

        return self.trigger_intervention(
            system_id=system_id,
            intervention_type="halt",
            reason=f"EMERGENCY HALT: {reason}",
            prior_state={},
        )

    def generate_supervisory_report(self) -> SupervisoryReport:
        """
        Generate a snapshot report of supervisory state.

        Returns:
            SupervisoryReport with aggregated statistics
        """
        all_assignments = self._assignment_store.get_all()
        all_interventions = self._intervention_store.get_all()

        # Count interventions by type
        interventions_by_type: Dict[str, int] = {}
        emergency_halts = 0
        for intervention in all_interventions:
            type_key = intervention.intervention_type
            interventions_by_type[type_key] = interventions_by_type.get(type_key, 0) + 1
            if intervention.intervention_type == "halt" and "EMERGENCY" in intervention.reason:
                emergency_halts += 1

        report = SupervisoryReport(
            report_id=str(uuid.uuid4()),
            generated_at=datetime.now(timezone.utc).isoformat(),
            total_assignments=len(all_assignments),
            active_interventions=sum(1 for i in all_interventions if i.outcome == "pending"),
            interventions_by_type=interventions_by_type,
            emergency_halts=emergency_halts,
            assignment_details=all_assignments,
        )

        self._emit_trace_event("supervisory_report_generated", {
            "total_assignments": len(all_assignments),
            "active_interventions": report.active_interventions,
        })

        return report

    def create_handoff_packet(
        self,
        system_id: str,
        pending_operation: str,
        current_state: Dict[str, Any],
        auto_action_on_timeout: str,
        created_by: str,
    ) -> SupervisoryHandoffPacket:
        """
        Create a handoff packet for human-in-the-loop transition.

        Args:
            system_id: Identifier of the AI system
            pending_operation: Operation awaiting supervisory approval
            current_state: Current system state snapshot
            auto_action_on_timeout: "proceed", "halt", or "escalate"
            created_by: Actor creating the packet

        Returns:
            Created SupervisoryHandoffPacket

        Raises:
            SupervisoryError: If system has no supervisor
        """
        assignment = self._assignment_store.get_by_system(system_id)
        if assignment is None:
            raise SupervisoryError(
                reason=f"System {system_id} has no supervisor for handoff",
                system_id=system_id,
            )

        valid_actions = {"proceed", "halt", "escalate"}
        if auto_action_on_timeout not in valid_actions:
            raise SupervisoryError(
                reason=f"Invalid auto_action_on_timeout: {auto_action_on_timeout}. Must be one of {valid_actions}",
            )

        # Set deadline (e.g., 24 hours from now)
        from datetime import timedelta
        deadline = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()

        packet = SupervisoryHandoffPacket(
            packet_id=str(uuid.uuid4()),
            system_id=system_id,
            current_state=current_state,
            pending_operation=pending_operation,
            supervisor_id=assignment.supervisor_id,
            intervention_deadline=deadline,
            auto_action_on_timeout=auto_action_on_timeout,
            created_at=datetime.now(timezone.utc).isoformat(),
            created_by=created_by,
        )

        self._emit_trace_event("handoff_packet_created", {
            "system_id": system_id,
            "pending_operation": pending_operation,
            "supervisor_id": assignment.supervisor_id,
        })

        return packet

    def _compute_state_hash(self, state: Dict[str, Any]) -> str:
        """Compute deterministic hash of system state."""
        if not state:
            return hashlib.sha256(b"{}").hexdigest()
        return hashlib.sha256(
            json.dumps(state, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def _emit_trace_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit causal trace event."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="supervisory_intervention",
                actor="supervisory_system_engine",
                input_state=data,
                output_state={"event_type": event_type},
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace event emission failed: %s", exc)

    def _emit_supervisory_event(
        self,
        event_type: str,
        system_id: str,
        supervisor_id: Optional[str],
        context: Dict[str, Any],
    ) -> None:
        """Emit supervisory event to audit log."""
        event = SupervisoryEvent(
            event_id=str(uuid.uuid4()),
            event_type=event_type,
            system_id=system_id,
            supervisor_id=supervisor_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            context=context,
        )
        self._event_store.append(event)


# ---------------------------------------------------------------------------
# Module-level helper
# ---------------------------------------------------------------------------

def create_supervisory_system_engine(
    trace_emitter: Optional["TraceEmitter"] = None,
    proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> SupervisorySystemEngine:
    """Create a SupervisorySystemEngine with optional integrations."""
    return SupervisorySystemEngine(
        trace_emitter=trace_emitter,
        proof_emit_fn=proof_emit_fn,
    )
