"""
WQ-UNI-064 — Autonomy Ladder Enforcement: Store

Append-only JSONL store for autonomy ladder state transitions.

Design constraints:
  - Thread-safe append operations
  - In-memory cache with persistent JSONL backing
  - Query by system_id, transition type, and temporal range
  - Current state tracking per system
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .autonomy_ladder_schema import (
    AutonomyLevel,
    TransitionType,
    LadderState,
    TransitionRecord,
    LadderTransitionReport,
    TransitionRejection,
    LEVEL_ORDER,
)

DEFAULT_STORE_PATH = Path("runtime_state/autonomy_ladder_transitions.jsonl")


class AutonomyLadderStore:
    """
    Append-only store for autonomy ladder transitions.

    Stores transition records in memory and persists to JSONL for audit trail.
    Tracks current state per system.
    """

    def __init__(self, storage_path: Path = DEFAULT_STORE_PATH) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._transitions: List[TransitionRecord] = []
        self._rejections: List[TransitionRejection] = []
        self._current_states: Dict[str, LadderState] = {}  # system_id -> state
        self._load()

    def _load(self) -> None:
        """Load existing records from JSONL file."""
        if not self._path.exists():
            return

        self._path.parent.mkdir(parents=True, exist_ok=True)

        with open(self._path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    record_type = data.get("record_type", "transition")

                    if record_type == "transition":
                        self._transitions.append(TransitionRecord.from_dict(data))
                    elif record_type == "rejection":
                        self._rejections.append(TransitionRejection.from_dict(data))
                    elif record_type == "state":
                        state = LadderState.from_dict(data)
                        self._current_states[state.system_id] = state
                except (json.JSONDecodeError, KeyError):
                    # Skip malformed records but continue loading
                    pass

        # Rebuild current states from transitions if no state records exist
        if not self._current_states and self._transitions:
            self._rebuild_current_states()

    def _rebuild_current_states(self) -> None:
        """Rebuild current states from transition history."""
        for transition in self._transitions:
            if not transition.rejection_reason:  # Skip rejected transitions
                state = LadderState(
                    state_id=f"state_{transition.system_id}_{len(self._current_states)}",
                    system_id=transition.system_id,
                    current_level=transition.to_level,
                    achieved_at=transition.transitioned_at,
                    achieved_by=transition.transitioned_by,
                    evidence_summary=transition.transition_reason,
                    performance_metrics={},
                    safety_incidents=0,
                    authorized_by=transition.authorized_by,
                )
                self._current_states[transition.system_id] = state

    def _ensure_dir(self) -> None:
        """Ensure the directory for the storage path exists."""
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def record_transition(self, transition: TransitionRecord) -> None:
        """
        Record a successful autonomy level transition.

        Args:
            transition: The transition record to store

        Raises:
            ValueError: If transition is None
        """
        if transition is None:
            raise ValueError("Transition cannot be None")

        with self._lock:
            self._transitions.append(transition)

            # Update current state
            state = LadderState(
                state_id=f"state_{transition.system_id}_{len(self._transitions)}",
                system_id=transition.system_id,
                current_level=transition.to_level,
                achieved_at=transition.transitioned_at,
                achieved_by=transition.transitioned_by,
                evidence_summary=transition.transition_reason,
                performance_metrics={},
                safety_incidents=0 if transition.safety_gate_passed else 1,
                authorized_by=transition.authorized_by,
            )
            self._current_states[transition.system_id] = state

            # Persist to JSONL
            self._ensure_dir()
            with open(self._path, "a") as f:
                # Write transition
                trans_data = transition.to_dict()
                trans_data["record_type"] = "transition"
                f.write(json.dumps(trans_data) + "\n")

                # Write updated state
                state_data = state.to_dict()
                state_data["record_type"] = "state"
                f.write(json.dumps(state_data) + "\n")

    def record_rejection(self, rejection: TransitionRejection) -> None:
        """
        Record a rejected transition attempt.

        Args:
            rejection: The rejection record to store

        Raises:
            ValueError: If rejection is None
        """
        if rejection is None:
            raise ValueError("Rejection cannot be None")

        with self._lock:
            self._rejections.append(rejection)
            self._ensure_dir()
            with open(self._path, "a") as f:
                data = rejection.to_dict()
                data["record_type"] = "rejection"
                f.write(json.dumps(data) + "\n")

    def get_current_state(self, system_id: str) -> Optional[LadderState]:
        """
        Get the current autonomy state for a system.

        Args:
            system_id: System identifier

        Returns:
            Current LadderState or None if system not tracked
        """
        return self._current_states.get(system_id)

    def get_transitions_for_system(self, system_id: str) -> List[TransitionRecord]:
        """
        Get all transitions for a system.

        Args:
            system_id: System identifier

        Returns:
            List of TransitionRecord sorted by transition time
        """
        transitions = [t for t in self._transitions if t.system_id == system_id]
        return sorted(transitions, key=lambda t: t.transitioned_at)

    def get_rejections_for_system(self, system_id: str) -> List[TransitionRejection]:
        """
        Get all rejections for a system.

        Args:
            system_id: System identifier

        Returns:
            List of TransitionRejection sorted by rejection time
        """
        rejections = [r for r in self._rejections if r.system_id == system_id]
        return sorted(rejections, key=lambda r: r.rejected_at)

    def get_transitions_by_type(self, transition_type: TransitionType) -> List[TransitionRecord]:
        """
        Get all transitions of a specific type.

        Args:
            transition_type: Type of transition to filter by

        Returns:
            List of matching TransitionRecord
        """
        return [t for t in self._transitions if t.transition_type == transition_type]

    def get_all_transitions(self) -> List[TransitionRecord]:
        """Get all transition records."""
        return list(self._transitions)

    def get_all_rejections(self) -> List[TransitionRejection]:
        """Get all rejection records."""
        return list(self._rejections)

    def get_transition_history(
        self,
        system_id: str,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> List[TransitionRecord]:
        """
        Get transition history for a system with optional time filters.

        Args:
            system_id: System identifier
            since: ISO8601 timestamp - return transitions after this time
            until: ISO8601 timestamp - return transitions before this time

        Returns:
            List of matching TransitionRecord
        """
        transitions = [t for t in self._transitions if t.system_id == system_id]

        if since:
            transitions = [t for t in transitions if t.transitioned_at >= since]

        if until:
            transitions = [t for t in transitions if t.transitioned_at <= until]

        return sorted(transitions, key=lambda t: t.transitioned_at)

    def generate_report(self, system_id: str) -> Optional[LadderTransitionReport]:
        """
        Generate a transition report for a system.

        Args:
            system_id: System identifier

        Returns:
            LadderTransitionReport or None if system not found
        """
        current_state = self.get_current_state(system_id)
        if current_state is None:
            return None

        transitions = self.get_transitions_for_system(system_id)

        progressions = sum(1 for t in transitions if t.transition_type == TransitionType.PROGRESSION)
        regressions = sum(1 for t in transitions if t.transition_type == TransitionType.REGRESSION)
        emergency_regressions = sum(1 for t in transitions if t.transition_type == TransitionType.EMERGENCY_REGRESSION)
        rejected = sum(1 for t in transitions if t.rejection_reason is not None)

        # Calculate average time at each level
        time_at_level: Dict[str, List[float]] = {level.value: [] for level in AutonomyLevel}
        for i, transition in enumerate(transitions):
            level_days = time_at_level[transition.from_level.value]
            if i + 1 < len(transitions):
                from_dt = datetime.fromisoformat(transition.transitioned_at.replace("Z", "+00:00"))
                to_dt = datetime.fromisoformat(transitions[i + 1].transitioned_at.replace("Z", "+00:00"))
                days = (to_dt - from_dt).total_seconds() / 86400
                level_days.append(days)

        average_time = {
            level: sum(days) / len(days) if days else 0.0
            for level, days in time_at_level.items()
        }

        return LadderTransitionReport(
            report_id=f"report_{system_id}_{datetime.now(timezone.utc).isoformat()}",
            generated_at=datetime.now(timezone.utc).isoformat(),
            system_id=system_id,
            current_level=current_state.current_level,
            total_transitions=len(transitions),
            progressions=progressions,
            regressions=regressions,
            emergency_regressions=emergency_regressions,
            rejected_transitions=rejected,
            transition_history=transitions,
            average_time_at_level=average_time,
        )

    def query(
        self,
        system_id: Optional[str] = None,
        transition_type: Optional[TransitionType] = None,
        from_level: Optional[AutonomyLevel] = None,
        to_level: Optional[AutonomyLevel] = None,
    ) -> List[TransitionRecord]:
        """
        Query transitions with filters.

        Args:
            system_id: Filter by system ID
            transition_type: Filter by transition type
            from_level: Filter by source level
            to_level: Filter by target level

        Returns:
            List of matching TransitionRecord
        """
        results = list(self._transitions)

        if system_id:
            results = [t for t in results if t.system_id == system_id]

        if transition_type:
            results = [t for t in results if t.transition_type == transition_type]

        if from_level:
            results = [t for t in results if t.from_level == from_level]

        if to_level:
            results = [t for t in results if t.to_level == to_level]

        return results


# Module-level singleton store
_store: Optional[AutonomyLadderStore] = None


def get_autonomy_ladder_store() -> AutonomyLadderStore:
    """Get the module-level singleton store."""
    global _store
    if _store is None:
        _store = AutonomyLadderStore()
    return _store


def reset_store() -> None:
    """Reset the module-level store (for testing)."""
    global _store
    _store = None
