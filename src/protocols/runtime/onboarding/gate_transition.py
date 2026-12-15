"""
WQ-UNI-142 — Gate Transition Orchestration Engine.

Implements gate transition authorization and history tracking for the
onboarding subsystem. Provides transition authorization, recording, and
retrieval of transition history.

Reference pattern: runtime/compliance/hipaa_npp.py

Admissibility rules enforced:
  1. All dataclasses frozen for immutability.
  2. transitioned_at is ISO8601 UTC timestamp.
  3. Transitions are immutable once recorded.
  4. Actor must be authorized (non-empty actor_id).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class GateTransitionError(ValueError):
    """
    Raised when a gate transition is invalid or unauthorized.

    Attributes:
        reason: Description of why the transition was rejected.
    """

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


# ---------------------------------------------------------------------------
# Core types — all frozen for immutability guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GateTransition:
    """
    Immutable record of a gate transition event.

    Records that a system transitioned from one gate to another, authorized
    by a specific actor. Once recorded, transitions cannot be modified.

    Fields:
        transition_id:    Unique identifier for this transition (uuid4).
        system_id:        Identifier of the system undergoing transition.
        from_gate:        The gate the system is transitioning from.
        to_gate:          The gate the system is transitioning to.
        authorized_by:    Actor ID who authorized this transition.
        transitioned_at:  ISO8601 UTC timestamp of the transition.
        conditions_met:   List of conditions that were satisfied for this
                          transition to be authorized.
    """
    transition_id: str
    system_id: str
    from_gate: str
    to_gate: str
    authorized_by: str
    transitioned_at: str
    conditions_met: tuple[str, ...]

    def to_dict(self) -> dict:
        """Convert to dictionary representation."""
        return {
            "transition_id": self.transition_id,
            "system_id": self.system_id,
            "from_gate": self.from_gate,
            "to_gate": self.to_gate,
            "authorized_by": self.authorized_by,
            "transitioned_at": self.transitioned_at,
            "conditions_met": list(self.conditions_met),
        }


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

class GateTransitionStore:
    """
    In-memory, thread-safe store for GateTransition records.

    Supports write and lookup by system_id. No persistence layer —
    in-memory only, matching the ComplianceStore pattern.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._transitions: Dict[str, List[GateTransition]] = {}

    def record_transition(self, record: GateTransition) -> None:
        """Store a transition record, indexed by system_id."""
        with self._lock:
            system_id = record.system_id
            if system_id not in self._transitions:
                self._transitions[system_id] = []
            self._transitions[system_id].append(record)

    def get_transitions(self, system_id: str) -> List[GateTransition]:
        """Return all transition records for the given system_id."""
        with self._lock:
            return list(self._transitions.get(system_id, []))

    def list_all_transitions(self) -> List[GateTransition]:
        """Return all transition records across all systems."""
        with self._lock:
            all_transitions: List[GateTransition] = []
            for transitions in self._transitions.values():
                all_transitions.extend(transitions)
            return all_transitions


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class GateTransitionOrchestrator:
    """
    Orchestrates gate transition authorization and recording.

    Responsibilities:
      - authorize_transition(): Authorize and record a gate transition.
      - get_transitions(): Retrieve transition history for a system.

    All transitions are immutable once recorded. Actor authorization is
    validated by ensuring actor_id is non-empty.
    """

    def __init__(self, store: GateTransitionStore) -> None:
        self._store = store

    def _validate_actor(self, actor_id: str) -> None:
        """
        Validate that the actor is authorized.

        Simple check: actor_id must be non-empty.

        Args:
            actor_id: The actor ID to validate.

        Raises:
            GateTransitionError: If actor_id is empty.
        """
        if not actor_id or not actor_id.strip():
            raise GateTransitionError("actor_id must be non-empty")

    def _validate_transition(
        self,
        system_id: str,
        from_gate: str,
        to_gate: str,
    ) -> None:
        """
        Validate transition parameters.

        Args:
            system_id: The system undergoing transition.
            from_gate: The source gate.
            to_gate: The destination gate.

        Raises:
            GateTransitionError: If transition parameters are invalid.
        """
        if not system_id or not system_id.strip():
            raise GateTransitionError("system_id must be non-empty")
        if not from_gate or not from_gate.strip():
            raise GateTransitionError("from_gate must be non-empty")
        if not to_gate or not to_gate.strip():
            raise GateTransitionError("to_gate must be non-empty")
        if from_gate == to_gate:
            raise GateTransitionError(
                "from_gate and to_gate must be different"
            )

    def authorize_transition(
        self,
        system_id: str,
        from_gate: str,
        to_gate: str,
        actor_id: str,
        conditions_met: List[str] | None = None,
    ) -> GateTransition:
        """
        Authorize and record a gate transition.

        Validates the actor and transition parameters, then creates an
        immutable GateTransition record.

        Args:
            system_id:      The system undergoing transition.
            from_gate:      The gate the system is transitioning from.
            to_gate:        The gate the system is transitioning to.
            actor_id:       The actor authorizing this transition.
            conditions_met: Optional list of conditions satisfied for this
                            transition.

        Returns:
            The created GateTransition record.

        Raises:
            GateTransitionError: If actor is unauthorized or transition
                                 parameters are invalid.
        """
        import uuid

        # Validate actor authorization
        self._validate_actor(actor_id)

        # Validate transition parameters
        self._validate_transition(system_id, from_gate, to_gate)

        # Create the transition record
        transition = GateTransition(
            transition_id=str(uuid.uuid4()),
            system_id=system_id,
            from_gate=from_gate,
            to_gate=to_gate,
            authorized_by=actor_id,
            transitioned_at=datetime.now(timezone.utc).isoformat(),
            conditions_met=tuple(conditions_met or []),
        )

        # Record the transition
        self._store.record_transition(transition)

        return transition

    def get_transitions(self, system_id: str) -> List[GateTransition]:
        """
        Retrieve all transition records for a system.

        Args:
            system_id: The system to retrieve transitions for.

        Returns:
            List of GateTransition records for the system, in chronological
            order (oldest first).
        """
        return self._store.get_transitions(system_id)
