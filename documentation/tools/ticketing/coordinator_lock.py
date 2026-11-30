"""WQ-UNI-3444: advisory coordinator-lock primitives.

This module exports the ``CoordinatorLock`` dataclass returned by
``TicketingClient.begin_coordination`` / ``extend_coordination``.

The exception type (``CoordinatorLockHeld``) lives in
``tools.ticketing.client`` because it must subclass ``TicketingError``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CoordinatorLock:
    """Immutable record of a successful coordinator-lock acquisition."""

    wq_id: str
    agent_id: str
    expires_at: datetime
