"""
WQ-379 — On-Call rotation scheduler.

Manages on-call shift rotation, current assignee resolution,
and shift handoff.

Design constraints:
  - Rotation state is append-only (shifts are immutable after creation).
  - Persistence is delegated to runtime/state/ — this module owns logic only.
  - Thread-safe for concurrent access.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator, Optional

from src.protocols.runtime.oncalls.schema import OnCallRole, OnCallShift


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class NoActiveShiftError(Exception):
    """Raised when no active on-call shift exists for the requested role."""


# ---------------------------------------------------------------------------
# On-Call Rotation
# ---------------------------------------------------------------------------


@dataclass
class OnCallRotation:
    """
    Stateful on-call rotation scheduler.

    Manages a list of OnCallShift records in insertion order. The active shift
    for each role is the most recent shift with ended_at=None that has the
    matching role.

    Thread-safe.

    Parameters
    ----------
    rotation_order : list of actor_id strings defining the rotation sequence.
    shift_duration_hours : default duration of each shift in hours.
    """

    rotation_order: list[str]
    shift_duration_hours: int = 8
    _shifts: list[OnCallShift] = None
    _lock: threading.Lock = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "_shifts", [])
        object.__setattr__(self, "_lock", threading.Lock())

    # ------------------------------------------------------------------
    # Shift management
    # ------------------------------------------------------------------

    def create_shift(
        self,
        assignee: str,
        role: OnCallRole,
        started_at: Optional[datetime] = None,
    ) -> OnCallShift:
        """
        Create and append a new on-call shift.

        If an active shift already exists for the given role, it is closed
        (ended_at set) before the new shift begins.

        Parameters
        ----------
        assignee   : actor_id of the person going on call.
        role       : OnCallRole for this shift.
        started_at : UTC datetime when the shift starts; defaults to now.

        Returns
        -------
        OnCallShift — the newly created shift record.
        """
        if started_at is None:
            started_at = datetime.now(timezone.utc)

        with self._lock:
            # Close any active shift for this role
            self._close_active_shift(role)

            rotation_index = len(self._shifts)
            shift = OnCallShift(
                shift_id=str(uuid.uuid4()),
                assignee=assignee,
                role=role,
                started_at=started_at,
                ended_at=None,
                rotation_index=rotation_index,
            )
            self._shifts.append(shift)
            return shift

    def _close_active_shift(self, role: OnCallRole) -> None:
        """Set ended_at on the active shift for the given role, if any."""
        now = datetime.now(timezone.utc)
        for shift in reversed(self._shifts):
            if shift.role == role and shift.ended_at is None:
                closed_shift = OnCallShift(
                    shift_id=shift.shift_id,
                    assignee=shift.assignee,
                    role=shift.role,
                    started_at=shift.started_at,
                    ended_at=now,
                    rotation_index=shift.rotation_index,
                )
                idx = self._shifts.index(shift)
                self._shifts[idx] = closed_shift
                break

    def end_shift(self, shift_id: str, ended_at: Optional[datetime] = None) -> OnCallShift:
        """
        End an on-call shift by shift_id.

        Parameters
        ----------
        shift_id  : Identifier of the shift to end.
        ended_at  : UTC datetime when the shift ends; defaults to now.

        Returns
        -------
        OnCallShift — the updated shift record.

        Raises
        ------
        ValueError : if shift_id is not found.
        """
        if ended_at is None:
            ended_at = datetime.now(timezone.utc)

        with self._lock:
            for i, shift in enumerate(self._shifts):
                if shift.shift_id == shift_id and shift.ended_at is None:
                    closed_shift = OnCallShift(
                        shift_id=shift.shift_id,
                        assignee=shift.assignee,
                        role=shift.role,
                        started_at=shift.started_at,
                        ended_at=ended_at,
                        rotation_index=shift.rotation_index,
                    )
                    self._shifts[i] = closed_shift
                    return closed_shift
            raise ValueError(f"No active shift found with shift_id={shift_id}")

    # ------------------------------------------------------------------
    # Active shift queries
    # ------------------------------------------------------------------

    def get_active_shift(self, role: OnCallRole) -> OnCallShift:
        """
        Return the currently active shift for the given role.

        Raises
        ------
        NoActiveShiftError : if no active shift exists for the role.
        """
        with self._lock:
            for shift in reversed(self._shifts):
                if shift.role == role and shift.ended_at is None:
                    return shift
            raise NoActiveShiftError(f"No active on-call shift for role={role.value}")

    def get_current_assignee(self, role: OnCallRole) -> str:
        """Return the actor_id of the current assignee for the given role."""
        return self.get_active_shift(role).assignee

    def get_rotation_index(self, role: OnCallRole) -> int:
        """Return the rotation_index of the current shift for the given role."""
        return self.get_active_shift(role).rotation_index

    def next_assignee(self, role: OnCallRole) -> str:
        """
        Return the actor_id of the next assignee in the rotation for the given role.

        Advances the rotation pointer by one position modulo len(rotation_order).
        """
        current_idx = self.get_rotation_index(role)
        next_idx = (current_idx + 1) % len(self.rotation_order)
        return self.rotation_order[next_idx]

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------

    def list_shifts(
        self,
        role: Optional[OnCallRole] = None,
        assignee: Optional[str] = None,
    ) -> list[OnCallShift]:
        """
        Return all shifts, optionally filtered.

        Parameters
        ----------
        role     : Filter by OnCallRole (default: all roles).
        assignee : Filter by actor_id (default: all assignees).

        Returns
        -------
        list of OnCallShift records in insertion order.
        """
        with self._lock:
            shifts = list(self._shifts)
        if role is not None:
            shifts = [s for s in shifts if s.role == role]
        if assignee is not None:
            shifts = [s for s in shifts if s.assignee == assignee]
        return shifts
