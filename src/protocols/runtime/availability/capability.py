"""
Capability State -- WQ-UNI-3507.

First-class runtime capability states. Peer to SLATier/DegradedMode in
runtime/availability/sla.py. SLATier describes infrastructure-level
availability (FULL/DEGRADED/UNAVAILABLE); CapabilityState describes
feature-level existence and readiness.

NOT_IMPLEMENTED: Feature does not exist. Will not respond. Distinct from
    UNAVAILABLE (feature exists but infra cannot serve it) and from error
    (unexpected failure). A known, declared absence -- not a silent gap.

Aligns with WQ-UNI-3506 CapabilityFlag vocabulary:
    NOT_IMPLEMENTED <-> NOT_IMPLEMENTED
    AVAILABLE       <-> SUPPORTED
    DEGRADED        <-> DEGRADED
    UNAVAILABLE     <-> UNAVAILABLE, BLOCKED
"""

from __future__ import annotations

from enum import Enum


class CapabilityState(str, Enum):
    """First-class runtime capability state.

    Values
    ------
    NOT_IMPLEMENTED
        Feature does not exist. Will not respond. This is an explicit
        declaration of absence -- never inferred from a 404 or a missing
        import. Systems MUST return this state directly when queried.

    AVAILABLE
        Feature is fully operational. All functionality works as expected.

    DEGRADED
        Feature is operational but at reduced capability. Some functionality
        may be limited or slower than normal. Matches SLATier.DEGRADED
        semantics at the feature level.

    UNAVAILABLE
        Feature exists but cannot currently serve requests. Typically due to
        infrastructure failure, dependency outage, or resource exhaustion.
        Differs from NOT_IMPLEMENTED: UNAVAILABLE means "was built, can't
        serve"; NOT_IMPLEMENTED means "was never built."
    """

    NOT_IMPLEMENTED = "not_implemented"
    AVAILABLE = "available"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"

    def can_serve(self) -> bool:
        """Return True if this state allows serving requests."""
        return self in (CapabilityState.AVAILABLE, CapabilityState.DEGRADED)

    def is_terminal(self) -> bool:
        """Return True if this state is terminal (will not change without
        intervention)."""
        return self == CapabilityState.NOT_IMPLEMENTED


def capability_state_from_string(value: str) -> CapabilityState:
    """Convert a string to CapabilityState, defaulting to NOT_IMPLEMENTED
    for unrecognised values -- safe refusal over silent assumption."""
    try:
        return CapabilityState(value)
    except ValueError:
        return CapabilityState.NOT_IMPLEMENTED
