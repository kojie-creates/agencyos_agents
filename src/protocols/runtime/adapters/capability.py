"""
Adapter Capability Flags -- WQ-UNI-3506.

Standardised capability reporting vocabulary for adapters. Each adapter
reports its current capability state using one of five flags.

Aligns with WQ-UNI-3507 CapabilityState:
    SUPPORTED        -> CapabilityState.AVAILABLE
    DEGRADED         -> CapabilityState.DEGRADED
    UNAVAILABLE      -> CapabilityState.UNAVAILABLE
    BLOCKED          -> CapabilityState.UNAVAILABLE (with specific cause)
    NOT_IMPLEMENTED  -> CapabilityState.NOT_IMPLEMENTED

UNKNOWN (from existing adapter enums) is distinct from NOT_IMPLEMENTED:
    UNKNOWN = "we don't know the state"
    NOT_IMPLEMENTED = "we know it doesn't exist"
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class CapabilityFlag(str, Enum):
    """Standardised adapter capability reporting vocabulary.

    Values
    ------
    SUPPORTED
        Integration exists and is fully operational.

    DEGRADED
        Integration exists but operates at reduced capacity. Some
        functionality may be limited.

    UNAVAILABLE
        Integration exists but cannot currently serve requests. Typically
        due to infrastructure failure or dependency outage.

    BLOCKED
        Integration exists but is blocked by an external condition
        (authentication failure, quota exhaustion, policy restriction).

    NOT_IMPLEMENTED
        Integration does not exist. Will not respond. This is an explicit
        declaration of absence -- never inferred from missing data.
    """

    SUPPORTED = "supported"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    BLOCKED = "blocked"
    NOT_IMPLEMENTED = "not_implemented"

    def to_capability_state(self):
        """Map this flag to the core runtime CapabilityState (WQ-UNI-3507)."""
        from src.protocols.runtime.availability.capability import CapabilityState

        _map = {
            CapabilityFlag.SUPPORTED: CapabilityState.AVAILABLE,
            CapabilityFlag.DEGRADED: CapabilityState.DEGRADED,
            CapabilityFlag.UNAVAILABLE: CapabilityState.UNAVAILABLE,
            CapabilityFlag.BLOCKED: CapabilityState.UNAVAILABLE,
            CapabilityFlag.NOT_IMPLEMENTED: CapabilityState.NOT_IMPLEMENTED,
        }
        return _map[self]

    def can_serve(self) -> bool:
        """Return True if this flag allows serving requests."""
        return self in (CapabilityFlag.SUPPORTED, CapabilityFlag.DEGRADED)


@dataclass(frozen=True)
class AdapterCapability:
    """Capability report for a single adapter.

    Attributes
    ----------
    adapter_id : str
        Unique adapter identifier.
    capability : CapabilityFlag
        Current capability state.
    detail : str | None
        Human-readable detail. Required for BLOCKED and UNAVAILABLE;
        optional for other states.
    checked_at : str
        ISO8601 timestamp of capability check.
    """

    adapter_id: str
    capability: CapabilityFlag
    detail: str | None = None
    checked_at: str = ""

    def to_dict(self) -> dict:
        return {
            "adapter_id": self.adapter_id,
            "capability": self.capability.value,
            "detail": self.detail,
            "checked_at": self.checked_at,
        }


def capability_flag_from_string(value: str) -> CapabilityFlag:
    """Convert a string to CapabilityFlag, defaulting to NOT_IMPLEMENTED
    for unrecognised values -- safe refusal over silent assumption."""
    try:
        return CapabilityFlag(value)
    except ValueError:
        return CapabilityFlag.NOT_IMPLEMENTED
