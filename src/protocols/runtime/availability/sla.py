"""
InnerLight — SLA Definition & Degraded Mode Behavior (WQ-341).

Defines system availability expectations, degraded mode contracts, and the
user-facing status surface for the InnerLight runtime.

SLA Targets
-----------
FULL        All runtime capabilities available. Profile resolution, memory,
            governance enforcement, and execution are all operational.

DEGRADED    Reduced capability set. At least one named DegradedMode is active.
            The system continues to serve requests within the constraints of
            the active degradation. Users receive explicit notification of
            reduced capability.

UNAVAILABLE The runtime cannot safely serve requests. No execution proceeds.
            All requests return a structured refusal with status detail.

Degraded Mode Contracts
-----------------------
Each DegradedMode names a specific subsystem failure. Multiple modes may be
active simultaneously. The set of active modes is reported in SystemStatus.

MEMORY_UNAVAILABLE      Memory store cannot be read or written. Sessions
                        proceed without persistent context. No prior facts
                        are retrievable.

PROFILE_UNAVAILABLE     Profile resolution failed. Execution proceeds with
                        default governance boundaries only. No client-specific
                        configuration is applied.

GOVERNANCE_READONLY     Governance controls are readable but cannot be updated.
                        Rule evaluation and enforcement continue. Override
                        requests and governance changes are rejected.

EXECUTION_SUSPENDED     Active execution is halted pending operator review.
                        No new turns are processed. Existing sessions are
                        preserved but frozen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import FrozenSet


class SLATier(str, Enum):
    """Service availability tier."""

    FULL = "full"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class DegradedMode(str, Enum):
    """Named degradation causes surfaced to users and operators."""

    MEMORY_UNAVAILABLE = "memory_unavailable"
    PROFILE_UNAVAILABLE = "profile_unavailable"
    GOVERNANCE_READONLY = "governance_readonly"
    EXECUTION_SUSPENDED = "execution_suspended"


# Human-readable descriptions keyed by DegradedMode, surfaced in status responses.
_DEGRADED_MODE_DESCRIPTIONS: dict[DegradedMode, str] = {
    DegradedMode.MEMORY_UNAVAILABLE: (
        "Memory store is unavailable. Sessions proceed without persistent context; "
        "no prior facts are retrievable."
    ),
    DegradedMode.PROFILE_UNAVAILABLE: (
        "Profile resolution failed. Execution proceeds with default governance "
        "boundaries only; no client-specific configuration is applied."
    ),
    DegradedMode.GOVERNANCE_READONLY: (
        "Governance controls are read-only. Rule evaluation continues, but override "
        "requests and governance changes are rejected."
    ),
    DegradedMode.EXECUTION_SUSPENDED: (
        "Execution is suspended pending operator review. No new turns are processed."
    ),
}


@dataclass(frozen=True)
class SystemStatus:
    """
    Current system availability state.

    Attributes:
        tier: The active SLA tier.
        active_degraded_modes: Frozenset of active DegradedMode values.
            Empty when tier is FULL.
        user_message: Human-readable summary suitable for surfacing to users.
    """

    tier: SLATier
    active_degraded_modes: FrozenSet[DegradedMode] = field(default_factory=frozenset)
    user_message: str = ""

    def is_operational(self) -> bool:
        """Return True if the system can serve requests (FULL or DEGRADED)."""
        return self.tier in (SLATier.FULL, SLATier.DEGRADED)

    def to_dict(self) -> dict:
        """Serialisable representation for API and MCP responses."""
        return {
            "tier": self.tier.value,
            "active_degraded_modes": sorted(m.value for m in self.active_degraded_modes),
            "user_message": self.user_message,
            "operational": self.is_operational(),
        }


def _build_user_message(tier: SLATier, modes: FrozenSet[DegradedMode]) -> str:
    if tier is SLATier.FULL:
        return "All systems operational."
    if tier is SLATier.UNAVAILABLE:
        return (
            "The InnerLight runtime is currently unavailable. "
            "No requests can be processed. Please contact your operator."
        )
    # DEGRADED — enumerate active mode descriptions
    lines = ["The InnerLight runtime is operating in degraded mode."]
    for mode in sorted(modes, key=lambda m: m.value):
        lines.append(f"  - {_DEGRADED_MODE_DESCRIPTIONS[mode]}")
    lines.append("Service continues within the constraints described above.")
    return "\n".join(lines)


def get_system_status(
    active_degraded_modes: FrozenSet[DegradedMode] | None = None,
) -> SystemStatus:
    """
    Return the current SystemStatus.

    This is the canonical user-facing status surface. Pass the set of
    DegradedMode values that are currently active; the tier is derived
    automatically.

    Args:
        active_degraded_modes: Frozenset of active DegradedMode values, or
            None / empty frozenset for a fully-operational system.

    Returns:
        SystemStatus with tier, active_degraded_modes, and user_message set.

    Examples:
        # Fully operational
        status = get_system_status()
        assert status.tier == SLATier.FULL

        # Memory subsystem down
        status = get_system_status(frozenset({DegradedMode.MEMORY_UNAVAILABLE}))
        assert status.tier == SLATier.DEGRADED

        # Execution suspended — system cannot serve requests
        status = get_system_status(frozenset({DegradedMode.EXECUTION_SUSPENDED}))
        assert status.tier == SLATier.UNAVAILABLE
    """
    if active_degraded_modes is None:
        active_degraded_modes = frozenset()

    if DegradedMode.EXECUTION_SUSPENDED in active_degraded_modes:
        tier = SLATier.UNAVAILABLE
    elif active_degraded_modes:
        tier = SLATier.DEGRADED
    else:
        tier = SLATier.FULL

    return SystemStatus(
        tier=tier,
        active_degraded_modes=active_degraded_modes,
        user_message=_build_user_message(tier, active_degraded_modes),
    )
