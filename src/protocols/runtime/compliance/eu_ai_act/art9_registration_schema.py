# WQ-UNI-334
"""
runtime/compliance/eu_ai_act/art9_registration_schema.py -- WQ-UNI-334

EU AI Act Article 9 High-Risk AI System Registration Schema Definitions.

Implements the registration lifecycle state machine for Art 9 high-risk AI
system registration in the EU database (Art 20/23). Reuses
EUDatabaseRegistrationPayload from art16_29_conformity_pack_schema.py (WQ-UNI-245)
without redefining it.

Design constraints:
    - All dataclasses frozen (immutable once constructed)
    - All timestamps ISO8601 UTC
    - RegistrationState is a closed enum — no ad-hoc extension
    - EUDatabaseRegistrationPayload consumed from WQ-UNI-245, not redefined

Regulatory basis:
    - Regulation (EU) 2024/1689 (EU AI Act), Article 9, Article 20, Article 23
    - Art 23: high-risk AI systems must be registered in EU database before
      placing on the market or putting into service
    - Art 20: information required for registration
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
import uuid


# ---------------------------------------------------------------------------
# Registration State -- lifecycle enum
# ---------------------------------------------------------------------------

class RegistrationState(str, Enum):
    """
    Article 9 registration lifecycle states.

    Lifecycle: PENDING → ACTIVE → UPDATED → WITHDRAWN

    State descriptions:
        PENDING   -- Registration created but not yet activated in EU database.
                    System is not yet deployed/registered.
        ACTIVE   -- Registration is active in the EU database. System is
                    lawfully registered and may be placed on the market.
        UPDATED  -- Active registration has been updated with new information.
                    Original registration remains but superseded by update.
        WITHDRAWN -- Registration has been withdrawn. System is no longer
                    registered; withdrawal may be voluntary or regulatory.

    Transitions:
        PENDING  → ACTIVE   (via activate(), requires valid art9_package_ref
                              and conformity_pack_ref)
        ACTIVE   → UPDATED  (via update())
        ACTIVE   → WITHDRAWN (via withdraw())
        UPDATED  → UPDATED  (via update())
        UPDATED  → WITHDRAWN (via withdraw())

    Invalid transitions (enforced):
        PENDING  → UPDATED  (cannot update before activation)
        PENDING  → WITHDRAWN (cannot withdraw before activation)
        WITHDRAWN → any (terminal state)
    """
    PENDING = "pending"
    ACTIVE = "active"
    UPDATED = "updated"
    WITHDRAWN = "withdrawn"


# ---------------------------------------------------------------------------
# Art 9 Registration Record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Art9Registration:
    """
    Immutable record of an Article 9 high-risk AI system registration.

    This record tracks the registration lifecycle state independently of the
    conformity pack assembly (WQ-UNI-245 owns the pack; this module owns the
    EU database registration lifecycle).

    Fields:
        registration_id:    Unique identifier for this registration record.
        system_id:         AI system identifier this registration covers.
        annex_iii_category: Annex III category applicable to the system.
        state:             Current RegistrationState in the lifecycle.
        created_at:        ISO8601 UTC timestamp when registration was created.
        updated_at:        ISO8601 UTC timestamp of last state transition.
        withdrawn_at:      ISO8601 UTC timestamp when registration was withdrawn,
                           or None if not withdrawn.
        submitted_at:      ISO8601 UTC timestamp when submitted to EU database,
                           or None if not yet submitted.
        art9_package_ref:   Art 9 risk management package reference (required for
                           activation).
        conformity_pack_ref: Art 16-29 conformity pack reference (required for
                           activation).
    """
    registration_id: str
    system_id: str
    annex_iii_category: str
    state: RegistrationState
    created_at: str                     # ISO8601 UTC
    updated_at: str                      # ISO8601 UTC
    withdrawn_at: Optional[str] = None   # ISO8601 UTC; None if not withdrawn
    submitted_at: Optional[str] = None  # ISO8601 UTC; None if not submitted
    art9_package_ref: str = ""          # required for activation
    conformity_pack_ref: str = ""       # required for activation

    def to_dict(self) -> dict:
        return {
            "registration_id": self.registration_id,
            "system_id": self.system_id,
            "annex_iii_category": self.annex_iii_category,
            "state": self.state.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "withdrawn_at": self.withdrawn_at,
            "submitted_at": self.submitted_at,
            "art9_package_ref": self.art9_package_ref,
            "conformity_pack_ref": self.conformity_pack_ref,
        }

    def is_active(self) -> bool:
        """Returns True if registration is in ACTIVE or UPDATED state."""
        return self.state in (RegistrationState.ACTIVE, RegistrationState.UPDATED)

    def is_terminal(self) -> bool:
        """Returns True if registration is in WITHDRAWN terminal state."""
        return self.state == RegistrationState.WITHDRAWN


# ---------------------------------------------------------------------------
# Registration Lifecycle Event
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegistrationLifecycleEvent:
    """
    Immutable record of a registration lifecycle state transition.

    Emitted for every state transition in the Art 9 registration lifecycle.
    All events are written to ImmutableEventLog for audit trail.

    Fields:
        event_id:          Unique identifier for this event.
        registration_id:   Reference to the Art9Registration record.
        from_state:        Previous RegistrationState before transition.
        to_state:          New RegistrationState after transition.
        triggered_by:      Actor/system that triggered the transition.
        timestamp:         ISO8601 UTC timestamp of the transition.
    """
    event_id: str
    registration_id: str
    from_state: Optional[RegistrationState]  # None for initial creation
    to_state: RegistrationState
    triggered_by: str
    timestamp: str                           # ISO8601 UTC

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "registration_id": self.registration_id,
            "from_state": self.from_state.value if self.from_state else None,
            "to_state": self.to_state.value,
            "triggered_by": self.triggered_by,
            "timestamp": self.timestamp,
        }


# ---------------------------------------------------------------------------
# Failure Modes -- Typed Exceptions
# ---------------------------------------------------------------------------

class Art9RegistrationError(ValueError):
    """Base exception for Art 9 registration errors."""


class InvalidStateTransitionError(Art9RegistrationError):
    """
    Raised when a registration state transition is not permitted.

    Triggers:
        - activate() called when state is not PENDING
        - update() called when state is PENDING or WITHDRAWN
        - withdraw() called when state is WITHDRAWN
        - Any transition from WITHDRAWN state
    """
    def __init__(
        self,
        registration_id: str,
        from_state: RegistrationState,
        to_state: RegistrationState,
    ) -> None:
        self.registration_id = registration_id
        self.from_state = from_state
        self.to_state = to_state
        super().__init__(
            f"Invalid transition for registration {registration_id}: "
            f"{from_state.value} → {to_state.value}"
        )


class RegistrationNotFoundError(Art9RegistrationError):
    """
    Raised when a registration record is not found in the store.

    Triggers:
        - get_registration() called with an unknown registration_id
        - activate/update/withdraw called with an unknown registration_id
    """
    def __init__(self, registration_id: str) -> None:
        self.registration_id = registration_id
        super().__init__(f"Registration {registration_id} not found")


class ActivationPrerequisitesNotMetError(Art9RegistrationError):
    """
    Raised when activation is attempted without meeting prerequisites.

    Triggers:
        - activate() called without a valid art9_package_ref
        - activate() called without a valid conformity_pack_ref
    """
    def __init__(self, registration_id: str, missing_prerequisite: str) -> None:
        self.registration_id = registration_id
        self.missing_prerequisite = missing_prerequisite
        super().__init__(
            f"Cannot activate registration {registration_id}: "
            f"missing {missing_prerequisite}"
        )
